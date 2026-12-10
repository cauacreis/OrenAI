"""Fixtures compartilhadas para os testes do backend OrenAI."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.db import configure_database, dispose_database
from backend.main import create_app
from backend.security import rate_limiter

DEV_HEADERS_CRIXAS = {"X-API-Key": "orenai-dev-crixas-key"}
DEV_HEADERS_GOIAS = {"X-API-Key": "orenai-dev-goias-key"}


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Configura banco SQLite temporário e limpa rate limit entre testes."""
    db_file = tmp_path / "orenai_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("ORENAI_AUTH_REQUIRED", "true")
    monkeypatch.setenv("ORENAI_RATE_LIMIT_PER_MIN", "120")
    rate_limiter.reset()
    dispose_database()
    configure_database(f"sqlite:///{db_file.as_posix()}")
    yield db_file
    dispose_database()
    rate_limiter.reset()


@pytest.fixture()
def client(isolated_env) -> TestClient:
    app = create_app()
    with TestClient(app) as tc:
        yield tc
