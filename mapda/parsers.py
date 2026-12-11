"""Parsers robustos para dados de mineradoras sob NDA (CSV PT-BR, UTM SIRGAS 2000, GeoJSON, GPKG)."""

from __future__ import annotations

import csv
import io
import json
import math
import re
import sqlite3
import struct
from pathlib import Path
from typing import Any, Optional, Tuple

import numpy as np
import pandas as pd

_CENSORED_RE = re.compile(r"^\s*<\s*([+-]?\d+(?:[.,]\d+)?)\s*$")
_PTBR_NUM_RE = re.compile(r"^\s*([+-]?\d+(?:\.\d{3})*),(\d+)\s*$")
_SIMPLE_COMMA_NUM_RE = re.compile(r"^\s*([+-]?\d+),(\d+)\s*$")


def parse_geochem_value(raw: Any) -> float:
    """Converte valor geoquimico PT-BR/EN ou censurado (`<LD -> 0.5 * LD`) para float."""
    if raw is None or (isinstance(raw, float) and math.isnan(raw)):
        return float("nan")
    if isinstance(raw, (int, float)):
        return float(raw)

    text = str(raw).strip()
    if not text or text.lower() in {"na", "nan", "null", "nd", "n/d", "-"}:
        return float("nan")

    # 1. Censura analitica (<LD -> 0.5 * LD)
    m_cens = _CENSORED_RE.match(text)
    if m_cens:
        dl = float(m_cens.group(1).replace(",", "."))
        return 0.5 * dl

    # 2. Numero com virgula decimal simples (ex: "12,34" ou "-14,54")
    m_simple = _SIMPLE_COMMA_NUM_RE.match(text)
    if m_simple:
        return float(f"{m_simple.group(1)}.{m_simple.group(2)}")

    # 3. Numero com separador de milhar "." e virgula decimal (ex: "1.234,56")
    m_pt = _PTBR_NUM_RE.match(text)
    if m_pt:
        int_part = m_pt.group(1).replace(".", "")
        return float(f"{int_part}.{m_pt.group(2)}")

    # 4. Formato padrao ponto decimal
    try:
        return float(text)
    except ValueError:
        return float("nan")


def utm_to_wgs84(
    easting: float,
    northing: float,
    zone: int = 22,
    southern_hemisphere: bool = True,
) -> Tuple[float, float]:
    """Converte coordenadas UTM (SIRGAS 2000 / WGS84) para `(latitude, longitude)`.

    Usa `pyproj` se disponivel; caso contrario aplica a transformacao analitica
    de Transverse Mercator sobre o elipsoide GRS80/WGS84 (precisao sub-metrica).
    """
    try:
        from pyproj import Transformer  # type: ignore

        epsg = (31960 + zone) if southern_hemisphere and 17 <= zone <= 25 else (32700 + zone if southern_hemisphere else 32600 + zone)
        transformer = Transformer.from_crs(f"EPSG:{epsg}", "EPSG:4326", always_xy=True)
        lon, lat = transformer.transform(float(easting), float(northing))
        return float(lat), float(lon)
    except ImportError:
        pass

    # Parametros GRS80 / WGS84
    a = 6378137.0
    f = 1.0 / 298.257222101  # GRS80 (SIRGAS 2000)
    e2 = 2.0 * f - f * f
    e_prime2 = e2 / (1.0 - e2)
    k0 = 0.9996

    x = float(easting) - 500000.0
    y = float(northing) - (10000000.0 if southern_hemisphere else 0.0)

    m = y / k0
    mu = m / (a * (1.0 - e2 / 4.0 - 3.0 * e2**2 / 64.0 - 5.0 * e2**3 / 256.0))

    e1 = (1.0 - math.sqrt(1.0 - e2)) / (1.0 + math.sqrt(1.0 - e2))
    j1 = 3.0 * e1 / 2.0 - 27.0 * e1**3 / 32.0
    j2 = 21.0 * e1**2 / 16.0 - 55.0 * e1**4 / 32.0
    j3 = 151.0 * e1**3 / 96.0
    j4 = 1097.0 * e1**4 / 512.0

    fp = mu + j1 * math.sin(2.0 * mu) + j2 * math.sin(4.0 * mu) + j3 * math.sin(6.0 * mu) + j4 * math.sin(8.0 * mu)

    sin_fp = math.sin(fp)
    cos_fp = math.cos(fp)
    tan_fp = math.tan(fp)

    c1 = e_prime2 * cos_fp**2
    t1 = tan_fp**2
    r1 = a * (1.0 - e2) / ((1.0 - e2 * sin_fp**2) ** 1.5)
    n1 = a / math.sqrt(1.0 - e2 * sin_fp**2)
    d = x / (n1 * k0)

    q1 = n1 * tan_fp / r1
    q2 = (d**2) / 2.0
    q3 = (5.0 + 3.0 * t1 + 10.0 * c1 - 4.0 * c1**2 - 9.0 * e_prime2) * (d**4) / 24.0
    q4 = (61.0 + 90.0 * t1 + 298.0 * c1 + 45.0 * t1**2 - 252.0 * e_prime2 - 3.0 * c1**2) * (d**6) / 720.0
    lat_rad = fp - q1 * (q2 - q3 + q4)

    q5 = d
    q6 = (1.0 + 2.0 * t1 + c1) * (d**3) / 6.0
    q7 = (5.0 - 2.0 * c1 + 28.0 * t1 - 3.0 * c1**2 + 8.0 * e_prime2 + 24.0 * t1**2) * (d**5) / 120.0
    lon0_deg = (zone - 1) * 6.0 - 180.0 + 3.0
    lon_rad = math.radians(lon0_deg) + (q5 - q6 + q7) / cos_fp

    return math.degrees(lat_rad), math.degrees(lon_rad)


def wgs84_to_utm(
    latitude: float,
    longitude: float,
    zone: Optional[int] = None,
) -> Tuple[float, float, int]:
    """Converte `(latitude, longitude)` WGS84 para `(easting, northing, zone)` SIRGAS 2000."""
    lon = float(longitude)
    lat = float(latitude)
    utm_zone = zone if zone is not None else int((lon + 180.0) // 6.0) + 1

    a = 6378137.0
    f = 1.0 / 298.257222101
    e2 = 2.0 * f - f * f
    e_prime2 = e2 / (1.0 - e2)
    k0 = 0.9996

    lat_rad = math.radians(lat)
    lon_rad = math.radians(lon)
    lon0_rad = math.radians((utm_zone - 1) * 6.0 - 180.0 + 3.0)

    n = a / math.sqrt(1.0 - e2 * math.sin(lat_rad) ** 2)
    t = math.tan(lat_rad) ** 2
    c = e_prime2 * math.cos(lat_rad) ** 2
    a_term = math.cos(lat_rad) * (lon_rad - lon0_rad)

    m = a * (
        (1.0 - e2 / 4.0 - 3.0 * e2**2 / 64.0 - 5.0 * e2**3 / 256.0) * lat_rad
        - (3.0 * e2 / 8.0 + 3.0 * e2**2 / 32.0 + 45.0 * e2**3 / 1024.0) * math.sin(2.0 * lat_rad)
        + (15.0 * e2**2 / 256.0 + 45.0 * e2**3 / 1024.0) * math.sin(4.0 * lat_rad)
        - (35.0 * e2**3 / 3072.0) * math.sin(6.0 * lat_rad)
    )

    easting = 500000.0 + k0 * n * (
        a_term
        + (1.0 - t + c) * a_term**3 / 6.0
        + (5.0 - 18.0 * t + t**2 + 72.0 * c - 58.0 * e_prime2) * a_term**5 / 120.0
    )
    northing = k0 * (
        m
        + n
        * math.tan(lat_rad)
        * (
            a_term**2 / 2.0
            + (5.0 - t + 9.0 * c + 4.0 * c**2) * a_term**4 / 24.0
            + (61.0 - 58.0 * t + t**2 + 600.0 * c - 330.0 * e_prime2) * a_term**6 / 720.0
        )
    )
    if lat < 0:
        northing += 10000000.0
    return float(easting), float(northing), utm_zone


def _decode_bytes(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "latin1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def parse_nda_csv(
    source: str | Path | bytes,
    utm_zone: int = 22,
    southern_hemisphere: bool = True,
) -> pd.DataFrame:
    """Le CSV de mineradora sob NDA (`,` ou `;`, decimal PT-BR, `<LD`, ou UTM -> WGS84)."""
    if isinstance(source, bytes):
        text = _decode_bytes(source)
    elif isinstance(source, Path) or (isinstance(source, str) and Path(source).exists()):
        text = _decode_bytes(Path(source).read_bytes())
    else:
        text = str(source)

    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2:
        raise ValueError("CSV vazio ou sem linhas de dados.")

    sep = ";" if lines[0].count(";") >= lines[0].count(",") and ";" in lines[0] else ","
    reader = csv.DictReader(io.StringIO("\n".join(lines)), delimiter=sep)
    rows = list(reader)
    if not rows:
        raise ValueError("Nenhuma amostra encontrada no CSV.")

    df = pd.DataFrame(rows)
    df.columns = [str(c).strip() for c in df.columns]

    # Converter colunas geoquimicas e numericas (incluindo <LD e virgula decimal PT-BR)
    id_like = {"sample_id", "id", "amostra", "projeto", "fonte", "fonte_campanha", "unidade_litologica", "notes"}
    for col in df.columns:
        if col.lower() in id_like:
            continue
        parsed = df[col].map(parse_geochem_value)
        if parsed.notna().sum() >= max(1, len(df) // 2):
            df[col] = parsed

    # Se vier em UTM sem latitude/longitude, converter para WGS84
    has_latlon = any(c.lower() in {"latitude", "lat"} for c in df.columns) and any(
        c.lower() in {"longitude", "lon"} for c in df.columns
    )
    if not has_latlon:
        x_col = next((c for c in df.columns if c.lower() in {"x", "utm_e", "easting"}), None)
        y_col = next((c for c in df.columns if c.lower() in {"y", "utm_n", "northing"}), None)
        if x_col and y_col:
            lats, lons = [], []
            for xv, yv in zip(df[x_col], df[y_col]):
                if pd.notna(xv) and pd.notna(yv):
                    lat, lon = utm_to_wgs84(float(xv), float(yv), zone=utm_zone, southern_hemisphere=southern_hemisphere)
                    lats.append(round(lat, 6))
                    lons.append(round(lon, 6))
                else:
                    lats.append(float("nan"))
                    lons.append(float("nan"))
            df["latitude"] = lats
            df["longitude"] = lons

    return df


def _geometry_centroid(geom: dict[str, Any]) -> Tuple[float, float]:
    gtype = (geom.get("type") or "").lower()
    coords = geom.get("coordinates") or []
    if gtype == "point" and len(coords) >= 2:
        return float(coords[1]), float(coords[0])

    pts: list[Tuple[float, float]] = []

    def _collect(node: Any) -> None:
        if isinstance(node, (list, tuple)) and len(node) >= 2 and isinstance(node[0], (int, float)):
            pts.append((float(node[1]), float(node[0])))
        elif isinstance(node, (list, tuple)):
            for child in node:
                _collect(child)

    _collect(coords)
    if not pts:
        return float("nan"), float("nan")
    return float(np.mean([p[0] for p in pts])), float(np.mean([p[1] for p in pts]))


def parse_geojson_samples(source: str | Path | dict[str, Any]) -> pd.DataFrame:
    """Extrai amostras e atributos de GeoJSON (`FeatureCollection`) para DataFrame WGS84."""
    if isinstance(source, dict):
        data = source
    elif isinstance(source, Path) or (isinstance(source, str) and Path(source).exists()):
        data = json.loads(Path(source).read_text(encoding="utf-8"))
    else:
        data = json.loads(str(source))

    features = data.get("features") or []
    rows = []
    for idx, feat in enumerate(features):
        props = dict(feat.get("properties") or {})
        lat, lon = _geometry_centroid(feat.get("geometry") or {})
        props.setdefault("sample_id", props.get("id") or f"GEOJSON-{idx+1:03d}")
        props["latitude"] = lat
        props["longitude"] = lon
        rows.append(props)

    if not rows:
        raise ValueError("GeoJSON nao contem features validas.")
    return pd.DataFrame(rows)


def _parse_gpkg_point_wkb(blob: bytes) -> Tuple[float, float]:
    """Extrai `(lat, lon)` de geometria Point em formato GeoPackage Binary (`GP`)."""
    if not blob or len(blob) < 8 or blob[:2] != b"GP":
        return float("nan"), float("nan")
    flags = blob[3]
    envelope_ind = (flags >> 1) & 0x07
    env_sizes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}
    offset = 8 + env_sizes.get(envelope_ind, 0)
    if len(blob) < offset + 21:
        return float("nan"), float("nan")
    byte_order = "<" if blob[offset] == 1 else ">"
    geom_type = struct.unpack(f"{byte_order}I", blob[offset + 1 : offset + 5])[0]
    if geom_type != 1:
        return float("nan"), float("nan")
    lon, lat = struct.unpack(f"{byte_order}2d", blob[offset + 5 : offset + 21])
    return float(lat), float(lon)


def parse_geopackage_samples(gpkg_path: str | Path, layer_name: Optional[str] = None) -> pd.DataFrame:
    """Le camada vetorial de GeoPackage (`.gpkg`) via SQLite padrao para DataFrame WGS84."""
    path = Path(gpkg_path)
    if not path.exists():
        raise FileNotFoundError(f"GeoPackage nao encontrado: {path}")

    with sqlite3.connect(str(path)) as conn:
        if layer_name is None:
            cur = conn.execute("SELECT table_name FROM gpkg_contents WHERE data_type = 'features' LIMIT 1")
            row = cur.fetchone()
            if not row:
                raise ValueError("GeoPackage nao contem camadas vetoriais.")
            layer_name = row[0]

        cur = conn.execute(f'SELECT * FROM "{layer_name}"')
        cols = [d[0] for d in cur.description]
        records = cur.fetchall()

    df = pd.DataFrame(records, columns=cols)
    geom_col = next((c for c in cols if c.lower() in {"geom", "geometry"}), None)
    if geom_col and "latitude" not in df.columns:
        coords = [_parse_gpkg_point_wkb(b) if isinstance(b, (bytes, bytearray)) else (float("nan"), float("nan")) for b in df[geom_col]]
        df["latitude"] = [c[0] for c in coords]
        df["longitude"] = [c[1] for c in coords]
        df = df.drop(columns=[geom_col])
    return df
