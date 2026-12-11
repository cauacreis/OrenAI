"""Smoke test E2E de piloto OrenAI (Docker/PostGIS ou servidor local HTTP).

Valida o fluxo real ponta a ponta:
1. Healthchecks de banco (opcional via Docker Compose), backend (`/health`) e frontend (`/`).
2. Bloqueio 401 sem credenciais + emissão de JWT HS256 via `POST /api/v1/auth/token`.
3. Inferência `POST /api/v1/predict` com CSV PT-BR (`;`, vírgula decimal, `<LD`, UTM SIRGAS 2000).
4. Registro e leitura de feedback HITL (`POST/GET /api/v1/feedback`).
5. Exportação OGC GeoPackage `.gpkg` (`GET /api/v1/export?format=gpkg&crs=sirgas2000`) com
   validação real de integridade SQLite/OGC e geometrias WKB `GP`.
6. Emissão e verificação criptográfica SHA-256 de laudo técnico (`POST /api/v1/reports/{id}`
   + `GET /api/v1/reports/{report_id}/verify`).
7. Reinício real do backend (`docker compose restart backend` ou callback customizado) com
   revalidação da persistência de HITL, GeoJSON e laudo SHA-256.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
import json
import math
import os
from pathlib import Path
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile
import time
from typing import Any

import httpx

GPKG_APPLICATION_ID = 1196444487  # 0x47504B47 ("GPKG")
REQUIRED_GPKG_TABLES = frozenset(
    {
        "gpkg_spatial_ref_sys",
        "gpkg_contents",
        "gpkg_geometry_columns",
    }
)
# Coordenadas UTM Zona 22S (SIRGAS 2000) na região de Crixás / Pilar (GO),
# com delimitador ';', vírgula decimal PT-BR e teores censurados (<LD).
PILOT_PTBR_UTM_CSV = (
    "sample_id;unidade_litologica;x;y;au_ppb;cu_mgkg;zn_mgkg;pb_mgkg;fe_pct;mn_mgkg;ag_mgkg;dist_falha_km\n"
    "E2E-CRX-01;Rio Vermelho;612075;8392180;<5;42,5;61,2;24,0;4,6;3100;0,35;0,54\n"
    "E2E-CRX-02;Pilar;615200;8389500;12,3;28,0;48,5;14,2;3,1;950;<0,5;1,20\n"
    "E2E-CRX-03;Serra do Cotovelo;618450;8386200;8,7;55,4;72,0;18,5;5,2;2450;0,28;0,85\n"
    "E2E-CRX-04;Greenstone Crixas;610900;8394100;<5;36,8;52,1;11,0;3,9;1620;<0,2;1,75\n"
)


@dataclass(frozen=True)
class SmokeConfig:
    """Parâmetros de execução do smoke E2E."""

    backend_url: str = "http://127.0.0.1:8000"
    frontend_url: str = "http://127.0.0.1:8787"
    api_key: str = "orenai-dev-crixas-key"
    project_name: str = "piloto_e2e_crixas"
    compose_file: Path = Path("docker-compose.yml")
    timeout: float = 30.0
    health_wait_seconds: float = 45.0
    skip_docker_db_check: bool = False
    skip_restart: bool = False
    json_out: Path | None = None
    postgres_user: str = "orenai"
    postgres_db: str = "orenai_db"

    @classmethod
    def from_env(cls) -> SmokeConfig:
        """Constrói configuração a partir das variáveis de ambiente padrão."""
        return cls(
            backend_url=os.getenv("ORENAI_BACKEND_URL", "http://127.0.0.1:8000").rstrip("/"),
            frontend_url=os.getenv("ORENAI_FRONTEND_URL", "http://127.0.0.1:8787").rstrip("/"),
            api_key=os.getenv("ORENAI_API_KEY", "orenai-dev-crixas-key"),
            project_name=os.getenv("ORENAI_E2E_PROJECT", "piloto_e2e_crixas"),
            compose_file=Path(os.getenv("ORENAI_COMPOSE_FILE", "docker-compose.yml")),
            timeout=float(os.getenv("ORENAI_E2E_TIMEOUT", "30.0")),
            health_wait_seconds=float(os.getenv("ORENAI_E2E_HEALTH_WAIT", "45.0")),
            postgres_user=os.getenv("POSTGRES_USER", "orenai"),
            postgres_db=os.getenv("POSTGRES_DB", "orenai_db"),
        )


@dataclass
class SmokeStepResult:
    """Resultado individual de uma etapa do fluxo E2E."""

    name: str
    status: str  # "ok" | "skipped" | "failed"
    duration_ms: float
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class SmokeRunReport:
    """Relatório estruturado de uma execução completa do smoke E2E."""

    passed: bool
    backend_url: str
    frontend_url: str
    project_name: str
    prediction_id: str | None = None
    report_id: str | None = None
    sha256_hash: str | None = None
    top_sample_id: str | None = None
    steps: list[SmokeStepResult] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_geopackage_ogc(
    gpkg_bytes: bytes,
    *,
    expected_srs_id: int = 4674,
    expected_feature_count: int | None = None,
    expected_confirmed_sample_id: str | None = None,
) -> dict[str, Any]:
    """Valida integridade SQLite e conformidade OGC GeoPackage 1.2 de bytes `.gpkg`.

    Verifica:
    - Cabeçalho SQLite3 e `PRAGMA integrity_check == 'ok'`.
    - `PRAGMA application_id == 1196444487` (`GPKG`).
    - Existência das tabelas OGC obrigatórias (`gpkg_spatial_ref_sys`, `gpkg_contents`,
      `gpkg_geometry_columns`) e registro do SRS esperado (ex.: 4674 SIRGAS 2000).
    - Presença da tabela vetorial, contagem de feições, cabeçalho binário `GP` + WKB Point
      com coordenadas geográficas finitas válidas (`[-90, 90] × [-180, 180]`) e status HITL refletido.
    """
    if not gpkg_bytes or len(gpkg_bytes) < 100 or not gpkg_bytes.startswith(b"SQLite format 3\x00"):
        raise ValueError("Payload .gpkg inválido: cabeçalho SQLite 3 ausente ou arquivo truncado.")

    with tempfile.TemporaryDirectory(prefix="orenai_gpkg_") as tmp_dir:
        gpkg_path = Path(tmp_dir) / "validated.gpkg"
        gpkg_path.write_bytes(gpkg_bytes)

        conn: sqlite3.Connection | None = None
        try:
            conn = sqlite3.connect(str(gpkg_path))

            integrity = conn.execute("PRAGMA integrity_check;").fetchone()
            if not integrity or str(integrity[0]).lower() != "ok":
                raise ValueError(f"PRAGMA integrity_check falhou no GeoPackage: {integrity}")

            app_id_row = conn.execute("PRAGMA application_id;").fetchone()
            app_id = int(app_id_row[0]) if app_id_row else 0
            if app_id != GPKG_APPLICATION_ID:
                raise ValueError(
                    f"application_id inválido no GeoPackage: {app_id} (esperado {GPKG_APPLICATION_ID})."
                )

            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            missing_tables = REQUIRED_GPKG_TABLES - tables
            if missing_tables:
                raise ValueError(f"Tabelas OGC obrigatórias ausentes no .gpkg: {sorted(missing_tables)}")

            srs_row = conn.execute(
                "SELECT srs_id, srs_name FROM gpkg_spatial_ref_sys WHERE srs_id = ?",
                (expected_srs_id,),
            ).fetchone()
            if srs_row is None:
                raise ValueError(
                    f"SRS esperado ({expected_srs_id}) não registrado em gpkg_spatial_ref_sys."
                )

            contents = conn.execute(
                "SELECT table_name, data_type, srs_id FROM gpkg_contents WHERE data_type = 'features'"
            ).fetchall()
            if not contents:
                raise ValueError("Nenhuma camada vetorial (data_type='features') registrada em gpkg_contents.")

            feature_table, _, content_srs_id = contents[0]
            if int(content_srs_id) != expected_srs_id:
                raise ValueError(
                    f"SRS da camada '{feature_table}' é {content_srs_id} (esperado {expected_srs_id})."
                )
            if feature_table not in tables:
                raise ValueError(f"Tabela vetorial '{feature_table}' listada em gpkg_contents não existe.")

            geom_meta = conn.execute(
                "SELECT column_name, geometry_type_name, srs_id FROM gpkg_geometry_columns WHERE table_name = ?",
                (feature_table,),
            ).fetchone()
            if geom_meta is None:
                raise ValueError(f"Camada '{feature_table}' ausente em gpkg_geometry_columns.")
            geom_col, geom_type, geom_srs_id = geom_meta
            if str(geom_type).upper() != "POINT" or int(geom_srs_id) != expected_srs_id:
                raise ValueError(
                    f"Metadados geométricos inesperados em gpkg_geometry_columns: {geom_meta}"
                )

            rows = conn.execute(
                f'SELECT sample_id, status, "{geom_col}" FROM "{feature_table}"'
            ).fetchall()
            if not rows:
                raise ValueError(f"Tabela vetorial '{feature_table}' está vazia.")
            if expected_feature_count is not None and len(rows) != expected_feature_count:
                raise ValueError(
                    f"Contagem de feições no .gpkg ({len(rows)}) diverge do esperado ({expected_feature_count})."
                )

            confirmed_samples: list[str] = []
            envelope_sizes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}
            for sample_id, status_val, geom_blob in rows:
                if not isinstance(geom_blob, (bytes, bytearray)) or len(geom_blob) < 29:
                    raise ValueError(f"Geometria inválida/truncada na amostra '{sample_id}'.")
                if geom_blob[:2] != b"GP":
                    raise ValueError(
                        f"Cabeçalho binário OGC 'GP' ausente na geometria da amostra '{sample_id}'."
                    )
                flags = geom_blob[3]
                gp_endian = "<" if (flags & 0x01) else ">"
                blob_srs_id = struct.unpack(f"{gp_endian}i", geom_blob[4:8])[0]
                if blob_srs_id != expected_srs_id:
                    raise ValueError(
                        f"SRS embutido na geometria de '{sample_id}' é {blob_srs_id} (esperado {expected_srs_id})."
                    )
                env_code = (flags >> 1) & 0x07
                if env_code not in envelope_sizes:
                    raise ValueError(
                        f"Código de envelope OGC inválido/reservado ({env_code}) na amostra '{sample_id}'."
                    )
                wkb_offset = 8 + envelope_sizes[env_code]
                if len(geom_blob) < wkb_offset + 21:
                    raise ValueError(f"WKB truncado na geometria da amostra '{sample_id}'.")
                if geom_blob[wkb_offset] not in (0, 1):
                    raise ValueError(
                        f"Byte-order WKB inválido ({geom_blob[wkb_offset]}) na amostra '{sample_id}'."
                    )
                byte_order = "<" if geom_blob[wkb_offset] == 1 else ">"
                wkb_type = struct.unpack(f"{byte_order}I", geom_blob[wkb_offset + 1 : wkb_offset + 5])[0]
                if wkb_type != 1:
                    raise ValueError(f"Tipo WKB inesperado ({wkb_type}) na amostra '{sample_id}'.")
                lon, lat = struct.unpack(f"{byte_order}dd", geom_blob[wkb_offset + 5 : wkb_offset + 21])
                if not (math.isfinite(lat) and math.isfinite(lon)) or not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                    raise ValueError(f"Coordenadas inválidas no .gpkg para '{sample_id}': ({lat}, {lon}).")
                if status_val == "confirmado":
                    confirmed_samples.append(str(sample_id))

            if expected_confirmed_sample_id and expected_confirmed_sample_id not in confirmed_samples:
                raise ValueError(
                    f"Status HITL 'confirmado' não refletido no .gpkg para '{expected_confirmed_sample_id}'. "
                    f"Confirmados encontrados: {confirmed_samples}"
                )

            return {
                "integrity_check": "ok",
                "application_id": app_id,
                "feature_table": feature_table,
                "srs_id": expected_srs_id,
                "feature_count": len(rows),
                "confirmed_samples": confirmed_samples,
            }
        except sqlite3.DatabaseError as exc:
            raise ValueError(f"Erro SQLite ao abrir GeoPackage: {exc}") from exc
        finally:
            if conn is not None:
                conn.close()


def _require_docker_cli() -> str:
    docker_bin = shutil.which("docker")
    if not docker_bin:
        raise RuntimeError(
            "CLI 'docker' não encontrado no PATH. Instale o Docker Desktop/Engine ou execute com "
            "--skip-docker-db-check --skip-restart contra um servidor backend local."
        )
    return docker_bin


def check_docker_db_ready(
    compose_file: Path,
    *,
    postgres_user: str = "orenai",
    postgres_db: str = "orenai_db",
    timeout: float = 30.0,
) -> dict[str, Any]:
    """Executa `pg_isready` no serviço `db` do Docker Compose."""
    docker_bin = _require_docker_cli()
    cmd = [
        docker_bin,
        "compose",
        "-f",
        str(compose_file),
        "exec",
        "-T",
        "db",
        "pg_isready",
        "-U",
        postgres_user,
        "-d",
        postgres_db,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    output = (proc.stdout or proc.stderr or "").strip()
    if proc.returncode != 0:
        raise RuntimeError(f"Healthcheck PostGIS (pg_isready) falhou (rc={proc.returncode}): {output}")
    return {"command": " ".join(cmd), "output": output}


def restart_docker_backend(compose_file: Path, *, timeout: float = 60.0) -> None:
    """Reinicia o container `backend` via Docker Compose para validar persistência."""
    docker_bin = _require_docker_cli()
    cmd = [docker_bin, "compose", "-f", str(compose_file), "restart", "backend"]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"Falha ao reiniciar container backend (rc={proc.returncode}): {detail}")


def wait_for_backend_health(
    client: httpx.Client,
    backend_url: str,
    *,
    max_wait_seconds: float = 45.0,
    poll_interval: float = 0.4,
) -> dict[str, Any]:
    """Aguarda `GET /health` responder `200 OK` com `status == 'ok'`."""
    deadline = time.monotonic() + max_wait_seconds
    last_error = "sem resposta"
    while time.monotonic() < deadline:
        try:
            resp = client.get(f"{backend_url}/health", timeout=5.0)
            if resp.status_code == 200:
                payload = resp.json()
                if payload.get("status") == "ok":
                    return payload
                last_error = f"payload inesperado: {payload}"
            else:
                last_error = f"HTTP {resp.status_code}"
        except Exception as exc:  # noqa: BLE001
            last_error = f"{type(exc).__name__}: {exc}"
        time.sleep(poll_interval)
    raise RuntimeError(
        f"Backend em {backend_url}/health não ficou saudável após {max_wait_seconds:.1f}s ({last_error})."
    )


def _record_step(
    report: SmokeRunReport,
    name: str,
    fn: Callable[[], dict[str, Any]],
) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        details = fn()
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        report.steps.append(SmokeStepResult(name=name, status="ok", duration_ms=elapsed_ms, details=details))
        return details
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        report.steps.append(
            SmokeStepResult(
                name=name,
                status="failed",
                duration_ms=elapsed_ms,
                details={"error": str(exc)},
            )
        )
        raise


def run_smoke_e2e(
    config: SmokeConfig,
    *,
    restart_hook: Callable[[], None] | None = None,
) -> SmokeRunReport:
    """Executa toda a jornada E2E do piloto OrenAI contra um stack HTTP real."""
    backend_url = config.backend_url.rstrip("/")
    frontend_url = config.frontend_url.rstrip("/")
    report = SmokeRunReport(
        passed=False,
        backend_url=backend_url,
        frontend_url=frontend_url,
        project_name=config.project_name,
    )

    try:
        with httpx.Client(timeout=config.timeout, follow_redirects=True) as client:
            # 1a. Healthcheck banco PostGIS (Docker Compose)
            if config.skip_docker_db_check:
                report.steps.append(
                    SmokeStepResult(
                        name="db_healthcheck",
                        status="skipped",
                        duration_ms=0.0,
                        details={"reason": "skip_docker_db_check=True"},
                    )
                )
            else:
                _record_step(
                    report,
                    "db_healthcheck",
                    lambda: check_docker_db_ready(
                        config.compose_file,
                        postgres_user=config.postgres_user,
                        postgres_db=config.postgres_db,
                        timeout=config.timeout,
                    ),
                )

            # 1b. Healthcheck backend
            def _step_backend_health() -> dict[str, Any]:
                payload = wait_for_backend_health(
                    client,
                    backend_url,
                    max_wait_seconds=config.health_wait_seconds,
                )
                if payload.get("status") != "ok":
                    raise AssertionError(f"/health status != 'ok': {payload}")
                if payload.get("model_loaded") is not True:
                    raise AssertionError(f"/health model_loaded != True: {payload}")
                if payload.get("auth_required") is not True:
                    raise AssertionError(f"/health auth_required != True: {payload}")
                return payload

            _record_step(report, "backend_healthcheck", _step_backend_health)

            # 1c. Healthcheck frontend
            def _step_frontend_health() -> dict[str, Any]:
                resp = client.get(f"{frontend_url}/")
                if resp.status_code != 200:
                    raise AssertionError(f"Frontend {frontend_url}/ retornou HTTP {resp.status_code}")
                if "OrenAI" not in resp.text:
                    raise AssertionError("HTML do frontend não contém a marca 'OrenAI'.")
                return {"status_code": resp.status_code, "bytes": len(resp.content)}

            _record_step(report, "frontend_healthcheck", _step_frontend_health)

            # 2a. Auth negativa (401 sem credenciais)
            def _step_unauth_401() -> dict[str, Any]:
                resp = client.post(
                    f"{backend_url}/api/v1/predict",
                    json={"dataset_name": "unauth.json", "samples": []},
                )
                if resp.status_code != 401:
                    raise AssertionError(
                        f"POST /api/v1/predict sem credenciais deveria retornar 401, retornou {resp.status_code}."
                    )
                return {"status_code": resp.status_code}

            _record_step(report, "auth_unauthenticated_401", _step_unauth_401)

            # 2b. Emissão JWT HS256 via X-API-Key
            token_state: dict[str, str] = {}

            def _step_auth_token() -> dict[str, Any]:
                resp = client.post(
                    f"{backend_url}/api/v1/auth/token",
                    headers={"X-API-Key": config.api_key},
                )
                if resp.status_code != 200:
                    raise AssertionError(
                        f"POST /api/v1/auth/token falhou (HTTP {resp.status_code}): {resp.text}"
                    )
                body = resp.json()
                access_token = str(body.get("access_token") or "")
                tenant_id = str(body.get("tenant_id") or "")
                role = str(body.get("role") or "")
                if len(access_token.split(".")) != 3 or not tenant_id or not role:
                    raise AssertionError(f"Resposta JWT inválida: {body}")
                token_state["access_token"] = access_token
                token_state["tenant_id"] = tenant_id
                token_state["role"] = role
                return {"tenant_id": tenant_id, "role": role, "expires_in": body.get("expires_in")}

            _record_step(report, "auth_jwt_token", _step_auth_token)
            bearer_headers = {"Authorization": f"Bearer {token_state['access_token']}"}

            # 3. Predict com CSV PT-BR + UTM SIRGAS 2000
            pred_state: dict[str, Any] = {}

            def _step_predict_csv() -> dict[str, Any]:
                resp = client.post(
                    f"{backend_url}/api/v1/predict",
                    headers=bearer_headers,
                    files={
                        "file": (
                            "piloto_crixas_utm.csv",
                            PILOT_PTBR_UTM_CSV.encode("utf-8"),
                            "text/csv",
                        )
                    },
                    data={
                        "dataset_name": "piloto_crixas_utm.csv",
                        "project_name": config.project_name,
                        "intent": "Exploração de ouro orogênico em Crixás",
                    },
                )
                if resp.status_code != 200:
                    raise AssertionError(
                        f"POST /api/v1/predict falhou (HTTP {resp.status_code}): {resp.text}"
                    )
                body = resp.json()
                pred_id = str(body.get("prediction_id") or "")
                sample_count = int(body.get("sample_count") or 0)
                targets = body.get("targets") or []
                if not pred_id.startswith("pred_"):
                    raise AssertionError(f"prediction_id inválido: {pred_id}")
                if body.get("project_name") != config.project_name:
                    raise AssertionError(f"project_name divergente: {body.get('project_name')}")
                if sample_count != 4 or len(targets) != sample_count:
                    raise AssertionError(
                        f"sample_count esperado == 4 (payload fixo) e igual a len(targets); obtido {sample_count}/{len(targets)}."
                    )

                for t in targets:
                    lat = float(t["latitude"])
                    lon = float(t["longitude"])
                    if not (-19.6 <= lat <= -12.3 and -53.3 <= lon <= -45.8):
                        raise AssertionError(
                            f"Coordenada convertida de UTM fora de Goiás para {t['sample_id']}: ({lat}, {lon})"
                        )
                    score = float(t["score"])
                    pct = float(t["percentile"])
                    unc = float(t["uncertainty"])
                    if not (0.0 <= score <= 100.0):
                        raise AssertionError(f"Score fora de [0, 100]: {score}")
                    if not (0.0 <= pct <= 100.0):
                        raise AssertionError(f"Percentil fora de [0, 100]: {pct}")
                    if t.get("quartile") not in {"Q1", "Q2", "Q3", "Q4"}:
                        raise AssertionError(f"Quartil inválido: {t.get('quartile')}")
                    if not (0.0 <= unc <= 1.0):
                        raise AssertionError(f"Incerteza fora de [0, 1]: {unc}")
                    if t.get("uncertainty_level") not in {"BAIXA", "MEDIA", "ALTA"}:
                        raise AssertionError(f"uncertainty_level inválido: {t.get('uncertainty_level')}")
                    if not (t.get("shap_factors") and len(t["shap_factors"]) > 0):
                        raise AssertionError(f"shap_factors ausentes em {t['sample_id']}")

                top_target = targets[0]
                pred_state["prediction_id"] = pred_id
                pred_state["sample_count"] = sample_count
                pred_state["top_sample_id"] = str(top_target["sample_id"])
                report.prediction_id = pred_id
                report.top_sample_id = pred_state["top_sample_id"]
                return {
                    "prediction_id": pred_id,
                    "engine": body.get("engine"),
                    "sample_count": sample_count,
                    "top_sample_id": pred_state["top_sample_id"],
                    "top_score": top_target["score"],
                    "top_lat_lon": [top_target["latitude"], top_target["longitude"]],
                }

            _record_step(report, "predict_ptbr_utm_csv", _step_predict_csv)

            # 4. Feedback HITL (POST + GET)
            def _step_hitl_feedback() -> dict[str, Any]:
                post_resp = client.post(
                    f"{backend_url}/api/v1/feedback",
                    headers=bearer_headers,
                    json={
                        "prediction_id": pred_state["prediction_id"],
                        "sample_id": pred_state["top_sample_id"],
                        "status": "confirmado",
                        "notes": "Confirmado em smoke E2E: veio aurífero em zona de cisalhamento.",
                        "geologist_id": "geo_piloto_e2e",
                    },
                )
                if post_resp.status_code != 200:
                    raise AssertionError(
                        f"POST /api/v1/feedback falhou (HTTP {post_resp.status_code}): {post_resp.text}"
                    )
                created = post_resp.json()
                if created.get("status") != "confirmado":
                    raise AssertionError(f"Status HITL inesperado: {created}")

                get_resp = client.get(
                    f"{backend_url}/api/v1/feedback",
                    params={"prediction_id": pred_state["prediction_id"]},
                    headers=bearer_headers,
                )
                if get_resp.status_code != 200:
                    raise AssertionError(f"GET /api/v1/feedback falhou (HTTP {get_resp.status_code})")
                items = get_resp.json()
                matched = [
                    item
                    for item in items
                    if item.get("sample_id") == pred_state["top_sample_id"]
                    and item.get("status") == "confirmado"
                ]
                if not matched:
                    raise AssertionError("Feedback HITL salvo não apareceu em GET /api/v1/feedback.")
                return {
                    "feedback_id": created.get("id"),
                    "sample_id": pred_state["top_sample_id"],
                    "status": "confirmado",
                    "total_records": len(items),
                }

            _record_step(report, "hitl_feedback", _step_hitl_feedback)

            # 5. Export .gpkg + integridade SQLite OGC (SIRGAS 2000 / EPSG:4674)
            def _step_export_gpkg() -> dict[str, Any]:
                resp = client.get(
                    f"{backend_url}/api/v1/export",
                    params={
                        "format": "gpkg",
                        "crs": "sirgas2000",
                        "prediction_id": pred_state["prediction_id"],
                    },
                    headers=bearer_headers,
                )
                if resp.status_code != 200:
                    raise AssertionError(
                        f"GET /api/v1/export?format=gpkg falhou (HTTP {resp.status_code}): {resp.text}"
                    )
                ctype = (resp.headers.get("content-type") or "").lower()
                if "geopackage" not in ctype:
                    raise AssertionError(f"Content-Type inesperado para .gpkg: '{ctype}'")
                gpkg_info = validate_geopackage_ogc(
                    resp.content,
                    expected_srs_id=4674,
                    expected_feature_count=pred_state["sample_count"],
                    expected_confirmed_sample_id=pred_state["top_sample_id"],
                )
                gpkg_info["bytes"] = len(resp.content)
                return gpkg_info

            _record_step(report, "export_gpkg_ogc", _step_export_gpkg)

            # 6. Laudo técnico imutável SHA-256 (TASK-C6)
            report_state: dict[str, str] = {}

            def _step_audit_report() -> dict[str, Any]:
                create_resp = client.post(
                    f"{backend_url}/api/v1/reports/{pred_state['prediction_id']}",
                    headers=bearer_headers,
                )
                if create_resp.status_code != 200:
                    raise AssertionError(
                        f"POST /api/v1/reports falhou (HTTP {create_resp.status_code}): {create_resp.text}"
                    )
                created = create_resp.json()
                rep_id = str(created.get("report_id") or "")
                digest = str(created.get("sha256_hash") or "")
                if not rep_id.startswith("rep_") or len(digest) != 64:
                    raise AssertionError(f"Laudo inválido retornado: {created}")
                if int((created.get("summary") or {}).get("confirmed_count", 0)) < 1:
                    raise AssertionError(f"Laudo não capturou feedback confirmado: {created.get('summary')}")

                verify_resp = client.get(
                    f"{backend_url}/api/v1/reports/{rep_id}/verify",
                    headers=bearer_headers,
                )
                if verify_resp.status_code != 200:
                    raise AssertionError(
                        f"GET /api/v1/reports/{rep_id}/verify falhou (HTTP {verify_resp.status_code})"
                    )
                ver = verify_resp.json()
                if ver.get("valid") is not True or ver.get("sha256_hash") != digest or ver.get("expected_hash") != digest:
                    raise AssertionError(f"Verificação SHA-256 falhou: {ver}")

                report_state["report_id"] = rep_id
                report_state["sha256_hash"] = digest
                report.report_id = rep_id
                report.sha256_hash = digest
                return {
                    "report_id": rep_id,
                    "sha256_hash": digest,
                    "valid": True,
                }

            _record_step(report, "audit_report_sha256", _step_audit_report)

            # 7. Reinício real do backend + validação de persistência pós-restart
            if config.skip_restart:
                report.steps.append(
                    SmokeStepResult(
                        name="restart_persistence",
                        status="skipped",
                        duration_ms=0.0,
                        details={"reason": "skip_restart=True"},
                    )
                )
            else:

                def _step_restart_persistence() -> dict[str, Any]:
                    if restart_hook is not None:
                        restart_hook()
                        mode = "custom_hook"
                    else:
                        restart_docker_backend(config.compose_file, timeout=max(config.timeout, 60.0))
                        mode = "docker_compose_restart"

                    health_after = wait_for_backend_health(
                        client,
                        backend_url,
                        max_wait_seconds=config.health_wait_seconds,
                    )
                    if health_after.get("status") != "ok":
                        raise AssertionError(f"/health pós-restart inválido: {health_after}")

                    fb_resp = client.get(
                        f"{backend_url}/api/v1/feedback",
                        params={"prediction_id": pred_state["prediction_id"]},
                        headers=bearer_headers,
                    )
                    if fb_resp.status_code != 200:
                        raise AssertionError(
                            f"GET /api/v1/feedback pós-restart falhou (HTTP {fb_resp.status_code})"
                        )
                    fb_items = fb_resp.json()
                    if not any(
                        item.get("sample_id") == pred_state["top_sample_id"]
                        and item.get("status") == "confirmado"
                        for item in fb_items
                    ):
                        raise AssertionError("Feedback HITL perdido após reinício do backend.")

                    gj_resp = client.get(
                        f"{backend_url}/api/v1/export",
                        params={
                            "format": "geojson",
                            "crs": "sirgas2000",
                            "prediction_id": pred_state["prediction_id"],
                        },
                        headers=bearer_headers,
                    )
                    if gj_resp.status_code != 200:
                        raise AssertionError(
                            f"GET /api/v1/export?format=geojson pós-restart falhou (HTTP {gj_resp.status_code})"
                        )
                    gj = gj_resp.json()
                    features = gj.get("features") or []
                    if gj.get("type") != "FeatureCollection" or len(features) != pred_state["sample_count"]:
                        raise AssertionError("GeoJSON pós-restart divergente da predição original.")
                    if not any(
                        (f.get("properties") or {}).get("sample_id") == pred_state["top_sample_id"]
                        and (f.get("properties") or {}).get("status") == "confirmado"
                        for f in features
                    ):
                        raise AssertionError("Status 'confirmado' não persistiu no GeoJSON pós-restart.")

                    rep_resp = client.get(
                        f"{backend_url}/api/v1/reports/{report_state['report_id']}/verify",
                        headers=bearer_headers,
                    )
                    if rep_resp.status_code != 200:
                        raise AssertionError(
                            f"GET /api/v1/reports/{report_state['report_id']}/verify pós-restart falhou "
                            f"(HTTP {rep_resp.status_code})"
                        )
                    rep_ver = rep_resp.json()
                    if (
                        rep_ver.get("valid") is not True
                        or rep_ver.get("sha256_hash") != report_state["sha256_hash"]
                        or rep_ver.get("expected_hash") != report_state["sha256_hash"]
                    ):
                        raise AssertionError(f"Integridade SHA-256 divergente pós-restart: {rep_ver}")

                    return {
                        "restart_mode": mode,
                        "feedback_count_after": len(fb_items),
                        "geojson_features_after": len(features),
                        "report_valid_after": True,
                    }

                _record_step(report, "restart_persistence", _step_restart_persistence)

        report.passed = True
    except Exception as exc:  # noqa: BLE001
        report.passed = False
        report.error = str(exc)

    if config.json_out is not None:
        config.json_out.parent.mkdir(parents=True, exist_ok=True)
        config.json_out.write_text(
            json.dumps(report.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    return report


def build_arg_parser() -> argparse.ArgumentParser:
    defaults = SmokeConfig.from_env()
    parser = argparse.ArgumentParser(
        description="Smoke test E2E do piloto OrenAI (Docker/PostGIS ou backend local HTTP)."
    )
    parser.add_argument("--backend-url", default=defaults.backend_url, help="URL base do backend FastAPI.")
    parser.add_argument("--frontend-url", default=defaults.frontend_url, help="URL base do frontend MVP.")
    parser.add_argument("--api-key", default=defaults.api_key, help="Chave X-API-Key do tenant de teste.")
    parser.add_argument("--project-name", default=defaults.project_name, help="Nome da campanha/projeto.")
    parser.add_argument(
        "--compose-file",
        type=Path,
        default=defaults.compose_file,
        help="Caminho do arquivo docker-compose.yml.",
    )
    parser.add_argument("--timeout", type=float, default=defaults.timeout, help="Timeout HTTP/Docker (s).")
    parser.add_argument(
        "--health-wait",
        type=float,
        default=defaults.health_wait_seconds,
        help="Tempo máximo de espera pelo /health após subida ou restart (s).",
    )
    parser.add_argument(
        "--skip-docker-db-check",
        action="store_true",
        help="Pula a verificação `docker compose exec -T db pg_isready` (útil fora do Docker).",
    )
    parser.add_argument(
        "--skip-restart",
        action="store_true",
        help="Pula `docker compose restart backend` e a revalidação pós-restart.",
    )
    parser.add_argument(
        "--postgres-user",
        default=defaults.postgres_user,
        help="Usuário PostgreSQL usado em `pg_isready` (padrão: env POSTGRES_USER ou 'orenai').",
    )
    parser.add_argument(
        "--postgres-db",
        default=defaults.postgres_db,
        help="Banco PostgreSQL usado em `pg_isready` (padrão: env POSTGRES_DB ou 'orenai_db').",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Salva evidência estruturada em JSON no caminho informado.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    config = SmokeConfig(
        backend_url=str(args.backend_url).rstrip("/"),
        frontend_url=str(args.frontend_url).rstrip("/"),
        api_key=str(args.api_key),
        project_name=str(args.project_name),
        compose_file=args.compose_file,
        timeout=float(args.timeout),
        health_wait_seconds=float(args.health_wait),
        skip_docker_db_check=bool(args.skip_docker_db_check),
        skip_restart=bool(args.skip_restart),
        json_out=args.json_out,
        postgres_user=str(args.postgres_user),
        postgres_db=str(args.postgres_db),
    )

    report = run_smoke_e2e(config)
    for step in report.steps:
        tag = {"ok": "OK", "skipped": "SKIP", "failed": "FAIL"}.get(step.status, step.status.upper())
        print(f"[{tag}] {step.name} ({step.duration_ms:.1f} ms)")

    if report.passed:
        print(
            f"[PASS] Smoke E2E concluido | prediction_id={report.prediction_id} "
            f"| report_id={report.report_id} | sha256={report.sha256_hash}"
        )
        return 0

    print(f"[ERROR] Smoke E2E falhou: {report.error}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
