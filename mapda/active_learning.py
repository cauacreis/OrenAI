"""Loop de Active Learning (HITL) com isolamento estrito por commodity (RN-003)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Iterable, Tuple

import numpy as np
import pandas as pd

from mapda.calibration import compute_ensemble_uncertainty

POSITIVE_DECISIONS = {"confirmed", "confirmado", "aprovado", "approved"}
NEGATIVE_DECISIONS = {"rejected", "rejeitado", "falso_positivo"}


@dataclass(frozen=True)
class ActiveLearningResult:
    """Resultado auditavel da recalibracao de pesos do ensemble via HITL."""

    commodity: str
    weights: Tuple[float, float, float]
    recall_at_top20_before: float
    recall_at_top20_after: float
    n_feedback_samples: int
    weights_checksum: str


def recall_at_k(y_true: np.ndarray, scores: np.ndarray, k: int = 20) -> float:
    """Calcula fracao dos positivos capturados no Top-K."""
    y = np.asarray(y_true, dtype=int)
    s = np.asarray(scores, dtype=float)
    total_pos = int(y.sum())
    if total_pos == 0:
        return 0.0
    k_eff = min(k, len(y))
    top_idx = np.argsort(-s, kind="mergesort")[:k_eff]
    return float(y[top_idx].sum() / total_pos)


def parse_hitl_feedback(
    feedback_records: Iterable[dict[str, Any]],
    expected_commodity: str,
) -> pd.DataFrame:
    """Valida e converte decisoes HITL em rotulos binarios, aplicando RN-003."""
    rows = []
    target_comm = expected_commodity.strip().lower()

    for rec in feedback_records:
        rec_comm = str(rec.get("commodity", expected_commodity)).strip().lower()
        if rec_comm != target_comm:
            raise ValueError(
                f"Violacao RN-003: tentativa de misturar feedback de '{rec_comm}' no silo '{target_comm}'."
            )

        decision = str(rec.get("decision", rec.get("status", ""))).strip().lower()
        if decision in POSITIVE_DECISIONS:
            label = 1
        elif decision in NEGATIVE_DECISIONS:
            label = 0
        else:
            continue

        rows.append(
            {
                "sample_id": str(rec.get("sample_id", "")),
                "label": label,
                "commodity": target_comm,
            }
        )

    return pd.DataFrame(rows)


def _compute_weights_checksum(commodity: str, weights: Tuple[float, float, float], n_samples: int) -> str:
    payload = f"{commodity.lower()}|{weights[0]:.4f}|{weights[1]:.4f}|{weights[2]:.4f}|{n_samples}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def recalibrate_ensemble_weights(
    models: Tuple[Any, Any, Any],
    X_eval: pd.DataFrame,
    y_eval: np.ndarray | pd.Series,
    commodity: str = "ouro",
    base_weights: Tuple[float, float, float] = (0.45, 0.35, 0.20),
    top_k: int = 20,
) -> ActiveLearningResult:
    """Recalibra pesos `(w_xgb, w_hgb, w_rf)` sobre amostras validadas por HITL.

    Busca deterministica no simplex (passo 0.05) maximizando `Recall@TopK` e
    desempatando por menor Brier score. Nunca piora o `Recall@TopK` em relacao
    aos pesos base.
    """
    y = np.asarray(y_eval, dtype=int)
    if len(X_eval) == 0 or len(y) != len(X_eval):
        raise ValueError("X_eval e y_eval devem ter o mesmo tamanho e nao podem ser vazios.")

    unc_df = compute_ensemble_uncertainty(models, X_eval, weights=base_weights)
    p_xgb = unc_df["prob_xgb"].to_numpy()
    p_hgb = unc_df["prob_hgb"].to_numpy()
    p_rf = unc_df["prob_rf"].to_numpy()

    base_prob = base_weights[0] * p_xgb + base_weights[1] * p_hgb + base_weights[2] * p_rf
    recall_before = recall_at_k(y, base_prob, k=top_k)
    best_brier = float(np.mean((base_prob - y) ** 2))
    best_recall = recall_before
    best_weights = base_weights

    # Grid deterministico no simplex (w1 + w2 + w3 = 1.0, passo 0.05)
    grid_vals = [round(i * 0.05, 2) for i in range(21)]
    for w1 in grid_vals:
        for w2 in grid_vals:
            w3 = round(1.0 - w1 - w2, 2)
            if w3 < 0.0 or w3 > 1.0:
                continue
            cand_prob = w1 * p_xgb + w2 * p_hgb + w3 * p_rf
            cand_recall = recall_at_k(y, cand_prob, k=top_k)
            cand_brier = float(np.mean((cand_prob - y) ** 2))
            if cand_recall > best_recall or (
                np.isclose(cand_recall, best_recall) and cand_brier < best_brier - 1e-9
            ):
                best_recall = cand_recall
                best_brier = cand_brier
                best_weights = (w1, w2, w3)

    checksum = _compute_weights_checksum(commodity, best_weights, len(y))
    return ActiveLearningResult(
        commodity=commodity.lower(),
        weights=best_weights,
        recall_at_top20_before=round(recall_before, 4),
        recall_at_top20_after=round(best_recall, 4),
        n_feedback_samples=int(len(y)),
        weights_checksum=checksum,
    )
