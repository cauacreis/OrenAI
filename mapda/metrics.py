"""Metricas de validacao prospectiva no formato de mercado (percentil / quartil)."""

from __future__ import annotations

from typing import Any, Iterable

import numpy as np
import pandas as pd


def compute_score_percentiles(scores: Iterable[float] | pd.Series) -> np.ndarray:
    """Calcula o percentil empirico (0.0 a 100.0) de cada amostra no conjunto avaliado."""
    arr = np.asarray(list(scores), dtype=float)
    if arr.size == 0:
        return np.array([], dtype=float)
    if np.isnan(arr).any():
        raise ValueError("Scores contem NaN; nao e possivel calcular percentis.")

    # Rank percentual medio para empates, convertido para [0, 100]
    ranks = pd.Series(arr).rank(method="average", pct=True).to_numpy()
    return np.round(ranks * 100.0, 2)


def compute_quartile_validation_metrics(
    y_true: Iterable[int] | pd.Series,
    scores: Iterable[float] | pd.Series,
    top_k_list: tuple[int, ...] = (20, 50, 100),
) -> dict[str, Any]:
    """Calcula fracao de ocorrencias conhecidas no quartil superior e metricas Top-K.

    Args:
        y_true: Rotulos binarios (1 = ocorrencia/lavra conhecida, 0 = fundo).
        scores: Scores continuos ou percentuais do modelo MAPDA.
        top_k_list: Cortes K para calculo de hits e lift.

    Returns:
        Dicionario com `n_samples`, `n_positives`, `base_rate`, `top_quartile_threshold`,
        `top_quartile_hits`, `top_quartile_fraction`, `positive_percentiles_summary` e `top_k`.
    """
    y = np.asarray(list(y_true), dtype=int)
    s = np.asarray(list(scores), dtype=float)
    if y.shape != s.shape:
        raise ValueError("y_true e scores devem ter o mesmo comprimento.")
    if y.size == 0:
        raise ValueError("Conjunto de validacao esta vazio.")

    percentiles = compute_score_percentiles(s)
    q75_threshold = float(np.percentile(s, 75.0))
    in_top_quartile = s >= q75_threshold

    n_positives = int(y.sum())
    top_q_hits = int(y[in_top_quartile].sum())
    top_q_fraction = float(top_q_hits / n_positives) if n_positives > 0 else 0.0
    base_rate = float(n_positives / len(y))

    pos_pcts = percentiles[y == 1]
    pos_summary = {
        "min": round(float(pos_pcts.min()), 2) if pos_pcts.size else 0.0,
        "median": round(float(np.median(pos_pcts)), 2) if pos_pcts.size else 0.0,
        "mean": round(float(pos_pcts.mean()), 2) if pos_pcts.size else 0.0,
        "max": round(float(pos_pcts.max()), 2) if pos_pcts.size else 0.0,
    }

    order = np.argsort(-s, kind="mergesort")
    y_sorted = y[order]
    top_k_metrics: dict[str, dict[str, float | int]] = {}
    for k in top_k_list:
        k_eff = min(k, len(y_sorted))
        hits = int(y_sorted[:k_eff].sum())
        prec = hits / k_eff if k_eff > 0 else 0.0
        lift = (prec / base_rate) if base_rate > 0 else 0.0
        top_k_metrics[f"top_{k}"] = {
            "k": k_eff,
            "hits": hits,
            "precision": round(prec, 4),
            "lift": round(lift, 2),
        }

    return {
        "n_samples": int(len(y)),
        "n_positives": n_positives,
        "base_rate": round(base_rate, 4),
        "top_quartile_threshold": round(q75_threshold, 4),
        "top_quartile_hits": top_q_hits,
        "top_quartile_fraction": round(top_q_fraction, 4),
        "positive_percentiles_summary": pos_summary,
        "top_k": top_k_metrics,
    }


def evaluate_crixas_market_table(
    df: pd.DataFrame,
    score_col: str = "score_anomalia_mapda",
    target_col: str = "alvo_ouro_real_5km",
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Adiciona `percentil_mapda` e `quartil_mapda` ao DataFrame e retorna resumo de pitch."""
    if score_col not in df.columns or target_col not in df.columns:
        raise ValueError(f"Colunas obrigatorias ausentes: {score_col}, {target_col}.")

    out = df.copy()
    out["percentil_mapda"] = compute_score_percentiles(out[score_col])
    out["quartil_mapda"] = np.where(
        out["percentil_mapda"] >= 75.0,
        "Q4 (Quartil Superior)",
        np.where(
            out["percentil_mapda"] >= 50.0,
            "Q3",
            np.where(out["percentil_mapda"] >= 25.0, "Q2", "Q1"),
        ),
    )

    summary = compute_quartile_validation_metrics(out[target_col], out[score_col])
    return out, summary


def format_pitch_validation_table(summary: dict[str, Any], dataset_label: str = "Crixas (Teste Cego)") -> str:
    """Gera tabela Markdown no formato comparativo de mercado para pitch e relatorios."""
    hits = summary["top_quartile_hits"]
    pos = summary["n_positives"]
    frac_pct = summary["top_quartile_fraction"] * 100.0
    pmax = summary["positive_percentiles_summary"]["max"]
    top20 = summary["top_k"].get("top_20", {})

    lines = [
        f"| Conjunto | Amostras | Ocorrencias Reais | No Quartil Superior (>=P75) | Maior Percentil Positivo | Top-20 (Lift) |",
        f"| :--- | :---: | :---: | :---: | :---: | :---: |",
        (
            f"| {dataset_label} | {summary['n_samples']} | {pos} ({summary['base_rate']*100:.1f}%) | "
            f"{hits}/{pos} ({frac_pct:.1f}%) | P{pmax:.1f} | "
            f"{top20.get('hits', 0)}/{top20.get('k', 20)} ({top20.get('lift', 0):.2f}x) |"
        ),
    ]
    return "\n".join(lines)
