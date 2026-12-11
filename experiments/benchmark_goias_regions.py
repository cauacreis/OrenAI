"""Benchmark espacial Leave-One-Region-Out em Goias (Ipora, Pontalina, Metalogenia)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import average_precision_score, roc_auc_score
from shapely.geometry import Point
from shapely.strtree import STRtree

from mapda.features import DEFAULT_FEATURE_COLS, build_feature_matrix, standardize_geochem_columns
from mapda.inference import load_model_bundle, predict_samples
from mapda.metrics import compute_quartile_validation_metrics

RAW_DIR = REPO_ROOT / "data" / "goias_sgb" / "raw"
OCCURRENCES_CSV = (
    REPO_ROOT / "data" / "goias_sgb" / "reference_maps" / "sgb_ocorrencias_minerais_go_mt_mg_pa.csv"
)
DEFAULT_OUTPUT_JSON = REPO_ROOT / "experiments" / "benchmark_goias_regions.json"

REGION_DATASETS: dict[str, Path] = {
    "Ipora": RAW_DIR / "sgb_goias_folha_ipora_oeste_solo_au.csv",
    "Pontalina": RAW_DIR / "sgb_goias_bambui_pontalina_bateia_au.csv",
    "Metalogenia": RAW_DIR / "sgb_goias_metalogenia_solo_sed_au.csv",
}


def label_gold_proximity(
    df: pd.DataFrame,
    occurrences_csv: Path = OCCURRENCES_CSV,
    radius_km: float = 10.0,
) -> np.ndarray:
    """Rotula amostras como 1 se estiverem a <= `radius_km` de ocorrencia de Au SGB."""
    occ = pd.read_csv(occurrences_csv)
    gold_occ = occ.loc[occ["is_gold"] == 1].dropna(subset=["latitude", "longitude"])
    pts_occ = [Point(float(lon), float(lat)) for lon, lat in zip(gold_occ["longitude"], gold_occ["latitude"])]
    tree = STRtree(pts_occ)

    lat_col = "latitude" if "latitude" in df.columns else "lat"
    lon_col = "longitude" if "longitude" in df.columns else "lon"
    labels = np.zeros(len(df), dtype=int)
    for idx, (lon, lat) in enumerate(zip(df[lon_col], df[lat_col])):
        if pd.isna(lon) or pd.isna(lat):
            continue
        pt = Point(float(lon), float(lat))
        nearest_idx = tree.nearest(pt)
        if nearest_idx is not None:
            dist_km = pt.distance(pts_occ[nearest_idx]) * 111.0
            if dist_km <= radius_km:
                labels[idx] = 1
    return labels


def _fit_and_predict_loro(X_train: pd.DataFrame, y_train: np.ndarray, X_test: pd.DataFrame) -> np.ndarray:
    """Treina ensemble deterministico leve (HGB + RF) e retorna probabilidades."""
    hgb = HistGradientBoostingClassifier(
        max_depth=4,
        max_iter=120,
        learning_rate=0.06,
        random_state=42,
    )
    rf = RandomForestClassifier(
        n_estimators=150,
        max_depth=8,
        class_weight="balanced",
        random_state=42,
        n_jobs=1,
    )
    hgb.fit(X_train, y_train)
    rf.fit(X_train, y_train)
    p_hgb = hgb.predict_proba(X_test)[:, 1]
    p_rf = rf.predict_proba(X_test)[:, 1]
    return 0.55 * p_hgb + 0.45 * p_rf


def run_multi_region_benchmark(
    radius_km: float = 10.0,
    output_json: Path | None = DEFAULT_OUTPUT_JSON,
) -> dict[str, Any]:
    """Executa validacao leave-one-region-out em Ipora, Pontalina e Metalogenia."""
    frames: list[pd.DataFrame] = []
    for region, csv_path in REGION_DATASETS.items():
        if not csv_path.exists():
            raise FileNotFoundError(f"Dataset regional nao encontrado: {csv_path}")
        df_reg = pd.read_csv(csv_path)
        df_reg["region"] = region
        df_reg["FONTE"] = region
        df_reg = standardize_geochem_columns(df_reg)
        df_reg["target_au"] = label_gold_proximity(df_reg, radius_km=radius_km)
        frames.append(df_reg)

    full_df = pd.concat(frames, ignore_index=True)
    _, X_all = build_feature_matrix(full_df, feature_cols=DEFAULT_FEATURE_COLS)
    y_all = full_df["target_au"].to_numpy(dtype=int)
    regions_series = full_df["region"]
    crixas_bundle = load_model_bundle()

    region_results: list[dict[str, Any]] = []
    for held_out, df_reg in zip(REGION_DATASETS, frames):
        test_mask = (regions_series == held_out).to_numpy()
        train_mask = ~test_mask

        X_train, y_train = X_all.loc[train_mask], y_all[train_mask]
        X_test, y_test = X_all.loc[test_mask], y_all[test_mask]

        probs = _fit_and_predict_loro(X_train, y_train, X_test)
        base_rate = float(np.mean(y_test))
        roc_auc = float(roc_auc_score(y_test, probs)) if len(np.unique(y_test)) > 1 else 0.5
        pr_auc = float(average_precision_score(y_test, probs)) if len(np.unique(y_test)) > 1 else base_rate

        q_metrics = compute_quartile_validation_metrics(y_test, probs, top_k_list=(20,))
        top20 = q_metrics["top_k"]["top_20"]

        # Avaliacao zero-shot do modelo oficial treinado em Crixas sobre a regiao
        zs_df = predict_samples(df_reg, bundle=crixas_bundle)
        zs_probs = zs_df["prob_mapda"].to_numpy(dtype=float)
        zs_roc = float(roc_auc_score(y_test, zs_probs)) if len(np.unique(y_test)) > 1 else 0.5
        zs_pr = float(average_precision_score(y_test, zs_probs)) if len(np.unique(y_test)) > 1 else base_rate
        zs_qm = compute_quartile_validation_metrics(y_test, zs_probs, top_k_list=(20,))
        zs_top20 = zs_qm["top_k"]["top_20"]

        region_results.append(
            {
                "region": held_out,
                "n_samples": int(len(y_test)),
                "n_positives": int(q_metrics["n_positives"]),
                "base_rate": round(base_rate, 4),
                "roc_auc": round(roc_auc, 4),
                "pr_auc": round(pr_auc, 4),
                "top20_hits": int(top20["hits"]),
                "lift_top20": round(float(top20["lift"]), 4),
                "q4_fraction": round(float(q_metrics["top_quartile_fraction"]), 4),
                "crixas_zero_shot": {
                    "roc_auc": round(zs_roc, 4),
                    "pr_auc": round(zs_pr, 4),
                    "top20_hits": int(zs_top20["hits"]),
                    "lift_top20": round(float(zs_top20["lift"]), 4),
                    "q4_fraction": round(float(zs_qm["top_quartile_fraction"]), 4),
                },
            }
        )

    summary = {
        "protocol": "leave-one-region-out + crixas-zero-shot",
        "label_definition": f"SGB Au occurrence within {radius_km:.1f} km",
        "n_regions": len(region_results),
        "total_samples": int(len(y_all)),
        "mean_roc_auc": round(float(np.mean([r["roc_auc"] for r in region_results])), 4),
        "mean_pr_auc": round(float(np.mean([r["pr_auc"] for r in region_results])), 4),
        "mean_lift_top20": round(float(np.mean([r["lift_top20"] for r in region_results])), 4),
        "mean_q4_fraction": round(float(np.mean([r["q4_fraction"] for r in region_results])), 4),
        "crixas_zero_shot_mean": {
            "roc_auc": round(float(np.mean([r["crixas_zero_shot"]["roc_auc"] for r in region_results])), 4),
            "pr_auc": round(float(np.mean([r["crixas_zero_shot"]["pr_auc"] for r in region_results])), 4),
            "lift_top20": round(float(np.mean([r["crixas_zero_shot"]["lift_top20"] for r in region_results])), 4),
            "q4_fraction": round(float(np.mean([r["crixas_zero_shot"]["q4_fraction"] for r in region_results])), 4),
        },
        "regions": region_results,
    }

    if output_json is not None:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        output_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return summary


if __name__ == "__main__":
    report = run_multi_region_benchmark()
    print(json.dumps(report, indent=2, ensure_ascii=False))
