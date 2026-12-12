"""Testes de regressao para os 6 bugs criticos de ML/predictor/raster e os 3 enxertos cientificos."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import Point, shape
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

from backend.services.predictor import (
    PRECOMPUTED_SHAP_WARNING,
    _engineer_model_matrix,
    normalize_input_rows,
    run_prediction,
)
from experiments.train_orenai_goias_gold_model import (
    FEATURE_COLS,
    GREENSTONE_LITHOLOGY_KEYWORDS,
    CampaignRankTransformer,
    assign_gold_labels_with_buffer,
    fit_stacking_ensemble,
    is_gold_substance,
    predict_stacking,
    prepare_geochem_base_features,
)
from mapda.features import (
    DEFAULT_FEATURE_COLS,
    _infer_litotype_flags_from_text,
    build_spatial_features,
)
from mapda.feedback_labels import apply_hitl_overrides, build_hitl_training_labels
from mapda.publish_policy import (
    STATUS_APPROVED,
    STATUS_EXPERIMENTAL,
    STATUS_REJECTED,
    evaluate_benchmark_file,
    evaluate_model_publication,
)
from mapda.raster_features import SENTINEL2_FEATURE_COLS, extract_raster_features
from mapda.terrain_h3 import (
    METERS_PER_DEG_LAT,
    TERRAIN_FEATURES,
    aggregate_targets_hex_grid,
    choose_hex_resolution_deg,
    compute_terrain_morphometrics,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
BENCHMARK_JSON = REPO_ROOT / "experiments" / "benchmark_goias_regions.json"


# ---------------------------------------------------------------------------
# BUG 1: BAUXITA / CAULIM / TAURINA / GLAUCONITA nao podem ser rotulados como Ouro
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [
        ("BAUXITA", False),
        ("bauxita aluminosa", False),
        ("CAULIM", False),
        ("TAURINA", False),
        ("GLAUCONITA", False),
        ("LAURITA", False),
        ("TESOURO", False),
        ("", False),
        (None, False),
        (np.nan, False),
        ("AU", True),
        ("au", True),
        ("OURO", True),
        ("ouro aluvionar", True),
        ("OURO (AU)", True),
        ("CU, AU", True),
        ("Au/Ag", True),
        ("MINERIO DE OURO", True),
    ],
)
def test_bug1_is_gold_substance_word_boundary(raw_value: object, expected: bool) -> None:
    assert is_gold_substance(raw_value) is expected


# ---------------------------------------------------------------------------
# BUG 2: CampaignRankTransformer sem vazamento treino -> teste
# ---------------------------------------------------------------------------


def test_bug2_campaign_rank_transformer_has_zero_train_test_leakage() -> None:
    train_df = pd.DataFrame(
        {
            "FONTE": ["CAMP_A", "CAMP_A", "CAMP_A", "CAMP_A", "CAMP_B", "CAMP_B"],
            "classe_litologica": ["Meta", "Meta", "Meta", "Meta", "Ignea", "Ignea"],
            "CU": [10.0, 20.0, 30.0, 40.0, 100.0, 200.0],
            "ZN": [5.0, 15.0, 25.0, np.nan, 50.0, 150.0],
        }
    )
    train_df["fonte_lito"] = train_df["FONTE"] + "|" + train_df["classe_litologica"]

    ranker = CampaignRankTransformer(
        group_col="FONTE",
        value_cols=["CU", "ZN"],
        secondary_group_col="fonte_lito",
        secondary_value_cols=["CU"],
    ).fit(train_df)

    tr_before = ranker.transform(train_df)

    # Adiciona outliers extremos no conjunto de teste (campanha vista e campanha inedita)
    extreme_test = pd.DataFrame(
        {
            "FONTE": ["CAMP_A", "CAMP_A", "CAMP_UNSEEN", "CAMP_UNSEEN"],
            "classe_litologica": ["Meta", "Meta", "Sed", "Sed"],
            "CU": [1e9, -1e9, 25.0, np.nan],
            "ZN": [1e9, 0.0, 30.0, np.nan],
        }
    )
    extreme_test["fonte_lito"] = extreme_test["FONTE"] + "|" + extreme_test["classe_litologica"]

    combined_eval = pd.concat([train_df, extreme_test], ignore_index=True)
    combined_transformed = ranker.transform(combined_eval)
    tr_after = ranker.transform(train_df)

    # Ranks do treino NAO mudam um unico bit mesmo com outliers extremos no teste
    pd.testing.assert_series_equal(tr_before["CU_pct_fonte"], tr_after["CU_pct_fonte"])
    pd.testing.assert_series_equal(tr_before["ZN_pct_fonte"], tr_after["ZN_pct_fonte"])
    pd.testing.assert_series_equal(
        tr_before["CU_pct_fonte"].reset_index(drop=True),
        combined_transformed.loc[: len(train_df) - 1, "CU_pct_fonte"].reset_index(drop=True),
    )

    # Valores extremos ficam limitados em [0, 1], grupo inedito usa ECDF global e NaN permanece NaN
    te_out = ranker.transform(extreme_test)
    assert te_out.loc[0, "CU_pct_fonte"] == pytest.approx(1.0)
    assert te_out.loc[1, "CU_pct_fonte"] == pytest.approx(0.0)
    assert 0.0 <= te_out.loc[2, "CU_pct_fonte"] <= 1.0
    assert np.isnan(te_out.loc[3, "CU_pct_fonte"])
    assert np.isnan(tr_before.loc[3, "ZN_pct_fonte"])


# ---------------------------------------------------------------------------
# BUG 3 & BUG 5: Preservar NaN (sem fillna(0.0)) + zona de exclusao 5-20 km
# ---------------------------------------------------------------------------


def test_bug3_missing_geochem_stays_nan_and_stacking_handles_nans() -> None:
    raw = pd.DataFrame(
        {
            "FONTE": ["C1"] * 4,
            "classe_litologica": ["Metamorfica"] * 4,
            "CU": [45.0, np.nan, "N/D", 12.0],
            "ZN": [60.0, 30.0, np.nan, np.nan],
            "PB": [15.0, np.nan, np.nan, 8.0],
            "AG": [0.2, np.nan, np.nan, np.nan],
            "NI": [np.nan, 40.0, np.nan, 25.0],
            "CO": [np.nan, 15.0, np.nan, 10.0],
            "CR": [np.nan, 80.0, np.nan, 50.0],
            "FE": [4.5, np.nan, np.nan, 2.1],
            "MN": [1200.0, np.nan, np.nan, 400.0],
        }
    )
    prepped = prepare_geochem_base_features(raw)

    # Valores ausentes permanecem NaN (nunca zerados para 0.0)
    assert np.isnan(prepped.loc[1, "CU"])
    assert np.isnan(prepped.loc[2, "CU"])
    assert np.isnan(prepped.loc[2, "ZN"])
    assert np.isnan(prepped.loc[2, "cu_zn_ratio"])
    assert np.isnan(prepped.loc[2, "chalcophile_idx"])
    assert np.isnan(prepped.loc[0, "mafic_idx"])
    assert np.isnan(prepped.loc[0, "AU"])

    # Ensemble deve treinar e predizer com NaNs (XGB/HGB nativo + Pipeline SimpleImputer no RF)
    assert FEATURE_COLS == DEFAULT_FEATURE_COLS
    rng = np.random.default_rng(42)
    n_rows = 80
    X_syn = pd.DataFrame(rng.normal(size=(n_rows, len(FEATURE_COLS))), columns=FEATURE_COLS)
    X_syn.iloc[::4, 0] = np.nan
    X_syn.iloc[::5, 3] = np.nan
    y_syn = np.array([1] * 35 + [0] * 45)

    models = fit_stacking_ensemble(X_syn, y_syn)
    assert isinstance(models[2], Pipeline)
    assert isinstance(models[2].named_steps["imputer"], SimpleImputer)
    assert models[2].named_steps["imputer"].strategy == "median"

    probs = predict_stacking(models, X_syn.iloc[:10])
    assert probs.shape == (10,)
    assert np.all(np.isfinite(probs))
    assert np.all((probs >= 0.0) & (probs <= 1.0))


def test_bug5_assign_gold_labels_with_buffer_zones() -> None:
    dists = np.array([0.0, 2.4, 5.0, 5.01, 12.0, 19.99, 20.0, 35.0, np.nan])
    labels = assign_gold_labels_with_buffer(dists, pos_radius_km=5.0, neg_min_radius_km=20.0)
    assert labels.tolist() == [1, 1, 1, -1, -1, -1, 0, 0, -1]

    with pytest.raises(ValueError):
        assign_gold_labels_with_buffer(dists, pos_radius_km=0.0, neg_min_radius_km=20.0)
    with pytest.raises(ValueError):
        assign_gold_labels_with_buffer(dists, pos_radius_km=10.0, neg_min_radius_km=5.0)


# ---------------------------------------------------------------------------
# BUG 4: Remocao de atalhos geograficos hardcoded em treino, mapda e predictor
# ---------------------------------------------------------------------------


def test_bug4_no_hardcoded_geographic_place_shortcuts(tmp_path: Path) -> None:
    forbidden_places = ("crixás", "crixas", "pilar", "rio vermelho", "cotovelo")
    for kw in GREENSTONE_LITHOLOGY_KEYWORDS:
        assert not any(place in kw.lower() for place in forbidden_places)

    # 1. mapda.features._infer_litotype_flags_from_text
    unknown_flags = _infer_litotype_flags_from_text("Localidade Desconhecida")
    for place in ("Crixás", "Crixas", "Rio Vermelho", "Pilar", "Serra do Cotovelo"):
        assert _infer_litotype_flags_from_text(place) == unknown_flags

    # Termos geologicos reais continuam funcionando normalmente
    geo_flags = _infer_litotype_flags_from_text("Sequencia Greenstone Arqueano com xisto e BIF")
    assert geo_flags["is_arqueano"] == 1
    assert geo_flags["has_metavulc_greenstone"] == 1
    assert geo_flags["has_xisto"] == 1
    assert geo_flags["has_bif_ferro"] == 1

    # 2. mapda.features.build_spatial_features sem mapas de referencia
    df_places = pd.DataFrame(
        [
            {"sample_id": "A", "latitude": -14.55, "longitude": -49.95, "unidade_litologica": "Crixás"},
            {"sample_id": "B", "latitude": -14.55, "longitude": -49.95, "unidade_litologica": "Localidade Desconhecida"},
        ]
    )
    sp_out = build_spatial_features(df_places, shapefiles_dir=None, reference_maps_dir=tmp_path / "missing")
    for flag_col in ("is_arqueano", "has_metavulc_greenstone", "has_xisto", "has_bif_ferro"):
        assert sp_out.loc[0, flag_col] == sp_out.loc[1, flag_col] == 0

    # 3. backend.services.predictor._engineer_model_matrix
    rows = normalize_input_rows(
        [
            {"sample_id": "P1", "latitude": -14.55, "longitude": -49.95, "unidade_litologica": "Crixás"},
            {"sample_id": "P2", "latitude": -14.55, "longitude": -49.95, "unidade_litologica": "Rio Vermelho"},
            {"sample_id": "P3", "latitude": -14.55, "longitude": -49.95, "unidade_litologica": "Pilar"},
            {"sample_id": "P4", "latitude": -14.55, "longitude": -49.95, "unidade_litologica": "Serra do Cotovelo"},
            {"sample_id": "P5", "latitude": -14.55, "longitude": -49.95, "unidade_litologica": "Localidade Desconhecida"},
        ]
    )
    mat = _engineer_model_matrix(rows, DEFAULT_FEATURE_COLS)
    geo_cols = [
        "dist_greenstone_km",
        "is_arqueano",
        "is_paleoproterozoico",
        "has_xisto",
        "has_metavulc_greenstone",
        "has_bif_ferro",
    ]
    baseline = mat.loc[4, geo_cols]
    for idx in range(4):
        pd.testing.assert_series_equal(mat.loc[idx, geo_cols], baseline, check_names=False)


# ---------------------------------------------------------------------------
# BUG 6: Aviso explicito em mapda_precomputed e STAC honesto em raster_features
# ---------------------------------------------------------------------------


def test_bug6_precomputed_csv_adds_explicit_shap_warning_without_fake_weights() -> None:
    res = run_prediction(
        [
            {
                "sample_id": "PRE-01",
                "unidade_litologica": "Xisto Arqueano",
                "latitude": -14.59,
                "longitude": -49.96,
                "score_anomalia_mapda": 88.5,
                "fatores_dominantes": "Greenstone/Arqueano/CU",
            },
            {
                "sample_id": "PRE-02",
                "unidade_litologica": "Metavulcanica",
                "latitude": -14.61,
                "longitude": -49.95,
                "score_anomalia_mapda": 62.0,
                "fatores_dominantes": "Falha/ZN",
            },
        ]
    )
    assert res["engine"] == "mapda_precomputed"
    assert len(res["targets"]) == 2
    for target in res["targets"]:
        assert PRECOMPUTED_SHAP_WARNING in target["data_warnings"]
        assert all(item["contribution"] == 0.0 for item in target["shap_breakdown"])


def test_bug6_raster_features_stac_remote_metadata_and_honest_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    df_pts = pd.DataFrame(
        [
            {"sample_id": "STAC-1", "latitude": -14.55, "longitude": -49.96},
            {"sample_id": "STAC-2", "latitude": -14.58, "longitude": -49.92},
        ]
    )

    # 1. Consulta STAC bem-sucedida via httpx.post mockado
    captured: dict[str, Any] = {}

    class _FakeResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {
                "type": "FeatureCollection",
                "features": [
                    {
                        "id": "S2B_MSIL2A_20250810_T22LGH",
                        "properties": {"datetime": "2025-08-10T13:42:11Z", "eo:cloud_cover": 4.2},
                    }
                ],
            }

    def _fake_post(url: str, *, json: dict[str, Any], timeout: float, follow_redirects: bool) -> _FakeResp:
        captured["url"] = url
        captured["json"] = json
        captured["timeout"] = timeout
        return _FakeResp()

    monkeypatch.setattr(httpx, "post", _fake_post)
    out_ok = extract_raster_features(
        df_pts,
        stac_url="https://stac.example.test/v1",
        allow_remote_stac=True,
        stac_timeout=2.5,
    )
    assert captured["url"] == "https://stac.example.test/v1/search"
    assert captured["json"]["collections"] == ["sentinel-2-l2a"]
    assert len(captured["json"]["bbox"]) == 4
    assert (out_ok["raster_source"] == "stac_remote_metadata").all()
    assert (out_ok["stac_item_id"] == "S2B_MSIL2A_20250810_T22LGH").all()
    assert out_ok["raster_warning"].str.contains("S2B_MSIL2A_20250810_T22LGH").all()
    assert not out_ok[SENTINEL2_FEATURE_COLS].isna().any().any()

    # 2. Consulta STAC falhando (rede indisponivel) -> fallback offline com diagnostico explicito
    def _failing_post(*args: Any, **kwargs: Any) -> Any:
        raise httpx.ConnectError("offline test network")

    monkeypatch.setattr(httpx, "post", _failing_post)
    out_fail = extract_raster_features(
        df_pts,
        stac_url="https://stac.example.test/v1",
        allow_remote_stac=True,
        stac_timeout=1.0,
    )
    assert (out_fail["raster_source"] == "offline_fallback").all()
    assert out_fail["raster_warning"].str.contains("ConnectError").all()
    assert not out_fail[SENTINEL2_FEATURE_COLS].isna().any().any()


# ---------------------------------------------------------------------------
# GRAFT A: mapda/publish_policy.py
# ---------------------------------------------------------------------------


def test_graft_publish_policy_rejects_broken_goias_benchmark_and_approves_strong_spatial(
    tmp_path: Path,
) -> None:
    # 1. Benchmark real de Goias (mean_roc_auc = 0.3331) deve ser REJECTED
    decision_real = evaluate_benchmark_file(BENCHMARK_JSON)
    assert decision_real.status == STATUS_REJECTED
    assert decision_real.approved is False
    assert decision_real.metrics["roc_auc"] == pytest.approx(0.3331, abs=1e-4)
    joined_reasons = " ".join(decision_real.reasons).lower()
    assert "roc-auc" in joined_reasons
    assert "pr-auc" in joined_reasons
    assert "lift@top20" in joined_reasons
    assert "q4" in joined_reasons

    # 2. Benchmark espacial forte deve retornar APPROVED
    strong_bench = {
        "protocol": "leave-one-region-out spatial block cv",
        "total_samples": 1200,
        "mean_roc_auc": 0.78,
        "mean_pr_auc": 0.56,
        "mean_lift_top20": 2.15,
        "mean_q4_fraction": 0.61,
        "regions": [
            {"region": "Crixas", "n_samples": 600, "n_positives": 120, "base_rate": 0.20, "roc_auc": 0.80, "lift_top20": 2.3},
            {"region": "Ipora", "n_samples": 600, "n_positives": 120, "base_rate": 0.20, "roc_auc": 0.76, "lift_top20": 2.0},
        ],
    }
    strong_path = tmp_path / "strong_benchmark.json"
    strong_path.write_text(json.dumps(strong_bench), encoding="utf-8")
    decision_strong = evaluate_benchmark_file(strong_path)
    assert decision_strong.status == STATUS_APPROVED
    assert decision_strong.approved is True
    assert decision_strong.reasons == ()
    assert decision_strong.banner == ""

    # 3. Modelo intermediario -> EXPERIMENTAL com banner explicito
    decision_exp = evaluate_model_publication(
        roc_auc=0.61,
        pr_auc=0.31,
        base_rate=0.20,
        lift_top20=1.15,
        q4_fraction=0.30,
        n_positives=45,
        protocol="spatial_block_cv",
    )
    assert decision_exp.status == STATUS_EXPERIMENTAL
    assert decision_exp.approved is False
    assert "EXPERIMENTAL" in decision_exp.banner

    # 4. Fail-closed: split aleatorio ou positivos insuficientes -> REJECTED mesmo com AUC alto
    decision_random = evaluate_model_publication(
        roc_auc=0.95,
        pr_auc=0.88,
        base_rate=0.20,
        lift_top20=3.5,
        q4_fraction=0.90,
        n_positives=100,
        protocol="random_split",
    )
    assert decision_random.status == STATUS_REJECTED
    assert any("espacial" in r.lower() for r in decision_random.reasons)

    decision_low_pos = evaluate_model_publication(
        roc_auc=0.85,
        pr_auc=0.60,
        base_rate=0.20,
        lift_top20=2.0,
        q4_fraction=0.50,
        n_positives=5,
        protocol="spatial_block_cv",
    )
    assert decision_low_pos.status == STATUS_REJECTED


# ---------------------------------------------------------------------------
# GRAFT B: mapda/terrain_h3.py
# ---------------------------------------------------------------------------


def test_graft_terrain_morphometrics_hill_valley_and_cos_lat_slope(tmp_path: Path) -> None:
    # Grade 5x5 centrada em Crixas (-14.55, -49.95)
    lat_axis = np.linspace(-14.57, -14.53, 5)
    lon_axis = np.linspace(-49.97, -49.93, 5)
    lon_g, lat_g = np.meshgrid(lon_axis, lat_axis)
    lats_1d = lat_g.ravel()
    lons_1d = lon_g.ravel()

    # 1. Plano inclinado estritamente Leste-Oeste com declive 0.05 m/m (testa correcao cos(lat))
    cos_ref = math.cos(math.radians(-14.55))
    x_m = (lons_1d - (-49.95)) * METERS_PER_DEG_LAT * cos_ref
    elev_plane = 400.0 + 0.05 * x_m
    df_plane = compute_terrain_morphometrics(lats_1d, lons_1d, elev_plane)
    assert list(df_plane.columns) == TERRAIN_FEATURES
    assert np.all(np.isfinite(df_plane.to_numpy()))
    center_idx = 12  # celula central (2, 2)
    assert df_plane.loc[center_idx, "slope"] == pytest.approx(0.05, rel=1e-2)
    assert df_plane.loc[center_idx, "tpi"] == pytest.approx(0.0, abs=1e-6)

    # 2. Morro sintetico (cume no centro -> TPI > 0, roughness > 0)
    r2 = (lat_g - (-14.55)) ** 2 + (lon_g - (-49.95)) ** 2
    elev_hill = 500.0 + 200.0 * np.exp(-r2 / (0.012**2))
    df_hill = compute_terrain_morphometrics(lats_1d, lons_1d, elev_hill.ravel())
    assert np.all(np.isfinite(df_hill.to_numpy()))
    assert df_hill.loc[center_idx, "elevation"] == pytest.approx(700.0, abs=1e-3)
    assert df_hill.loc[center_idx, "tpi"] > 20.0
    assert df_hill.loc[center_idx, "roughness"] > 10.0

    # 3. Vale sintetico (depressao no centro -> TPI < 0, roughness > 0)
    elev_valley = 700.0 - 200.0 * np.exp(-r2 / (0.012**2))
    df_valley = compute_terrain_morphometrics(lats_1d, lons_1d, elev_valley.ravel())
    assert np.all(np.isfinite(df_valley.to_numpy()))
    assert df_valley.loc[center_idx, "tpi"] < -20.0
    assert df_valley.loc[center_idx, "roughness"] > 10.0

    # 4. Grade 2D direta + malha grande (>64 pts exercitando KDTree)
    df_2d = compute_terrain_morphometrics(lat_axis, lon_axis, elev_hill)
    assert list(df_2d.columns) == TERRAIN_FEATURES
    assert np.all(np.isfinite(df_2d.to_numpy()))
    assert df_2d.loc[center_idx, "tpi"] > 20.0

    big_lat = np.linspace(-14.60, -14.50, 10)
    big_lon = np.linspace(-50.00, -49.90, 10)
    blon_g, blat_g = np.meshgrid(big_lon, big_lat)
    belev = 500.0 + 100.0 * np.exp(-((blat_g + 14.55) ** 2 + (blon_g + 49.95) ** 2) / (0.02**2))
    df_big = compute_terrain_morphometrics(blat_g.ravel(), blon_g.ravel(), belev.ravel())
    assert len(df_big) == 100
    assert np.all(np.isfinite(df_big.to_numpy()))

    # 5. Degradacao limpa do hook rasterio sem quebrar quando arquivo nao existe
    df_missing = compute_terrain_morphometrics(
        lats_1d[:3],
        lons_1d[:3],
        elevations=None,
        raster_path=tmp_path / "inexistente.tif",
    )
    assert list(df_missing.columns) == TERRAIN_FEATURES
    assert len(df_missing) == 3
    assert df_missing.attrs.get("source") == "raster_not_found"


def test_graft_hex_grid_resolution_and_valid_rfc7946_geojson() -> None:
    res_small = choose_hex_resolution_deg(0.15)
    res_med = choose_hex_resolution_deg(0.55)
    res_large = choose_hex_resolution_deg(4.5)
    assert 0.0 < res_small < res_med < res_large

    # Alvos reais simulados em Crixas (-14.55, -49.95) e Ipora (-16.44, -51.12)
    targets = [
        {"sample_id": "CX-1", "latitude": -14.550, "longitude": -49.950, "score": 91.0, "quartile": "Q4", "uncertainty": 0.18},
        {"sample_id": "CX-2", "latitude": -14.552, "longitude": -49.951, "score": 83.0, "quartile": "Q4", "uncertainty": 0.24},
        {"sample_id": "CX-3", "latitude": -14.590, "longitude": -49.980, "score": 64.0, "quartile": "Q3", "uncertainty": 0.42},
        {"sample_id": "IP-1", "latitude": -16.440, "longitude": -51.120, "score": 78.0, "quartile": "Q4", "uncertainty": 0.31},
        {"sample_id": "IP-2", "latitude": -16.442, "longitude": -51.122, "score": 40.0, "quartile": "Q2", "uncertainty": 0.55},
    ]
    fc = aggregate_targets_hex_grid(targets, resolution_km=3.0)
    assert fc["type"] == "FeatureCollection"
    assert fc["metadata"]["crs"] == "EPSG:4326"
    assert fc["metadata"]["target_count"] == len(targets)
    assert len(fc["features"]) >= 3
    assert sum(f["properties"]["count"] for f in fc["features"]) == len(targets)

    # Verifica validade geometrica RFC 7946 (poligono fechado com 7 vertices, valido no Shapely)
    polygons = []
    for feat in fc["features"]:
        assert feat["type"] == "Feature"
        assert feat["geometry"]["type"] == "Polygon"
        ring = feat["geometry"]["coordinates"][0]
        assert len(ring) == 7
        assert ring[0] == ring[-1]
        poly = shape(feat["geometry"])
        assert poly.is_valid
        assert poly.area > 0.0
        polygons.append(poly)

        props = feat["properties"]
        assert props["max_score"] >= props["mean_score"]
        assert props["dominant_quartile"] in {"Q1", "Q2", "Q3", "Q4"}
        assert props["mean_uncertainty"] is not None

    # Cada alvo deve estar coberto por pelo menos um hexagono gerado
    for t in targets:
        pt = Point(t["longitude"], t["latitude"])
        assert any(poly.buffer(1e-5).contains(pt) for poly in polygons)

    # Aceita DataFrame e entrada vazia com resolucao automatica
    fc_df = aggregate_targets_hex_grid(pd.DataFrame(targets))
    assert fc_df["metadata"]["target_count"] == len(targets)
    assert fc_df["metadata"]["resolution_km"] > 0.0
    fc_empty = aggregate_targets_hex_grid([])
    assert fc_empty["features"] == []
    assert fc_empty["metadata"]["cell_count"] == 0


# ---------------------------------------------------------------------------
# GRAFT C: mapda/feedback_labels.py
# ---------------------------------------------------------------------------


def test_graft_feedback_labels_dedup_recency_rn003_and_proxy_overrides() -> None:
    feedback = [
        # Decisao inicial depois revertida pelo geologo (mais recente vence)
        {
            "sample_id": "AM-01",
            "status": "confirmado",
            "commodity": "ouro",
            "geologist_id": "geo_1",
            "created_at": "2026-03-01T10:00:00Z",
        },
        {
            "sample_id": "AM-01",
            "status": "rejeitado",
            "commodity": "ouro",
            "geologist_id": "geo_2",
            "created_at": "2026-03-02T14:30:00Z",
        },
        # Confirmado em zona de buffer (-1 no proxy)
        {
            "sample_id": "AM-02",
            "status": "confirmado",
            "commodity": "ouro",
            "geologist_id": "geo_1",
            "created_at": "2026-03-02T09:00:00Z",
        },
        # Pendente deve ser ignorado
        {
            "sample_id": "AM-03",
            "status": "pendente",
            "commodity": "ouro",
            "geologist_id": "geo_1",
            "created_at": "2026-03-02T11:00:00Z",
        },
    ]
    proxy = pd.Series({"AM-01": 1, "AM-02": -1, "AM-03": 0, "AM-04": 0})

    res = build_hitl_training_labels(
        feedback,
        expected_commodity="ouro",
        feedback_weight=2.5,
        proxy_labels=proxy,
    )
    assert res.commodity == "ouro"
    assert len(res.labels_df) == 2
    by_sid = res.labels_df.set_index("sample_id")
    assert by_sid.loc["AM-01", "label"] == 0  # decisao mais recente venceu
    assert by_sid.loc["AM-01", "sample_weight"] == pytest.approx(2.5)
    assert by_sid.loc["AM-01", "revision_count"] == 2
    assert by_sid.loc["AM-02", "label"] == 1
    assert "AM-03" not in by_sid.index  # pendente ignorado

    assert res.stats["n_ignored_pending"] == 1
    assert res.stats["n_deduplicated"] == 1
    assert res.stats["n_decision_flips"] == 1
    assert res.stats["n_proxy_conflicts"] == 1  # AM-01: proxy=1, humano=0
    assert res.stats["n_promoted_from_buffer"] == 1  # AM-02: proxy=-1 -> humano=1

    # Reconciliacao com proxy via apply_hitl_overrides
    merged, ov_stats = apply_hitl_overrides(proxy, res, feedback_weight=2.5, proxy_weight=1.0)
    assert merged.loc["AM-01", "label"] == 0.0
    assert merged.loc["AM-01", "sample_weight"] == pytest.approx(2.5)
    assert merged.loc["AM-01", "label_source"] == "hitl"
    assert merged.loc["AM-02", "label"] == 1.0
    assert merged.loc["AM-02", "label_source"] == "hitl"
    assert merged.loc["AM-04", "label_source"] == "proxy"
    assert merged.loc["AM-04", "sample_weight"] == pytest.approx(1.0)
    assert ov_stats["n_proxy_conflicts"] == 1
    assert ov_stats["n_promoted_from_buffer"] == 1

    # RN-003: misturar commodity diferente deve levantar ValueError explicito
    mixed = feedback + [{"sample_id": "CU-9", "status": "confirmado", "commodity": "cobre"}]
    with pytest.raises(ValueError, match="RN-003"):
        build_hitl_training_labels(mixed, expected_commodity="ouro")
