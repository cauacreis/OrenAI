"""Testes de hardening de infraestrutura/Docker/segurança, Alembic e laudo PDF nativo."""

from __future__ import annotations

import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient

import backend.main as backend_main
from backend.db import _ensure_postgres_columns, get_engine
from backend.services.pdf_report import build_report_pdf_bytes
from tests.backend.conftest import DEV_HEADERS_CRIXAS, DEV_HEADERS_GOIAS

REPO_ROOT = Path(__file__).resolve().parents[2]
EXPECTED_DB_TABLES = frozenset(
    {
        "prediction_runs",
        "prediction_targets",
        "hitl_feedback",
        "agent_audit_logs",
        "tenant_calibration_runs",
        "report_artifacts",
    }
)


def test_gitignore_protects_env_and_compose_override() -> None:
    """Garante que .env, .env.* e docker-compose.override.yml são ignorados e .env.example permitido."""
    gitignore_text = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    lines = {line.strip() for line in gitignore_text.splitlines() if line.strip() and not line.strip().startswith("#")}
    assert ".env" in lines
    assert ".env.*" in lines
    assert "!.env.example" in lines
    assert "docker-compose.override.yml" in lines

    if (REPO_ROOT / ".git").exists():
        for secret_file in (".env", ".env.piloto", "docker-compose.override.yml"):
            proc = subprocess.run(
                ["git", "check-ignore", "-v", secret_file],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            assert proc.returncode == 0, f"{secret_file} deveria estar ignorado pelo git: {proc.stderr}"

        example_proc = subprocess.run(
            ["git", "check-ignore", ".env.example"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        assert example_proc.returncode == 1, ".env.example não deveria estar ignorado pelo git."


def test_dockerfile_hardening_libgomp_quoted_psycopg2_and_alembic() -> None:
    """Valida libgomp1 antes do pip install, aspas em psycopg2-binary e cópia do Alembic."""
    dockerfile_text = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "libgomp1" in dockerfile_text
    assert dockerfile_text.index("libgomp1") < dockerfile_text.index("pip install")
    assert '"psycopg2-binary>=2.9.9"' in dockerfile_text
    assert re.search(r'(?<!")psycopg2-binary>=2\.9\.9(?!")', dockerfile_text) is None
    assert "COPY alembic.ini /app/alembic.ini" in dockerfile_text
    assert "COPY alembic /app/alembic" in dockerfile_text
    assert re.search(r"(?m)^USER\s+orenai\b", dockerfile_text) is not None
    assert "EXPOSE 8000" in dockerfile_text
    assert "HEALTHCHECK" in dockerfile_text


def test_docker_compose_hardening_loopback_env_cors_and_healthcheck() -> None:
    """Valida bind loopback do Postgres, repasse de envs NDA, CORS 127.0.0.1 e healthcheck do backend."""
    compose_text = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")

    # Postgres restrito a loopback (nunca 0.0.0.0)
    assert '"127.0.0.1:5432:5432"' in compose_text
    assert '"5432:5432"' not in compose_text

    # Variáveis NDA e runtime repassadas ao backend
    for env_key in (
        "ORENAI_API_KEYS_JSON:",
        "ORENAI_JWT_TTL_SECONDS:",
        "ORENAI_RATE_LIMIT_PER_MIN:",
        "ORENAI_MAX_UPLOAD_MB:",
        "ORENAI_CORS_ORIGINS:",
    ):
        assert env_key in compose_text

    assert "http://127.0.0.1:8787" in compose_text
    assert "http://localhost:8787" in compose_text

    # Backend com healthcheck e frontend aguardando backend healthy
    assert "http://127.0.0.1:8000/health" in compose_text
    assert compose_text.count("condition: service_healthy") >= 2
    assert re.search(r"(?s)frontend:.*?depends_on:\s*\n\s+backend:\s*\n\s+condition:\s*service_healthy", compose_text)


def test_requirements_pins_sklearn_reportlab_and_alembic() -> None:
    """Valida teto do scikit-learn (<1.10.0) e presença de reportlab e alembic."""
    req_text = (REPO_ROOT / "backend" / "requirements.txt").read_text(encoding="utf-8")
    assert re.search(r"(?m)^scikit-learn>=1\.5\.0,<1\.10\.0\s*$", req_text) is not None
    assert re.search(r"(?m)^reportlab>=4\.2\.0\s*$", req_text) is not None
    assert re.search(r"(?m)^alembic>=1\.13\.0\s*$", req_text) is not None


def test_health_reports_db_ok_degraded_fallback_and_pool_pre_ping(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valida pool_pre_ping=True, db_ok=True em operação normal e fallback degraded sem erro 500."""
    engine = get_engine()
    assert getattr(engine.pool, "_pre_ping", False) is True

    healthy = client.get("/health")
    assert healthy.status_code == 200
    body = healthy.json()
    assert body["status"] == "ok"
    assert body["db_ok"] is True

    monkeypatch.setattr(backend_main, "check_database_health", lambda: False)
    degraded = client.get("/health")
    assert degraded.status_code == 200
    degraded_body = degraded.json()
    assert degraded_body["status"] == "degraded"
    assert degraded_body["db_ok"] is False


def test_postgres_wave3_column_guard_executes_idempotent_ddl() -> None:
    """Garante que o guarda PostgreSQL emite os 6 comandos idempotentes ADD COLUMN IF NOT EXISTS."""
    executed_sql: list[str] = []

    class _DummyConn:
        def execute(self, stmt: Any) -> None:
            executed_sql.append(str(stmt))

    class _DummyCtx:
        def __enter__(self) -> _DummyConn:
            return _DummyConn()

        def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
            return None

    class _DummyEngine:
        def begin(self) -> _DummyCtx:
            return _DummyCtx()

    _ensure_postgres_columns(_DummyEngine())  # type: ignore[arg-type]
    assert len(executed_sql) == 6
    assert all("ADD COLUMN IF NOT EXISTS" in sql for sql in executed_sql)
    joined = "\n".join(executed_sql)
    for col in ("project_name", "percentile", "quartile", "uncertainty", "uncertainty_level", "raw_features_json"):
        assert col in joined


def test_alembic_upgrade_and_downgrade_on_fresh_sqlite(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Executa alembic upgrade head + downgrade base + upgrade head em SQLite limpo."""
    db_path = tmp_path / "alembic_fresh.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    cfg = AlembicConfig(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.attributes["configure_logger"] = False

    alembic_command.upgrade(cfg, "head")

    conn = sqlite3.connect(str(db_path))
    try:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert EXPECTED_DB_TABLES.issubset(tables), f"Tabelas ausentes: {EXPECTED_DB_TABLES - tables}"
        assert "alembic_version" in tables
        version_row = conn.execute("SELECT version_num FROM alembic_version").fetchone()
        assert version_row is not None and version_row[0] == "0001_initial_orenai"
    finally:
        conn.close()

    # Valida reversibilidade (downgrade base) e re-aplicação limpa
    alembic_command.downgrade(cfg, "base")
    conn = sqlite3.connect(str(db_path))
    try:
        tables_after_down = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert EXPECTED_DB_TABLES.isdisjoint(tables_after_down)
    finally:
        conn.close()

    # Valida também invocação via CLI `python -m alembic upgrade head`
    cli_env = os.environ.copy()
    cli_env["DATABASE_URL"] = db_url
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(REPO_ROOT),
        env=cli_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"alembic CLI falhou:\nstdout={proc.stdout}\nstderr={proc.stderr}"

    conn = sqlite3.connect(str(db_path))
    try:
        tables_rebuilt = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert EXPECTED_DB_TABLES.issubset(tables_rebuilt)
    finally:
        conn.close()


def test_report_native_pdf_endpoint_and_tenant_isolation(client: TestClient) -> None:
    """Valida fluxo POST /reports/{pred_id} -> GET /reports/{report_id}/pdf e isolamento cross-tenant."""
    pred = client.post(
        "/api/v1/predict",
        json={
            "dataset_name": "campanha_pdf_crixas.json",
            "project_name": "Piloto Crixás <Au & Cu>",
            "samples": [
                {
                    "sample_id": "PDF-01",
                    "region": "Rio Vermelho",
                    "latitude": -14.59179,
                    "longitude": -49.96068,
                    "cu_mgkg": 44,
                    "fe_pct": 4.6,
                    "mn_mgkg": 3200,
                },
                {
                    "sample_id": "PDF-02",
                    "region": "Pilar & Greenstone",
                    "latitude": -14.57091,
                    "longitude": -49.97093,
                    "cu_mgkg": 25,
                    "fe_pct": 3.1,
                    "mn_mgkg": 1500,
                },
            ],
        },
        headers=DEV_HEADERS_CRIXAS,
    )
    assert pred.status_code == 200
    pred_id = pred.json()["prediction_id"]

    fb = client.post(
        "/api/v1/feedback",
        json={"prediction_id": pred_id, "sample_id": "PDF-01", "status": "confirmado", "notes": "Veio <LD verificado"},
        headers=DEV_HEADERS_CRIXAS,
    )
    assert fb.status_code == 200

    rep = client.post(f"/api/v1/reports/{pred_id}", headers=DEV_HEADERS_CRIXAS)
    assert rep.status_code == 200
    rep_body = rep.json()
    report_id = rep_body["report_id"]

    pdf_resp = client.get(f"/api/v1/reports/{report_id}/pdf", headers=DEV_HEADERS_CRIXAS)
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"].startswith("application/pdf")
    assert f"orenai_laudo_{report_id}.pdf" in pdf_resp.headers.get("content-disposition", "")
    assert pdf_resp.headers.get("x-report-sha256") == rep_body["sha256_hash"]

    pdf_bytes = pdf_resp.content
    assert pdf_bytes.startswith(b"%PDF-1.")
    assert b"%%EOF" in pdf_bytes[-64:]
    assert len(pdf_bytes) > 2048

    # Bloqueia acesso cross-tenant e acesso não autenticado
    cross_tenant = client.get(f"/api/v1/reports/{report_id}/pdf", headers=DEV_HEADERS_GOIAS)
    assert cross_tenant.status_code == 404

    unauth = client.get(f"/api/v1/reports/{report_id}/pdf")
    assert unauth.status_code == 401


def test_pdf_builder_handles_edge_cases_xml_chars_offline_mode_and_empty_targets() -> None:
    """Valida robustez do gerador PDF com caracteres XML, modo offline e lista vazia."""
    pdf_offline = build_report_pdf_bytes(
        report_id="rep_edge_01",
        prediction_id="pred_edge_01",
        tenant_id="tenant-edge",
        project_name="Bloco <Norte> & Sul",
        generated_by="geo_qa",
        sha256_hash="a" * 64,
        summary={
            "total_targets": 1,
            "confirmed_count": 0,
            "rejected_count": 0,
            "pending_count": 1,
            "top_score": 88.5,
            "q4_count": 1,
            "high_uncertainty_count": 1,
        },
        canonical_payload={
            "dataset_name": "amostras_<LD>&raw.csv",
            "model_version": "precomputed-v0",
            "engine_used": "offline_precomputed_fallback",
            "targets": [
                {
                    "sample_id": "S<1>&A",
                    "region": "Crixás <Zona 22S>",
                    "score": 88.5,
                    "percentile": 99.0,
                    "quartile": "Q4",
                    "uncertainty": 0.62,
                    "uncertainty_level": "ALTA",
                    "status": "pendente",
                    "shap_factors": ["Au <5 ppb & Cu alto"],
                    "data_warnings": ["Teor <LD substituído por LD/2"],
                }
            ],
        },
    )
    assert pdf_offline.startswith(b"%PDF-1.")
    assert len(pdf_offline) > 2048

    pdf_empty = build_report_pdf_bytes(
        report_id="rep_empty_01",
        prediction_id="pred_empty_01",
        tenant_id="tenant-edge",
        project_name="Lote Vazio",
        generated_by="geo_qa",
        sha256_hash="b" * 64,
        summary={"total_targets": 0, "confirmed_count": 0, "rejected_count": 0, "pending_count": 0, "top_score": 0.0, "q4_count": 0, "high_uncertainty_count": 0},
        canonical_payload={"dataset_name": "vazio.csv", "model_version": "v1", "engine_used": "mapda_joblib_ensemble", "targets": []},
    )
    assert pdf_empty.startswith(b"%PDF-1.")
    assert len(pdf_empty) > 1500
