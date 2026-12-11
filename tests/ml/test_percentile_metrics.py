"""Testes para metricas de validacao no formato de mercado (percentil / quartil)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mapda.metrics import (
    compute_quartile_validation_metrics,
    compute_score_percentiles,
    evaluate_crixas_market_table,
    format_pitch_validation_table,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
CRIXAS_CSV = REPO_ROOT / "mvp" / "demo-data" / "orenai-crixas-modelo-predicoes-real.csv"


def test_compute_score_percentiles_bounds_and_order() -> None:
    scores = [10.0, 20.0, 30.0, 40.0]
    pcts = compute_score_percentiles(scores)
    assert list(pcts) == [25.0, 50.0, 75.0, 100.0]
    assert np.all((pcts >= 0.0) & (pcts <= 100.0))


def test_compute_quartile_validation_metrics_exact_fraction() -> None:
    # 8 amostras, 4 positivas concentradas no topo (scores maiores)
    y = [0, 0, 0, 0, 0, 1, 1, 1]
    s = [10, 20, 30, 40, 50, 60, 80, 95]
    # Top 25% (P >= 75) corresponde aos 2 maiores scores (80 e 95) -> 2 de 3 positivos
    metrics = compute_quartile_validation_metrics(y, s, top_k_list=(2, 4))
    assert metrics["n_samples"] == 8
    assert metrics["n_positives"] == 3
    assert metrics["top_quartile_hits"] == 2
    assert metrics["top_quartile_fraction"] == pytest.approx(2 / 3, abs=1e-4)
    assert metrics["top_k"]["top_2"]["hits"] == 2


def test_evaluate_crixas_market_table_and_pitch_markdown() -> None:
    df = pd.read_csv(CRIXAS_CSV)
    enriched, summary = evaluate_crixas_market_table(df)

    assert "percentil_mapda" in enriched.columns
    assert "quartil_mapda" in enriched.columns
    assert enriched["percentil_mapda"].between(0.0, 100.0).all()
    assert summary["n_samples"] == len(df)
    assert summary["n_positives"] > 0
    assert summary["top_quartile_hits"] > 0
    assert summary["positive_percentiles_summary"]["max"] >= 95.0

    md_table = format_pitch_validation_table(summary)
    assert "Crixas (Teste Cego)" in md_table
    assert "Q4" not in md_table  # resumo agregado usa >=P75 e Pxx
    assert ">=P75" in md_table
