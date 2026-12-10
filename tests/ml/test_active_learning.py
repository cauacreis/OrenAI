"""Testes de Active Learning (HITL), curva de incerteza e isolamento RN-003."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mapda.active_learning import parse_hitl_feedback, recalibrate_ensemble_weights
from mapda.calibration import compute_ensemble_uncertainty, compute_reliability_curve
from mapda.features import build_feature_matrix
from mapda.inference import load_model_bundle

REPO_ROOT = Path(__file__).resolve().parents[2]
CRIXAS_CSV = REPO_ROOT / "mvp" / "demo-data" / "orenai-crixas-modelo-predicoes-real.csv"


def test_ensemble_uncertainty_and_reliability_curve() -> None:
    df = pd.read_csv(CRIXAS_CSV).head(60)
    bundle = load_model_bundle()
    _, X = build_feature_matrix(df, feature_cols=bundle["feature_cols"])

    unc = compute_ensemble_uncertainty(bundle["models"], X)
    assert len(unc) == len(df)
    assert not unc.isna().any().any()
    assert unc["uncertainty"].between(0.0, 1.0).all()
    assert set(unc["uncertainty_level"]).issubset({"ALTA", "MEDIA", "BAIXA"})

    rel = compute_reliability_curve(df["alvo_ouro_real_5km"], unc["prob_ensemble"], n_bins=4)
    assert not rel.empty
    assert (rel["count"] > 0).all()


def test_active_learning_recalibration_preserves_or_improves_recall_and_rn003() -> None:
    df = pd.read_csv(CRIXAS_CSV).head(80)
    bundle = load_model_bundle()
    _, X = build_feature_matrix(df, feature_cols=bundle["feature_cols"])
    y_hitl = df["alvo_ouro_real_5km"].to_numpy()

    # Simular registros HITL no silo 'ouro'
    feedback_ok = [
        {"sample_id": str(sid), "decision": "CONFIRMADO" if y == 1 else "REJEITADO", "commodity": "ouro"}
        for sid, y in zip(df["sample_id"], y_hitl)
    ]
    parsed = parse_hitl_feedback(feedback_ok, expected_commodity="ouro")
    assert len(parsed) == len(df)

    res = recalibrate_ensemble_weights(bundle["models"], X, parsed["label"].to_numpy(), commodity="ouro")
    assert sum(res.weights) == pytest.approx(1.0, abs=1e-6)
    assert res.recall_at_top20_after >= res.recall_at_top20_before
    assert len(res.weights_checksum) == 16

    # RN-003: tentar misturar feedback de 'cobre' no silo 'ouro' deve falhar
    feedback_mixed = feedback_ok[:2] + [{"sample_id": "CU-1", "decision": "CONFIRMADO", "commodity": "cobre"}]
    with pytest.raises(ValueError, match="RN-003"):
        parse_hitl_feedback(feedback_mixed, expected_commodity="ouro")
