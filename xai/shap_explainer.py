"""Modulo XAI (TreeSHAP) para explicabilidade individual dos alvos MAPDA."""

from __future__ import annotations

from typing import Any, List, Tuple

import numpy as np
import pandas as pd
import shap


def format_factor_label(col_name: str) -> str:
    """Converte nome interno da feature para rotulo legivel exibido no MVP/API."""
    return (
        col_name.replace("_pct_fonte", "")
        .replace("_pct_lito", "(lito)")
        .replace("dist_greenstone_km", "Greenstone")
        .replace("dist_shear_km", "Cisalh.")
        .replace("dist_fault_km", "Falha")
        .replace("is_arqueano", "Arqueano")
    )


def _extract_positive_shap_matrix(shap_values: Any) -> np.ndarray:
    """Normaliza saida de TreeExplainer para matriz 2D `(n_samples, n_features)`."""
    if isinstance(shap_values, list):
        arr = np.asarray(shap_values[-1])
    else:
        arr = np.asarray(shap_values)
        if arr.ndim == 3:
            arr = arr[:, :, -1]
    return arr


def explain_top_factors(
    tree_model: Any,
    X: pd.DataFrame,
    feature_cols: list[str],
    top_k: int = 3,
) -> Tuple[List[List[dict[str, Any]]], List[str]]:
    """Calcula TreeSHAP por amostra e retorna fatores estruturados e strings `f1/f2/f3`."""
    if len(X) == 0:
        return [], []

    explainer = shap.TreeExplainer(tree_model)
    raw_sv = explainer.shap_values(X)
    sv_matrix = _extract_positive_shap_matrix(raw_sv)

    structured_factors: List[List[dict[str, Any]]] = []
    formatted_labels: List[str] = []

    for i in range(len(X)):
        row_sv = sv_matrix[i]
        pairs = sorted(zip(feature_cols, row_sv), key=lambda item: -float(item[1]))[:top_k]
        sample_factors = [
            {
                "feature": col,
                "label": format_factor_label(col),
                "shap_value": round(float(val), 4),
            }
            for col, val in pairs
        ]
        structured_factors.append(sample_factors)
        formatted_labels.append("/".join(item["label"] for item in sample_factors))

    return structured_factors, formatted_labels
