"""Engenharia de atributos espaciais e geoquimicos para o motor MAPDA."""

from __future__ import annotations

import os
from typing import Optional, Tuple

import numpy as np
import pandas as pd

BASE_ELEMENTS = [
    "CU", "PB", "ZN", "NI", "CO", "CR", "FE", "MN",
    "AG", "BI", "MO", "V", "BA", "SR", "Y", "ZR",
]

RAW_TO_NORM_COLS = BASE_ELEMENTS + [
    "cu_zn_ratio",
    "ni_cr_ratio",
    "fe_mn_ratio",
    "ag_cu_ratio",
    "chalcophile_idx",
    "mafic_idx",
]

LITO_PCT_COLS = [
    "CU", "PB", "ZN", "NI", "CO", "FE", "MN",
    "AG", "BI", "MO", "chalcophile_idx",
]

STRUCT_GEO_COLS = [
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

DEFAULT_FEATURE_COLS = (
    [f"{c}_pct_fonte" for c in RAW_TO_NORM_COLS]
    + [f"{c}_pct_lito" for c in LITO_PCT_COLS]
    + STRUCT_GEO_COLS
)

# Mapeamento de aliases de entrada (MVP CSVs / GeoBank / SGB) para colunas canonicas
COLUMN_ALIASES = {
    "CU": ["CU", "cu_mgkg", "cu_ppm", "Cu"],
    "PB": ["PB", "pb_mgkg", "pb_ppm", "Pb"],
    "ZN": ["ZN", "zn_mgkg", "zn_ppm", "Zn"],
    "NI": ["NI", "ni_mgkg", "ni_ppm", "Ni"],
    "CO": ["CO", "co_mgkg", "co_ppm", "Co"],
    "CR": ["CR", "cr_mgkg", "cr_ppm", "Cr"],
    "FE": ["FE", "fe_pct", "Fe"],
    "MN": ["MN", "mn_mgkg", "mn_ppm", "Mn"],
    "AG": ["AG", "ag_mgkg", "ag_ppm", "Ag"],
    "BI": ["BI", "bi_mgkg", "bi_ppm", "Bi"],
    "MO": ["MO", "mo_mgkg", "mo_ppm", "Mo"],
    "V": ["V", "v_mgkg", "v_ppm"],
    "BA": ["BA", "ba_mgkg", "ba_ppm"],
    "SR": ["SR", "sr_mgkg", "sr_ppm"],
    "Y": ["Y", "y_mgkg", "y_ppm"],
    "ZR": ["ZR", "zr_mgkg", "zr_ppm"],
    "AU": ["AU", "au_ppb", "au_mgkg", "Au"],
}


def _resolve_numeric_series(df: pd.DataFrame, candidates: list[str]) -> pd.Series:
    """Retorna a primeira coluna candidata encontrada convertida para float, ou zeros."""
    for col in candidates:
        if col in df.columns:
            return pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    return pd.Series(0.0, index=df.index, dtype=float)


def standardize_geochem_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Padroniza coordenadas, campanha (FONTE), litologia e elementos geoquimicos."""
    out = df.copy()

    if "lat" not in out.columns and "latitude" in out.columns:
        out["lat"] = pd.to_numeric(out["latitude"], errors="coerce")
    if "lon" not in out.columns and "longitude" in out.columns:
        out["lon"] = pd.to_numeric(out["longitude"], errors="coerce")

    if "FONTE" not in out.columns:
        if "fonte_campanha" in out.columns:
            out["FONTE"] = out["fonte_campanha"].fillna("PADRAO").astype(str)
        elif "projeto" in out.columns:
            out["FONTE"] = out["projeto"].fillna("PADRAO").astype(str)
        else:
            out["FONTE"] = "PADRAO"

    if "unidade_litologica" not in out.columns:
        out["unidade_litologica"] = "N/D"
    else:
        out["unidade_litologica"] = out["unidade_litologica"].fillna("N/D").astype(str)

    if "classe_litologica" not in out.columns:
        out["classe_litologica"] = "Outro"
    else:
        out["classe_litologica"] = out["classe_litologica"].fillna("Outro").astype(str)

    for canonical, aliases in COLUMN_ALIASES.items():
        out[canonical] = _resolve_numeric_series(out, aliases)

    return out


def _infer_litotype_flags_from_text(text: str) -> dict[str, int]:
    """Infere flags geologicas basicas a partir do texto de unidade/classe litologica."""
    txt = (text or "").lower()
    return {
        "is_arqueano": int("arqueano" in txt or "rio vermelho" in txt or "crixás" in txt or "crixas" in txt),
        "is_paleoproterozoico": int("paleoproter" in txt),
        "is_proterozoico": int("proteroz" in txt),
        "is_fanerozoico": int("faneroz" in txt),
        "is_metamorfica": int("metamor" in txt or "metamór" in txt or "xisto" in txt or "gnaisse" in txt),
        "is_ignea": int("ígnea" in txt or "ignea" in txt or "granit" in txt),
        "is_sedimentar": int("sedimentar" in txt),
        "has_xisto": int("xisto" in txt or "filito" in txt or "micaxisto" in txt),
        "has_metavulc_greenstone": int(
            any(k in txt for k in ("metavulc", "greenstone", "metabasalto", "komati", "anfibolito", "rio vermelho"))
        ),
        "has_maf_ultramaf": int(any(k in txt for k in ("ultramáf", "ultramaf", "peridot", "serpentin", "gabro"))),
        "has_granito_gnaisse": int(any(k in txt for k in ("granit", "tonalit", "monzogran", "gnaisse"))),
        "has_bif_ferro": int(any(k in txt for k in ("ferríf", "ferrif", "itabir", "formação ferr", "bif"))),
    }


def build_spatial_features(
    df_pts: pd.DataFrame,
    shapefiles_dir: Optional[str] = None,
) -> pd.DataFrame:
    """Calcula ou preserva features estruturais e litologicas para pontos georreferenciados.

    Quando `shapefiles_dir` existe e contem `Estrutura/goias _estrut.shp` e
    `Litologia/goias_lito.shp`, usa consulta espacial `STRtree`. Caso contrario,
    usa colunas ja presentes (ex.: `dist_falha_km`) e inferencia deterministica
    sobre `unidade_litologica` sem gerar NaNs.
    """
    out = standardize_geochem_features_input(df_pts)

    has_shapefiles = bool(
        shapefiles_dir
        and os.path.exists(os.path.join(shapefiles_dir, "Estrutura", "goias _estrut.shp"))
        and os.path.exists(os.path.join(shapefiles_dir, "Litologia", "goias_lito.shp"))
    )

    if has_shapefiles:
        return _build_spatial_features_from_shapefiles(out, shapefiles_dir)  # pragma: no cover

    # Fallback deterministico quando shapefiles pesados nao estao presentes
    if "dist_fault_km" not in out.columns:
        if "dist_falha_km" in out.columns:
            out["dist_fault_km"] = pd.to_numeric(out["dist_falha_km"], errors="coerce").fillna(5.0)
        else:
            out["dist_fault_km"] = 5.0
    if "dist_shear_km" not in out.columns:
        out["dist_shear_km"] = out["dist_fault_km"]
    if "dist_greenstone_km" not in out.columns:
        out["dist_greenstone_km"] = 5.0
    for dens_col in ("fault_density_3km", "fault_density_5km", "fault_density_10km"):
        if dens_col not in out.columns:
            out[dens_col] = 0.0

    # Preencher flags geologicas se ausentes
    missing_flags = [c for c in STRUCT_GEO_COLS if c not in out.columns]
    if missing_flags:
        inferred = [
            _infer_litotype_flags_from_text(f"{u} {c}")
            for u, c in zip(out["unidade_litologica"], out["classe_litologica"])
        ]
        inferred_df = pd.DataFrame(inferred, index=out.index)
        for col in missing_flags:
            out[col] = inferred_df[col] if col in inferred_df.columns else 0

    return out


def standardize_geochem_features_input(df: pd.DataFrame) -> pd.DataFrame:
    """Alias interno para padronizacao antes de features espaciais."""
    return standardize_geochem_columns(df)


def _build_spatial_features_from_shapefiles(df_pts: pd.DataFrame, base_gis: str) -> pd.DataFrame:  # pragma: no cover
    import shapefile
    from shapely.geometry import Point, shape
    from shapely.strtree import STRtree

    sf_est = shapefile.Reader(
        os.path.join(base_gis, "Estrutura", "goias _estrut.shp"),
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

    sf_lito = shapefile.Reader(
        os.path.join(base_gis, "Litologia", "goias_lito.shp"),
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
                    if any(k in txt for k in ["greenstone", "metavulc", "xisto", "komati", "ferríf", "crixás", "pilar"]):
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

    flag_arrays = {col: np.zeros(n, dtype=int) for col in STRUCT_GEO_COLS[6:]}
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

            flag_arrays["is_arqueano"][idx] = int("arqueano" in eon or "arqueano" in era)
            flag_arrays["is_paleoproterozoico"][idx] = int("paleoproter" in era)
            flag_arrays["is_proterozoico"][idx] = int("proteroz" in eon)
            flag_arrays["is_fanerozoico"][idx] = int("faneroz" in eon)
            flag_arrays["is_metamorfica"][idx] = int("metamor" in classe or "metamór" in classe)
            flag_arrays["is_ignea"][idx] = int("ígnea" in classe or "ignea" in classe)
            flag_arrays["is_sedimentar"][idx] = int("sedimentar" in classe)
            flag_arrays["has_xisto"][idx] = int("xisto" in txt or "filito" in txt or "micaxisto" in txt)
            flag_arrays["has_metavulc_greenstone"][idx] = int(
                "metavulc" in txt or "greenstone" in txt or "metabasalto" in txt or "komati" in txt or "anfibolito" in txt
            )
            flag_arrays["has_maf_ultramaf"][idx] = int(
                "ultramáf" in txt or "peridot" in txt or "serpentin" in txt or "gabro" in txt or "máf" in txt
            )
            flag_arrays["has_granito_gnaisse"][idx] = int(
                "granit" in txt or "tonalit" in txt or "monzogran" in txt or "gnaisse" in txt
            )
            flag_arrays["has_bif_ferro"][idx] = int("ferríf" in txt or "itabir" in txt or "formação ferr" in txt)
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
    for col, arr in flag_arrays.items():
        out[col] = arr
    out["unidade_litologica"] = lito_names
    out["classe_litologica"] = lito_classes
    return out


def engineer_geochem_features(df: pd.DataFrame) -> Tuple[pd.DataFrame, list[str]]:
    """Calcula razoes pathfinder e normalizacoes por campanha e litologia."""
    out = standardize_geochem_columns(df)

    out["cu_zn_ratio"] = out["CU"] / (out["ZN"] + 1.0)
    out["ni_cr_ratio"] = out["NI"] / (out["CR"] + 1.0)
    out["fe_mn_ratio"] = (out["FE"] * 1000.0) / (out["MN"] + 1.0)
    out["ag_cu_ratio"] = out["AG"] / (out["CU"] + 1.0)
    out["chalcophile_idx"] = (
        np.log1p(out["CU"].clip(lower=0.0))
        + np.log1p(out["PB"].clip(lower=0.0))
        + np.log1p(out["ZN"].clip(lower=0.0))
        + np.log1p((out["AG"].clip(lower=0.0)) * 10.0)
    )
    out["mafic_idx"] = (
        np.log1p(out["NI"].clip(lower=0.0))
        + np.log1p(out["CR"].clip(lower=0.0))
        + np.log1p(out["CO"].clip(lower=0.0))
    )

    feature_cols: list[str] = []
    for c in RAW_TO_NORM_COLS:
        col_f = f"{c}_pct_fonte"
        out[col_f] = out.groupby("FONTE")[c].rank(pct=True).fillna(0.5)
        feature_cols.append(col_f)

    out["fonte_lito"] = out["FONTE"].astype(str) + "|" + out["classe_litologica"].astype(str)
    for c in LITO_PCT_COLS:
        col_fl = f"{c}_pct_lito"
        out[col_fl] = out.groupby("fonte_lito")[c].rank(pct=True).fillna(0.5)
        feature_cols.append(col_fl)

    feature_cols.extend(STRUCT_GEO_COLS)
    return out, feature_cols


def build_feature_matrix(
    df: pd.DataFrame,
    feature_cols: Optional[list[str]] = None,
    shapefiles_dir: Optional[str] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Pipeline completo de features retornando `(df_enriquecido, X_features)`."""
    target_cols = feature_cols or DEFAULT_FEATURE_COLS
    df_sp = build_spatial_features(df, shapefiles_dir=shapefiles_dir)
    df_feat, _ = engineer_geochem_features(df_sp)

    for col in target_cols:
        if col not in df_feat.columns:
            df_feat[col] = 0.0

    X = df_feat[target_cols].apply(pd.to_numeric, errors="coerce").fillna(0.0)
    return df_feat, X
