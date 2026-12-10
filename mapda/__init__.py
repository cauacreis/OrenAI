"""Pacote MAPDA (Mineral Anomaly Pattern Detection Algorithm) da OrenAI."""

from mapda.features import (
    DEFAULT_FEATURE_COLS,
    build_feature_matrix,
    build_spatial_features,
    engineer_geochem_features,
)
from mapda.inference import load_model_bundle, predict_samples, predict_stacking
from mapda.spatial_cv import (
    CRIXAS_LAT,
    CRIXAS_LON,
    assert_no_spatial_leakage,
    crixas_bbox_mask,
    make_spatial_blocks,
    split_spatial_cv,
)

__all__ = [
    "CRIXAS_LAT",
    "CRIXAS_LON",
    "DEFAULT_FEATURE_COLS",
    "assert_no_spatial_leakage",
    "build_feature_matrix",
    "build_spatial_features",
    "crixas_bbox_mask",
    "engineer_geochem_features",
    "load_model_bundle",
    "make_spatial_blocks",
    "predict_samples",
    "predict_stacking",
    "split_spatial_cv",
]
