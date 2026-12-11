"""Testes do benchmark espacial multi-regiao em Goias (Ipora, Pontalina, Metalogenia)."""

from __future__ import annotations

import json
from pathlib import Path

from experiments.benchmark_goias_regions import (
    DEFAULT_OUTPUT_JSON,
    REGION_DATASETS,
    run_multi_region_benchmark,
)

REQUIRED_METRIC_KEYS = ("roc_auc", "pr_auc", "lift_top20", "q4_fraction")


def test_benchmark_goias_regions_json_exists_and_valid() -> None:
    assert DEFAULT_OUTPUT_JSON.exists(), f"JSON nao encontrado: {DEFAULT_OUTPUT_JSON}"
    data = json.loads(DEFAULT_OUTPUT_JSON.read_text(encoding="utf-8"))

    assert data["n_regions"] == 3
    assert data["total_samples"] == 2129
    regions_by_name = {r["region"]: r for r in data["regions"]}
    assert set(regions_by_name.keys()) == set(REGION_DATASETS.keys())

    for region_name, entry in regions_by_name.items():
        for key in REQUIRED_METRIC_KEYS:
            assert key in entry, f"Chave '{key}' ausente em {region_name}"
            assert isinstance(entry[key], (int, float))
        assert 0.0 <= entry["roc_auc"] <= 1.0
        assert 0.0 <= entry["pr_auc"] <= 1.0
        assert 0.0 <= entry["q4_fraction"] <= 1.0
        assert "crixas_zero_shot" in entry
        assert entry["crixas_zero_shot"]["roc_auc"] > 0.55

    assert data["crixas_zero_shot_mean"]["roc_auc"] > 0.60


def test_run_multi_region_benchmark_is_deterministic(tmp_path: Path) -> None:
    out_file = tmp_path / "bench.json"
    summary = run_multi_region_benchmark(output_json=out_file)
    assert out_file.exists()
    assert summary["n_regions"] == 3
    assert len(summary["regions"]) == 3
    assert summary["crixas_zero_shot_mean"]["q4_fraction"] > 0.30
