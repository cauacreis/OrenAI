"""Testes de regressao e integridade espacial (anti-data leakage) do MAPDA em Crixas."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mapda.features import DEFAULT_FEATURE_COLS, build_feature_matrix
from mapda.inference import load_model_bundle, predict_samples
from mapda.spatial_cv import (
    CRIXAS_LAT,
    CRIXAS_LON,
    assert_no_spatial_leakage,
    crixas_bbox_mask,
    make_spatial_blocks,
    split_spatial_cv,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
CRIXAS_CSV = REPO_ROOT / "mvp" / "demo-data" / "orenai-crixas-modelo-predicoes-real.csv"
BELT_CSV = REPO_ROOT / "mvp" / "demo-data" / "orenai-goias-crixas-belt-real.csv"


@pytest.fixture(scope="module")
def crixas_df() -> pd.DataFrame:
    assert CRIXAS_CSV.exists(), f"Dataset de Crixas nao encontrado: {CRIXAS_CSV}"
    return pd.read_csv(CRIXAS_CSV)


@pytest.fixture(scope="module")
def model_bundle() -> dict:
    return load_model_bundle()


def test_feature_matrix_matches_bundle_schema(crixas_df: pd.DataFrame, model_bundle: dict) -> None:
    expected_cols = model_bundle["feature_cols"]
    assert len(expected_cols) == len(DEFAULT_FEATURE_COLS) == 51
    _, X = build_feature_matrix(crixas_df.head(25), feature_cols=expected_cols)
    assert list(X.columns) == expected_cols
    assert not X.isna().any().any()


def test_predict_samples_crixas_real_csv_is_deterministic(
    crixas_df: pd.DataFrame, model_bundle: dict
) -> None:
    sample_df = crixas_df.head(40).copy()
    res_1 = predict_samples(sample_df, bundle=model_bundle)
    res_2 = predict_samples(sample_df, bundle=model_bundle)

    assert len(res_1) == len(sample_df)
    assert not res_1["score_anomalia_mapda"].isna().any()
    assert not res_1["prob_mapda"].isna().any()
    assert res_1["score_anomalia_mapda"].between(0.0, 100.0).all()

    # Determinismo estrito entre execucoes
    pd.testing.assert_series_equal(res_1["prob_mapda"], res_2["prob_mapda"])
    pd.testing.assert_series_equal(res_1["fatores_dominantes"], res_2["fatores_dominantes"])

    # TreeSHAP real com 3 fatores por amostra
    assert res_1["fatores_dominantes"].apply(lambda s: len(str(s).split("/")) == 3).all()
    assert res_1["shap_factors"].apply(lambda items: len(items) == 3 and "shap_value" in items[0]).all()


def test_predict_samples_handles_missing_columns_and_nans(model_bundle: dict) -> None:
    minimal_df = pd.DataFrame(
        [
            {"sample_id": "T-1", "latitude": -14.55, "longitude": -49.95, "cu_mgkg": 42.0, "fe_pct": np.nan},
            {"sample_id": "T-2", "latitude": -14.60, "longitude": -49.98, "cu_mgkg": np.nan, "fe_pct": 3.1},
        ]
    )
    res = predict_samples(minimal_df, bundle=model_bundle)
    assert len(res) == 2
    assert not res["score_anomalia_mapda"].isna().any()
    assert (res["fatores_dominantes"].str.len() > 0).all()


def test_predict_samples_rejects_invalid_input(model_bundle: dict) -> None:
    with pytest.raises(ValueError):
        predict_samples(pd.DataFrame(), bundle=model_bundle)

    no_coords = pd.DataFrame([{"sample_id": "X-1", "cu_mgkg": 10.0}])
    with pytest.raises(ValueError):
        predict_samples(no_coords, bundle=model_bundle)


def test_no_spatial_leakage_crixas_bbox_exclusion(crixas_df: pd.DataFrame) -> None:
    belt_df = pd.read_csv(BELT_CSV)
    # Garantir amostras externas fora da bbox de Crixas + amostras reais dentro de Crixas
    outside_df = belt_df.loc[~crixas_bbox_mask(belt_df), ["sample_id", "latitude", "longitude"]].copy()
    inside_df = crixas_df.loc[crixas_bbox_mask(crixas_df), ["sample_id", "latitude", "longitude"]].copy()

    assert len(outside_df) > 0, "Esperava amostras fora da bounding box de Crixas no dataset da faixa."
    assert len(inside_df) == len(crixas_df), "Todas as amostras de Crixas devem estar na bbox oficial."

    combined = pd.concat([outside_df, inside_df], ignore_index=True)
    mask = crixas_bbox_mask(combined)
    train_df = combined.loc[~mask].copy()
    test_df = combined.loc[mask].copy()

    # Nenhum ponto do treino pode cair dentro da bbox de Crixas
    assert (
        ~(
            (train_df["longitude"] >= CRIXAS_LON[0])
            & (train_df["longitude"] <= CRIXAS_LON[1])
            & (train_df["latitude"] >= CRIXAS_LAT[0])
            & (train_df["latitude"] <= CRIXAS_LAT[1])
        )
    ).all()
    assert_no_spatial_leakage(train_df, test_df)

    # Injetar propositalmente 1 amostra de Crixas no treino deve falhar
    leaked_train = pd.concat([train_df, test_df.iloc[[0]]], ignore_index=True)
    with pytest.raises(AssertionError, match="Data leakage"):
        assert_no_spatial_leakage(leaked_train, test_df)


def test_spatial_block_cv_disjoint_blocks_and_buffer(crixas_df: pd.DataFrame) -> None:
    belt_df = pd.read_csv(BELT_CSV)
    geo_df = pd.concat(
        [
            belt_df[["sample_id", "latitude", "longitude"]],
            crixas_df[["sample_id", "latitude", "longitude"]].head(50),
        ],
        ignore_index=True,
    )

    blocks = make_spatial_blocks(geo_df, block_deg=0.4)
    for tr_idx, va_idx in split_spatial_cv(geo_df, n_splits=3, block_deg=0.4):
        tr_blocks = set(blocks.iloc[tr_idx])
        va_blocks = set(blocks.iloc[va_idx])
        assert tr_blocks.isdisjoint(va_blocks)

    # Teste explicito de violacao de distancia minima (fora da bbox de Crixas)
    pt_a = pd.DataFrame([{"latitude": -13.500, "longitude": -48.500}])
    pt_b = pd.DataFrame([{"latitude": -13.505, "longitude": -48.502}])
    with pytest.raises(AssertionError, match="distancia minima"):
        assert_no_spatial_leakage(pt_a, pt_b, min_buffer_km=5.0)
