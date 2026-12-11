"""Testes da TASK-C2: Orquestrador MAS (zero alucinação + silos) e persistência HITL."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import configure_database, dispose_database
from backend.main import create_app
from tests.backend.conftest import DEV_HEADERS_CRIXAS


def test_hitl_feedback_persists_across_server_restart(isolated_env: Path) -> None:
    app_one = create_app()
    with TestClient(app_one) as tc_one:
        pred = tc_one.post(
            "/api/v1/predict",
            json={
                "dataset_name": "hitl_crixas.json",
                "intent": "Ouro em Crixás",
                "samples": [
                    {
                        "sample_id": "40300114",
                        "region": "Rio Vermelho",
                        "latitude": -14.59179,
                        "longitude": -49.96068,
                        "cu_mgkg": 40,
                        "fe_pct": 4.6,
                        "mn_mgkg": 3200,
                    }
                ],
            },
            headers=DEV_HEADERS_CRIXAS,
        )
        assert pred.status_code == 200
        prediction_id = pred.json()["prediction_id"]

        fb = tc_one.post(
            "/api/v1/feedback",
            json={
                "prediction_id": prediction_id,
                "sample_id": "40300114",
                "status": "confirmado",
                "notes": "Confirmado em campo junto a veio de quartzo.",
                "geologist_id": "geo_caua",
            },
            headers=DEV_HEADERS_CRIXAS,
        )
        assert fb.status_code == 200
        assert fb.json()["status"] == "confirmado"

    # Simula restart completo do servidor e pool de banco apontando para o mesmo arquivo SQLite
    dispose_database()
    configure_database(f"sqlite:///{isolated_env.as_posix()}")
    app_two = create_app()
    with TestClient(app_two) as tc_two:
        hist = tc_two.get(f"/api/v1/feedback?prediction_id={prediction_id}", headers=DEV_HEADERS_CRIXAS)
        assert hist.status_code == 200
        items = hist.json()
        assert len(items) == 1
        assert items[0]["sample_id"] == "40300114"
        assert items[0]["status"] == "confirmado"

        detail = tc_two.get(f"/api/v1/predictions/{prediction_id}", headers=DEV_HEADERS_CRIXAS)
        assert detail.status_code == 200
        assert detail.json()["targets"][0]["status"] == "confirmado"


def test_mas_cites_only_present_shap_factors_and_isolates_commodity_silos(client: TestClient) -> None:
    pred = client.post(
        "/api/v1/predict",
        json={
            "dataset_name": "silo_cobre.json",
            "intent": "Exploração de cobre pórfiro em Carajás",
            "samples": [
                {
                    "sample_id": "SC-01",
                    "region": "Serra do Cotovelo",
                    "latitude": -14.89708,
                    "longitude": -49.68918,
                    "fe_pct": 0.0,
                    "mn_mgkg": 0.0,
                }
            ],
        },
        headers=DEV_HEADERS_CRIXAS,
    )
    assert pred.status_code == 200
    body = pred.json()

    assert body["intent"]["commodity"] == "cobre"
    assert body["intent"]["silo_isolated"] is True
    assert "silo protegido" in body["intent"]["warning"].lower()

    target = body["targets"][0]
    assert any("fe e mn zerados" in w.lower() for w in target["data_warnings"])
    rationale = target["geologist_rationale"]
    for factor in target["shap_factors"]:
        assert factor in rationale


def test_hitl_trims_leading_whitespace_in_sample_ids_from_csv(client: TestClient) -> None:
    csv_bytes = (
        "sample_id,unidade_litologica,latitude,longitude,score_anomalia_mapda,fatores_dominantes\n"
        "    40300114,Rio Vermelho,-14.59179,-49.96068,91.0,has_bif_ferro/Arqueano/Greenstone\n"
    ).encode("utf-8")
    pred = client.post(
        "/api/v1/predict",
        files={"file": ("crixas_spaces.csv", csv_bytes, "text/csv")},
        headers=DEV_HEADERS_CRIXAS,
    )
    assert pred.status_code == 200
    pred_id = pred.json()["prediction_id"]
    assert pred.json()["targets"][0]["sample_id"] == "40300114"

    fb = client.post(
        "/api/v1/feedback",
        json={"prediction_id": pred_id, "sample_id": "40300114", "status": "confirmado"},
        headers=DEV_HEADERS_CRIXAS,
    )
    assert fb.status_code == 200
    assert fb.json()["sample_id"] == "40300114"
