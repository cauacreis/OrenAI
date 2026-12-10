"""Pacote MAPDA (Mineral Anomaly Pattern Detection Algorithm) da OrenAI."""

from mapda.active_learning import ActiveLearningResult, parse_hitl_feedback, recalibrate_ensemble_weights
from mapda.calibration import compute_ensemble_uncertainty, compute_reliability_curve
from mapda.features import (
    DEFAULT_FEATURE_COLS,
    build_feature_matrix,
    build_spatial_features,
    engineer_geochem_features,
)
from mapda.inference import load_model_bundle, predict_samples, predict_stacking
from mapda.metrics import (
    compute_quartile_validation_metrics,
    compute_score_percentiles,
    evaluate_crixas_market_table,
    format_pitch_validation_table,
)
from mapda.parsers import (
    parse_geochem_value,
    parse_geopackage_samples,
    parse_geojson_samples,
    parse_nda_csv,
    utm_to_wgs84,
    wgs84_to_utm,
)
from mapda.raster_features import SENTINEL2_FEATURE_COLS, compute_sentinel2_indices, extract_raster_features
from mapda.spatial_cv import (
    CRIXAS_LAT,
    CRIXAS_LON,
    assert_no_spatial_leakage,
    crixas_bbox_mask,
    make_spatial_blocks,
    split_spatial_cv,
)

__all__ = [
    "ActiveLearningResult",
    "CRIXAS_LAT",
    "CRIXAS_LON",
    "DEFAULT_FEATURE_COLS",
    "SENTINEL2_FEATURE_COLS",
    "assert_no_spatial_leakage",
    "build_feature_matrix",
    "build_spatial_features",
    "compute_ensemble_uncertainty",
    "compute_quartile_validation_metrics",
    "compute_reliability_curve",
    "compute_score_percentiles",
    "compute_sentinel2_indices",
    "crixas_bbox_mask",
    "engineer_geochem_features",
    "evaluate_crixas_market_table",
    "extract_raster_features",
    "format_pitch_validation_table",
    "load_model_bundle",
    "make_spatial_blocks",
    "parse_geochem_value",
    "parse_geopackage_samples",
    "parse_geojson_samples",
    "parse_hitl_feedback",
    "parse_nda_csv",
    "predict_samples",
    "predict_stacking",
    "recalibrate_ensemble_weights",
    "split_spatial_cv",
    "utm_to_wgs84",
    "wgs84_to_utm",
]
