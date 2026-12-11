"""Testes da TASK-C5: projetos por campanha, Active Learning (/api/v1/retrain), RN-003 e RBAC."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from tests.backend.conftest import DEV_HEADERS_CRIXAS, DEV_HEADERS_GOIAS


def _seed_project_prediction(client: TestClient, project_name: str = "crixas_norte") -> str:
    pred = client.post(
        "/api/v1/predict",
        json={
            "dataset_name": "campanha_hitl.json",
            "project_name": project_name,
            "intent": "Ouro em Crixás",
            "samples": [
                {
                    "sample_id": "AL-01",
                    "region": "Rio Vermelho",
                    "latitude": -14.59179,
                    "longitude": -49.96068,
                    "cu_mgkg": 48,
                    "zn_mgkg": 55,
                    "fe_pct": 4.9,
                    "mn_mgkg": 3100,
                },
                {
                    "sample_id": "AL-02",
                    "region": "Serra do Cotovelo",
                    "latitude": -14.89708,
                    "longitude": -49.68918,
                    "cu_mgkg": 12,
                    "zn_mgkg": 30,
                    "fe_pct": 0.0,
                    "mn_mgkg": 0.0,
                },
            ],
        },
        headers=DEV_HEADERS_CRIXAS,
    )
    assert pred.status_code == 200
    assert pred.json()["project_name"] == project_name
    return pred.json()["prediction_id"]


def test_projects_filter_retrain_hitl_and_tenant_isolation(client: TestClient) -> None:
    pred_id = _seed_project_prediction(client, project_name="crixas_norte")
    _seed_project_prediction(client, project_name="pilar_sul")

    filtered = client.get("/api/v1/predictions?project_name=crixas_norte", headers=DEV_HEADERS_CRIXAS)
    assert filtered.status_code == 200
    items = filtered.json()
    assert len(items) == 1
    assert items[0]["project_name"] == "crixas_norte"

    # Sem feedback HITL resolvido retorna 422
    empty_retrain = client.post(
        "/api/v1/retrain",
        json={"commodity": "ouro", "project_name": "crixas_norte"},
        headers=DEV_HEADERS_CRIXAS,
    )
    assert empty_retrain.status_code == 422

    # Registra confirmação + rejeição HITL
    assert (
        client.post(
            "/api/v1/feedback",
            json={"prediction_id": pred_id, "sample_id": "AL-01", "status": "confirmado"},
            headers=DEV_HEADERS_CRIXAS,
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/feedback",
            json={"prediction_id": pred_id, "sample_id": "AL-02", "status": "rejeitado"},
            headers=DEV_HEADERS_CRIXAS,
        ).status_code
        == 200
    )

    retrain = client.post(
        "/api/v1/retrain",
        json={"commodity": "ouro", "project_name": "crixas_norte", "top_k": 20},
        headers=DEV_HEADERS_CRIXAS,
    )
    assert retrain.status_code == 200
    body = retrain.json()
    assert body["calibration_id"].startswith("cal_")
    assert body["tenant_id"] == "crixas-pilot"
    assert body["n_feedback_samples"] == 2
    assert abs(sum(body["weights"]) - 1.0) < 1e-6
    assert body["recall_at_top20_after"] >= body["recall_at_top20_before"]
    assert len(body["weights_checksum"]) == 16

    # Histórico isolado por tenant
    hist_owner = client.get("/api/v1/retrain/history", headers=DEV_HEADERS_CRIXAS)
    assert len(hist_owner.json()) == 1
    hist_other = client.get("/api/v1/retrain/history", headers=DEV_HEADERS_GOIAS)
    assert hist_other.json() == []


def test_retrain_enforces_rn003_and_role_rbac(isolated_env, monkeypatch: pytest.MonkeyPatch) -> None:
    keys = {
        "orenai-dev-crixas-key": {"tenant_id": "crixas-pilot", "subject": "geo_caua", "role": "geologist"},
        "orenai-auditor-key": {"tenant_id": "crixas-pilot", "subject": "auditor_1", "role": "auditor"},
    }
    monkeypatch.setenv("ORENAI_API_KEYS_JSON", json.dumps(keys))

    with TestClient(create_app()) as tc:
        # Auditor não pode recalibrar modelo (403 Forbidden)
        forbidden = tc.post(
            "/api/v1/retrain",
            json={"commodity": "ouro"},
            headers={"X-API-Key": "orenai-auditor-key"},
        )
        assert forbidden.status_code == 403

        # RN-003 bloqueia commodity sem modelo próprio
        bad_comm = tc.post(
            "/api/v1/retrain",
            json={"commodity": "cobre"},
            headers={"X-API-Key": "orenai-dev-crixas-key"},
        )
        assert bad_comm.status_code == 422
        assert "rn-003" in bad_comm.json()["detail"].lower()
