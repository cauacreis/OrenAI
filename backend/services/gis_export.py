"""Geradores de exportação GIS (GeoJSON, Shapefile .zip e OGC GeoPackage .gpkg)."""

from __future__ import annotations

import io
import json
import sqlite3
import struct
import tempfile
import zipfile
from pathlib import Path
from typing import Any

import shapefile

from backend.security import neutralize_csv_cell

_PRJ_WKT: dict[str, str] = {
    "epsg4326": (
        'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],'
        'PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433],AUTHORITY["EPSG","4326"]]'
    ),
    "sirgas2000": (
        'GEOGCS["SIRGAS 2000",DATUM["Sistema_de_Referencia_Geocentrico_para_las_AmericaS_2000",'
        'SPHEROID["GRS 1980",6378137,298.257222101]],PRIMEM["Greenwich",0],'
        'UNIT["degree",0.0174532925199433],AUTHORITY["EPSG","4674"]]'
    ),
}

_SRS_EPSG: dict[str, int] = {
    "epsg4326": 4326,
    "sirgas2000": 4674,
}


def _safe_target_props(target: dict[str, Any]) -> dict[str, Any]:
    factors = " | ".join(str(f) for f in (target.get("shap_factors") or []))
    return {
        "sample_id": neutralize_csv_cell(target.get("sample_id", "")),
        "region": neutralize_csv_cell(target.get("region", "")),
        "score": round(float(target.get("score", 0.0)), 2),
        "percentile": round(float(target.get("percentile", 50.0)), 2),
        "quartile": neutralize_csv_cell(target.get("quartile", "Q2")),
        "uncertainty": round(float(target.get("uncertainty", 0.25)), 4),
        "uncertainty_level": neutralize_csv_cell(target.get("uncertainty_level", "BAIXA")),
        "confidence": neutralize_csv_cell(target.get("confidence", "")),
        "risk": int(target.get("risk", 0)),
        "shap": neutralize_csv_cell(factors),
        "status": neutralize_csv_cell(target.get("status", "pendente")),
        "rationale": neutralize_csv_cell(target.get("geologist_rationale", "")),
    }


def build_geojson_bytes(targets: list[dict[str, Any]], crs: str = "epsg4326") -> bytes:
    """Serializa alvos como GeoJSON FeatureCollection validada."""
    epsg = _SRS_EPSG.get(crs, 4326)
    features = []
    for item in targets:
        lon = float(item["longitude"])
        lat = float(item["latitude"])
        props = _safe_target_props(item)
        props["crs_epsg"] = epsg
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": props,
            }
        )
    payload = {
        "type": "FeatureCollection",
        "name": "orenai_targets",
        "metadata": {"crs_epsg": epsg, "crs_label": crs.upper(), "count": len(features)},
        "features": features,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


def build_shapefile_zip_bytes(targets: list[dict[str, Any]], crs: str = "epsg4326") -> bytes:
    """Gera Shapefile (.shp/.shx/.dbf/.prj) empacotado em ZIP compatível com QGIS/ArcGIS."""
    wkt = _PRJ_WKT.get(crs, _PRJ_WKT["epsg4326"])
    with tempfile.TemporaryDirectory() as tmp_dir:
        stem = Path(tmp_dir) / "orenai_targets"
        writer = shapefile.Writer(str(stem), shapeType=shapefile.POINT, encoding="utf-8")
        writer.field("SAMPLE_ID", "C", size=60)
        writer.field("REGION", "C", size=80)
        writer.field("SCORE", "N", size=8, decimal=2)
        writer.field("PERCENTILE", "N", size=7, decimal=2)
        writer.field("QUARTILE", "C", size=8)
        writer.field("UNCERT", "N", size=7, decimal=4)
        writer.field("UNC_LVL", "C", size=12)
        writer.field("CONFID", "C", size=20)
        writer.field("RISK", "N", size=5, decimal=0)
        writer.field("SHAP", "C", size=120)
        writer.field("STATUS", "C", size=20)

        for item in targets:
            props = _safe_target_props(item)
            writer.point(float(item["longitude"]), float(item["latitude"]))
            writer.record(
                props["sample_id"][:60],
                props["region"][:80],
                props["score"],
                props["percentile"],
                props["quartile"][:8],
                props["uncertainty"],
                props["uncertainty_level"][:12],
                props["confidence"][:20],
                props["risk"],
                props["shap"][:120],
                props["status"][:20],
            )
        writer.close()
        (stem.with_suffix(".prj")).write_text(wkt, encoding="utf-8")

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for ext in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
                fpath = stem.with_suffix(ext)
                if fpath.exists():
                    zf.write(fpath, arcname=f"orenai_targets{ext}")
        return buf.getvalue()


def _encode_gpkg_point(lon: float, lat: float, srs_id: int) -> bytes:
    """Codifica geometria POINT no padrão binário OGC GeoPackage (GP header + WKB)."""
    gp_header = b"GP" + struct.pack("<BBi", 0, 1, srs_id)
    wkb_point = struct.pack("<BIdd", 1, 1, lon, lat)
    return gp_header + wkb_point


def build_geopackage_bytes(targets: list[dict[str, Any]], crs: str = "epsg4326") -> bytes:
    """Gera banco OGC GeoPackage (.gpkg) completo usando SQLite padrão."""
    srs_id = _SRS_EPSG.get(crs, 4326)
    wkt = _PRJ_WKT.get(crs, _PRJ_WKT["epsg4326"])
    lons = [float(t["longitude"]) for t in targets] or [-49.96]
    lats = [float(t["latitude"]) for t in targets] or [-14.55]

    with tempfile.TemporaryDirectory() as tmp_dir:
        gpkg_path = Path(tmp_dir) / "orenai_targets.gpkg"
        conn = sqlite3.connect(str(gpkg_path))
        try:
            conn.execute("PRAGMA application_id = 1196444487;")
            conn.execute("PRAGMA user_version = 10200;")
            conn.executescript(
                """
                CREATE TABLE gpkg_spatial_ref_sys (
                    srs_name TEXT NOT NULL,
                    srs_id INTEGER NOT NULL PRIMARY KEY,
                    organization TEXT NOT NULL,
                    organization_coordsys_id INTEGER NOT NULL,
                    definition TEXT NOT NULL,
                    description TEXT
                );
                CREATE TABLE gpkg_contents (
                    table_name TEXT NOT NULL PRIMARY KEY,
                    data_type TEXT NOT NULL,
                    identifier TEXT UNIQUE,
                    description TEXT DEFAULT '',
                    last_change DATETIME NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    min_x DOUBLE,
                    min_y DOUBLE,
                    max_x DOUBLE,
                    max_y DOUBLE,
                    srs_id INTEGER,
                    CONSTRAINT fk_gc_r_srs_id FOREIGN KEY (srs_id) REFERENCES gpkg_spatial_ref_sys(srs_id)
                );
                CREATE TABLE gpkg_geometry_columns (
                    table_name TEXT NOT NULL,
                    column_name TEXT NOT NULL,
                    geometry_type_name TEXT NOT NULL,
                    srs_id INTEGER NOT NULL,
                    z TINYINT NOT NULL,
                    m TINYINT NOT NULL,
                    CONSTRAINT pk_geom_cols PRIMARY KEY (table_name, column_name)
                );
                CREATE TABLE orenai_targets (
                    fid INTEGER PRIMARY KEY AUTOINCREMENT,
                    geom BLOB,
                    sample_id TEXT,
                    region TEXT,
                    score REAL,
                    percentile REAL,
                    quartile TEXT,
                    uncertainty REAL,
                    uncertainty_level TEXT,
                    confidence TEXT,
                    risk INTEGER,
                    shap_factors TEXT,
                    status TEXT,
                    geologist_rationale TEXT
                );
                """
            )
            conn.executemany(
                "INSERT INTO gpkg_spatial_ref_sys VALUES (?, ?, ?, ?, ?, ?)",
                [
                    ("Undefined Cartesian SRS", -1, "NONE", -1, "undefined", "Undefined cartesian"),
                    ("Undefined Geographic SRS", 0, "NONE", 0, "undefined", "Undefined geographic"),
                    ("WGS 84 geodetic", 4326, "EPSG", 4326, _PRJ_WKT["epsg4326"], "WGS 84"),
                    ("SIRGAS 2000", 4674, "EPSG", 4674, _PRJ_WKT["sirgas2000"], "SIRGAS 2000"),
                ],
            )
            conn.execute(
                "INSERT INTO gpkg_contents (table_name, data_type, identifier, description, min_x, min_y, max_x, max_y, srs_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    "orenai_targets",
                    "features",
                    "orenai_targets",
                    f"OrenAI targets ({wkt[:30]}...)",
                    min(lons),
                    min(lats),
                    max(lons),
                    max(lats),
                    srs_id,
                ),
            )
            conn.execute(
                "INSERT INTO gpkg_geometry_columns VALUES (?, ?, ?, ?, ?, ?)",
                ("orenai_targets", "geom", "POINT", srs_id, 0, 0),
            )
            for item in targets:
                props = _safe_target_props(item)
                geom_blob = _encode_gpkg_point(float(item["longitude"]), float(item["latitude"]), srs_id)
                conn.execute(
                    """
                    INSERT INTO orenai_targets
                    (geom, sample_id, region, score, percentile, quartile, uncertainty, uncertainty_level, confidence, risk, shap_factors, status, geologist_rationale)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        geom_blob,
                        props["sample_id"],
                        props["region"],
                        props["score"],
                        props["percentile"],
                        props["quartile"],
                        props["uncertainty"],
                        props["uncertainty_level"],
                        props["confidence"],
                        props["risk"],
                        props["shap"],
                        props["status"],
                        props["rationale"],
                    ),
                )
            conn.commit()
        finally:
            conn.close()
        return gpkg_path.read_bytes()
