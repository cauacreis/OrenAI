"""Calculo de incerteza do ensemble MAPDA e curva de confiabilidade."""

from __future__ import annotations

from typing import Any, Tuple

import numpy as np
import pandas as pd


def compute_ensemble_uncertainty(
    models: Tuple[Any, Any, Any],
    X: pd.DataFrame,
    weights: Tuple[float, float, float] = (0.45, 0.35, 0.20),
) -> pd.DataFrame:
    """Calcula incerteza por amostra combinando entropia preditiva e variancia entre modelos.

    Returns:
        DataFrame com `prob_xgb`, `prob_hgb`, `prob_rf`, `prob_ensemble`,
        `model_std`, `predictive_entropy` e `uncertainty` (escala 0.0 a 1.0).
    """
    m_xgb, m_hgb, m_rf = models
    p_xgb = np.clip(m_xgb.predict_proba(X)[:, 1], 1e-6, 1.0 - 1e-6)
    p_hgb = np.clip(m_hgb.predict_proba(X)[:, 1], 1e-6, 1.0 - 1e-6)
    p_rf = np.clip(m_rf.predict_proba(X)[:, 1], 1e-6, 1.0 - 1e-6)

    p_ens = np.clip(weights[0] * p_xgb + weights[1] * p_hgb + weights[2] * p_rf, 1e-6, 1.0 - 1e-6)

    # Desvio padrao normalizado entre os 3 estimadores (maximo teorico para [0,1] ~ 0.5)
    stacked = np.vstack([p_xgb, p_hgb, p_rf])
    model_std = np.std(stacked, axis=0)
    norm_std = np.clip(model_std / 0.5, 0.0, 1.0)

    # Entropia binaria normalizada (base 2, maximo = 1.0 em p = 0.5)
    entropy = -(p_ens * np.log2(p_ens) + (1.0 - p_ens) * np.log2(1.0 - p_ens))
    entropy = np.clip(entropy, 0.0, 1.0)

    # Indice composto de incerteza: 60% discordancia entre modelos + 40% entropia
    uncertainty = np.clip(0.60 * norm_std + 0.40 * entropy, 0.0, 1.0)
    level = np.where(uncertainty >= 0.65, "ALTA", np.where(uncertainty >= 0.35, "MEDIA", "BAIXA"))

    return pd.DataFrame(
        {
            "prob_xgb": np.round(p_xgb, 6),
            "prob_hgb": np.round(p_hgb, 6),
            "prob_rf": np.round(p_rf, 6),
            "prob_ensemble": np.round(p_ens, 6),
            "model_std": np.round(model_std, 6),
            "predictive_entropy": np.round(entropy, 6),
            "uncertainty": np.round(uncertainty, 4),
            "uncertainty_level": level,
        },
        index=X.index,
    )


def compute_reliability_curve(
    y_true: np.ndarray | pd.Series,
    probs: np.ndarray | pd.Series,
    n_bins: int = 5,
) -> pd.DataFrame:
    """Calcula bins de calibracao (confianca media predita vs fracao empirica positiva)."""
    y = np.asarray(y_true, dtype=int)
    p = np.asarray(probs, dtype=float)
    if len(y) == 0:
        raise ValueError("Conjunto vazio para curva de confiabilidade.")

    edges = np.linspace(0.0, 1.0, n_bins + 1)
    rows = []
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (p >= lo) & (p <= hi if i == n_bins - 1 else p < hi)
        if mask.any():
            rows.append(
                {
                    "bin": f"[{lo:.2f}, {hi:.2f}]",
                    "count": int(mask.sum()),
                    "mean_predicted_prob": round(float(p[mask].mean()), 4),
                    "empirical_positive_rate": round(float(y[mask].mean()), 4),
                }
            )
    return pd.DataFrame(rows)
