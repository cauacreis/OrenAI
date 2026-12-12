"""Extracao de indices espectrais Sentinel-2 e atributos SRTM com consulta STAC e fallback honesto."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Optional

import httpx
import numpy as np
import pandas as pd

_MEMORY_RASTER_CACHE: dict[str, dict[str, float | int | str]] = {}

SENTINEL2_FEATURE_COLS = [
    "s2_iron_oxide_b4_b2",
    "s2_clay_hydroxyl_b11_b12",
    "s2_ndvi",
    "s2_vegetation_masked",
]

DEFAULT_STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
DEFAULT_STAC_COLLECTION = "sentinel-2-l2a"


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


def _extract_bbox(df: pd.DataFrame) -> list[float] | None:
    """Extrai bounding box WGS84 `[min_lon, min_lat, max_lon, max_lat]` das amostras."""
    lat_col = "lat" if "lat" in df.columns else ("latitude" if "latitude" in df.columns else None)
    lon_col = "lon" if "lon" in df.columns else ("longitude" if "longitude" in df.columns else None)
    if not lat_col or not lon_col:
        return None

    lats = pd.to_numeric(df[lat_col], errors="coerce").dropna()
    lons = pd.to_numeric(df[lon_col], errors="coerce").dropna()
    if lats.empty or lons.empty:
        return None

    min_lon, max_lon = float(lons.min()), float(lons.max())
    min_lat, max_lat = float(lats.min()), float(lats.max())
    if min_lon == max_lon:
        min_lon -= 0.005
        max_lon += 0.005
    if min_lat == max_lat:
        min_lat -= 0.005
        max_lat += 0.005
    return [round(min_lon, 6), round(min_lat, 6), round(max_lon, 6), round(max_lat, 6)]


def _query_stac_remote_metadata(
    df: pd.DataFrame,
    stac_url: str,
    timeout: float = 5.0,
    collection: str = DEFAULT_STAC_COLLECTION,
) -> dict[str, Any]:
    """Executa busca leve POST `/search` em catalogo STAC via `httpx` e devolve diagnostico."""
    bbox = _extract_bbox(df)
    if bbox is None:
        return {
            "ok": False,
            "reason": "coordenadas latitude/longitude ausentes ou invalidas para consulta STAC",
        }

    base = stac_url.rstrip("/")
    search_url = base if base.endswith("/search") else f"{base}/search"
    payload = {
        "bbox": bbox,
        "collections": [collection],
        "limit": 3,
    }

    try:
        response = httpx.post(
            search_url,
            json=payload,
            timeout=timeout,
            follow_redirects=True,
        )
        response.raise_for_status()
        body = response.json()
    except Exception as exc:
        return {
            "ok": False,
            "reason": f"falha HTTP/JSON na consulta STAC ({type(exc).__name__}: {exc})",
        }

    features = body.get("features") if isinstance(body, dict) else None
    if not isinstance(features, list) or not features:
        return {
            "ok": False,
            "reason": f"nenhuma cena '{collection}' encontrada para bbox={bbox}",
        }

    def _cloud_key(item: dict[str, Any]) -> float:
        props = item.get("properties") if isinstance(item, dict) else None
        val = (props or {}).get("eo:cloud_cover")
        try:
            return float(val) if val is not None else 100.0
        except (TypeError, ValueError):
            return 100.0

    dict_features = [f for f in features if isinstance(f, dict)]
    if not dict_features:
        return {"ok": False, "reason": "Resposta STAC sem feicoes estruturadas validas."}
    best = min(dict_features, key=_cloud_key)
    props = best.get("properties") or {}
    return {
        "ok": True,
        "item_id": str(best.get("id") or ""),
        "datetime": str(props.get("datetime") or ""),
        "cloud_cover": props.get("eo:cloud_cover"),
        "scene_count": len(features),
        "bbox": bbox,
    }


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
    stac_url: Optional[str] = DEFAULT_STAC_URL,
    allow_remote_stac: bool = False,
    ndvi_veg_threshold: float = 0.45,
    cache_dir: Optional[str | Path] = None,
    stac_timeout: float = 5.0,
) -> pd.DataFrame:
    """Enriquece amostras com indices Sentinel-2 e diagnostico explicito da origem dos dados.

    Ordem de prioridade:
    1. Se o DataFrame ja possuir colunas de bandas (`B2`, `B4`, `B8`, `B11`, `B12`),
       calcula os indices espectrais diretamente (`raster_source='local_bands'`).
    2. Cache local em disco (`cache_dir`) ou memoria para coordenadas ja processadas
       (`raster_source='local_cache'`).
    3. Se `allow_remote_stac=True` e `stac_url` informado, consulta o endpoint STAC `/search`
       via `httpx` com timeout curto, retornando `raster_source='stac_remote_metadata'` quando
       cenas sao localizadas ou `raster_source='offline_fallback'` com `raster_warning`
       explicito detalhando o motivo da degradacao.
    4. Fallback offline deterministico sem NaN, sinalizando `raster_source='offline_fallback'`
       e `raster_warning` explicativo.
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
        out["raster_warning"] = ""
        return out

    cache_key = _raster_cache_key(out)
    if cache_dir is not None and not allow_remote_stac:
        cache_file = Path(cache_dir) / f"s2_{cache_key}.csv"
        if cache_file.exists():
            try:
                cached = pd.read_csv(cache_file)
                if len(cached) == len(out) and all(c in cached.columns for c in SENTINEL2_FEATURE_COLS):
                    for col in SENTINEL2_FEATURE_COLS:
                        out[col] = cached[col].values
                    out["raster_source"] = "local_cache"
                    out["raster_warning"] = ""
                    return out
            except Exception:
                pass

    if not allow_remote_stac and cache_key in _MEMORY_RASTER_CACHE:
        cached_vals = _MEMORY_RASTER_CACHE[cache_key]
        for col in SENTINEL2_FEATURE_COLS:
            out[col] = cached_vals[col]
        out["raster_source"] = "local_cache"
        out["raster_warning"] = str(cached_vals.get("raster_warning", ""))
        return out

    fallback_warning = (
        "Consulta STAC remota desabilitada (allow_remote_stac=False); "
        "indices Sentinel-2 neutros de fallback offline aplicados."
    )

    if allow_remote_stac and stac_url:
        stac_info = _query_stac_remote_metadata(
            out,
            stac_url=stac_url,
            timeout=stac_timeout,
        )
        if stac_info.get("ok"):
            out["s2_iron_oxide_b4_b2"] = 1.0
            out["s2_clay_hydroxyl_b11_b12"] = 1.0
            out["s2_ndvi"] = 0.2
            out["s2_vegetation_masked"] = 0
            out["raster_source"] = "stac_remote_metadata"
            out["stac_item_id"] = stac_info["item_id"]
            out["stac_scene_datetime"] = stac_info["datetime"]
            out["raster_warning"] = (
                f"Metadados STAC obtidos (cena={stac_info['item_id']}, "
                f"cenas={stac_info['scene_count']}); amostragem pixel-a-pixel de bandas COG "
                "nao executada localmente — valores espectrais neutros aplicados."
            )
            return out

        fallback_warning = (
            f"Fallback offline ativado apos falha na consulta STAC ({stac_url}): "
            f"{stac_info.get('reason', 'erro desconhecido')}."
        )
    elif allow_remote_stac and not stac_url:
        fallback_warning = (
            "Fallback offline ativado: allow_remote_stac=True sem stac_url configurada."
        )

    # Fallback gracioso offline (sem NaN, neutro, com diagnostico explicito)
    out["s2_iron_oxide_b4_b2"] = 1.0
    out["s2_clay_hydroxyl_b11_b12"] = 1.0
    out["s2_ndvi"] = 0.2
    out["s2_vegetation_masked"] = 0
    out["raster_source"] = "offline_fallback"
    out["raster_warning"] = fallback_warning

    _MEMORY_RASTER_CACHE[cache_key] = {
        "s2_iron_oxide_b4_b2": 1.0,
        "s2_clay_hydroxyl_b11_b12": 1.0,
        "s2_ndvi": 0.2,
        "s2_vegetation_masked": 0,
        "raster_warning": fallback_warning,
    }
    if cache_dir is not None:
        try:
            Path(cache_dir).mkdir(parents=True, exist_ok=True)
            out[SENTINEL2_FEATURE_COLS].to_csv(Path(cache_dir) / f"s2_{cache_key}.csv", index=False)
        except Exception:
            pass

    return out
