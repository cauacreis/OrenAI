"""Testes da TASK-C3: Auth JWT/API Key, isolamento multi-tenant, rate limit e hardening."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.security import neutralize_csv_cell, rate_limiter, sanitize_filename
from tests.backend.conftest import DEV_HEADERS_CRIXAS, DEV_HEADERS_GOIAS


def test_requires_auth_and_issues_valid_jwt(client: TestClient) -> None:
    no_auth = client.post(
        "/api/v1/predict",
        json={"samples": [{"latitude": -14.59, "longitude": -49.96}]},
    )
    assert no_auth.status_code == 401

    bad_key = client.post("/api/v1/auth/token", headers={"X-API-Key": "chave-falsa"})
    assert bad_key.status_code == 401

    tok_resp = client.post("/api/v1/auth/token", headers=DEV_HEADERS_CRIXAS)
    assert tok_resp.status_code == 200
    token = tok_resp.json()["access_token"]

    pred = client.post(
        "/api/v1/predict",
        json={"samples": [{"sample_id": "JWT-1", "latitude": -14.59, "longitude": -49.96}]},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert pred.status_code == 200
    assert pred.json()["tenant_id"] == "crixas-pilot"


def test_tenant_isolation_blocks_cross_tenant_read_feedback_and_export(client: TestClient) -> None:
    pred = client.post(
        "/api/v1/predict",
        json={"samples": [{"sample_id": "PRIV-1", "latitude": -14.59, "longitude": -49.96}]},
        headers=DEV_HEADERS_CRIXAS,
    )
    assert pred.status_code == 200
    pred_id = pred.json()["prediction_id"]

    # Outro tenant não pode ler, listar, comentar nem exportar dados de crixas-pilot
    assert client.get(f"/api/v1/predictions/{pred_id}", headers=DEV_HEADERS_GOIAS).status_code == 404
    assert client.get("/api/v1/predictions", headers=DEV_HEADERS_GOIAS).json() == []
    assert (
        client.post(
            "/api/v1/feedback",
            json={"prediction_id": pred_id, "sample_id": "PRIV-1", "status": "rejeitado"},
            headers=DEV_HEADERS_GOIAS,
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/export?prediction_id={pred_id}", headers=DEV_HEADERS_GOIAS).status_code == 404


def test_rate_limit_path_traversal_and_csv_injection(isolated_env, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ORENAI_RATE_LIMIT_PER_MIN", "3")
    rate_limiter.reset()
    with TestClient(create_app()) as tc:
        # Path traversal bloqueado
        bad_file = tc.post(
            "/api/v1/predict",
            files={"file": ("../../etc/passwd.csv", b"latitude,longitude\n-14.5,-49.9\n", "text/csv")},
            headers=DEV_HEADERS_CRIXAS,
        )
        assert bad_file.status_code == 400

        # As 3 primeiras chamadas autenticadas passam (bad_file acima já consumiu 1 na dependência get_current_auth)
        ok1 = tc.get("/api/v1/predictions", headers=DEV_HEADERS_CRIXAS)
        ok2 = tc.get("/api/v1/predictions", headers=DEV_HEADERS_CRIXAS)
        assert ok1.status_code == 200
        assert ok2.status_code == 200

        # 4ª chamada na mesma janela retorna 429
        limited = tc.get("/api/v1/predictions", headers=DEV_HEADERS_CRIXAS)
        assert limited.status_code == 429

    # Valida sanitizers diretamente
    with pytest.raises(ValueError):
        sanitize_filename("../evil.csv")
    assert neutralize_csv_cell("=CMD('calc')") == "'=CMD('calc')"
    assert neutralize_csv_cell("-14.59179") == "-14.59179"
