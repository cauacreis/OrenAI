"""Engenharia de atributos espaciais e geoquimicos para o motor MAPDA."""

from __future__ import annotations

import functools
import json
import os
from pathlib import Path
from typing import Any, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin

DEFAULT_SGB_REFERENCE_MAPS_DIR = (
    Path(__file__).resolve().parent.parent / "data" / "goias_sgb" / "reference_maps"
)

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


def _infer_litotype_flags_from_text(text: str) -> dict[str, int]:
    """Infere flags geologicas estritamente a partir de terminologia litologica/cronoestratigrafica."""
    txt = (text or "").lower()
    return {
        "is_arqueano": int("arquean" in txt),
        "is_paleoproterozoico": int("paleoproter" in txt),
        "is_proterozoico": int("proteroz" in txt),
        "is_fanerozoico": int(
            any(k in txt for k in ("faneroz", "paleozóic", "paleozoic", "mesozóic", "mesozoic", "cenozóic", "cenozoic"))
        ),
        "is_metamorfica": int(
            any(k in txt for k in ("metamor", "metamór", "xisto", "gnaisse", "filito", "anfibolito", "quartzito"))
        ),
        "is_ignea": int(any(k in txt for k in ("ígnea", "ignea", "granit", "gabro", "tonalit", "basalt", "diorit"))),
        "is_sedimentar": int(any(k in txt for k in ("sediment", "arenit", "conglomerad", "pelit", "calcár", "calcar"))),
        "has_xisto": int("xisto" in txt or "filito" in txt or "micaxisto" in txt),
        "has_metavulc_greenstone": int(
            any(k in txt for k in ("metavulc", "greenstone", "metabasalto", "komati", "anfibolito"))
        ),
        "has_maf_ultramaf": int(
            any(k in txt for k in ("ultramáf", "ultramaf", "peridot", "serpentin", "gabro", "máf", "mafica", "máfica"))
        ),
        "has_granito_gnaisse": int(any(k in txt for k in ("granit", "tonalit", "monzogran", "gnaisse"))),
        "has_bif_ferro": int(any(k in txt for k in ("ferríf", "ferrif", "itabir", "formação ferr", "formacao ferr", "bif"))),
    }


def build_spatial_features(
    df_pts: pd.DataFrame,
    shapefiles_dir: Optional[str] = None,
    reference_maps_dir: Optional[str | Path] = None,
) -> pd.DataFrame:
    """Calcula ou preserva features estruturais e litologicas para pontos georreferenciados.

    Ordem de prioridade:
    1. Quando `shapefiles_dir` existe e contem `Estrutura/goias _estrut.shp` e
       `Litologia/goias_lito.shp`, usa consulta espacial `STRtree` nos shapefiles completos.
    2. Quando `reference_maps_dir` (ou `data/goias_sgb/reference_maps/`) contem
       `sgb_estruturas_falhas_regioes.json` e `sgb_litologia_estados_regioes.json`,
       usa consulta espacial `STRtree` nos mapas SGB portateis (ideal para Docker).
    3. Caso contrario, usa colunas ja presentes (ex.: `dist_falha_km`) e inferencia
       deterministica sobre `unidade_litologica` sem gerar NaNs.
    """
    out = standardize_geochem_features_input(df_pts)

    has_shapefiles = bool(
        shapefiles_dir
        and os.path.exists(os.path.join(shapefiles_dir, "Estrutura", "goias _estrut.shp"))
        and os.path.exists(os.path.join(shapefiles_dir, "Litologia", "goias_lito.shp"))
    )

    if has_shapefiles:
        return _build_spatial_features_from_shapefiles(out, shapefiles_dir)  # pragma: no cover

    ref_dir = Path(reference_maps_dir) if reference_maps_dir is not None else DEFAULT_SGB_REFERENCE_MAPS_DIR
    est_json = ref_dir / "sgb_estruturas_falhas_regioes.json"
    lito_json = ref_dir / "sgb_litologia_estados_regioes.json"
    if est_json.exists() and lito_json.exists() and "lat" in out.columns and "lon" in out.columns:
        try:
            return _build_spatial_features_from_sgb_json(out, ref_dir)
        except Exception:
            pass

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


@functools.lru_cache(maxsize=4)
def _load_sgb_reference_trees(ref_dir_str: str) -> dict[str, Any]:
    """Carrega e indexa via STRtree os JSONs portateis de falhas e litologia SGB."""
    from shapely.geometry import LineString, MultiLineString, Polygon
    from shapely.strtree import STRtree

    ref_dir = Path(ref_dir_str)
    with (ref_dir / "sgb_estruturas_falhas_regioes.json").open("r", encoding="utf-8") as f:
        est_items = json.load(f)

    all_lines: list[Any] = []
    shear_lines: list[Any] = []
    for item in est_items:
        paths = item.get("paths") or []
        valid_paths = [p for p in paths if isinstance(p, list) and len(p) >= 2]
        if not valid_paths:
            continue
        geom = LineString(valid_paths[0]) if len(valid_paths) == 1 else MultiLineString(valid_paths)
        if geom.is_empty:
            continue
        all_lines.append(geom)
        tipo = str(item.get("tipo", "")).lower()
        regime = str(item.get("regime", "")).lower()
        if "cisalhamento" in tipo or "compressional" in tipo or "compressional" in regime:
            shear_lines.append(geom)

    with (ref_dir / "sgb_litologia_estados_regioes.json").open("r", encoding="utf-8") as f:
        lito_items = json.load(f)

    lito_geoms: list[Any] = []
    lito_attrs: list[dict[str, Any]] = []
    gs_geoms: list[Any] = []
    for item in lito_items:
        ring = item.get("ring") or []
        if not isinstance(ring, list) or len(ring) < 3:
            continue
        try:
            poly = Polygon(ring)
            if not poly.is_valid:
                poly = poly.buffer(0)
            if poly.is_empty:
                continue
        except Exception:
            continue
        lito_geoms.append(poly)
        lito_attrs.append(item)
        txt = f"{item.get('nome', '')} {item.get('litotipos', '')}".lower()
        if any(k in txt for k in GREENSTONE_LITHOLOGY_KEYWORDS):
            gs_geoms.append(poly)

    return {
        "all_lines": all_lines,
        "shear_lines": shear_lines,
        "fault_tree": STRtree(all_lines) if all_lines else None,
        "shear_tree": STRtree(shear_lines) if shear_lines else None,
        "lito_geoms": lito_geoms,
        "lito_attrs": lito_attrs,
        "lito_tree": STRtree(lito_geoms) if lito_geoms else None,
        "gs_geoms": gs_geoms,
        "gs_tree": STRtree(gs_geoms) if gs_geoms else None,
    }


def _build_spatial_features_from_sgb_json(df_pts: pd.DataFrame, ref_dir: Path) -> pd.DataFrame:
    """Computa distancias estruturais, densidade de falhas e flags litologicas via SGB JSON."""
    from shapely.geometry import Point

    trees = _load_sgb_reference_trees(str(ref_dir.resolve()))
    all_lines = trees["all_lines"]
    shear_lines = trees["shear_lines"]
    fault_tree = trees["fault_tree"]
    shear_tree = trees["shear_tree"]
    lito_geoms = trees["lito_geoms"]
    lito_attrs = trees["lito_attrs"]
    lito_tree = trees["lito_tree"]
    gs_geoms = trees["gs_geoms"]
    gs_tree = trees["gs_tree"]

    n = len(df_pts)
    dist_fault = np.full(n, 5.0)
    dist_shear = np.full(n, 5.0)
    dist_gs = np.full(n, 5.0)
    dens_3km = np.zeros(n)
    dens_5km = np.zeros(n)
    dens_10km = np.zeros(n)

    flag_arrays = {col: np.zeros(n, dtype=int) for col in STRUCT_GEO_COLS[6:]}
    lito_names: list[str] = []
    lito_classes: list[str] = []
    deg_3km, deg_5km, deg_10km = 3.0 / 110.0, 5.0 / 110.0, 10.0 / 110.0

    lats = pd.to_numeric(df_pts["lat"], errors="coerce").values
    lons = pd.to_numeric(df_pts["lon"], errors="coerce").values
    orig_units = df_pts["unidade_litologica"].tolist()
    orig_classes = df_pts["classe_litologica"].tolist()

    for idx, (lon, lat) in enumerate(zip(lons, lats)):
        if np.isnan(lon) or np.isnan(lat):
            inferred = _infer_litotype_flags_from_text(f"{orig_units[idx]} {orig_classes[idx]}")
            for col in flag_arrays:
                flag_arrays[col][idx] = inferred.get(col, 0)
            lito_names.append(orig_units[idx])
            lito_classes.append(orig_classes[idx])
            continue

        pt = Point(float(lon), float(lat))
        if fault_tree is not None:
            nf = fault_tree.nearest(pt)
            if nf is not None:
                dist_fault[idx] = min(100.0, pt.distance(all_lines[nf]) * 110.0)
            dens_3km[idx] = len(fault_tree.query(pt.buffer(deg_3km)))
            dens_5km[idx] = len(fault_tree.query(pt.buffer(deg_5km)))
            dens_10km[idx] = len(fault_tree.query(pt.buffer(deg_10km)))

        if shear_tree is not None:
            ns = shear_tree.nearest(pt)
            if ns is not None:
                dist_shear[idx] = min(100.0, pt.distance(shear_lines[ns]) * 110.0)
        else:
            dist_shear[idx] = dist_fault[idx]

        if gs_tree is not None:
            ng = gs_tree.nearest(pt)
            if ng is not None:
                dist_gs[idx] = min(100.0, pt.distance(gs_geoms[ng]) * 110.0)

        matched = None
        if lito_tree is not None:
            for c_idx in lito_tree.query(pt):
                if lito_geoms[c_idx].contains(pt):
                    matched = lito_attrs[c_idx]
                    break

        if matched:
            era = str(matched.get("era_max", "")).lower()
            nome = str(matched.get("nome", "")).strip()
            lito = str(matched.get("litotipos", "")).strip()
            amb = str(matched.get("ambiente_tectonico", "")).strip()
            txt = f"{nome} {lito} {amb}".lower()

            flag_arrays["is_arqueano"][idx] = int("arqueano" in era)
            flag_arrays["is_paleoproterozoico"][idx] = int("paleoproter" in era)
            flag_arrays["is_proterozoico"][idx] = int("proteroz" in era)
            flag_arrays["is_fanerozoico"][idx] = int(
                any(k in era for k in ("faneroz", "paleozóico", "paleozoico", "mesozóico", "mesozoico", "cenozóico", "cenozoico"))
            )
            inferred = _infer_litotype_flags_from_text(txt)
            for col in STRUCT_GEO_COLS[10:]:
                flag_arrays[col][idx] = inferred.get(col, 0)

            lito_names.append(nome if nome else orig_units[idx])
            if flag_arrays["is_metamorfica"][idx]:
                lito_classes.append("Metamórfica")
            elif flag_arrays["is_ignea"][idx]:
                lito_classes.append("Ígnea")
            elif flag_arrays["is_sedimentar"][idx]:
                lito_classes.append("Sedimentar")
            else:
                lito_classes.append(orig_classes[idx])
        else:
            inferred = _infer_litotype_flags_from_text(f"{orig_units[idx]} {orig_classes[idx]}")
            for col in flag_arrays:
                flag_arrays[col][idx] = inferred.get(col, 0)
            lito_names.append(orig_units[idx])
            lito_classes.append(orig_classes[idx])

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
    out["spatial_source"] = "sgb_reference_maps"
    return out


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
    reference_maps_dir: Optional[str | Path] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Pipeline completo de features retornando `(df_enriquecido, X_features)`."""
    target_cols = feature_cols or DEFAULT_FEATURE_COLS
    df_sp = build_spatial_features(
        df,
        shapefiles_dir=shapefiles_dir,
        reference_maps_dir=reference_maps_dir,
    )
    df_feat, _ = engineer_geochem_features(df_sp)

    for col in target_cols:
        if col not in df_feat.columns:
            df_feat[col] = 0.0

    X = df_feat[target_cols].apply(pd.to_numeric, errors="coerce").fillna(0.0)
    return df_feat, X


class CampaignRankTransformer(BaseEstimator, TransformerMixin):
    """Normalizador ECDF empírico por campanha/grupo sem vazamento entre treino e teste.

    Durante `fit(train_df)`, armazena distribuições ordenadas apenas de valores finitos do
    conjunto de treino por grupo e globalmente. Em `transform(df)`, projeta novos valores
    usando `np.searchsorted` (percentil empírico mid-rank em `[0, 1]`), recorrendo à ECDF
    global de treino para grupos inéditos e preservando `np.nan` para ensaios ausentes.
    """

    def __init__(
        self,
        group_col: str = "FONTE",
        value_cols: list[str] | None = None,
        suffix: str = "_pct_fonte",
        secondary_group_col: str | None = "fonte_lito",
        secondary_value_cols: list[str] | None = None,
        secondary_suffix: str = "_pct_lito",
    ) -> None:
        self.group_col = group_col
        self.value_cols = value_cols
        self.suffix = suffix
        self.secondary_group_col = secondary_group_col
        self.secondary_value_cols = secondary_value_cols
        self.secondary_suffix = secondary_suffix

        self._fitted_primary_cols: list[str] = []
        self._fitted_secondary_cols: list[str] = []
        self._primary_group_ecdfs: dict[str, dict[str, np.ndarray]] = {}
        self._primary_global_ecdfs: dict[str, np.ndarray] = {}
        self._secondary_group_ecdfs: dict[str, dict[str, np.ndarray]] = {}
        self._secondary_global_ecdfs: dict[str, np.ndarray] = {}
        self._is_fitted: bool = False

    @staticmethod
    def _ecdf_lookup(values: np.ndarray, ref_sorted: np.ndarray) -> np.ndarray:
        out = np.full(values.shape, np.nan, dtype=float)
        if ref_sorted.size == 0:
            return out
        finite_mask = np.isfinite(values)
        if not np.any(finite_mask):
            return out
        valid_vals = values[finite_mask]
        left = np.searchsorted(ref_sorted, valid_vals, side="left")
        right = np.searchsorted(ref_sorted, valid_vals, side="right")
        out[finite_mask] = (left + right) / (2.0 * float(ref_sorted.size))
        return out

    @staticmethod
    def _fit_group_table(
        train_df: pd.DataFrame,
        group_col: str,
        cols: list[str],
    ) -> tuple[dict[str, dict[str, np.ndarray]], dict[str, np.ndarray]]:
        group_ecdfs: dict[str, dict[str, np.ndarray]] = {}
        global_ecdfs: dict[str, np.ndarray] = {}
        groups = train_df[group_col].fillna("__MISSING__").astype(str).to_numpy()

        for col in cols:
            arr = pd.to_numeric(train_df[col], errors="coerce").to_numpy(dtype=float)
            finite_all = arr[np.isfinite(arr)]
            global_ecdfs[col] = np.sort(finite_all).copy()

            per_grp: dict[str, np.ndarray] = {}
            for grp_val in np.unique(groups):
                grp_arr = arr[groups == grp_val]
                grp_finite = grp_arr[np.isfinite(grp_arr)]
                if grp_finite.size > 0:
                    per_grp[str(grp_val)] = np.sort(grp_finite).copy()
            group_ecdfs[col] = per_grp

        return group_ecdfs, global_ecdfs

    def _transform_group_table(
        self,
        df: pd.DataFrame,
        group_col: str,
        cols: list[str],
        suffix: str,
        group_ecdfs: dict[str, dict[str, np.ndarray]],
        global_ecdfs: dict[str, np.ndarray],
        out: pd.DataFrame,
    ) -> None:
        groups = df[group_col].fillna("__MISSING__").astype(str).to_numpy()
        unique_groups = np.unique(groups)

        for col in cols:
            arr = pd.to_numeric(df[col], errors="coerce").to_numpy(dtype=float)
            pct = np.full(len(df), np.nan, dtype=float)
            per_grp = group_ecdfs[col]
            global_ref = global_ecdfs[col]

            for grp_val in unique_groups:
                mask = groups == grp_val
                ref = per_grp.get(str(grp_val), global_ref)
                pct[mask] = self._ecdf_lookup(arr[mask], ref)

            out[f"{col}{suffix}"] = pct

    def fit(self, train_df: pd.DataFrame, y: Any = None) -> CampaignRankTransformer:
        if self.group_col not in train_df.columns:
            raise KeyError(f"Coluna de grupo '{self.group_col}' ausente no DataFrame de treino.")

        if self.value_cols is not None:
            primary_cols = list(self.value_cols)
        else:
            primary_cols = [c for c in RAW_TO_NORM_COLS if c in train_df.columns]

        self._fitted_primary_cols = primary_cols
        self._primary_group_ecdfs, self._primary_global_ecdfs = self._fit_group_table(
            train_df, self.group_col, primary_cols
        )

        use_secondary = (
            self.secondary_group_col is not None
            and self.secondary_group_col in train_df.columns
            and (self.secondary_value_cols is not None or self.value_cols is None)
        )
        if use_secondary:
            sec_cols = (
                list(self.secondary_value_cols)
                if self.secondary_value_cols is not None
                else [c for c in LITO_PCT_COLS if c in train_df.columns]
            )
            self._fitted_secondary_cols = sec_cols
            self._secondary_group_ecdfs, self._secondary_global_ecdfs = self._fit_group_table(
                train_df, str(self.secondary_group_col), sec_cols
            )
        else:
            self._fitted_secondary_cols = []
            self._secondary_group_ecdfs = {}
            self._secondary_global_ecdfs = {}

        self._is_fitted = True
        return self

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        if not self._is_fitted:
            raise RuntimeError("CampaignRankTransformer precisa ser ajustado via fit(train_df) antes de transform().")

        out = df.copy()
        self._transform_group_table(
            out,
            self.group_col,
            self._fitted_primary_cols,
            self.suffix,
            self._primary_group_ecdfs,
            self._primary_global_ecdfs,
            out,
        )
        if self._fitted_secondary_cols and self.secondary_group_col is not None:
            if self.secondary_group_col not in out.columns and "FONTE" in out.columns and "classe_litologica" in out.columns:
                out[self.secondary_group_col] = (
                    out["FONTE"].astype(str) + "|" + out["classe_litologica"].astype(str)
                )
            self._transform_group_table(
                out,
                self.secondary_group_col,
                self._fitted_secondary_cols,
                self.secondary_suffix,
                self._secondary_group_ecdfs,
                self._secondary_global_ecdfs,
                out,
            )
        return out
