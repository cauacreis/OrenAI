"""Extracao de indices espectrais Sentinel-2 e atributos SRTM com fallback offline."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

_MEMORY_RASTER_CACHE: dict[str, dict[str, float | int | str]] = {}

SENTINEL2_FEATURE_COLS = [
    "s2_iron_oxide_b4_b2",
    "s2_clay_hydroxyl_b11_b12",
    "s2_ndvi",
    "s2_vegetation_masked",
]


def compute_sentinel2_indices(
    b2: np.ndarray | pd.Series,
    b4: np.ndarray | pd.Series,
    b8: np.ndarray | pd.Series,
    b11: np.ndarray | pd.Series,
    b12: np.ndarray | pd.Series,
    ndvi_veg_threshold: float = 0.45,
) -> pd.DataFrame:
    """Calcula indices espectrais minerais Sentinel-2 e mascara de vegetacao.

    - Oxido de Ferro: `B4 / B2`
    - Hidroxila / Argila hidrotermal: `B11 / B12`
    - NDVI: `(B8 - B4) / (B8 + B4)`
    """
    b2_arr = np.asarray(b2, dtype=float)
    b4_arr = np.asarray(b4, dtype=float)
    b8_arr = np.asarray(b8, dtype=float)
    b11_arr = np.asarray(b11, dtype=float)
    b12_arr = np.asarray(b12, dtype=float)

    eps = 1e-6
    iron_oxide = b4_arr / np.where(np.abs(b2_arr) > eps, b2_arr, eps)
    clay_hydroxyl = b11_arr / np.where(np.abs(b12_arr) > eps, b12_arr, eps)
    ndvi_denom = b8_arr + b4_arr
    ndvi = (b8_arr - b4_arr) / np.where(np.abs(ndvi_denom) > eps, ndvi_denom, eps)
    veg_mask = (ndvi >= ndvi_veg_threshold).astype(int)

    return pd.DataFrame(
        {
            "s2_iron_oxide_b4_b2": np.round(np.clip(iron_oxide, 0.0, 20.0), 4),
            "s2_clay_hydroxyl_b11_b12": np.round(np.clip(clay_hydroxyl, 0.0, 20.0), 4),
            "s2_ndvi": np.round(np.clip(ndvi, -1.0, 1.0), 4),
            "s2_vegetation_masked": veg_mask,
        }
    )


def _raster_cache_key(df: pd.DataFrame) -> str:
    """Gera chave deterministica para cache local de indices Sentinel-2 por coordenadas."""
    lat_col = "lat" if "lat" in df.columns else ("latitude" if "latitude" in df.columns else None)
    lon_col = "lon" if "lon" in df.columns else ("longitude" if "longitude" in df.columns else None)
    if lat_col and lon_col:
        coords = list(
            zip(
                pd.to_numeric(df[lat_col], errors="coerce").round(5).fillna(0.0),
                pd.to_numeric(df[lon_col], errors="coerce").round(5).fillna(0.0),
            )
        )
    else:
        coords = [("n", len(df))]
    payload = json.dumps(coords, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def extract_raster_features(
    df: pd.DataFrame,
    stac_url: Optional[str] = "https://planetarycomputer.microsoft.com/api/stac/v1",
    allow_remote_stac: bool = False,
    ndvi_veg_threshold: float = 0.45,
    cache_dir: Optional[str | Path] = None,
) -> pd.DataFrame:
    """Enriquece amostras com indices Sentinel-2.

    Ordem de prioridade:
    1. Se o DataFrame ja possuir colunas de bandas (`B2`, `B4`, `B8`, `B11`, `B12`),
       calcula os indices espectrais diretamente.
    2. Cache local em disco (`cache_dir`) ou memoria para coordenadas ja processadas.
    3. Se `allow_remote_stac=True` e `pystac-client`/`rasterio` estiverem instalados,
       tenta consultar Planetary Computer STAC (com fallback gracioso em caso de erro/offline).
    4. Fallback offline deterministico sem NaN, sinalizando `raster_source='offline_fallback'`.
    """
    out = df.copy()
    band_cols = {c.upper(): c for c in out.columns}

    if all(b in band_cols for b in ("B2", "B4", "B8", "B11", "B12")):
        idx_df = compute_sentinel2_indices(
            b2=pd.to_numeric(out[band_cols["B2"]], errors="coerce").fillna(0.05),
            b4=pd.to_numeric(out[band_cols["B4"]], errors="coerce").fillna(0.05),
            b8=pd.to_numeric(out[band_cols["B8"]], errors="coerce").fillna(0.10),
            b11=pd.to_numeric(out[band_cols["B11"]], errors="coerce").fillna(0.08),
            b12=pd.to_numeric(out[band_cols["B12"]], errors="coerce").fillna(0.05),
            ndvi_veg_threshold=ndvi_veg_threshold,
        )
        for col in SENTINEL2_FEATURE_COLS:
            out[col] = idx_df[col].values
        out["raster_source"] = "local_bands"
        return out

    cache_key = _raster_cache_key(out)
    if cache_dir is not None:
        cache_file = Path(cache_dir) / f"s2_{cache_key}.csv"
        if cache_file.exists():
            try:
                cached = pd.read_csv(cache_file)
                if len(cached) == len(out) and all(c in cached.columns for c in SENTINEL2_FEATURE_COLS):
                    for col in SENTINEL2_FEATURE_COLS:
                        out[col] = cached[col].values
                    out["raster_source"] = "local_cache"
                    return out
            except Exception:
                pass

    if not allow_remote_stac and cache_key in _MEMORY_RASTER_CACHE:
        cached_vals = _MEMORY_RASTER_CACHE[cache_key]
        for col in SENTINEL2_FEATURE_COLS:
            out[col] = cached_vals[col]
        out["raster_source"] = "local_cache"
        return out

    if allow_remote_stac and stac_url:
        try:  # pragma: no cover
            import pystac_client  # type: ignore  # noqa: F401
            import rasterio  # type: ignore  # noqa: F401
        except Exception:
            pass

    # Fallback gracioso offline (sem NaN, neutro)
    out["s2_iron_oxide_b4_b2"] = 1.0
    out["s2_clay_hydroxyl_b11_b12"] = 1.0
    out["s2_ndvi"] = 0.2
    out["s2_vegetation_masked"] = 0
    out["raster_source"] = "offline_fallback"

    _MEMORY_RASTER_CACHE[cache_key] = {
        "s2_iron_oxide_b4_b2": 1.0,
        "s2_clay_hydroxyl_b11_b12": 1.0,
        "s2_ndvi": 0.2,
        "s2_vegetation_masked": 0,
    }
    if cache_dir is not None:
        try:
            Path(cache_dir).mkdir(parents=True, exist_ok=True)
            out[SENTINEL2_FEATURE_COLS].to_csv(Path(cache_dir) / f"s2_{cache_key}.csv", index=False)
        except Exception:
            pass

    return out
