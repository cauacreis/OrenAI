"""Testes da TASK-C6: Laudo técnico imutável com hash SHA-256 e detecção de adulteração."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from tests.backend.conftest import DEV_HEADERS_CRIXAS, DEV_HEADERS_GOIAS


def test_immutable_report_sha256_snapshot_verify_and_tamper_detection(
    client: TestClient,
    isolated_env: Path,
) -> None:
    pred = client.post(
        "/api/v1/predict",
        json={
            "dataset_name": "laudo_crixas.json",
            "project_name": "piloto_crixas",
            "samples": [
                {
                    "sample_id": "REP-01",
                    "region": "Rio Vermelho",
                    "latitude": -14.59179,
                    "longitude": -49.96068,
                    "cu_mgkg": 44,
                    "fe_pct": 4.6,
                    "mn_mgkg": 3200,
                },
                {
                    "sample_id": "REP-02",
                    "region": "Pilar",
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

    # Confirma 1 amostra antes de emitir o laudo
    fb = client.post(
        "/api/v1/feedback",
        json={"prediction_id": pred_id, "sample_id": "REP-01", "status": "confirmado"},
        headers=DEV_HEADERS_CRIXAS,
    )
    assert fb.status_code == 200

    rep = client.post(f"/api/v1/reports/{pred_id}", headers=DEV_HEADERS_CRIXAS)
    assert rep.status_code == 200
    rep_data = rep.json()
    report_id = rep_data["report_id"]
    assert report_id.startswith("rep_")
    assert len(rep_data["sha256_hash"]) == 64
    assert rep_data["summary"]["confirmed_count"] == 1
    assert rep_data["summary"]["pending_count"] == 1

    # Alterar HITL depois da emissão não muda o laudo congelado nem o hash
    client.post(
        "/api/v1/feedback",
        json={"prediction_id": pred_id, "sample_id": "REP-02", "status": "rejeitado"},
        headers=DEV_HEADERS_CRIXAS,
    )
    fetched = client.get(f"/api/v1/reports/{report_id}", headers=DEV_HEADERS_CRIXAS)
    assert fetched.status_code == 200
    assert fetched.json()["summary"]["rejected_count"] == 0

    verified = client.get(f"/api/v1/reports/{report_id}/verify", headers=DEV_HEADERS_CRIXAS)
    assert verified.status_code == 200
    assert verified.json()["valid"] is True

    # Isolamento entre tenants
    assert client.post(f"/api/v1/reports/{pred_id}", headers=DEV_HEADERS_GOIAS).status_code == 404
    assert client.get(f"/api/v1/reports/{report_id}", headers=DEV_HEADERS_GOIAS).status_code == 404

    # Simula adulteração direta no banco -> /verify deve acusar valid=False
    conn = sqlite3.connect(str(isolated_env))
    try:
        raw_json = conn.execute("SELECT canonical_payload_json FROM report_artifacts WHERE id=?", (report_id,)).fetchone()[0]
        tampered = json.loads(raw_json)
        tampered["targets"][0]["score"] = 99.9
        conn.execute(
            "UPDATE report_artifacts SET canonical_payload_json=? WHERE id=?",
            (json.dumps(tampered), report_id),
        )
        conn.commit()
    finally:
        conn.close()

    tamper_check = client.get(f"/api/v1/reports/{report_id}/verify", headers=DEV_HEADERS_CRIXAS)
    assert tamper_check.status_code == 200
    assert tamper_check.json()["valid"] is False
    assert tamper_check.json()["expected_hash"] != tamper_check.json()["sha256_hash"]
