"""Testes para parsers NDA (PT-BR, UTM, GeoJSON, GPKG) e indices Sentinel-2."""

from __future__ import annotations

import json
import sqlite3
import struct

import numpy as np
import pandas as pd
import pytest

from mapda.parsers import (
    parse_geochem_value,
    parse_geopackage_samples,
    parse_geojson_samples,
    parse_nda_csv,
    utm_to_wgs84,
    wgs84_to_utm,
)
from mapda.raster_features import SENTINEL2_FEATURE_COLS, compute_sentinel2_indices, extract_raster_features


def test_parse_geochem_value_ptbr_and_censored() -> None:
    assert parse_geochem_value("12,34") == pytest.approx(12.34)
    assert parse_geochem_value("1.234,56") == pytest.approx(1234.56)
    assert parse_geochem_value("<5") == pytest.approx(2.5)
    assert parse_geochem_value("< 0,5") == pytest.approx(0.25)
    assert np.isnan(parse_geochem_value("N/D"))


def test_utm_sirgas2000_to_wgs84_crixas_accuracy() -> None:
    # Coordenada de referencia em Crixas (GO): -14.54, -49.96 (UTM Zona 22S)
    ref_lat, ref_lon = -14.54, -49.96
    easting, northing, zone = wgs84_to_utm(ref_lat, ref_lon, zone=22)
    assert zone == 22

    lat, lon = utm_to_wgs84(easting, northing, zone=22, southern_hemisphere=True)
    # Erro em metros (< 10 m exigido no DoD)
    err_lat_m = abs(lat - ref_lat) * 111320.0
    err_lon_m = abs(lon - ref_lon) * 111320.0 * np.cos(np.radians(ref_lat))
    err_m = float(np.hypot(err_lat_m, err_lon_m))
    assert err_m < 10.0


def test_parse_nda_csv_semicolon_ptbr_censored_and_utm() -> None:
    easting, northing, _ = wgs84_to_utm(-14.54, -49.96, zone=22)
    csv_text = (
        "sample_id;x;y;au_ppb;cu_mgkg;fe_pct\n"
        f"NDA-001;{easting:.2f};{northing:.2f};<5;42,5;3,12\n"
        f"NDA-002;{easting+500:.2f};{northing+500:.2f};18,4;<0,5;4,50\n"
    )
    df = parse_nda_csv(csv_text, utm_zone=22, southern_hemisphere=True)
    assert len(df) == 2
    assert df.loc[0, "au_ppb"] == pytest.approx(2.5)
    assert df.loc[0, "cu_mgkg"] == pytest.approx(42.5)
    assert df.loc[0, "fe_pct"] == pytest.approx(3.12)
    assert df.loc[1, "cu_mgkg"] == pytest.approx(0.25)
    assert df.loc[0, "latitude"] == pytest.approx(-14.54, abs=1e-4)
    assert df.loc[0, "longitude"] == pytest.approx(-49.96, abs=1e-4)


def test_parse_geojson_and_geopackage(tmp_path) -> None:
    geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"sample_id": "GJ-1", "au_ppb": 15.0},
                "geometry": {"type": "Point", "coordinates": [-49.96, -14.54]},
            }
        ],
    }
    df_gj = parse_geojson_samples(json.dumps(geojson))
    assert df_gj.loc[0, "sample_id"] == "GJ-1"
    assert df_gj.loc[0, "latitude"] == pytest.approx(-14.54)
    assert df_gj.loc[0, "longitude"] == pytest.approx(-49.96)

    # Criar GeoPackage minimo valido em SQLite
    gpkg_path = tmp_path / "samples.gpkg"
    with sqlite3.connect(str(gpkg_path)) as conn:
        conn.execute("CREATE TABLE gpkg_contents (table_name TEXT, data_type TEXT)")
        conn.execute("INSERT INTO gpkg_contents VALUES ('amostras', 'features')")
        conn.execute("CREATE TABLE amostras (sample_id TEXT, geom BLOB)")
        gp_header = b"GP\x00\x00" + struct.pack("<i", 4326)
        wkb_pt = struct.pack("<BI2d", 1, 1, -49.96, -14.54)
        conn.execute("INSERT INTO amostras VALUES (?, ?)", ("GPKG-1", gp_header + wkb_pt))

    df_gpkg = parse_geopackage_samples(gpkg_path)
    assert df_gpkg.loc[0, "sample_id"] == "GPKG-1"
    assert df_gpkg.loc[0, "latitude"] == pytest.approx(-14.54)
    assert df_gpkg.loc[0, "longitude"] == pytest.approx(-49.96)


def test_sentinel2_indices_and_offline_fallback() -> None:
    idx_df = compute_sentinel2_indices(
        b2=[0.04, 0.05],
        b4=[0.12, 0.06],
        b8=[0.14, 0.35],
        b11=[0.20, 0.10],
        b12=[0.10, 0.10],
    )
    assert list(idx_df.columns) == SENTINEL2_FEATURE_COLS
    assert idx_df.loc[0, "s2_iron_oxide_b4_b2"] == pytest.approx(3.0)
    assert idx_df.loc[0, "s2_clay_hydroxyl_b11_b12"] == pytest.approx(2.0)
    assert idx_df.loc[0, "s2_vegetation_masked"] == 0
    assert idx_df.loc[1, "s2_vegetation_masked"] == 1

    # Modo offline fallback sem colunas de bandas
    df_no_bands = pd.DataFrame([{"sample_id": "S-1", "latitude": -14.54, "longitude": -49.96}])
    out = extract_raster_features(df_no_bands, allow_remote_stac=False)
    assert out.loc[0, "raster_source"] == "offline_fallback"
    assert not out[SENTINEL2_FEATURE_COLS].isna().any().any()
