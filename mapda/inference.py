"""Inferencia deterministica do ensemble MAPDA + explicabilidade TreeSHAP."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Tuple

import joblib
import numpy as np
import pandas as pd

from mapda.features import DEFAULT_FEATURE_COLS, build_feature_matrix
from mapda.spatial_cv import extract_lat_lon
from xai.shap_explainer import explain_top_factors

DEFAULT_MODEL_PATH = (
    Path(__file__).resolve().parent.parent
    / "experiments"
    / "models"
    / "orenai_mapda_goias_gold.joblib"
)

DEFAULT_ENSEMBLE_WEIGHTS = (0.45, 0.35, 0.20)


def load_model_bundle(model_path: Optional[str | Path] = None) -> dict[str, Any]:
    """Carrega o bundle `.joblib` oficial do modelo MAPDA."""
    path = Path(model_path) if model_path is not None else DEFAULT_MODEL_PATH
    if not path.exists():
        raise FileNotFoundError(f"Modelo MAPDA nao encontrado em: {path}")
    return joblib.load(path)


def predict_stacking(
    models: Tuple[Any, Any, Any],
    X: pd.DataFrame,
    weights: Tuple[float, float, float] = DEFAULT_ENSEMBLE_WEIGHTS,
) -> np.ndarray:
    """Combina probabilidades de XGBoost, HistGradientBoosting e RandomForest."""
    m_xgb, m_hgb, m_rf = models
    p1 = m_xgb.predict_proba(X)[:, 1]
    p2 = m_hgb.predict_proba(X)[:, 1]
    p3 = m_rf.predict_proba(X)[:, 1]
    return weights[0] * p1 + weights[1] * p2 + weights[2] * p3


def predict_samples(
    df: pd.DataFrame,
    bundle: Optional[dict[str, Any]] = None,
    model_path: Optional[str | Path] = None,
    shapefiles_dir: Optional[str] = None,
    top_k_shap: int = 3,
) -> pd.DataFrame:
    """Executa predicao deterministica MAPDA + TreeSHAP sobre DataFrame de amostras.

    Args:
        df: DataFrame contendo coordenadas (`latitude`/`longitude` ou `lat`/`lon`) e
            colunas geoquimicas/litologicas opcionais.
        bundle: Dicionario ja carregado do `.joblib` (opcional).
        model_path: Caminho alternativo para `.joblib` (opcional).
        shapefiles_dir: Diretorio de shapefiles SGB/CPRM para features espaciais completas.
        top_k_shap: Quantidade de fatores TreeSHAP retornados por amostra.

    Returns:
        DataFrame ordenado por `score_anomalia_mapda` decrescente (preservando indice
        original em `sample_index`), com `prob_mapda`, `score_anomalia_mapda`,
        `fatores_dominantes` e `shap_factors`.
    """
    if not isinstance(df, pd.DataFrame) or df.empty:
        raise ValueError("DataFrame de entrada esta vazio.")

    extract_lat_lon(df)

    loaded = bundle if bundle is not None else load_model_bundle(model_path=model_path)
    feature_cols = list(loaded.get("feature_cols", DEFAULT_FEATURE_COLS))
    models = loaded["models"]

    df_feat, X = build_feature_matrix(
        df,
        feature_cols=feature_cols,
        shapefiles_dir=shapefiles_dir,
    )
    probs = predict_stacking(models, X)
    structured_shap, formatted_shap = explain_top_factors(
        models[0],
        X,
        feature_cols=feature_cols,
        top_k=top_k_shap,
    )

    result = df.copy()
    result["prob_mapda"] = np.round(probs.astype(float), 6)
    result["score_anomalia_mapda"] = np.round(probs.astype(float) * 100.0, 1)
    result["fatores_dominantes"] = formatted_shap
    result["shap_factors"] = structured_shap
    result["unidade_litologica"] = df_feat["unidade_litologica"].values
    return result
