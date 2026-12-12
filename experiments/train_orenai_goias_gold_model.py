"""
OrenAI MAPDA — Pipeline Completo de Treinamento, Validação Espacial e TreeSHAP
Domínio: Prospectividade para Ouro (Au) no Estado de Goiás e Faixa Crixás
Dados 100% Reais e Públicos: SGB/CPRM (sig_goias.zip + OGC API) + ANM (GO.zip)
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import warnings
from typing import Any

import joblib
import numpy as np
import pandas as pd
import shapefile
import shap
import xgboost as xgb
from shapely.geometry import Point, shape
from shapely.strtree import STRtree
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mapda.features import CampaignRankTransformer  # noqa: E402, F401
BASE_GIS = os.path.join(ROOT, "scratch", "crixas_data", "rigeo", "sig_goias", "Goias")

_GOLD_SUBSTANCE_RE = re.compile(r"\b(?:AU|OURO)\b", re.IGNORECASE)

BASE_ELEMS: list[str] = [
    "CU",
    "PB",
    "ZN",
    "NI",
    "CO",
    "CR",
    "FE",
    "MN",
    "AG",
    "BI",
    "MO",
    "V",
    "BA",
    "SR",
    "Y",
    "ZR",
]

RAW_TO_NORM_COLS: list[str] = BASE_ELEMS + [
    "cu_zn_ratio",
    "ni_cr_ratio",
    "fe_mn_ratio",
    "ag_cu_ratio",
    "chalcophile_idx",
    "mafic_idx",
]

LITO_PCT_COLS: list[str] = [
    "CU",
    "PB",
    "ZN",
    "NI",
    "CO",
    "FE",
    "MN",
    "AG",
    "BI",
    "MO",
    "chalcophile_idx",
]

STRUCT_GEO_COLS: list[str] = [
    "dist_fault_km",
    "dist_shear_km",
    "dist_greenstone_km",
    "fault_density_3km",
    "fault_density_5km",
    "fault_density_10km",
    "is_arqueano",
    "is_paleoproterozoico",
    "is_proterozoico",
    "is_fanerozoico",
    "is_metamorfica",
    "is_ignea",
    "is_sedimentar",
    "has_xisto",
    "has_metavulc_greenstone",
    "has_maf_ultramaf",
    "has_granito_gnaisse",
    "has_bif_ferro",
]

# Termos estritamente geológicos/litológicos (sem atalhos de topônimos municipais)
GREENSTONE_LITHOLOGY_KEYWORDS: tuple[str, ...] = (
    "greenstone",
    "metavulc",
    "metabasalto",
    "komati",
    "anfibolito",
    "xisto",
    "ferríf",
    "ferrif",
)

FEATURE_COLS: list[str] = (
    [f"{c}_pct_fonte" for c in RAW_TO_NORM_COLS]
    + [f"{c}_pct_lito" for c in LITO_PCT_COLS]
    + STRUCT_GEO_COLS
)


def is_gold_substance(value: object) -> bool:
    """Identifica ocorrências reais de Ouro (Au) via fronteira de palavra estrita.

    Rejeita falsos positivos por substring como 'BAUXITA', 'CAULIM', 'TAURINA' e 'GLAUCONITA',
    aceitando rótulos reais como 'AU', 'OURO', 'OURO (AU)', 'CU, AU' e 'Au/Ag'.
    """
    if value is None:
        return False
    if isinstance(value, (float, np.floating)) and np.isnan(value):
        return False
    text = str(value).strip()
    if not text:
        return False
    return bool(_GOLD_SUBSTANCE_RE.search(text))


def assign_gold_labels_with_buffer(
    dist_gold_km: np.ndarray | pd.Series | list[float],
    pos_radius_km: float = 5.0,
    neg_min_radius_km: float = 20.0,
) -> np.ndarray:
    """Rotula amostras com zona de exclusão negativa (buffer intermediário).

    Retorna:
      - `1`  para amostras a `<= pos_radius_km` de ocorrência de ouro;
      - `-1` para amostras na zona de buffer `(pos_radius_km, neg_min_radius_km)` ou com distância NaN;
      - `0`  para amostras a `>= neg_min_radius_km` (negativos distais confiáveis).
    """
    if pos_radius_km <= 0.0:
        raise ValueError(f"pos_radius_km deve ser positivo (recebido {pos_radius_km}).")
    if neg_min_radius_km < pos_radius_km:
        raise ValueError(
            f"neg_min_radius_km ({neg_min_radius_km}) deve ser >= pos_radius_km ({pos_radius_km})."
        )

    dist = np.asarray(dist_gold_km, dtype=float)
    labels = np.full(dist.shape, -1, dtype=int)
    finite = np.isfinite(dist)
    labels[finite & (dist >= neg_min_radius_km)] = 0
    labels[finite & (dist <= pos_radius_km)] = 1
    return labels


def load_gold_targets() -> np.ndarray:
    gold_pts = []

    sf_rm = shapefile.Reader(
        os.path.join(BASE_GIS, "Ocorrência Mineral", "goias_recmin.shp"),
        encoding="latin1",
        encodingErrors="replace",
    )
    for sr, rec in zip(sf_rm.iterShapes(), sf_rm.iterRecords()):
        d = rec.as_dict()
        if is_gold_substance(d.get("SUBST_PRIN")) or is_gold_substance(d.get("SUBST_SEC")):
            if sr.points:
                gold_pts.append((float(sr.points[0][0]), float(sr.points[0][1])))

    rm_path = os.path.join(ROOT, "scratch", "crixas_data", "sgb_go", "recursos_minerais.json")
    if os.path.exists(rm_path):
        with open(rm_path, encoding="utf-8") as fh:
            for f in json.load(fh):
                p = f["properties"]
                if is_gold_substance(p.get("substancias")):
                    c = (f.get("geometry") or {}).get("coordinates")
                    if c and len(c) >= 2:
                        gold_pts.append((float(c[0]), float(c[1])))

    sf_anm = shapefile.Reader(
        os.path.join(BASE_GIS, "anm_go", "GO.shp")
        if os.path.exists(os.path.join(BASE_GIS, "anm_go", "GO.shp"))
        else os.path.join(ROOT, "scratch", "crixas_data", "anm_go", "GO.shp"),
        encoding="latin1",
        encodingErrors="replace",
    )
    for sr, rec in zip(sf_anm.iterShapes(), sf_anm.iterRecords()):
        d = rec.as_dict()
        if is_gold_substance(d.get("SUBS")) and d.get("FASE") in (
            "CONCESSÃO DE LAVRA",
            "REQUERIMENTO DE LAVRA",
            "LAVRA GARIMPEIRA",
        ):
            bb = getattr(sr, "bbox", None)
            if bb:
                gold_pts.append(((bb[0] + bb[2]) / 2.0, (bb[1] + bb[3]) / 2.0))

    return np.array(gold_pts)


def build_features(df_pts: pd.DataFrame) -> pd.DataFrame:
    # 1. Estruturas / Falhas
    sf_est = shapefile.Reader(
        os.path.join(BASE_GIS, "Estrutura", "goias _estrut.shp"),
        encoding="latin1",
        encodingErrors="replace",
    )
    all_lines, shear_lines = [], []
    for i in range(len(sf_est)):
        try:
            sh = sf_est.shape(i)
            if getattr(sh, "points", None) and len(sh.points) >= 2:
                g = shape(sh.__geo_interface__)
                if not g.is_empty:
                    all_lines.append(g)
                    tipo = str(sf_est.record(i).as_dict().get("TIPO", "")).lower()
                    if "cisalhamento" in tipo or "compressional" in tipo:
                        shear_lines.append(g)
        except Exception:
            pass
    fault_tree = STRtree(all_lines)
    shear_tree = STRtree(shear_lines)

    # 2. Litologia (termos estritamente geológicos, sem atalhos geográficos)
    sf_lito = shapefile.Reader(
        os.path.join(BASE_GIS, "Litologia", "goias_lito.shp"),
        encoding="latin1",
        encodingErrors="replace",
    )
    lito_geoms, lito_attrs, gs_geoms = [], [], []
    for i in range(len(sf_lito)):
        try:
            sh = sf_lito.shape(i)
            if getattr(sh, "points", None) and len(sh.points) >= 3:
                g = shape(sh.__geo_interface__)
                if not g.is_empty:
                    rec = sf_lito.record(i).as_dict()
                    lito_geoms.append(g)
                    lito_attrs.append(rec)
                    txt = f"{rec.get('NOME_UNIDA', '')} {rec.get('LITOTIPO1', '')} {rec.get('LITOTIPO2', '')}".lower()
                    if any(k in txt for k in GREENSTONE_LITHOLOGY_KEYWORDS):
                        gs_geoms.append(g)
        except Exception:
            pass
    lito_tree = STRtree(lito_geoms)
    gs_tree = STRtree(gs_geoms)

    n = len(df_pts)
    dist_fault = np.full(n, 50.0)
    dist_shear = np.full(n, 50.0)
    dist_gs = np.full(n, 50.0)
    dens_3km = np.zeros(n)
    dens_5km = np.zeros(n)
    dens_10km = np.zeros(n)

    is_arq = np.zeros(n, dtype=int)
    is_paleoprot = np.zeros(n, dtype=int)
    is_prot = np.zeros(n, dtype=int)
    is_faner = np.zeros(n, dtype=int)
    is_meta = np.zeros(n, dtype=int)
    is_ign = np.zeros(n, dtype=int)
    is_sed = np.zeros(n, dtype=int)
    has_xisto = np.zeros(n, dtype=int)
    has_metavulc = np.zeros(n, dtype=int)
    has_maf_ultra = np.zeros(n, dtype=int)
    has_gran = np.zeros(n, dtype=int)
    has_bif = np.zeros(n, dtype=int)
    lito_names, lito_classes = [], []

    deg_3km, deg_5km, deg_10km = 3.0 / 110.0, 5.0 / 110.0, 10.0 / 110.0

    for idx, (lon, lat) in enumerate(zip(df_pts["lon"].values, df_pts["lat"].values)):
        pt = Point(lon, lat)
        nf = fault_tree.nearest(pt)
        if nf is not None:
            dist_fault[idx] = min(100.0, pt.distance(all_lines[nf]) * 110.0)
        ns = shear_tree.nearest(pt)
        if ns is not None:
            dist_shear[idx] = min(100.0, pt.distance(shear_lines[ns]) * 110.0)
        ng = gs_tree.nearest(pt)
        if ng is not None:
            dist_gs[idx] = min(100.0, pt.distance(gs_geoms[ng]) * 110.0)

        dens_3km[idx] = len(fault_tree.query(pt.buffer(deg_3km)))
        dens_5km[idx] = len(fault_tree.query(pt.buffer(deg_5km)))
        dens_10km[idx] = len(fault_tree.query(pt.buffer(deg_10km)))

        matched = None
        for c_idx in lito_tree.query(pt):
            if lito_geoms[c_idx].contains(pt):
                matched = lito_attrs[c_idx]
                break
        if matched:
            eon = str(matched.get("EON_IDAD_M", "")).lower()
            era = str(matched.get("ERA_MAXIMA", "")).lower()
            classe = str(matched.get("CLASSE_ROC", "")).lower()
            nome = str(matched.get("NOME_UNIDA", "")).lower()
            l1 = str(matched.get("LITOTIPO1", "")).lower()
            l2 = str(matched.get("LITOTIPO2", "")).lower()
            txt = f"{classe} {nome} {l1} {l2}"

            is_arq[idx] = int("arqueano" in eon or "arqueano" in era)
            is_paleoprot[idx] = int("paleoproter" in era)
            is_prot[idx] = int("proteroz" in eon)
            is_faner[idx] = int("faneroz" in eon)
            is_meta[idx] = int("metamor" in classe or "metamór" in classe)
            is_ign[idx] = int("ígnea" in classe or "ignea" in classe)
            is_sed[idx] = int("sedimentar" in classe)
            has_xisto[idx] = int("xisto" in txt or "filito" in txt or "micaxisto" in txt)
            has_metavulc[idx] = int(
                "metavulc" in txt
                or "greenstone" in txt
                or "metabasalto" in txt
                or "komati" in txt
                or "anfibolito" in txt
            )
            has_maf_ultra[idx] = int(
                "ultramáf" in txt or "peridot" in txt or "serpentin" in txt or "gabro" in txt or "máf" in txt
            )
            has_gran[idx] = int("granit" in txt or "tonalit" in txt or "monzogran" in txt or "gnaisse" in txt)
            has_bif[idx] = int("ferríf" in txt or "itabir" in txt or "formação ferr" in txt)
            lito_names.append(matched.get("NOME_UNIDA", "") or "N/D")
            lito_classes.append(matched.get("CLASSE_ROC", "") or "Outro")
        else:
            lito_names.append("N/D")
            lito_classes.append("Outro")

    out = df_pts.copy()
    out["dist_fault_km"] = np.round(dist_fault, 3)
    out["dist_shear_km"] = np.round(dist_shear, 3)
    out["dist_greenstone_km"] = np.round(dist_gs, 3)
    out["fault_density_3km"] = dens_3km
    out["fault_density_5km"] = dens_5km
    out["fault_density_10km"] = dens_10km
    out["is_arqueano"] = is_arq
    out["is_paleoproterozoico"] = is_paleoprot
    out["is_proterozoico"] = is_prot
    out["is_fanerozoico"] = is_faner
    out["is_metamorfica"] = is_meta
    out["is_ignea"] = is_ign
    out["is_sedimentar"] = is_sed
    out["has_xisto"] = has_xisto
    out["has_metavulc_greenstone"] = has_metavulc
    out["has_maf_ultramaf"] = has_maf_ultra
    out["has_granito_gnaisse"] = has_gran
    out["has_bif_ferro"] = has_bif
    out["unidade_litologica"] = lito_names
    out["classe_litologica"] = lito_classes
    return out


def prepare_geochem_base_features(df: pd.DataFrame) -> pd.DataFrame:
    """Converte ensaios geoquímicos preservando `np.nan` (sem imputar zeros falsos) e gera razões."""
    out = df.copy()
    for c in BASE_ELEMS + ["AU"]:
        if c in out.columns:
            out[c] = pd.to_numeric(out[c], errors="coerce")
        else:
            out[c] = np.nan

    out["cu_zn_ratio"] = out["CU"] / (out["ZN"] + 1.0)
    out["ni_cr_ratio"] = out["NI"] / (out["CR"] + 1.0)
    out["fe_mn_ratio"] = (out["FE"] * 1000.0) / (out["MN"] + 1.0)
    out["ag_cu_ratio"] = out["AG"] / (out["CU"] + 1.0)

    chalco_terms = pd.DataFrame(
        {
            "cu": np.log1p(out["CU"].clip(lower=0.0)),
            "pb": np.log1p(out["PB"].clip(lower=0.0)),
            "zn": np.log1p(out["ZN"].clip(lower=0.0)),
            "ag": np.log1p((out["AG"].clip(lower=0.0)) * 10.0),
        },
        index=out.index,
    )
    out["chalcophile_idx"] = chalco_terms.sum(axis=1, min_count=1)

    mafic_terms = pd.DataFrame(
        {
            "ni": np.log1p(out["NI"].clip(lower=0.0)),
            "cr": np.log1p(out["CR"].clip(lower=0.0)),
            "co": np.log1p(out["CO"].clip(lower=0.0)),
        },
        index=out.index,
    )
    out["mafic_idx"] = mafic_terms.sum(axis=1, min_count=1)

    fonte_series = out["FONTE"] if "FONTE" in out.columns else pd.Series("PADRAO", index=out.index)
    lito_series = (
        out["classe_litologica"] if "classe_litologica" in out.columns else pd.Series("Outro", index=out.index)
    )
    out["FONTE"] = fonte_series.fillna("PADRAO").astype(str)
    out["classe_litologica"] = lito_series.fillna("Outro").astype(str)
    out["fonte_lito"] = out["FONTE"] + "|" + out["classe_litologica"]
    return out


def engineer_geochem_features(
    df: pd.DataFrame,
    ranker: CampaignRankTransformer | None = None,
) -> tuple[pd.DataFrame, list[str]]:
    """Prepara features geoquímicas preservando NaNs e aplica ECDF via `CampaignRankTransformer`.

    Para evitar vazamento entre treino e teste, passe um `CampaignRankTransformer` ajustado
    exclusivamente sobre o conjunto de treino; se `ranker=None`, ajusta apenas sobre `df`.
    """
    out = prepare_geochem_base_features(df)
    transformer = ranker if ranker is not None else CampaignRankTransformer().fit(out)
    transformed = transformer.transform(out)
    return transformed, list(FEATURE_COLS)


def fit_stacking_ensemble(X_tr: pd.DataFrame, y_tr: np.ndarray):
    """Ajusta ensemble multimodal tratando NaNs nativamente (XGB/HGB) e via SimpleImputer no RF."""
    pw = (len(y_tr) - y_tr.sum()) / max(y_tr.sum(), 1)
    m_xgb = xgb.XGBClassifier(
        n_estimators=220,
        max_depth=3,
        learning_rate=0.04,
        min_child_weight=25,
        reg_lambda=5.0,
        subsample=0.8,
        colsample_bytree=0.7,
        scale_pos_weight=pw,
        random_state=42,
        n_jobs=-1,
    )
    m_hgb = HistGradientBoostingClassifier(
        max_iter=200,
        max_depth=4,
        min_samples_leaf=40,
        l2_regularization=3.0,
        learning_rate=0.04,
        class_weight="balanced",
        random_state=42,
    )
    m_rf = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
            (
                "rf",
                RandomForestClassifier(
                    n_estimators=200,
                    max_depth=7,
                    min_samples_leaf=20,
                    class_weight="balanced_subsample",
                    random_state=42,
                    n_jobs=-1,
                ),
            ),
        ]
    )

    m_xgb.fit(X_tr, y_tr)
    m_hgb.fit(X_tr, y_tr)
    m_rf.fit(X_tr, y_tr)
    return m_xgb, m_hgb, m_rf


def predict_stacking(models, X: pd.DataFrame, weights=(0.45, 0.35, 0.20)) -> np.ndarray:
    m_xgb, m_hgb, m_rf = models
    p1 = m_xgb.predict_proba(X)[:, 1]
    p2 = m_hgb.predict_proba(X)[:, 1]
    p3 = m_rf.predict_proba(X)[:, 1]
    return weights[0] * p1 + weights[1] * p2 + weights[2] * p3


def main():
    warnings.filterwarnings("ignore")
    t0 = time.perf_counter()
    print("=" * 78)
    print(" [ORENAI MAPDA] TREINAMENTO MULTIMODAL GOIÁS & VALIDAÇÃO CEGA EM CRIXÁS")
    print("=" * 78)

    gold_arr = load_gold_targets()
    sf = shapefile.Reader(
        os.path.join(BASE_GIS, "Geoquímica", "goias_geoquimica.shp"),
        encoding="latin1",
        encodingErrors="replace",
    )
    rows = []
    for sr, rec in zip(sf.iterShapes(), sf.iterRecords()):
        if not sr.points:
            continue
        d = rec.as_dict()
        d["lon"], d["lat"] = float(sr.points[0][0]), float(sr.points[0][1])
        rows.append(d)
    df = pd.DataFrame(rows)

    dx = (df["lon"].values[:, None] - gold_arr[None, :, 0]) * 107.0
    dy = (df["lat"].values[:, None] - gold_arr[None, :, 1]) * 111.0
    df["dist_gold_km"] = np.sqrt(dx**2 + dy**2).min(axis=1)
    df["y_buffer"] = assign_gold_labels_with_buffer(
        df["dist_gold_km"].values,
        pos_radius_km=5.0,
        neg_min_radius_km=20.0,
    )
    df["y"] = (df["dist_gold_km"] <= 5.0).astype(int)

    df = build_features(df)
    df = prepare_geochem_base_features(df)

    # Spatial block ID (~0.8 deg grid) for state-wide Spatial Block CV
    df["spatial_block"] = (
        (df["lon"] / 0.8).round().astype(str) + "_" + (df["lat"] / 0.8).round().astype(str)
    )

    cx_mask = (
        (df["lon"] >= -50.5)
        & (df["lon"] <= -49.5)
        & (df["lat"] >= -15.1)
        & (df["lat"] <= -14.0)
    )
    tr_raw = df[~cx_mask].copy()
    tr_labeled = tr_raw[tr_raw["y_buffer"] != -1].copy()
    te_raw = df[cx_mask].copy()

    # Protocolo 1: ajusta CampaignRankTransformer SOMENTE no treino (sem vazamento!)
    ranker_blind = CampaignRankTransformer().fit(tr_labeled)
    tr_df = ranker_blind.transform(tr_labeled)
    te_df = ranker_blind.transform(te_raw)
    feature_cols = list(FEATURE_COLS)

    n_buffer_tr = int((tr_raw["y_buffer"] == -1).sum())
    print(f"[*] Total de amostras reais em Goiás: {len(df)} (Positivos <=5km Ouro: {df['y'].sum()})")
    print(
        f"[*] Treino (Goiás fora de Crixás, sem buffer 5-20km): {len(tr_df)} "
        f"(Positivos: {int((tr_df['y_buffer'] == 1).sum())}, Excluídos no buffer: {n_buffer_tr})"
    )
    print(
        f"[*] Teste Cego (Município Crixás):   {len(te_df)} "
        f"(Positivos: {te_df['y'].sum()}, base_rate={te_df['y'].mean()*100:.1f}%)"
    )
    print(f"[*] Total de features multimodais:   {len(feature_cols)}")

    # Protocolo 1: Treinar fora de Crixás (sem zona de buffer), testar cego em Crixás
    models_blind = fit_stacking_ensemble(tr_df[feature_cols], tr_df["y_buffer"].values)
    probs_xgb = models_blind[0].predict_proba(te_df[feature_cols])[:, 1]
    probs_hgb = models_blind[1].predict_proba(te_df[feature_cols])[:, 1]
    probs_rf = models_blind[2].predict_proba(te_df[feature_cols])[:, 1]
    probs_ens = predict_stacking(models_blind, te_df[feature_cols])

    print("\n--- [PROTOCOLO 1] TESTE CEGO EM CRIXÁS (ZERO AMOSTRAS DE CRIXÁS NO TREINO) ---")
    br = te_df["y"].mean()
    for m_name, p in [
        ("XGBoost Regularizado", probs_xgb),
        ("HistGradientBoosting", probs_hgb),
        ("RandomForest Balanceado", probs_rf),
        ("MAPDA Ensemble (Stack)", probs_ens),
    ]:
        auc = roc_auc_score(te_df["y"], p)
        ap = average_precision_score(te_df["y"], p)
        ranked = te_df.assign(prob=p).sort_values("prob", ascending=False)
        t20 = int(ranked.head(20)["y"].sum())
        t50 = int(ranked.head(50)["y"].sum())
        t100 = int(ranked.head(100)["y"].sum())
        print(
            f"  {m_name:24s} | ROC-AUC={auc:.4f} | PR-AUC={ap:.4f} "
            f"| Top20={t20}/20 ({t20/20/br:.2f}x) | Top50={t50}/50 ({t50/50/br:.2f}x) "
            f"| Top100={t100}/100 ({t100/100/br:.2f}x)"
        )

    # Protocolo 2: Spatial Block 5-Fold CV em TODO Goiás com fit do ranker POR FOLD (zero leakage)
    gkf = GroupKFold(n_splits=5)
    cv_probs = np.full(len(df), np.nan, dtype=float)
    for tr_idx, va_idx in gkf.split(df, df["y"].values, groups=df["spatial_block"].values):
        fold_tr_raw = df.iloc[tr_idx]
        fold_tr_labeled = fold_tr_raw[fold_tr_raw["y_buffer"] != -1].copy()
        fold_va_raw = df.iloc[va_idx].copy()

        fold_ranker = CampaignRankTransformer().fit(fold_tr_labeled)
        fold_tr = fold_ranker.transform(fold_tr_labeled)
        fold_va = fold_ranker.transform(fold_va_raw)

        y_fold_tr = fold_tr["y_buffer"].values
        pw_fold = (len(y_fold_tr) - y_fold_tr.sum()) / max(y_fold_tr.sum(), 1)
        fold_xgb = xgb.XGBClassifier(
            n_estimators=220,
            max_depth=3,
            learning_rate=0.04,
            min_child_weight=25,
            reg_lambda=5.0,
            subsample=0.8,
            colsample_bytree=0.7,
            scale_pos_weight=pw_fold,
            random_state=42,
            n_jobs=-1,
        )
        fold_xgb.fit(fold_tr[feature_cols], y_fold_tr)
        cv_probs[va_idx] = fold_xgb.predict_proba(fold_va[feature_cols])[:, 1]

    cv_auc = roc_auc_score(df["y"], cv_probs)
    cv_ap = average_precision_score(df["y"], cv_probs)
    labeled_mask = (df["y_buffer"] != -1).to_numpy()
    cv_auc_no_buf = roc_auc_score(df.loc[labeled_mask, "y_buffer"], cv_probs[labeled_mask])
    cv_ap_no_buf = average_precision_score(df.loc[labeled_mask, "y_buffer"], cv_probs[labeled_mask])
    print(f"\n--- [PROTOCOLO 2] SPATIAL BLOCK 5-FOLD CV EM TODO GOIÁS (n={len(df)}) ---")
    print(f"  XGBoost Spatial Block CV (completo)  | ROC-AUC={cv_auc:.4f} | PR-AUC={cv_ap:.4f}")
    print(f"  XGBoost Spatial Block CV (sem buffer)| ROC-AUC={cv_auc_no_buf:.4f} | PR-AUC={cv_ap_no_buf:.4f}")

    # Explicabilidade TreeSHAP nos Top-5 alvos preditos de Crixás (usando modelo cego!)
    explainer = shap.TreeExplainer(models_blind[0])
    te_ranked = te_df.assign(prob=probs_ens).sort_values("prob", ascending=False).copy()
    sv = explainer.shap_values(te_ranked[feature_cols])

    shap_top3_labels = []
    for i in range(len(te_ranked)):
        row_sv = sv[i]
        pairs = sorted(zip(feature_cols, row_sv), key=lambda x: -x[1])[:3]
        clean_names = [
            k.replace("_pct_fonte", "")
            .replace("_pct_lito", "(lito)")
            .replace("dist_greenstone_km", "Greenstone")
            .replace("dist_shear_km", "Cisalh.")
            .replace("dist_fault_km", "Falha")
            .replace("is_arqueano", "Arqueano")
            for k, _ in pairs
        ]
        shap_top3_labels.append("/".join(clean_names))
    te_ranked["fatores_shap"] = shap_top3_labels

    print("\n--- [TOP 10 ALVOS PREDITOS EM CRIXÁS PELO MODELO TREINADO FORA DE CRIXÁS] ---")
    for rank_i, (_, r) in enumerate(te_ranked.head(10).iterrows(), 1):
        print(
            f"  #{rank_i:02d} {r['AMOSTRA']:14s} | Prob={r['prob']*100:5.1f}% | DistOuroReal={r['dist_gold_km']:5.2f}km (Hit={r['y']}) "
            f"| Lito={str(r['unidade_litologica'])[:28]:28s} | SHAP: {r['fatores_shap']}"
        )

    # Salvar modelo final (treinado em Goiás rotulado sem buffer) + predições cegas de Crixás para o MVP
    models_dir = os.path.join(ROOT, "experiments", "models")
    os.makedirs(models_dir, exist_ok=True)
    full_labeled = df[df["y_buffer"] != -1].copy()
    final_ranker = CampaignRankTransformer().fit(full_labeled)
    full_transformed = final_ranker.transform(full_labeled)
    final_models = fit_stacking_ensemble(full_transformed[feature_cols], full_transformed["y_buffer"].values)
    bundle = {
        "models": final_models,
        "feature_cols": feature_cols,
        "rank_transformer": final_ranker,
        "label_buffer_km": {"pos_radius_km": 5.0, "neg_min_radius_km": 20.0},
        "metrics_blind_crixas": {
            "roc_auc": round(float(roc_auc_score(te_df["y"], probs_ens)), 4),
            "pr_auc": round(float(average_precision_score(te_df["y"], probs_ens)), 4),
            "top50_hits": int(te_ranked.head(50)["y"].sum()),
            "top100_hits": int(te_ranked.head(100)["y"].sum()),
            "base_rate": round(float(br), 4),
        },
        "metrics_spatial_block_cv": {
            "roc_auc": round(float(cv_auc), 4),
            "pr_auc": round(float(cv_ap), 4),
            "roc_auc_no_buffer": round(float(cv_auc_no_buf), 4),
            "pr_auc_no_buffer": round(float(cv_ap_no_buf), 4),
        },
    }
    model_path = os.path.join(models_dir, "orenai_mapda_goias_gold.joblib")
    joblib.dump(bundle, model_path)

    # Exportar top 250 amostras preditas cegamente em Crixás para o MVP web
    export_df = pd.DataFrame(
        {
            "sample_id": te_ranked["AMOSTRA"],
            "fonte_campanha": te_ranked["FONTE"],
            "unidade_litologica": te_ranked["unidade_litologica"],
            "latitude": te_ranked["lat"].round(5),
            "longitude": te_ranked["lon"].round(5),
            "cu_mgkg": te_ranked["CU"],
            "zn_mgkg": te_ranked["ZN"],
            "pb_mgkg": te_ranked["PB"],
            "ni_mgkg": te_ranked["NI"],
            "co_mgkg": te_ranked["CO"],
            "fe_pct": te_ranked["FE"],
            "mn_mgkg": te_ranked["MN"],
            "ag_mgkg": te_ranked["AG"],
            "dist_falha_km": te_ranked["dist_fault_km"],
            "dist_ouro_real_km": te_ranked["dist_gold_km"].round(2),
            "alvo_ouro_real_5km": te_ranked["y"],
            "score_anomalia_mapda": np.round(te_ranked["prob"] * 100.0, 1),
            "fatores_dominantes": te_ranked["fatores_shap"],
        }
    ).head(250)

    for rel_dir in [os.path.join("mvp", "demo-data"), os.path.join("Modelo De MVP", "extracted_mvp", "demo-data")]:
        out_dir = os.path.join(ROOT, rel_dir)
        os.makedirs(out_dir, exist_ok=True)
        export_df.to_csv(os.path.join(out_dir, "orenai-crixas-modelo-predicoes-real.csv"), index=False, encoding="utf-8")

    print("-" * 78)
    print(f" [OK] Modelo salvo em: {model_path}")
    print(
        f" [OK] Predições cegas de Crixás salvas em mvp/demo-data/orenai-crixas-modelo-predicoes-real.csv "
        f"({len(export_df)} pts)"
    )
    print(f" [OK] Tempo total de execução: {time.perf_counter() - t0:.1f}s")
    print("=" * 78)


if __name__ == "__main__":
    main()
