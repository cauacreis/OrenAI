"""Testes E2E da TASK-A1: contrato Docker/PostGIS, validador OGC .gpkg e piloto HTTP ao vivo."""

from __future__ import annotations

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from typing import IO

import pytest

from backend.services.gis_export import build_geopackage_bytes
from scripts.smoke_pilot_e2e import SmokeConfig, run_smoke_e2e, validate_geopackage_ogc

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCKER_COMPOSE_PATH = REPO_ROOT / "docker-compose.yml"
DOCKERFILE_PATH = REPO_ROOT / "Dockerfile"
RUNBOOK_PATH = REPO_ROOT / "infra" / "RUNBOOK_DOCKER_PILOTO.md"
MVP_DIR = REPO_ROOT / "mvp"


class _QuietStaticHandler(SimpleHTTPRequestHandler):
    """Handler HTTP estático sem poluir o stdout do pytest."""

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return


def _reserve_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        return int(sock.getsockname()[1])


def _stop_process(proc: subprocess.Popen[str] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def _start_uvicorn_process(
    *,
    port: int,
    db_file: Path,
    frontend_port: int,
    log_handle: IO[str],
) -> subprocess.Popen[str]:
    env = os.environ.copy()
    env.pop("ORENAI_API_KEYS_JSON", None)
    env.pop("ORENAI_MODEL_PATH", None)
    env["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    env["ORENAI_AUTH_REQUIRED"] = "true"
    env["ORENAI_JWT_SECRET"] = "e2e-pilot-deterministic-test-secret-0123456789"
    env["ORENAI_RATE_LIMIT_PER_MIN"] = "240"
    env["ORENAI_CORS_ORIGINS"] = f"http://127.0.0.1:{frontend_port},http://localhost:{frontend_port}"
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{REPO_ROOT}{os.pathsep}{existing_pp}" if existing_pp else str(REPO_ROOT)

    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        text=True,
    )


def test_docker_compose_and_dockerfile_contract() -> None:
    """Valida contrato estrutural do docker-compose.yml e Dockerfile sem dependências externas."""
    compose_text = DOCKER_COMPOSE_PATH.read_text(encoding="utf-8")
    dockerfile_text = DOCKERFILE_PATH.read_text(encoding="utf-8")

    # Contrato docker-compose.yml (PostGIS + FastAPI + Nginx + volume persistente + hardening NDA)
    assert "postgis/postgis:16-3.4-alpine" in compose_text
    assert "pg_isready" in compose_text
    assert "pgdata:/var/lib/postgresql/data" in compose_text
    assert re.search(r"(?m)^volumes:\s*\n\s+pgdata:\s*$", compose_text) is not None
    assert '"127.0.0.1:5432:5432"' in compose_text
    assert '"5432:5432"' not in compose_text
    assert '"8000:8000"' in compose_text
    assert '"8787:80"' in compose_text
    assert compose_text.count("condition: service_healthy") >= 2
    assert "postgresql+psycopg2://" in compose_text
    assert "ORENAI_AUTH_REQUIRED" in compose_text
    assert "ORENAI_API_KEYS_JSON" in compose_text
    assert "127.0.0.1:8787" in compose_text
    assert "./mvp:/usr/share/nginx/html:ro" in compose_text
    assert "nginx:alpine" in compose_text

    # Contrato Dockerfile (Python 3.11, libgomp1, psycopg2-binary com aspas, non-root user, HEALTHCHECK, Alembic)
    assert re.search(r"(?m)^FROM\s+python:3\.11-slim\b", dockerfile_text) is not None
    assert "libgomp1" in dockerfile_text
    assert '"psycopg2-binary>=2.9.9"' in dockerfile_text
    assert re.search(r"(?m)^USER\s+orenai\b", dockerfile_text) is not None
    assert "HEALTHCHECK" in dockerfile_text
    assert "/health" in dockerfile_text
    assert "backend.main:app" in dockerfile_text
    for expected_copy in (
        "backend",
        "agents",
        "mapda",
        "xai",
        "experiments/models",
        "docs/API_CONTRACT.md",
        "alembic.ini",
        "alembic",
    ):
        assert f"COPY {expected_copy} /app/{expected_copy}" in dockerfile_text


def test_runbook_docker_piloto_has_mandatory_sections() -> None:
    """Garante que o runbook de piloto cobre operação, segurança NDA, E2E e achados reais."""
    assert RUNBOOK_PATH.exists(), f"Runbook ausente em {RUNBOOK_PATH}"
    text = RUNBOOK_PATH.read_text(encoding="utf-8")

    required_tokens = [
        "postgis/postgis:16-3.4-alpine",
        "pgdata",
        "8000",
        "8787",
        "docker compose config -q",
        "docker compose up -d --build",
        "scripts/smoke_pilot_e2e.py",
        "ORENAI_E2E_LIVE=1",
        "psql",
        "pg_dump",
        "pg_restore",
        "ORENAI_API_KEYS_JSON",
        "ORENAI_CORS_ORIGINS",
        "psycopg2-binary",
        "libgomp1",
        "scikit-learn",
        "alembic upgrade head",
        "/pdf",
    ]
    missing = [token for token in required_tokens if token not in text]
    assert not missing, f"Runbook sem itens obrigatórios: {missing}"


def test_validate_geopackage_ogc_valid_and_corrupted(tmp_path: Path) -> None:
    """Valida tanto .gpkg OGC íntegro (SIRGAS 2000) quanto payloads corrompidos/incompletos."""
    targets = [
        {
            "sample_id": "VAL-01",
            "region": "Rio Vermelho",
            "latitude": -14.59179,
            "longitude": -49.96068,
            "score": 89.4,
            "percentile": 100.0,
            "quartile": "Q4",
            "uncertainty": 0.19,
            "uncertainty_level": "BAIXA",
            "confidence": "alta",
            "risk": 22,
            "shap_factors": ["Greenstone", "Arqueano"],
            "status": "confirmado",
            "geologist_rationale": "Alvo confirmado em zona de cisalhamento.",
        },
        {
            "sample_id": "VAL-02",
            "region": "Pilar",
            "latitude": -14.57091,
            "longitude": -49.97093,
            "score": 61.2,
            "percentile": 50.0,
            "quartile": "Q3",
            "uncertainty": 0.44,
            "uncertainty_level": "MEDIA",
            "confidence": "baixa",
            "risk": 48,
            "shap_factors": ["Cu"],
            "status": "pendente",
            "geologist_rationale": "Pendente de visita de campo.",
        },
    ]
    gpkg_bytes = build_geopackage_bytes(targets, crs="sirgas2000")

    meta = validate_geopackage_ogc(
        gpkg_bytes,
        expected_srs_id=4674,
        expected_feature_count=2,
        expected_confirmed_sample_id="VAL-01",
    )
    assert meta["integrity_check"] == "ok"
    assert meta["srs_id"] == 4674
    assert meta["feature_count"] == 2
    assert meta["confirmed_samples"] == ["VAL-01"]

    # Falha limpa para bytes vazios ou corrompidos
    with pytest.raises(ValueError, match="SQLite 3"):
        validate_geopackage_ogc(b"")
    with pytest.raises(ValueError, match="SQLite 3"):
        validate_geopackage_ogc(b"corrupted-not-a-geopackage-bytes")

    # Falha limpa para SRS incompatível
    with pytest.raises(ValueError, match="SRS"):
        validate_geopackage_ogc(gpkg_bytes, expected_srs_id=4326)

    # Falha limpa para confirmação HITL ausente
    with pytest.raises(ValueError, match="confirmado"):
        validate_geopackage_ogc(gpkg_bytes, expected_srs_id=4674, expected_confirmed_sample_id="VAL-02")

    # Falha limpa para SQLite válido sem tabelas/application_id OGC
    plain_sqlite = tmp_path / "plain.sqlite"
    conn = sqlite3.connect(str(plain_sqlite))
    try:
        conn.execute("CREATE TABLE dummy (id INTEGER PRIMARY KEY)")
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(ValueError, match="application_id"):
        validate_geopackage_ogc(plain_sqlite.read_bytes())


def test_smoke_pilot_e2e_live_uvicorn_and_restart_persistence(tmp_path: Path) -> None:
    """Sobe uvicorn + frontend estático reais, executa smoke E2E e reinicia o processo backend."""
    db_file = tmp_path / "orenai_e2e_pilot.db"
    evidence_file = tmp_path / "smoke_evidence.json"
    uvicorn_log = tmp_path / "uvicorn_e2e.log"

    handler_cls = partial(_QuietStaticHandler, directory=str(MVP_DIR))
    static_server: ThreadingHTTPServer | None = None
    static_thread: threading.Thread | None = None
    proc_holder: dict[str, subprocess.Popen[str] | None] = {"proc": None}
    pids_seen: list[int] = []

    with uvicorn_log.open("w", encoding="utf-8") as log_handle:
        try:
            static_server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
            frontend_port = int(static_server.server_address[1])
            static_thread = threading.Thread(target=static_server.serve_forever, daemon=True)
            static_thread.start()

            backend_port = _reserve_free_port()
            while backend_port == frontend_port:
                backend_port = _reserve_free_port()

            first_proc = _start_uvicorn_process(
                port=backend_port,
                db_file=db_file,
                frontend_port=frontend_port,
                log_handle=log_handle,
            )
            proc_holder["proc"] = first_proc
            pids_seen.append(first_proc.pid)

            def _restart_uvicorn() -> None:
                _stop_process(proc_holder["proc"])
                time.sleep(0.3)
                restarted_proc = _start_uvicorn_process(
                    port=backend_port,
                    db_file=db_file,
                    frontend_port=frontend_port,
                    log_handle=log_handle,
                )
                proc_holder["proc"] = restarted_proc
                pids_seen.append(restarted_proc.pid)

            config = SmokeConfig(
                backend_url=f"http://127.0.0.1:{backend_port}",
                frontend_url=f"http://127.0.0.1:{frontend_port}",
                api_key="orenai-dev-crixas-key",
                project_name="piloto_e2e_uvicorn_restart",
                timeout=30.0,
                health_wait_seconds=60.0,
                skip_docker_db_check=True,
                skip_restart=False,
                json_out=evidence_file,
            )
            report = run_smoke_e2e(config, restart_hook=_restart_uvicorn)
        finally:
            _stop_process(proc_holder["proc"])
            if static_server is not None:
                static_server.shutdown()
                static_server.server_close()
            if static_thread is not None:
                static_thread.join(timeout=5)

    log_tail = uvicorn_log.read_text(encoding="utf-8", errors="replace")[-1500:]
    assert report.passed, f"Smoke E2E falhou: {report.error}\n--- uvicorn log ---\n{log_tail}"
    assert len(pids_seen) == 2 and pids_seen[0] != pids_seen[1], f"Restart real não gerou novo PID: {pids_seen}"

    step_status = {step.name: step.status for step in report.steps}
    assert step_status["db_healthcheck"] == "skipped"
    for required_step in (
        "backend_healthcheck",
        "frontend_healthcheck",
        "auth_unauthenticated_401",
        "auth_jwt_token",
        "predict_ptbr_utm_csv",
        "hitl_feedback",
        "export_gpkg_ogc",
        "audit_report_sha256",
        "restart_persistence",
    ):
        assert step_status.get(required_step) == "ok", f"Etapa '{required_step}' falhou: {step_status}"

    assert evidence_file.exists()
    saved = json.loads(evidence_file.read_text(encoding="utf-8"))
    assert saved["passed"] is True
    assert saved["prediction_id"] == report.prediction_id
    assert saved["report_id"] == report.report_id
    assert len(saved["sha256_hash"]) == 64


def test_live_docker_compose_stack_if_enabled() -> None:
    """Executa smoke E2E real contra Docker Compose + PostGIS quando ORENAI_E2E_LIVE=1."""
    if os.getenv("ORENAI_E2E_LIVE", "").strip() != "1":
        pytest.skip("Defina ORENAI_E2E_LIVE=1 com `docker compose up -d --build` ativo para rodar contra PostGIS.")

    report = run_smoke_e2e(SmokeConfig.from_env())
    assert report.passed, f"Smoke E2E Docker/PostGIS falhou: {report.error}"
