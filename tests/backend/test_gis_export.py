"""Testes da TASK-C4: Exportação GIS em GeoJSON, Shapefile (.zip) e GeoPackage (.gpkg)."""

from __future__ import annotations

import io
import sqlite3
import struct
import zipfile
from pathlib import Path

import shapefile
from fastapi.testclient import TestClient

from tests.backend.conftest import DEV_HEADERS_CRIXAS


def _seed_prediction(client: TestClient) -> str:
    resp = client.post(
        "/api/v1/predict",
        json={
            "dataset_name": "gis_seed.json",
            "intent": "Ouro Crixás",
            "samples": [
                {
                    "sample_id": "G-01",
                    "region": "Rio Vermelho",
                    "latitude": -14.59179,
                    "longitude": -49.96068,
                    "cu_mgkg": 40,
                    "fe_pct": 4.6,
                    "mn_mgkg": 3200,
                },
                {
                    "sample_id": "G-02",
                    "region": "Pilar",
                    "latitude": -14.57091,
                    "longitude": -49.97093,
                    "cu_mgkg": 30,
                    "fe_pct": 2.9,
                    "mn_mgkg": 1900,
                },
            ],
        },
        headers=DEV_HEADERS_CRIXAS,
    )
    assert resp.status_code == 200
    return resp.json()["prediction_id"]


def test_export_geojson_and_sirgas2000(client: TestClient) -> None:
    pred_id = _seed_prediction(client)
    resp = client.get(f"/api/v1/export?format=geojson&crs=sirgas2000&prediction_id={pred_id}", headers=DEV_HEADERS_CRIXAS)
    assert resp.status_code == 200
    data = resp.json()
    assert data["type"] == "FeatureCollection"
    assert data["metadata"]["crs_epsg"] == 4674
    assert len(data["features"]) == 2
    props = data["features"][0]["properties"]
    assert "percentile" in props and "uncertainty" in props
    coords = data["features"][0]["geometry"]["coordinates"]
    assert len(coords) == 2


def test_export_shapefile_zip_opens_with_pyshp(client: TestClient) -> None:
    pred_id = _seed_prediction(client)
    resp = client.get(f"/api/v1/export?format=shp&crs=epsg4326&prediction_id={pred_id}", headers=DEV_HEADERS_CRIXAS)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/zip"

    zf = zipfile.ZipFile(io.BytesIO(resp.content))
    names = set(zf.namelist())
    assert {"orenai_targets.shp", "orenai_targets.shx", "orenai_targets.dbf", "orenai_targets.prj"}.issubset(names)
    assert "4326" in zf.read("orenai_targets.prj").decode("utf-8")

    reader = shapefile.Reader(
        shp=io.BytesIO(zf.read("orenai_targets.shp")),
        shx=io.BytesIO(zf.read("orenai_targets.shx")),
        dbf=io.BytesIO(zf.read("orenai_targets.dbf")),
        encoding="utf-8",
    )
    assert len(reader.shapes()) == 2
    assert {rec.as_dict()["SAMPLE_ID"] for rec in reader.records()} == {"G-01", "G-02"}


def test_export_geopackage_valid_ogc_sqlite(client: TestClient, tmp_path: Path) -> None:
    pred_id = _seed_prediction(client)
    resp = client.get(f"/api/v1/export?format=gpkg&crs=epsg4326&prediction_id={pred_id}", headers=DEV_HEADERS_CRIXAS)
    assert resp.status_code == 200

    gpkg_file = tmp_path / "out.gpkg"
    gpkg_file.write_bytes(resp.content)

    conn = sqlite3.connect(str(gpkg_file))
    try:
        app_id = conn.execute("PRAGMA application_id;").fetchone()[0]
        assert app_id == 1196444487
        contents = conn.execute("SELECT table_name, data_type, srs_id FROM gpkg_contents").fetchall()
        assert contents == [("orenai_targets", "features", 4326)]
        rows = conn.execute("SELECT sample_id, geom FROM orenai_targets").fetchall()
        assert len(rows) == 2
        for _, geom_blob in rows:
            assert geom_blob[:2] == b"GP"
            # GP header (8 bytes) + WKB byte order (1 byte) + Point type (4 bytes) + (lon, lat)
            lon, lat = struct.unpack("<dd", geom_blob[13:29])
            assert -51.0 < lon < -48.0
            assert -16.0 < lat < -13.0
    finally:
        conn.close()
