"""Validacao espacial (Spatial Block CV) e garantias anti-data leakage."""

from __future__ import annotations

from typing import Iterator, Tuple

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

CRIXAS_LON = (-50.5, -49.5)
CRIXAS_LAT = (-15.1, -14.0)


def extract_lat_lon(df: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
    """Extrai series numericas `(lat, lon)` aceitando `lat`/`lon` ou `latitude`/`longitude`."""
    lat_col = "lat" if "lat" in df.columns else "latitude"
    lon_col = "lon" if "lon" in df.columns else "longitude"
    if lat_col not in df.columns or lon_col not in df.columns:
        raise ValueError("DataFrame deve conter colunas de coordenadas ('latitude'/'longitude' ou 'lat'/'lon').")

    lat = pd.to_numeric(df[lat_col], errors="coerce")
    lon = pd.to_numeric(df[lon_col], errors="coerce")
    if lat.isna().any() or lon.isna().any():
        raise ValueError("Coordenadas contem valores nulos ou nao numericos.")
    return lat, lon


def crixas_bbox_mask(df: pd.DataFrame) -> pd.Series:
    """Retorna mascara booleana dos pontos dentro da bounding box de Crixas (GO)."""
    lat, lon = extract_lat_lon(df)
    return (
        (lon >= CRIXAS_LON[0])
        & (lon <= CRIXAS_LON[1])
        & (lat >= CRIXAS_LAT[0])
        & (lat <= CRIXAS_LAT[1])
    )


def make_spatial_blocks(df: pd.DataFrame, block_deg: float = 0.8) -> pd.Series:
    """Agrupa amostras em blocos espaciais regulares (~`block_deg` graus) para GroupKFold."""
    if block_deg <= 0:
        raise ValueError("block_deg deve ser positivo.")
    lat, lon = extract_lat_lon(df)
    bx = (lon / block_deg).round().astype(int).astype(str)
    by = (lat / block_deg).round().astype(int).astype(str)
    return bx + "_" + by


def split_spatial_cv(
    df: pd.DataFrame,
    n_splits: int = 5,
    block_deg: float = 0.8,
) -> Iterator[Tuple[np.ndarray, np.ndarray]]:
    """Gera splits de validacao cruzada espacial via GroupKFold (proibido split aleatorio)."""
    blocks = make_spatial_blocks(df, block_deg=block_deg)
    n_unique = blocks.nunique()
    if n_unique < n_splits:
        raise ValueError(
            f"Numero de blocos espaciais ({n_unique}) menor que n_splits ({n_splits})."
        )
    gkf = GroupKFold(n_splits=n_splits)
    return gkf.split(df, groups=blocks)


def assert_no_spatial_leakage(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    min_buffer_km: float = 0.0,
) -> None:
    """Valida que nao ha vazamento espacial entre conjuntos de treino e teste."""
    tr_lat, tr_lon = extract_lat_lon(train_df)
    te_lat, te_lon = extract_lat_lon(test_df)

    # 1. Nenhuma coordenada exata compartilhada
    tr_coords = set(zip(tr_lat.round(6), tr_lon.round(6)))
    te_coords = set(zip(te_lat.round(6), te_lon.round(6)))
    overlap = tr_coords & te_coords
    if overlap:
        raise AssertionError(
            f"Data leakage detectado: {len(overlap)} coordenada(s) compartilhada(s) entre treino e teste."
        )

    # 2. Se o teste esta contido na bbox de Crixas, nenhum ponto de treino pode estar nela
    te_in_crixas = crixas_bbox_mask(test_df).all() if len(test_df) > 0 else False
    if te_in_crixas:
        leaked_crixas = int(crixas_bbox_mask(train_df).sum())
        if leaked_crixas > 0:
            raise AssertionError(
                f"Data leakage detectado: {leaked_crixas} amostra(s) de treino dentro da bounding box de Crixas."
            )

    # 3. Distancia minima opcional entre treino e teste
    if min_buffer_km > 0 and len(train_df) > 0 and len(test_df) > 0:
        dx = (tr_lon.to_numpy()[:, None] - te_lon.to_numpy()[None, :]) * 107.0
        dy = (tr_lat.to_numpy()[:, None] - te_lat.to_numpy()[None, :]) * 111.0
        min_dist = float(np.sqrt(dx**2 + dy**2).min())
        if min_dist < min_buffer_km:
            raise AssertionError(
                f"Data leakage detectado: distancia minima treino-teste={min_dist:.3f} km < {min_buffer_km:.3f} km."
            )
