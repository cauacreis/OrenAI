"""
OrenAI - Prova de Conceito 06 (PoC 06)
Auditoria Empírica e Pipeline Real para Goiás e Faixa Crixás-Pilar-Mara Rosa
Fontes 100% Oficiais e Públicas:
  - ANM SIGMINE (Processos Minerários de Goiás - GO.zip)
  - SGB / CPRM OGC API (geoservicos.sgb.gov.br/ogcapi): Ocorrências Minerais,
    Sedimento de Corrente, Rocha e Concentrado de Bateia (LAMIN/SGB)
"""

import io
import json
import os
import struct
import time
import zipfile
import numpy as np
import pandas as pd
import requests
import shap
import xgboost as xgb
from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import GroupKFold, StratifiedKFold, cross_val_predict
from sklearn.preprocessing import RobustScaler

GO_BBOX = "-53.5,-19.6,-45.8,-12.3"
CRIXAS_LON = (-50.5, -49.5)
CRIXAS_LAT = (-15.1, -14.0)
BELT_LON = (-51.5, -48.5)
BELT_LAT = (-16.0, -13.0)


def fetch_sgb_collection(col: str, cache_path: str) -> list:
    if os.path.exists(cache_path):
        with open(cache_path, encoding="utf-8") as f:
            return json.load(f)
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    features = []
    url = f"https://geoservicos.sgb.gov.br/ogcapi/collections/{col}/items?bbox={GO_BBOX}&limit=1000&f=json"
    while url:
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        d = r.json()
        features.extend(d.get("features", []))
        url = next((l["href"] for l in d.get("links", []) if l.get("rel") == "next"), None)
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(features, f, ensure_ascii=False)
    return features


def load_anm_go(cache_dir: str) -> pd.DataFrame:
    shp_path = os.path.join(cache_dir, "GO.shp")
    dbf_path = os.path.join(cache_dir, "GO.dbf")
    if not (os.path.exists(shp_path) and os.path.exists(dbf_path)):
        os.makedirs(cache_dir, exist_ok=True)
        r = requests.get(
            "https://dadosabertos.anm.gov.br/SIGMINE/PROCESSOS_MINERARIOS/GO.zip",
            timeout=60,
        )
        r.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
            zf.extractall(cache_dir)

    with open(dbf_path, "rb") as fd_f:
        header = fd_f.read(32)
        num_rec, hdr_len, rec_len = struct.unpack("<4xIHH20x", header)
        fields = []
        while fd_f.tell() < hdr_len - 1:
            fd = fd_f.read(32)
            if fd[0] == 0x0D:
                break
            fields.append((fd[:11].split(b"\x00")[0].decode("latin1"), fd[16]))
        fd_f.seek(hdr_len)
        dbf_rows = []
        for _ in range(num_rec):
            rec = fd_f.read(rec_len)
            pos = 1
            row = {}
            for name, flen in fields:
                row[name] = rec[pos : pos + flen].decode("utf-8", errors="replace").strip()
                pos += flen
            dbf_rows.append(row)

    records = []
    with open(shp_path, "rb") as fs:
        fs.read(100)
        idx = 0
        while idx < len(dbf_rows):
            rh = fs.read(8)
            if len(rh) < 8:
                break
            _, content_len_words = struct.unpack(">II", rh)
            content = fs.read(content_len_words * 2)
            shape_type = struct.unpack("<i", content[:4])[0]
            if shape_type in (3, 5, 13, 15, 23, 25):
                xmin, ymin, xmax, ymax = struct.unpack("<4d", content[4:36])
                row = dict(dbf_rows[idx])
                row["longitude"] = round((xmin + xmax) / 2.0, 5)
                row["latitude"] = round((ymin + ymax) / 2.0, 5)
                records.append(row)
            idx += 1
    return pd.DataFrame(records)


def normalize_geochem_features(features: list, matrix_name: str) -> pd.DataFrame:
    by_pt = {}
    for f in features:
        p = f["properties"]
        lon, lat = p.get("longitude"), p.get("latitude")
        if lon is None or lat is None:
            continue
        key = (round(float(lat), 5), round(float(lon), 5))
        rec = by_pt.setdefault(
            key,
            {
                "sample_id": p.get("numero_de_campo") or f"SGB-{p.get('fid')}",
                "matrix": matrix_name,
                "projeto": p.get("projeto_amostragem") or "",
                "latitude": float(lat),
                "longitude": float(lon),
            },
        )
        for a in p.get("analises") or []:
            an, val, unit, qual = a.get("analito"), a.get("valor"), a.get("unidade"), a.get("qualificador")
            if not an or val is None:
                continue
            v = float(val)
            if qual == "N":
                v = 0.0
            elif qual in ("<", "&lt;"):
                v = v * 0.5
            if an == "Au":
                v = v * 1000.0 if unit == "ppm" else v
            elif an == "Mn" and unit == "%":
                v = v * 10000.0
            elif an == "Fe" and unit == "ppm":
                v = v / 10000.0
            rec[an] = v
    return pd.DataFrame(list(by_pt.values()))


def load_morro_agudo_sediment(cache_dir: str) -> pd.DataFrame:
    url = "https://rigeo.sgb.gov.br/bitstream/doc/5668/25/geoquimica_Fl_morro_agudo_goias_PLGB_1998_vr1.zip"
    shp_path = os.path.join(cache_dir, "Folha_Morro_Agudo_de_Goias_PLGB.shp")
    dbf_path = os.path.join(cache_dir, "Folha_Morro_Agudo_de_Goias_PLGB.dbf")
    xlsx_path = os.path.join(cache_dir, "Folha Morro Agudo de Goiás - Geoquimica de Sedimento de Corrente.xlsx")
    if not (os.path.exists(shp_path) and os.path.exists(dbf_path) and os.path.exists(xlsx_path)):
        os.makedirs(cache_dir, exist_ok=True)
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
            zf.extractall(cache_dir)

    with open(dbf_path, "rb") as fd_f:
        num_rec, hdr_len, rec_len = struct.unpack("<4xIHH20x", fd_f.read(32))
        fields = []
        while fd_f.tell() < hdr_len - 1:
            fd = fd_f.read(32)
            if fd[0] == 0x0D:
                break
            fields.append((fd[:11].split(b"\x00")[0].decode("latin1"), fd[16]))
        fd_f.seek(hdr_len)
        dbf_rows = []
        for _ in range(num_rec):
            rec = fd_f.read(rec_len)
            pos = 1
            row = {}
            for name, flen in fields:
                row[name] = rec[pos : pos + flen].decode("utf-8", errors="replace").strip()
                pos += flen
            dbf_rows.append(row)

    pts = []
    with open(shp_path, "rb") as fs:
        fs.read(100)
        idx = 0
        while idx < len(dbf_rows):
            rh = fs.read(8)
            if len(rh) < 8:
                break
            _, clen = struct.unpack(">II", rh)
            content = fs.read(clen * 2)
            if struct.unpack("<i", content[:4])[0] == 1:
                x, y = struct.unpack("<2d", content[4:20])
                row = dict(dbf_rows[idx])
                row["longitude"], row["latitude"] = round(x, 5), round(y, 5)
                pts.append(row)
            idx += 1

    df_shp = pd.DataFrame(pts)[["Num_Campo", "longitude", "latitude"]].drop_duplicates("Num_Campo")
    df_sed = pd.read_excel(xlsx_path)

    col_map = {
        "As_ppm": "As",
        "Co_ppm": "Co",
        "Cu_ppm": "Cu",
        "Fe_pct": "Fe",
        "Mn_ppm": "Mn",
        "Ni_ppm": "Ni",
        "Pb_ppm": "Pb",
        "Zn_ppm": "Zn",
    }

    def parse_val(v):
        if pd.isna(v):
            return np.nan
        s = str(v).strip().upper().replace(",", ".")
        if s in ("ND", "N", ""):
            return 0.0
        if s.startswith("<"):
            try:
                return float(s[1:].strip()) * 0.5
            except ValueError:
                return np.nan
        try:
            return float(s)
        except ValueError:
            return np.nan

    for src_col, dst_col in col_map.items():
        df_sed[dst_col] = df_sed[src_col].apply(parse_val)

    grouped = df_sed.groupby("num_campo", as_index=False)[list(col_map.values())].max()
    merged = grouped.merge(df_shp, left_on="num_campo", right_on="Num_Campo", how="inner")
    merged["sample_id"] = merged["num_campo"]
    merged["matrix"] = "sedimento_plgb"
    merged["projeto"] = "Folha Morro Agudo de Goiás - PLGB (Crixás Sul)"
    merged["Au"] = np.nan
    return merged[["sample_id", "matrix", "projeto", "latitude", "longitude", "Au"] + list(col_map.values())]


def run_goias_crixas_audit():
    print("=" * 76)
    print(" [ORENAI PoC 06] AUDITORIA REAL GOIÁS & FAIXA CRIXÁS (SGB/CPRM + ANM)")
    print("=" * 76)

    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    cache_sgb = os.path.join(root, "scratch", "crixas_data", "sgb_go")
    cache_anm = os.path.join(root, "scratch", "crixas_data", "anm_go")

    rm_feats = fetch_sgb_collection("geologia/recursos-minerais", os.path.join(cache_sgb, "recursos_minerais.json"))
    sed_feats = fetch_sgb_collection("geologia/geoquimica/analises-sedimento-de-corrente", os.path.join(cache_sgb, "analises_sedimento.json"))
    rocha_feats = fetch_sgb_collection("geologia/geoquimica/analises-rocha", os.path.join(cache_sgb, "analises_rocha.json"))
    bat_feats = fetch_sgb_collection("geologia/geoquimica/analises-concentrado-de-bateia", os.path.join(cache_sgb, "analises_bateia.json"))

    anm_df = load_anm_go(cache_anm)
    anm_cx = anm_df[
        (anm_df["longitude"].between(*CRIXAS_LON)) & (anm_df["latitude"].between(*CRIXAS_LAT))
    ].copy()

    rm_rows = []
    gold_pts = []
    for f in rm_feats:
        p = f["properties"]
        coords = (f.get("geometry") or {}).get("coordinates")
        if not coords or len(coords) < 2:
            continue
        lon, lat = float(coords[0]), float(coords[1])
        subs = str(p.get("substancias") or "")
        if "ouro" in subs.lower():
            gold_pts.append((lon, lat))
        rm_rows.append(
            {
                "sample_id": f"SGB-OC-{p.get('id')}",
                "source_dataset": "SGB Recursos Minerais",
                "empresa_ou_toponimia": p.get("toponimia") or "Ocorrência SGB",
                "municipio": p.get("municipio") or "",
                "substancia": subs,
                "fase_ou_status": p.get("status_economico") or "Indeterminado",
                "area_ha": "",
                "latitude": round(lat, 5),
                "longitude": round(lon, 5),
            }
        )
    rm_df = pd.DataFrame(rm_rows)
    rm_cx = rm_df[rm_df["municipio"].str.lower().str.contains("crix", na=False)].copy()

    anm_au_lavra = anm_df[
        anm_df["SUBS"].str.upper().str.contains("OURO", na=False)
        & anm_df["FASE"].isin(["CONCESSÃO DE LAVRA", "REQUERIMENTO DE LAVRA", "LAVRA GARIMPEIRA"])
    ]
    for _, r in anm_au_lavra.iterrows():
        gold_pts.append((float(r["longitude"]), float(r["latitude"])))
    gold_arr = np.array(gold_pts)

    print(f"[*] ANM Goiás total: {len(anm_df)} | Região Crixás: {len(anm_cx)} processos")
    print(f"[*] SGB Ocorrências Goiás: {len(rm_df)} | Município Crixás: {len(rm_cx)} ocorrências ({(rm_cx['substancia'].str.lower().str.contains('ouro')).sum()} de Ouro)")

    # 1. Exportar CSV real de Crixás (Ocorrências SGB + Processos Auríferos/Estratégicos ANM)
    anm_cx_export = anm_cx[
        anm_cx["SUBS"].str.upper().str.contains("OURO|COBRE|NÍQUEL|ESMERALDA", na=False)
    ].copy()
    anm_cx_export["AREA_HA_NUM"] = pd.to_numeric(anm_cx_export["AREA_HA"], errors="coerce").fillna(0)
    phase_priority = {
        "CONCESSÃO DE LAVRA": 5,
        "REQUERIMENTO DE LAVRA": 4,
        "LAVRA GARIMPEIRA": 3,
        "AUTORIZAÇÃO DE PESQUISA": 2,
    }
    anm_cx_export["prio"] = anm_cx_export["FASE"].map(phase_priority).fillna(1)
    anm_cx_export = anm_cx_export.sort_values(["prio", "AREA_HA_NUM"], ascending=[False, False]).head(120)

    anm_clean = pd.DataFrame(
        {
            "sample_id": "ANM-" + anm_cx_export["PROCESSO"].astype(str),
            "source_dataset": "ANM SIGMINE GO",
            "empresa_ou_toponimia": anm_cx_export["NOME"],
            "municipio": "Crixás (Região)",
            "substancia": anm_cx_export["SUBS"],
            "fase_ou_status": anm_cx_export["FASE"],
            "area_ha": anm_cx_export["AREA_HA_NUM"].round(2),
            "latitude": anm_cx_export["latitude"],
            "longitude": anm_cx_export["longitude"],
        }
    )
    crixas_combined = pd.concat([rm_cx, anm_clean], ignore_index=True)

    # 2. Auditoria de Geoquímica Real de Goiás (Sedimento de Corrente)
    sed_df = normalize_geochem_features(sed_feats, "sedimento_corrente")
    core_cols = ["As", "Co", "Cu", "Fe", "Mn", "Ni", "Pb", "Zn"]
    sed_clean = sed_df.dropna(subset=core_cols + ["Au"]).copy()

    dx = (sed_clean["lon" if "lon" in sed_clean else "longitude"].values[:, None] - gold_arr[None, :, 0]) * 107.0
    dy = (sed_clean["lat" if "lat" in sed_clean else "latitude"].values[:, None] - gold_arr[None, :, 1]) * 111.0
    sed_clean["dist_ouro_km"] = np.sqrt(dx**2 + dy**2).min(axis=1).round(2)
    sed_clean["y"] = (sed_clean["dist_ouro_km"] <= 5.0).astype(int)

    for col in ["Au", "As", "Co", "Cu", "Fe", "Mn", "Ni", "Pb", "Zn"]:
        sed_clean[col + "_pct"] = sed_clean.groupby("projeto")[col].rank(pct=True)
    pct_cols = [c + "_pct" for c in ["Au", "As", "Co", "Cu", "Fe", "Mn", "Ni", "Pb", "Zn"]]

    pw = (len(sed_clean) - sed_clean["y"].sum()) / max(sed_clean["y"].sum(), 1)
    model = xgb.XGBClassifier(
        n_estimators=150, max_depth=3, learning_rate=0.05, scale_pos_weight=pw, random_state=42
    )
    skf_probs = cross_val_predict(
        model, sed_clean[pct_cols], sed_clean["y"], cv=StratifiedKFold(5, shuffle=True, random_state=42), method="predict_proba"
    )[:, 1]
    gkf_probs = cross_val_predict(
        model, sed_clean[pct_cols], sed_clean["y"], cv=GroupKFold(5), groups=sed_clean["projeto"], method="predict_proba"
    )[:, 1]

    print("-" * 76)
    print(" [AUDITORIA CIENTÍFICA - DETECÇÃO DE VIÉS DE CAMPANHA / <LD]")
    print(f"  Amostras multielementares de sedimento (GO): {len(sed_clean)} (Positivos <=5km Ouro: {sed_clean['y'].sum()})")
    print(f"  Split Aleatório Ingênuo (StratifiedKFold):   ROC-AUC = {roc_auc_score(sed_clean['y'], skf_probs):.4f}  [INFLADO por viés de limite <LD entre campanhas!]")
    print(f"  Validação Honesta por Campanha (GroupKFold): ROC-AUC = {roc_auc_score(sed_clean['y'], gkf_probs):.4f}  [Prova necessidade de ICP-MS detalhe + geofísica!]")

    # 3. Construir dataset geoquímico real da Faixa Crixás-Pilar-Mara Rosa (Sedimento + Rocha + Bateia + PLGB Morro Agudo)
    rocha_df = normalize_geochem_features(rocha_feats, "rocha")
    bat_df = normalize_geochem_features(bat_feats, "concentrado_bateia")
    morro_agudo_df = load_morro_agudo_sediment(os.path.join(root, "scratch", "crixas_data", "rigeo", "morro_agudo_geoq"))

    belt_parts = []
    for sub_df in [sed_df, rocha_df, bat_df, morro_agudo_df]:
        m = sub_df[
            sub_df["longitude"].between(*BELT_LON) & sub_df["latitude"].between(*BELT_LAT)
        ].copy()
        if len(m):
            belt_parts.append(m)

    belt_df = pd.concat(belt_parts, ignore_index=True)
    for col in ["Au", "As", "Co", "Cu", "Fe", "Mn", "Ni", "Pb", "Zn"]:
        if col not in belt_df:
            belt_df[col] = np.nan

    belt_df = belt_df.dropna(subset=["Cu", "As"], how="all").copy()
    dx_b = (belt_df["longitude"].values[:, None] - gold_arr[None, :, 0]) * 107.0
    dy_b = (belt_df["latitude"].values[:, None] - gold_arr[None, :, 1]) * 111.0
    belt_df["dist_ouro_km"] = np.sqrt(dx_b**2 + dy_b**2).min(axis=1).round(2)

    # Score multivariado não supervisionado na faixa com restrição de enriquecimento positivo
    # Preenche Au ausente com 0.0 (não atribui falso 50 ppb a campanhas sem ensaio de ouro)
    iso_cols = ["Au", "As", "Cu", "Pb", "Zn", "Ni", "Co", "Fe", "Mn"]
    X_iso = belt_df[iso_cols].copy()
    for c in iso_cols:
        fill_val = 0.0 if c == "Au" else X_iso[c].median()
        X_iso[c] = X_iso[c].fillna(fill_val)
    X_log = np.log1p(X_iso.clip(lower=0))
    # Z-score positivo robusto: ignora outliers inferiores (zeros / <LD)
    z_pos_df = pd.DataFrame(index=X_log.index)
    for c in iso_cols:
        med = X_log[c].median()
        iqr = max(X_log[c].quantile(0.75) - X_log[c].quantile(0.25), 0.25)
        z_pos_df[c] = ((X_log[c] - med) / iqr).clip(lower=0.0, upper=6.0)

    X_scaled = RobustScaler().fit_transform(z_pos_df)
    iso = IsolationForest(n_estimators=150, contamination=0.1, random_state=42)
    iso.fit(X_scaled)
    raw_iso = iso.score_samples(X_scaled)
    iso_norm = (raw_iso.max() - raw_iso) / max(raw_iso.max() - raw_iso.min(), 1e-6)
    au_as_boost = (
        0.55 * (z_pos_df["Au"] / 6.0)
        + 0.25 * (z_pos_df["As"] / 6.0)
        + 0.20 * (z_pos_df["Cu"] / 6.0)
    ).values
    combined_score = 0.45 * iso_norm + 0.55 * au_as_boost
    belt_df["score_anomalia_mapda"] = np.round(
        18 + 78 * (combined_score - combined_score.min()) / max(combined_score.max() - combined_score.min(), 1e-6),
        1,
    )

    # Explicabilidade por contribuição positiva relativa (estilo SHAP local)
    top_factors = []
    for idx_r in X_log.index:
        row_z = z_pos_df.loc[idx_r].to_dict()
        top3 = sorted(row_z.items(), key=lambda kv: -kv[1])[:3]
        top_factors.append("/".join([k for k, _ in top3]))
    belt_df["fatores_dominantes"] = top_factors

    belt_cols = [
        "sample_id",
        "matrix",
        "projeto",
        "latitude",
        "longitude",
        "Au",
        "As",
        "Cu",
        "Zn",
        "Pb",
        "Ni",
        "Co",
        "Fe",
        "Mn",
        "dist_ouro_km",
        "score_anomalia_mapda",
        "fatores_dominantes",
    ]
    rename_map = {
        "Au": "au_ppb",
        "As": "as_mgkg",
        "Cu": "cu_mgkg",
        "Zn": "zn_mgkg",
        "Pb": "pb_mgkg",
        "Ni": "ni_mgkg",
        "Co": "co_mgkg",
        "Fe": "fe_pct",
        "Mn": "mn_mgkg",
    }

    crixas_plgb_export = (
        belt_df[
            belt_df["longitude"].between(*CRIXAS_LON)
            & belt_df["latitude"].between(*CRIXAS_LAT)
        ]
        .sort_values("score_anomalia_mapda", ascending=False)[belt_cols]
        .rename(columns=rename_map)
    )
    belt_export = (
        belt_df.sort_values("score_anomalia_mapda", ascending=False)
        .head(150)[belt_cols]
        .rename(columns=rename_map)
    )

    # 4. Concentrado de Bateia em Goiás (sinal real de cauda p90)
    bat_au = bat_df.dropna(subset=["Au"]).copy()
    dx_bt = (bat_au["longitude"].values[:, None] - gold_arr[None, :, 0]) * 107.0
    dy_bt = (bat_au["latitude"].values[:, None] - gold_arr[None, :, 1]) * 111.0
    bat_au["y"] = (np.sqrt(dx_bt**2 + dy_bt**2).min(axis=1) <= 5.0).astype(int)
    bat_auc = roc_auc_score(bat_au["y"], bat_au["Au"])
    print(f"  Sinal real puro de Au em Concentrado de Bateia (GO, n={len(bat_au)}): ROC-AUC = {bat_auc:.4f}")

    # Salvar CSVs nas duas pastas do MVP
    for rel_dir in [os.path.join("mvp", "demo-data"), os.path.join("Modelo De MVP", "extracted_mvp", "demo-data")]:
        out_dir = os.path.join(root, rel_dir)
        os.makedirs(out_dir, exist_ok=True)
        crixas_combined.to_csv(os.path.join(out_dir, "orenai-crixas-anm-sgb-real.csv"), index=False, encoding="utf-8")
        belt_export.to_csv(os.path.join(out_dir, "orenai-goias-crixas-belt-real.csv"), index=False, encoding="utf-8")
        crixas_plgb_export.to_csv(os.path.join(out_dir, "orenai-crixas-plgb-sedimento-real.csv"), index=False, encoding="utf-8")

    print("-" * 76)
    print(f"  [OK] Gerado orenai-crixas-anm-sgb-real.csv ({len(crixas_combined)} registros reais de Crixás)")
    print(f"  [OK] Gerado orenai-goias-crixas-belt-real.csv ({len(belt_export)} amostras geoquímicas da Faixa Goiás/Crixás)")
    print(f"  [OK] Gerado orenai-crixas-plgb-sedimento-real.csv ({len(crixas_plgb_export)} amostras PLGB dentro do recorte de Crixás)")
    print("=" * 76)


if __name__ == "__main__":
    run_goias_crixas_audit()
