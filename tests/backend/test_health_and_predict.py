"""Testes da TASK-C1: /health, OpenAPI /docs, CORS e /api/v1/predict (JSON e CSV)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.backend.conftest import DEV_HEADERS_CRIXAS


def test_health_and_openapi_docs(client: TestClient) -> None:
    health = client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["service"] == "orenai-api"
    assert body["model_loaded"] is True

    docs = client.get("/docs")
    assert docs.status_code == 200

    cors = client.options(
        "/api/v1/predict",
        headers={
            "Origin": "http://localhost:8787",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert cors.status_code == 200
    assert cors.headers.get("access-control-allow-origin") == "http://localhost:8787"


def test_predict_json_valid_contract(client: TestClient) -> None:
    payload = {
        "dataset_name": "amostras_crixas.json",
        "intent": "Exploração de ouro em Crixás",
        "samples": [
            {
                "sample_id": "AM-001",
                "region": "Rio Vermelho",
                "latitude": -14.59179,
                "longitude": -49.96068,
                "cu_mgkg": 40,
                "zn_mgkg": 60,
                "pb_mgkg": 24,
                "ni_mgkg": 56,
                "co_mgkg": 60,
                "fe_pct": 4.6,
                "mn_mgkg": 3200,
                "ag_mgkg": 0.25,
                "dist_falha_km": 0.54,
            },
            {
                "sample_id": "AM-002",
                "region": "Serra do Cotovelo",
                "latitude": -14.89708,
                "longitude": -49.68918,
                "cu_mgkg": 58,
                "zn_mgkg": 50,
                "pb_mgkg": 10,
                "fe_pct": 0.0,
                "mn_mgkg": 0.0,
            },
        ],
    }

    resp = client.post("/api/v1/predict", json=payload, headers=DEV_HEADERS_CRIXAS)
    assert resp.status_code == 200
    data = resp.json()

    assert data["prediction_id"].startswith("pred_")
    assert data["tenant_id"] == "crixas-pilot"
    assert data["sample_count"] == 2
    assert data["engine"] in {"mapda_package_ensemble", "mapda_joblib_ensemble"}
    assert data["cluster_summary"]["top_score"] >= 1.0
    assert len(data["targets"]) == 2

    first = data["targets"][0]
    assert set(
        [
            "sample_id",
            "region",
            "latitude",
            "longitude",
            "score",
            "percentile",
            "quartile",
            "uncertainty",
            "uncertainty_level",
            "confidence",
            "shap_factors",
            "status",
        ]
    ).issubset(first.keys())
    assert 0.0 <= first["percentile"] <= 100.0
    assert first["quartile"] in {"Q1", "Q2", "Q3", "Q4"}
    assert 0.0 <= first["uncertainty"] <= 1.0
    assert first["uncertainty_level"] in {"BAIXA", "MEDIA", "ALTA"}
    assert len(first["shap_factors"]) > 0


def test_predict_csv_upload_and_missing_latlon_returns_422(client: TestClient) -> None:
    valid_csv = (
        "sample_id,unidade_litologica,latitude,longitude,cu_mgkg,zn_mgkg,fe_pct,mn_mgkg\n"
        "CX-01,Rio Vermelho,-14.59179,-49.96068,42,61,4.6,3100\n"
        "CX-02,Pilar,-14.61000,-49.91000,18,45,3.2,800\n"
    ).encode("utf-8")

    ok = client.post(
        "/api/v1/predict",
        files={"file": ("crixas_test.csv", valid_csv, "text/csv")},
        headers=DEV_HEADERS_CRIXAS,
    )
    assert ok.status_code == 200
    assert ok.json()["sample_count"] == 2

    invalid_csv = b"sample_id,cu_mgkg,zn_mgkg\nAM-1,40,60\n"
    bad = client.post(
        "/api/v1/predict",
        files={"file": ("sem_coords.csv", invalid_csv, "text/csv")},
        headers=DEV_HEADERS_CRIXAS,
    )
    assert bad.status_code == 422
    assert "latitude" in bad.json()["detail"].lower()
    assert "longitude" in bad.json()["detail"].lower()


def test_predict_nda_csv_semicolon_ptbr_and_utm_sirgas2000(client: TestClient) -> None:
    nda_csv = (
        "sample_id;unidade_litologica;x;y;au_ppb;cu_mgkg;fe_pct;mn_mgkg\n"
        "NDA-01;Rio Vermelho;612075;8392180;<5;42,5;4,6;3100\n"
        "NDA-02;Pilar;615200;8389500;12,3;28,0;3,1;950\n"
    ).encode("utf-8")

    resp = client.post(
        "/api/v1/predict",
        files={"file": ("campanha_nda.csv", nda_csv, "text/csv")},
        headers=DEV_HEADERS_CRIXAS,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["sample_count"] == 2
    target = body["targets"][0]
    assert -15.0 < target["latitude"] < -14.0
    assert -50.5 < target["longitude"] < -49.5
    assert 0.0 <= target["uncertainty"] <= 1.0
    assert target["quartile"] in {"Q1", "Q2", "Q3", "Q4"}
