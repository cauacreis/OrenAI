"""Camada de inferência MAPDA + TreeSHAP desacoplada para a API OrenAI."""

from __future__ import annotations

import csv
import importlib
import io
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import shap

from backend.config import get_settings

logger = logging.getLogger(__name__)

PRECOMPUTED_SHAP_WARNING = (
    "Modo pré-computado (score do CSV): contribuições SHAP são aproximações ilustrativas, "
    "não recalculadas via TreeSHAP."
)

_BASE_ELEMS = ["CU", "PB", "ZN", "NI", "CO", "CR", "FE", "MN", "AG", "BI", "MO", "V", "BA", "SR", "Y", "ZR"]
_ELEM_ALIASES: dict[str, tuple[str, ...]] = {
    "CU": ("cu_mgkg", "cu_ppm", "cu"),
    "PB": ("pb_mgkg", "pb_ppm", "pb"),
    "ZN": ("zn_mgkg", "zn_ppm", "zn"),
    "NI": ("ni_mgkg", "ni_ppm", "ni"),
    "CO": ("co_mgkg", "co_ppm", "co"),
    "CR": ("cr_mgkg", "cr_ppm", "cr"),
    "FE": ("fe_pct", "fe"),
    "MN": ("mn_mgkg", "mn_ppm", "mn"),
    "AG": ("ag_mgkg", "ag_ppm", "ag"),
    "BI": ("bi_mgkg", "bi_ppm", "bi"),
    "MO": ("mo_mgkg", "mo_ppm", "mo"),
    "V": ("v_mgkg", "v_ppm", "v"),
    "BA": ("ba_mgkg", "ba_ppm", "ba"),
    "SR": ("sr_mgkg", "sr_ppm", "sr"),
    "Y": ("y_mgkg", "y_ppm", "y"),
    "ZR": ("zr_mgkg", "zr_ppm", "zr"),
    "AU": ("au_ppb", "au_ppm", "au"),
    "AS": ("as_ppm", "as_mgkg", "as"),
}


class PredictionValidationError(ValueError):
    """Erro de validação de entrada com mensagem em português para HTTP 422."""


@lru_cache(maxsize=2)
def _load_bundle(model_path_str: str) -> dict[str, Any] | None:
    path = Path(model_path_str)
    if not path.exists():
        logger.warning("Modelo joblib não encontrado em %s", path)
        return None
    return joblib.load(path)


def is_model_available() -> bool:
    """Indica se o bundle MAPDA treinado está acessível em disco."""
    return _load_bundle(str(get_settings().model_path)) is not None


def is_mapda_package_available() -> bool:
    """Verifica se o pacote modular `mapda.inference` (TASK-G1) já está instalado."""
    try:
        mod = importlib.import_module("mapda.inference")
        return callable(getattr(mod, "predict_samples", None))
    except ImportError:
        return False


def _clean_feature_label(name: str) -> str:
    return (
        name.replace("_pct_fonte", "")
        .replace("_pct_lito", "(lito)")
        .replace("dist_greenstone_km", "Greenstone")
        .replace("dist_shear_km", "Cisalh.")
        .replace("dist_fault_km", "Falha")
        .replace("is_arqueano", "Arqueano")
    )


def _decode_csv_bytes(raw_bytes: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "latin1"):
        try:
            return raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise PredictionValidationError("Não foi possível decodificar o CSV em UTF-8 ou Latin-1.")


def parse_csv_rows(raw_bytes: bytes) -> list[dict[str, Any]]:
    """Converte bytes CSV (`,` ou `;`, decimal PT-BR, `<LD` e UTM -> WGS84) via mapda.parsers."""
    text = _decode_csv_bytes(raw_bytes).strip()
    if not text:
        raise PredictionValidationError("Arquivo CSV vazio.")
    try:
        parsers_mod = importlib.import_module("mapda.parsers")
        parse_nda = getattr(parsers_mod, "parse_nda_csv", None)
    except ImportError:
        parse_nda = None

    if callable(parse_nda):
        try:
            df_parsed = parse_nda(raw_bytes)
            df_clean = df_parsed.where(pd.notna(df_parsed), None)
            rows = df_clean.to_dict(orient="records")
            if not rows:
                raise PredictionValidationError("CSV contém apenas cabeçalho, sem amostras.")
            return rows
        except ValueError as exc:
            raise PredictionValidationError(str(exc)) from exc

    first_line = text.splitlines()[0]
    delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if not reader.fieldnames:
        raise PredictionValidationError("Cabeçalho do CSV não encontrado.")
    rows = [{(k or "").strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items()} for row in reader]
    if not rows:
        raise PredictionValidationError("CSV contém apenas cabeçalho, sem amostras.")
    return rows


def _lookup_case_insensitive(row: dict[str, Any], candidates: tuple[str, ...]) -> Any:
    lowered = {str(k).strip().lower(): v for k, v in row.items() if k is not None}
    for cand in candidates:
        if cand in lowered and lowered[cand] not in (None, ""):
            return lowered[cand]
    return None


def _parse_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value) if np.isfinite(value) else None
    text = str(value).strip()
    if text.startswith("<"):
        try:
            return float(text[1:].replace(",", ".")) * 0.5
        except ValueError:
            return None
    try:
        parsed = float(text.replace(",", "."))
        return parsed if np.isfinite(parsed) else None
    except ValueError:
        return None


def normalize_input_rows(rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Valida lat/lon e padroniza colunas para inferência e detecção de alertas."""
    if not rows:
        raise PredictionValidationError("Nenhuma amostra enviada para análise.")

    normalized: list[dict[str, Any]] = []
    for idx, row in enumerate(rows, start=1):
        raw_lat = _lookup_case_insensitive(row, ("latitude", "lat"))
        raw_lon = _lookup_case_insensitive(row, ("longitude", "lon", "lng"))
        lat = _parse_float(raw_lat)
        lon = _parse_float(raw_lon)
        if lat is None or lon is None or not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
            raise PredictionValidationError(
                "Colunas obrigatórias ausentes ou inválidas: informe 'latitude' e 'longitude' numéricas válidas."
            )

        sid = _lookup_case_insensitive(row, ("sample_id", "amostra", "id", "codigo"))
        region = _lookup_case_insensitive(row, ("unidade_litologica", "region", "regiao", "alvo", "local"))
        fonte = _lookup_case_insensitive(row, ("fonte_campanha", "fonte", "campanha"))
        dist_fault = _parse_float(_lookup_case_insensitive(row, ("dist_falha_km", "dist_fault_km")))
        dist_gold = _parse_float(_lookup_case_insensitive(row, ("dist_ouro_real_km", "dist_gold_km")))
        pre_score = _parse_float(_lookup_case_insensitive(row, ("score_anomalia_mapda", "score")))
        raw_factors = _lookup_case_insensitive(row, ("fatores_dominantes", "fatores_shap"))

        item: dict[str, Any] = {
            "sample_id": str(sid if sid is not None else f"AM-{idx:03d}").strip()[:120] or f"AM-{idx:03d}",
            "region": str(region if region is not None else "Área importada").strip()[:180] or "Área importada",
            "latitude": lat,
            "longitude": lon,
            "FONTE": str(fonte if fonte is not None else "API_UPLOAD").strip() or "API_UPLOAD",
            "unidade_litologica": str(region if region is not None else "N/D").strip() or "N/D",
            "dist_falha_km": dist_fault,
            "dist_gold_km": dist_gold,
            "pre_score": pre_score,
            "raw_factors": str(raw_factors).strip() if raw_factors else "",
        }
        for elem, aliases in _ELEM_ALIASES.items():
            raw_val = _lookup_case_insensitive(row, aliases)
            item[elem] = _parse_float(raw_val)
        normalized.append(item)

    return pd.DataFrame(normalized)


def _engineer_model_matrix(df: pd.DataFrame, feature_cols: list[str]) -> pd.DataFrame:
    work = df.copy()
    for elem in _BASE_ELEMS + ["AU", "AS"]:
        work[elem] = pd.to_numeric(work[elem], errors="coerce").fillna(0.0)

    work["cu_zn_ratio"] = work["CU"] / (work["ZN"] + 1.0)
    work["ni_cr_ratio"] = work["NI"] / (work["CR"] + 1.0)
    work["fe_mn_ratio"] = (work["FE"] * 1000.0) / (work["MN"] + 1.0)
    work["ag_cu_ratio"] = work["AG"] / (work["CU"] + 1.0)
    work["chalcophile_idx"] = (
        np.log1p(work["CU"]) + np.log1p(work["PB"]) + np.log1p(work["ZN"]) + np.log1p(work["AG"] * 10.0)
    )
    work["mafic_idx"] = np.log1p(work["NI"]) + np.log1p(work["CR"]) + np.log1p(work["CO"])

    raw_to_norm = _BASE_ELEMS + [
        "cu_zn_ratio",
        "ni_cr_ratio",
        "fe_mn_ratio",
        "ag_cu_ratio",
        "chalcophile_idx",
        "mafic_idx",
    ]
    for col in raw_to_norm:
        work[f"{col}_pct_fonte"] = work.groupby("FONTE")[col].rank(pct=True)

    work["classe_litologica"] = "Metamorfica"
    work["fonte_lito"] = work["FONTE"].astype(str) + "|" + work["unidade_litologica"].astype(str)
    for col in ["CU", "PB", "ZN", "NI", "CO", "FE", "MN", "AG", "BI", "MO", "chalcophile_idx"]:
        work[f"{col}_pct_lito"] = work.groupby("fonte_lito")[col].rank(pct=True)

    lito_lower = work["unidade_litologica"].astype(str).str.lower()
    work["dist_fault_km"] = pd.to_numeric(work["dist_falha_km"], errors="coerce").fillna(5.0)
    work["dist_shear_km"] = work["dist_fault_km"] * 1.15
    work["dist_greenstone_km"] = np.where(
        lito_lower.str.contains("greenstone|metavulc|metabasalto|komati|anfibolito", regex=True),
        0.5,
        6.0,
    )
    work["fault_density_3km"] = np.where(work["dist_fault_km"] <= 1.5, 2.0, 1.0)
    work["fault_density_5km"] = work["fault_density_3km"] + 1.0
    work["fault_density_10km"] = work["fault_density_5km"] + 2.0

    work["is_arqueano"] = lito_lower.str.contains("arquean", regex=True).astype(int)
    work["is_paleoproterozoico"] = lito_lower.str.contains("paleoproter", regex=True).astype(int)
    work["is_proterozoico"] = lito_lower.str.contains("proteroz", regex=True).astype(int)
    work["is_fanerozoico"] = lito_lower.str.contains("faneroz|paleoz|mesoz|cenoz", regex=True).astype(int)
    work["is_metamorfica"] = lito_lower.str.contains(
        "metamor|metamór|xisto|gnaisse|filito|anfibolito|quartzito", regex=True
    ).astype(int)
    work["is_ignea"] = lito_lower.str.contains("ígnea|ignea|granit|gabro|tonalit|basalt", regex=True).astype(int)
    work["is_sedimentar"] = lito_lower.str.contains("sediment|aluvi|arenit|conglomerad", regex=True).astype(int)
    work["has_xisto"] = lito_lower.str.contains("xisto|filito|micaxisto", regex=True).astype(int)
    work["has_metavulc_greenstone"] = lito_lower.str.contains(
        "greenstone|metavulc|metabasalto|komati|anfibolito",
        regex=True,
    ).astype(int)
    work["has_maf_ultramaf"] = lito_lower.str.contains(
        "ultramaf|ultramáf|peridot|serpentin|gabro|máf|komati", regex=True
    ).astype(int)
    work["has_granito_gnaisse"] = lito_lower.str.contains("granit|gnaisse|tonalit|monzogran", regex=True).astype(int)
    work["has_bif_ferro"] = lito_lower.str.contains(
        "bif|ferríf|ferrif|itabir|formação ferr|formacao ferr", regex=True
    ).astype(int)

    for col in feature_cols:
        if col not in work.columns:
            work[col] = 0.0
    return work[feature_cols].astype(float)


def _collect_data_warnings(row: pd.Series, has_mapda_pkg: bool) -> list[str]:
    warnings: list[str] = []
    fe_val = row.get("FE")
    mn_val = row.get("MN")
    if fe_val is not None and mn_val is not None and fe_val == 0.0 and mn_val == 0.0:
        warnings.append("Fe e Mn zerados na amostra (possível dado ausente de laboratório).")
    if row.get("AU") is None and row.get("AS") is None:
        warnings.append("Amostra sem ensaio direto de Au/As.")
    if row.get("dist_falha_km") is None and not has_mapda_pkg:
        warnings.append("Sem cruzamento estrutural SGB local; distância de falha padrão aplicada.")
    return warnings


def _quartile_for_percentile(percentile: float) -> str:
    if percentile >= 75.0:
        return "Q4"
    if percentile >= 50.0:
        return "Q3"
    if percentile >= 25.0:
        return "Q2"
    return "Q1"


def _fallback_uncertainty(score: float, warnings: list[str]) -> tuple[float, str]:
    p = min(0.98, max(0.02, score / 100.0))
    entropy = -(p * np.log2(p) + (1.0 - p) * np.log2(1.0 - p))
    boost = 0.22 if any("fe e mn zerados" in w.lower() for w in warnings) else 0.0
    val = float(np.clip(0.55 * entropy + 0.12 + boost, 0.05, 0.98))
    level = "ALTA" if val >= 0.65 else "MEDIA" if val >= 0.35 else "BAIXA"
    return round(val, 4), level


def _extract_raw_features(row: pd.Series) -> dict[str, Any]:
    raw: dict[str, Any] = {
        "FONTE": str(row.get("FONTE") or "API_UPLOAD"),
        "unidade_litologica": str(row.get("unidade_litologica") or row.get("region") or "N/D"),
    }
    if row.get("dist_falha_km") is not None and pd.notna(row.get("dist_falha_km")):
        raw["dist_falha_km"] = float(row["dist_falha_km"])
    for elem in _ELEM_ALIASES:
        val = row.get(elem)
        if val is not None and pd.notna(val):
            raw[elem] = float(val)
    return raw


def _attach_market_metrics(targets: list[dict[str, Any]]) -> None:
    """Preenche percentil empírico, quartil (Q1-Q4) e fallback de incerteza."""
    if not targets:
        return
    scores = [float(t["score"]) for t in targets]
    try:
        metrics_mod = importlib.import_module("mapda.metrics")
        pcts = metrics_mod.compute_score_percentiles(scores)
    except Exception:
        pcts = (pd.Series(scores).rank(method="average", pct=True).to_numpy() * 100.0).round(2)

    for target, pct in zip(targets, pcts):
        pct_val = round(float(pct), 2)
        target["percentile"] = pct_val
        target["quartile"] = _quartile_for_percentile(pct_val)
        if "uncertainty" not in target or target["uncertainty"] is None:
            u_val, u_lvl = _fallback_uncertainty(float(target["score"]), target.get("data_warnings") or [])
            target["uncertainty"] = u_val
            target["uncertainty_level"] = u_lvl


def run_prediction(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Executa inferência MAPDA + TreeSHAP + incerteza + percentis sobre amostras validadas."""
    df = normalize_input_rows(rows)
    has_mapda_pkg = is_mapda_package_available()
    bundle = _load_bundle(str(get_settings().model_path))
    has_precomputed = df["pre_score"].notna().all()

    if has_precomputed:
        scores = np.clip(df["pre_score"].to_numpy(dtype=float), 0.0, 99.9)
        shap_lists: list[list[dict[str, Any]]] = []
        for raw_f in df["raw_factors"]:
            parts = [p.strip() for p in str(raw_f).replace("|", "/").split("/") if p.strip()][:3]
            if not parts:
                parts = ["Geoquímica", "Estrutura"]
            # Não fabricar pesos TreeSHAP sintéticos quando o score veio pré-computado no CSV
            shap_lists.append([{"feature": p, "contribution": 0.0} for p in parts])
        engine_used = "mapda_precomputed"
        model_version = "orenai_mapda_goias_gold_v1"
    elif has_mapda_pkg and bundle is not None:
        mod = importlib.import_module("mapda.inference")
        pkg_df = mod.predict_samples(df, bundle=bundle)
        if isinstance(pkg_df, dict) and "targets" in pkg_df:
            return pkg_df

        unc_by_idx: dict[Any, tuple[float, str]] = {}
        try:
            feat_mod = importlib.import_module("mapda.features")
            cal_mod = importlib.import_module("mapda.calibration")
            feature_cols = list(bundle.get("feature_cols", []))
            _, X_mat = feat_mod.build_feature_matrix(df, feature_cols=feature_cols)
            unc_df = cal_mod.compute_ensemble_uncertainty(bundle["models"], X_mat)
            for idx_val, u_row in unc_df.iterrows():
                unc_by_idx[idx_val] = (round(float(u_row["uncertainty"]), 4), str(u_row["uncertainty_level"]))
        except Exception as exc:
            logger.debug("Fallback de incerteza ativado: %s", exc)

        targets_out: list[dict[str, Any]] = []
        for idx_val, row in pkg_df.iterrows():
            score = float(row["score_anomalia_mapda"])
            raw_shap = row.get("shap_factors") or []
            breakdown = [
                {
                    "feature": str(item.get("label") or item.get("feature") or "Fator"),
                    "contribution": round(float(item.get("shap_value", 0.0)), 4),
                }
                for item in raw_shap
            ]
            factors = [item["feature"] for item in breakdown]
            confidence = "alta" if score >= 80 else "media" if score >= 65 else "baixa"
            region_val = str(row.get("region") or row.get("unidade_litologica") or "Área importada")
            u_pair = unc_by_idx.get(idx_val)
            targets_out.append(
                {
                    "sample_id": str(row["sample_id"]),
                    "region": region_val,
                    "latitude": round(float(row["latitude"]), 6),
                    "longitude": round(float(row["longitude"]), 6),
                    "score": round(score, 1),
                    "uncertainty": u_pair[0] if u_pair else None,
                    "uncertainty_level": u_pair[1] if u_pair else None,
                    "confidence": confidence,
                    "shap_factors": factors,
                    "shap_breakdown": breakdown,
                    "data_warnings": _collect_data_warnings(row, has_mapda_pkg),
                    "raw_features": _extract_raw_features(row),
                    "dist_gold_km": row.get("dist_gold_km"),
                    "status": "pendente",
                }
            )
        _attach_market_metrics(targets_out)
        targets_out.sort(key=lambda item: item["score"], reverse=True)
        return {
            "model_version": "orenai_mapda_goias_gold_v1",
            "engine": "mapda_package_ensemble",
            "targets": targets_out,
        }
    elif bundle is not None:
        feature_cols: list[str] = bundle["feature_cols"]
        m_xgb, m_hgb, m_rf = bundle["models"]
        X = _engineer_model_matrix(df, feature_cols)
        probs = (
            0.45 * m_xgb.predict_proba(X)[:, 1]
            + 0.35 * m_hgb.predict_proba(X)[:, 1]
            + 0.20 * m_rf.predict_proba(X)[:, 1]
        )
        scores = np.round(np.clip(probs * 100.0, 1.0, 99.0), 1)
        explainer = shap.TreeExplainer(m_xgb)
        sv = explainer.shap_values(X)
        if isinstance(sv, list):
            sv = sv[-1]
        shap_lists = []
        for idx in range(len(X)):
            row_sv = sv[idx]
            pairs = sorted(zip(feature_cols, row_sv), key=lambda item: abs(float(item[1])), reverse=True)[:3]
            shap_lists.append(
                [{"feature": _clean_feature_label(k), "contribution": round(float(v), 4)} for k, v in pairs]
            )
        engine_used = "mapda_joblib_ensemble"
        model_version = "orenai_mapda_goias_gold_v1"
    else:
        # Fallback determinístico caso artefato .joblib não esteja montado
        scores = np.full(len(df), 55.0)
        shap_lists = [[{"feature": "Fallback_Basico", "contribution": 0.1}] for _ in range(len(df))]
        engine_used = "fallback_heuristic"
        model_version = "fallback_v0"

    targets: list[dict[str, Any]] = []
    for idx, row in df.iterrows():
        score = float(scores[idx])
        breakdown = shap_lists[idx]
        factors = [item["feature"] for item in breakdown]
        confidence = "alta" if score >= 80 else "media" if score >= 65 else "baixa"
        warnings_list = _collect_data_warnings(row, has_mapda_pkg)
        if engine_used == "mapda_precomputed":
            warnings_list.append(PRECOMPUTED_SHAP_WARNING)
        targets.append(
            {
                "sample_id": str(row["sample_id"]),
                "region": str(row["region"]),
                "latitude": round(float(row["latitude"]), 6),
                "longitude": round(float(row["longitude"]), 6),
                "score": round(score, 1),
                "confidence": confidence,
                "shap_factors": factors,
                "shap_breakdown": breakdown,
                "data_warnings": warnings_list,
                "raw_features": _extract_raw_features(row),
                "dist_gold_km": row.get("dist_gold_km"),
                "status": "pendente",
            }
        )

    _attach_market_metrics(targets)
    targets.sort(key=lambda item: item["score"], reverse=True)
    return {
        "model_version": model_version,
        "engine": engine_used,
        "targets": targets,
    }
