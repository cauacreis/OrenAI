"""Testes de integracao para features espaciais SGB portateis e Sentinel-2 no predict_samples."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from mapda.features import build_feature_matrix, build_spatial_features
from mapda.inference import load_model_bundle, predict_samples
from mapda.raster_features import SENTINEL2_FEATURE_COLS

REPO_ROOT = Path(__file__).resolve().parents[2]
IPORA_CSV = REPO_ROOT / "data" / "goias_sgb" / "raw" / "sgb_goias_folha_ipora_oeste_solo_au.csv"
PONTALINA_CSV = REPO_ROOT / "data" / "goias_sgb" / "raw" / "sgb_goias_bambui_pontalina_bateia_au.csv"


@pytest.fixture(scope="module")
def model_bundle() -> dict:
    return load_model_bundle()


def test_build_spatial_features_uses_sgb_reference_maps_without_shapefiles() -> None:
    assert IPORA_CSV.exists(), f"Dataset de Ipora nao encontrado: {IPORA_CSV}"
    df_ipora = pd.read_csv(IPORA_CSV).head(20)

    out = build_spatial_features(df_ipora, shapefiles_dir=None)

    assert "spatial_source" in out.columns
    assert (out["spatial_source"] == "sgb_reference_maps").all()
    assert not out["dist_fault_km"].isna().any()
    assert not out["dist_shear_km"].isna().any()
    assert not out["dist_greenstone_km"].isna().any()
    assert (out["dist_fault_km"] != 5.0).any(), "Esperava distancias reais calculadas via SGB JSON."
    assert (out["unidade_litologica"] != "N/D").any(), "Esperava litologia real resolvida via SGB JSON."


def test_build_feature_matrix_fallback_when_reference_maps_missing(tmp_path: Path) -> None:
    df_pontalina = pd.read_csv(PONTALINA_CSV).head(10)
    df_feat, X = build_feature_matrix(
        df_pontalina,
        shapefiles_dir=None,
        reference_maps_dir=tmp_path / "nao_existe",
    )
    assert len(df_feat) == 10
    assert X.shape == (10, 51)
    assert not X.isna().any().any()


def test_predict_samples_sentinel2_flag_and_local_cache(model_bundle: dict, tmp_path: Path) -> None:
    df_ipora = pd.read_csv(IPORA_CSV).head(12)

    # Padrao: enrich_sentinel2=False mantem contrato original
    res_plain = predict_samples(df_ipora, bundle=model_bundle, enrich_sentinel2=False)
    for col in SENTINEL2_FEATURE_COLS:
        assert col not in res_plain.columns

    # Primeira chamada com cache_dir cria arquivo de cache local
    res_s2_first = predict_samples(
        df_ipora,
        bundle=model_bundle,
        enrich_sentinel2=True,
        allow_remote_stac=False,
        sentinel2_cache_dir=tmp_path,
    )
    for col in SENTINEL2_FEATURE_COLS:
        assert col in res_s2_first.columns
        assert not res_s2_first[col].isna().any()
    assert (res_s2_first["raster_source"] == "offline_fallback").all()
    assert list(tmp_path.glob("s2_*.csv")), "Esperava arquivo de cache CSV criado."

    # Segunda chamada deve reutilizar cache local
    res_s2_cached = predict_samples(
        df_ipora,
        bundle=model_bundle,
        enrich_sentinel2=True,
        allow_remote_stac=False,
        sentinel2_cache_dir=tmp_path,
    )
    assert (res_s2_cached["raster_source"] == "local_cache").all()
    pd.testing.assert_series_equal(res_s2_first["prob_mapda"], res_s2_cached["prob_mapda"])


def test_predict_samples_sentinel2_with_local_bands(model_bundle: dict) -> None:
    df_bands = pd.DataFrame(
        [
            {
                "sample_id": "S2-1",
                "latitude": -16.44,
                "longitude": -51.12,
                "cu_mgkg": 55.0,
                "B2": 0.04,
                "B4": 0.12,
                "B8": 0.25,
                "B11": 0.22,
                "B12": 0.11,
            }
        ]
    )
    res = predict_samples(df_bands, bundle=model_bundle, enrich_sentinel2=True)
    assert res.loc[0, "raster_source"] == "local_bands"
    assert res.loc[0, "s2_iron_oxide_b4_b2"] == pytest.approx(3.0, rel=1e-3)
    assert res.loc[0, "s2_clay_hydroxyl_b11_b12"] == pytest.approx(2.0, rel=1e-3)
