"""Morfometria de terreno (elevation/slope/roughness/tpi) e agregacao hexagonal metrica WGS84.

Modulo leve sem dependencias extras obrigatorias (`numpy`, `pandas`, `math` + `scikit-learn`
ja presente no ambiente):

  1. ``compute_terrain_morphometrics(lats, lons, elevations)``:
     Calcula `elevation`, `slope` (m/m com correcao de achatamento `cos(lat)`),
     `roughness` (desvio-padrao local) e `tpi` (Topographic Position Index) sobre malhas 2D
     ou pontos 1D dispersos, com hook opcional para GeoTIFF via `rasterio` (degradando
     limpamente quando `rasterio` nao esta instalado).

  2. ``choose_hex_resolution_deg(span_deg)`` e ``aggregate_targets_hex_grid(targets, resolution_km)``:
     Agrega alvos prospectivos em celulas hexagonais metricas pointy-top e exporta um
     GeoJSON ``FeatureCollection`` WGS84 (RFC 7946) pronto para Leaflet 2D e GIS.
"""

from __future__ import annotations

import math
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Sequence

import numpy as np
import pandas as pd

TERRAIN_FEATURES: list[str] = ["elevation", "slope", "roughness", "tpi"]
METERS_PER_DEG_LAT: float = 111_320.0
KM_PER_DEG_LAT: float = 111.32
DEFAULT_WINDOW: int = 3

_AXIAL_NEIGHBOR_DIRS: tuple[tuple[int, int], ...] = (
    (1, 0),
    (-1, 0),
    (0, 1),
    (0, -1),
    (1, -1),
    (-1, 1),
)


def sample_terrain_from_geotiff(
    lats: Sequence[float] | np.ndarray,
    lons: Sequence[float] | np.ndarray,
    raster_path: str | Path,
    window: int = DEFAULT_WINDOW,
) -> pd.DataFrame:
    """Hook opcional de amostragem de GeoTIFF via `rasterio` com degradacao graciosa.

    Se `rasterio` nao estiver instalado ou o arquivo nao existir, retorna DataFrame com
    colunas `TERRAIN_FEATURES` preenchidas com `np.nan` e metadados em `df.attrs`.
    """
    if window < 3 or window % 2 == 0:
        raise ValueError(f"window deve ser impar >= 3 (recebido {window}).")

    lats_arr = np.asarray(lats, dtype=np.float64).ravel()
    lons_arr = np.asarray(lons, dtype=np.float64).ravel()
    if len(lats_arr) != len(lons_arr):
        raise ValueError("lats e lons devem ter o mesmo comprimento.")

    n = len(lats_arr)
    empty_out = pd.DataFrame({f: np.full(n, np.nan, dtype=float) for f in TERRAIN_FEATURES}, columns=TERRAIN_FEATURES)

    path = Path(raster_path)
    if not path.exists():
        empty_out.attrs["source"] = "raster_not_found"
        empty_out.attrs["warning"] = f"GeoTIFF de elevacao nao encontrado em {path}."
        return empty_out

    try:
        import rasterio  # type: ignore
        from rasterio.transform import rowcol  # type: ignore
        from rasterio.windows import Window  # type: ignore
    except ImportError:
        empty_out.attrs["source"] = "rasterio_unavailable"
        empty_out.attrs["warning"] = (
            "Biblioteca opcional 'rasterio' nao instalada; forneca arrays de elevacao "
            "para compute_terrain_morphometrics() ou instale rasterio para ler GeoTIFF."
        )
        return empty_out

    if n == 0:
        empty_out.attrs["source"] = "geotiff"
        return empty_out

    half = window // 2
    with rasterio.open(path) as ds:
        rows, cols = rowcol(ds.transform, lons_arr, lats_arr)
        rows = np.asarray(rows, dtype=np.int64)
        cols = np.asarray(cols, dtype=np.int64)
        cell_deg = float(ds.res[0])
        nodata = ds.nodata

        r0 = int(max(0, rows.min() - half))
        r1 = int(min(ds.height, rows.max() + half + 1))
        c0 = int(max(0, cols.min() - half))
        c1 = int(min(ds.width, cols.max() + half + 1))
        if r1 <= r0 or c1 <= c0:
            return pd.DataFrame(
                {col: np.full(n, np.nan, dtype=float) for col in TERRAIN_FEATURES}
            )
        sub = ds.read(1, window=Window(c0, r0, c1 - c0, r1 - r0)).astype(np.float64)

    if nodata is not None:
        sub = np.where(sub == nodata, np.nan, sub)

    sh, sw = sub.shape
    lr = rows - r0
    lc = cols - c0
    in_sub = (lr >= 0) & (lr < sh) & (lc >= 0) & (lc < sw)
    lr_c = np.clip(lr, 0, sh - 1)
    lc_c = np.clip(lc, 0, sw - 1)

    elev = np.full(n, np.nan, dtype=float)
    elev[in_sub] = sub[lr_c[in_sub], lc_c[in_sub]]

    cos_lat = np.clip(np.cos(np.radians(lats_arr)), 1e-6, 1.0)
    dy_m = cell_deg * METERS_PER_DEG_LAT
    dx_m = cell_deg * METERS_PER_DEG_LAT * cos_lat

    neigh = np.full((n, window * window), np.nan, dtype=float)
    for oi, dr in enumerate(range(-half, half + 1)):
        rr = np.clip(lr_c + dr, 0, sh - 1)
        for oj, dc in enumerate(range(-half, half + 1)):
            cc = np.clip(lc_c + dc, 0, sw - 1)
            neigh[:, oi * window + oj] = sub[rr, cc]

    up = sub[np.clip(lr_c - 1, 0, sh - 1), lc_c]
    down = sub[np.clip(lr_c + 1, 0, sh - 1), lc_c]
    left = sub[lr_c, np.clip(lc_c - 1, 0, sw - 1)]
    right = sub[lr_c, np.clip(lc_c + 1, 0, sw - 1)]

    with np.errstate(invalid="ignore", divide="ignore"):
        gx = (right - left) / (2.0 * dx_m)
        gy = (up - down) / (2.0 * dy_m)
        slope = np.where(in_sub, np.hypot(gx, gy), np.nan)
        roughness = np.where(in_sub, np.nanstd(neigh, axis=1), np.nan)
        tpi = np.where(in_sub, elev - np.nanmean(neigh, axis=1), np.nan)

    df = pd.DataFrame(
        {
            "elevation": elev,
            "slope": slope,
            "roughness": roughness,
            "tpi": tpi,
        },
        columns=TERRAIN_FEATURES,
    )
    df.attrs["source"] = "geotiff"
    return df


def _morphometrics_from_2d_grid(
    lat_grid: np.ndarray,
    lon_grid: np.ndarray,
    elev_grid: np.ndarray,
    window: int = DEFAULT_WINDOW,
) -> pd.DataFrame:
    """Computa morfometria sobre malha 2D regular corrigindo distorcao metrica `cos(lat)`."""
    ny, nx = elev_grid.shape
    half = window // 2

    # Espacamento metrico local (m) por celula
    if ny > 1:
        dlat = np.gradient(lat_grid, axis=0)
    else:
        dlat = np.ones_like(lat_grid)
    if nx > 1:
        dlon = np.gradient(lon_grid, axis=1)
    else:
        dlon = np.ones_like(lon_grid)

    cos_lat = np.clip(np.cos(np.radians(lat_grid)), 1e-6, 1.0)
    dy_m = np.where(np.abs(dlat) > 1e-12, dlat * METERS_PER_DEG_LAT, np.nan)
    dx_m = np.where(np.abs(dlon) > 1e-12, dlon * METERS_PER_DEG_LAT * cos_lat, np.nan)

    with np.errstate(invalid="ignore", divide="ignore"):
        dz_dy = np.gradient(elev_grid, axis=0) / dy_m if ny > 1 else np.zeros_like(elev_grid)
        dz_dx = np.gradient(elev_grid, axis=1) / dx_m if nx > 1 else np.zeros_like(elev_grid)
        slope_grid = np.hypot(dz_dx, dz_dy)

    roughness_grid = np.full((ny, nx), np.nan, dtype=float)
    tpi_grid = np.full((ny, nx), np.nan, dtype=float)
    for r in range(ny):
        r0, r1 = max(0, r - half), min(ny, r + half + 1)
        for c in range(nx):
            c0, c1 = max(0, c - half), min(nx, c + half + 1)
            patch = elev_grid[r0:r1, c0:c1]
            finite = patch[np.isfinite(patch)]
            if finite.size > 0 and np.isfinite(elev_grid[r, c]):
                roughness_grid[r, c] = float(np.std(finite))
                tpi_grid[r, c] = float(elev_grid[r, c] - np.mean(finite))

    df = pd.DataFrame(
        {
            "elevation": elev_grid.ravel(),
            "slope": slope_grid.ravel(),
            "roughness": roughness_grid.ravel(),
            "tpi": tpi_grid.ravel(),
        },
        columns=TERRAIN_FEATURES,
    )
    df.attrs["source"] = "elevation_grid_2d"
    return df


def compute_terrain_morphometrics(
    lats: Sequence[float] | np.ndarray | pd.Series,
    lons: Sequence[float] | np.ndarray | pd.Series,
    elevations: Sequence[float] | np.ndarray | pd.Series | None = None,
    *,
    k_neighbors: int = 8,
    window: int = DEFAULT_WINDOW,
    raster_path: str | Path | None = None,
) -> pd.DataFrame:
    """Deriva `elevation`, `slope` (m/m com `cos(lat)`), `roughness` e `tpi`.

    Suporta:
      - Arrays 1D `(N,)` de pontos dispersos ou de uma grade achatada;
      - Grades 2D `(ny, nx)` de `elevations` com `lats`/`lons` 2D ou eixos 1D `(ny,)` e `(nx,)`;
      - Hook opcional `raster_path` (GeoTIFF via `rasterio`) quando `elevations is None`.
    """
    if window < 3 or window % 2 == 0:
        raise ValueError(f"window deve ser impar >= 3 (recebido {window}).")
    if k_neighbors < 1:
        raise ValueError(f"k_neighbors deve ser >= 1 (recebido {k_neighbors}).")

    if elevations is None:
        if raster_path is not None:
            return sample_terrain_from_geotiff(lats, lons, raster_path=raster_path, window=window)
        raise ValueError("Forneca `elevations` ou `raster_path` para compute_terrain_morphometrics().")

    elev_arr = np.asarray(elevations, dtype=np.float64)
    lats_in = np.asarray(lats, dtype=np.float64)
    lons_in = np.asarray(lons, dtype=np.float64)

    # Caminho 2D direto (grade regular)
    if elev_arr.ndim == 2:
        ny, nx = elev_arr.shape
        if lats_in.ndim == 1 and lons_in.ndim == 1 and len(lats_in) == ny and len(lons_in) == nx:
            lon_grid, lat_grid = np.meshgrid(lons_in, lats_in)
            return _morphometrics_from_2d_grid(lat_grid, lon_grid, elev_arr, window=window)
        if lats_in.shape == elev_arr.shape and lons_in.shape == elev_arr.shape:
            return _morphometrics_from_2d_grid(lats_in, lons_in, elev_arr, window=window)
        raise ValueError(
            f"Dimensoes incompativeis para grade 2D: lats={lats_in.shape}, "
            f"lons={lons_in.shape}, elevations={elev_arr.shape}."
        )

    lats_1d = lats_in.ravel()
    lons_1d = lons_in.ravel()
    elev_1d = elev_arr.ravel()
    n = len(elev_1d)
    if len(lats_1d) != n or len(lons_1d) != n:
        raise ValueError("lats, lons e elevations devem ter o mesmo comprimento.")

    if n == 0:
        return pd.DataFrame({f: np.array([], dtype=float) for f in TERRAIN_FEATURES}, columns=TERRAIN_FEATURES)

    if n == 1:
        is_fin = np.isfinite(elev_1d[0])
        return pd.DataFrame(
            {
                "elevation": [float(elev_1d[0])],
                "slope": [0.0 if is_fin else np.nan],
                "roughness": [0.0 if is_fin else np.nan],
                "tpi": [0.0 if is_fin else np.nan],
            },
            columns=TERRAIN_FEATURES,
        )

    # Indice metrico aproximado para selecao eficiente de vizinhos em O(N log N)
    valid_coord_mask = np.isfinite(lats_1d) & np.isfinite(lons_1d) & np.isfinite(elev_1d)
    valid_indices = np.flatnonzero(valid_coord_mask)

    slope_out = np.full(n, np.nan, dtype=float)
    rough_out = np.full(n, np.nan, dtype=float)
    tpi_out = np.full(n, np.nan, dtype=float)

    if valid_indices.size == 0:
        return pd.DataFrame(
            {"elevation": elev_1d, "slope": slope_out, "roughness": rough_out, "tpi": tpi_out},
            columns=TERRAIN_FEATURES,
        )

    if valid_indices.size == 1:
        idx0 = int(valid_indices[0])
        slope_out[idx0] = 0.0
        rough_out[idx0] = 0.0
        tpi_out[idx0] = 0.0
        return pd.DataFrame(
            {"elevation": elev_1d, "slope": slope_out, "roughness": rough_out, "tpi": tpi_out},
            columns=TERRAIN_FEATURES,
        )

    ref_lat = float(np.mean(lats_1d[valid_indices]))
    ref_cos = max(1e-6, math.cos(math.radians(ref_lat)))
    coords_valid = np.column_stack(
        [
            lats_1d[valid_indices] * METERS_PER_DEG_LAT,
            lons_1d[valid_indices] * METERS_PER_DEG_LAT * ref_cos,
        ]
    )

    k_eff = min(k_neighbors + 1, valid_indices.size)
    if valid_indices.size > 64:
        from sklearn.neighbors import KDTree

        tree = KDTree(coords_valid)
        _, nn_local = tree.query(coords_valid, k=k_eff)
    else:
        diff = coords_valid[:, None, :] - coords_valid[None, :, :]
        dist2 = np.sum(diff * diff, axis=2)
        nn_local = np.argsort(dist2, axis=1, kind="mergesort")[:, :k_eff]

    for pos, orig_idx in enumerate(valid_indices):
        neigh_orig = valid_indices[nn_local[pos]]
        z_center = elev_1d[orig_idx]
        z_neigh = elev_1d[neigh_orig]

        rough_out[orig_idx] = float(np.std(z_neigh))
        tpi_out[orig_idx] = float(z_center - np.mean(z_neigh))

        # Ajuste local de plano z - z0 = gx*dx_m + gy*dy_m usando cos(lat_i) exato do ponto
        cos_i = max(1e-6, math.cos(math.radians(float(lats_1d[orig_idx]))))
        dx_m = (lons_1d[neigh_orig] - lons_1d[orig_idx]) * METERS_PER_DEG_LAT * cos_i
        dy_m = (lats_1d[neigh_orig] - lats_1d[orig_idx]) * METERS_PER_DEG_LAT
        dz = z_neigh - z_center

        non_zero = (dx_m * dx_m + dy_m * dy_m) > 1e-12
        if not np.any(non_zero):
            slope_out[orig_idx] = 0.0
            continue

        design = np.column_stack([dx_m[non_zero], dy_m[non_zero]])
        rhs = dz[non_zero]
        grad, _, _, _ = np.linalg.lstsq(design, rhs, rcond=None)
        slope_out[orig_idx] = float(np.hypot(grad[0], grad[1]))

    df = pd.DataFrame(
        {
            "elevation": elev_1d,
            "slope": slope_out,
            "roughness": rough_out,
            "tpi": tpi_out,
        },
        columns=TERRAIN_FEATURES,
    )
    df.attrs["source"] = "elevation_points_1d"
    return df


def choose_hex_resolution_deg(span_deg: float) -> float:
    """Seleciona o raio hexagonal em graus proporcional a extensao espacial (`span_deg`).

    Recortes menores recebem malha mais fina; extensoes regionais/estaduais recebem celulas
    mais largas para evitar fragmentacao visual no mapa 2D.
    """
    if not isinstance(span_deg, (int, float)) or not math.isfinite(float(span_deg)) or span_deg <= 0.0:
        return 0.025
    span = float(span_deg)
    if span < 0.25:
        return 0.012
    if span < 0.75:
        return 0.025
    if span < 3.0:
        return 0.06
    if span < 6.0:
        return 0.14
    return 0.30


def _axial_round(q_f: float, r_f: float) -> tuple[int, int]:
    """Arredondamento cubico exato para coordenadas hexagonais axiais (q, r)."""
    s_f = -q_f - r_f
    rq = round(q_f)
    rr = round(r_f)
    rs = round(s_f)

    q_diff = abs(rq - q_f)
    r_diff = abs(rr - r_f)
    s_diff = abs(rs - s_f)

    if q_diff > r_diff and q_diff > s_diff:
        rq = -rr - rs
    elif r_diff > s_diff:
        rr = -rq - rs
    return int(rq), int(rr)


def _point_to_pointy_hex(x_km: float, y_km: float, radius_km: float) -> tuple[int, int]:
    q_f = (math.sqrt(3.0) / 3.0 * x_km - (1.0 / 3.0) * y_km) / radius_km
    r_f = ((2.0 / 3.0) * y_km) / radius_km
    return _axial_round(q_f, r_f)


def _hex_polygon_ring_wgs84(
    q: int,
    r: int,
    radius_km: float,
    cos_ref_lat: float,
) -> tuple[list[list[float]], float, float]:
    """Retorna `(ring_ccw_lon_lat, center_lat, center_lon)` em WGS84 valido RFC 7946."""
    cx_km = radius_km * math.sqrt(3.0) * (q + r / 2.0)
    cy_km = radius_km * 1.5 * r
    center_lat = cy_km / KM_PER_DEG_LAT
    center_lon = cx_km / (KM_PER_DEG_LAT * cos_ref_lat)

    ring: list[list[float]] = []
    for k in range(6):
        angle_rad = math.radians(60.0 * k + 30.0)
        vx_km = cx_km + radius_km * math.cos(angle_rad)
        vy_km = cy_km + radius_km * math.sin(angle_rad)
        v_lon = round(vx_km / (KM_PER_DEG_LAT * cos_ref_lat), 6)
        v_lat = round(vy_km / KM_PER_DEG_LAT, 6)
        ring.append([v_lon, v_lat])
    ring.append(ring[0])
    return ring, center_lat, center_lon


def _quartile_from_percentile(pct: float) -> str:
    if pct >= 75.0:
        return "Q4"
    if pct >= 50.0:
        return "Q3"
    if pct >= 25.0:
        return "Q2"
    return "Q1"


def _normalize_target_records(targets: pd.DataFrame | Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    if isinstance(targets, pd.DataFrame):
        raw_items = targets.to_dict(orient="records")
    else:
        raw_items = list(targets)

    cleaned: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_items):
        if not isinstance(item, dict):
            continue
        lat = item.get("latitude", item.get("lat"))
        lon = item.get("longitude", item.get("lon"))
        try:
            lat_f = float(lat)
            lon_f = float(lon)
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(lat_f) and math.isfinite(lon_f)):
            continue

        score_raw = item.get("score", item.get("score_anomalia_mapda"))
        if score_raw is None and item.get("prob_mapda") is not None:
            try:
                score_raw = float(item["prob_mapda"]) * 100.0
            except (TypeError, ValueError):
                score_raw = 0.0
        try:
            score_f = float(score_raw) if score_raw is not None else 0.0
            if not math.isfinite(score_f):
                score_f = 0.0
        except (TypeError, ValueError):
            score_f = 0.0

        unc_raw = item.get("uncertainty")
        unc_f: float | None = None
        if unc_raw is not None:
            try:
                val = float(unc_raw)
                if math.isfinite(val):
                    unc_f = val
            except (TypeError, ValueError):
                unc_f = None

        quartile = item.get("quartile", item.get("quartil_mapda"))
        q_str = str(quartile).strip().upper() if quartile is not None and str(quartile).strip() else ""
        if q_str not in {"Q1", "Q2", "Q3", "Q4"}:
            q_str = ""

        sid = str(item.get("sample_id", item.get("id", f"T-{idx + 1}"))).strip()
        cleaned.append(
            {
                "sample_id": sid,
                "latitude": lat_f,
                "longitude": lon_f,
                "score": score_f,
                "quartile": q_str,
                "uncertainty": unc_f,
            }
        )

    # Preencher quartis faltantes via percentil empirico do lote
    if cleaned and any(not rec["quartile"] for rec in cleaned):
        scores_series = pd.Series([rec["score"] for rec in cleaned], dtype=float)
        pcts = (scores_series.rank(method="average", pct=True) * 100.0).to_numpy()
        for rec, pct in zip(cleaned, pcts):
            if not rec["quartile"]:
                rec["quartile"] = _quartile_from_percentile(float(pct))

    return cleaned


def aggregate_targets_hex_grid(
    targets: pd.DataFrame | Iterable[dict[str, Any]],
    resolution_km: float | None = None,
) -> dict[str, Any]:
    """Agrega alvos em celulas hexagonais metricas pointy-top e retorna GeoJSON FeatureCollection.

    Cada Feature possui geometria `Polygon` WGS84 (RFC 7946) e propriedades:
      - `hex_id`, `q`, `r`, `center_lat`, `center_lon`
      - `count`, `mean_score`, `max_score`, `dominant_quartile`, `mean_uncertainty`, `sample_ids`
    """
    records = _normalize_target_records(targets)
    if not records:
        return {
            "type": "FeatureCollection",
            "metadata": {
                "crs": "EPSG:4326",
                "hex_orientation": "pointy_top",
                "resolution_km": round(float(resolution_km), 3) if resolution_km else None,
                "cell_count": 0,
                "target_count": 0,
                "adjacency_fraction": 0.0,
            },
            "features": [],
        }

    lats = [r["latitude"] for r in records]
    lons = [r["longitude"] for r in records]
    ref_lat = float(np.mean(lats))
    cos_ref_lat = max(0.1, math.cos(math.radians(ref_lat)))

    if resolution_km is None:
        span_deg = max(max(lats) - min(lats), max(lons) - min(lons))
        res_km = choose_hex_resolution_deg(span_deg) * KM_PER_DEG_LAT
    else:
        res_km = float(resolution_km)
        if not math.isfinite(res_km) or res_km <= 0.0:
            raise ValueError(f"resolution_km deve ser positivo e finito (recebido {resolution_km}).")

    buckets: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for rec in records:
        x_km = rec["longitude"] * KM_PER_DEG_LAT * cos_ref_lat
        y_km = rec["latitude"] * KM_PER_DEG_LAT
        cell_key = _point_to_pointy_hex(x_km, y_km, res_km)
        buckets.setdefault(cell_key, []).append(rec)

    cell_set = set(buckets.keys())
    adjacent_cells = 0
    features: list[dict[str, Any]] = []

    quartile_priority = {"Q4": 4, "Q3": 3, "Q2": 2, "Q1": 1}

    for (q, r), items in buckets.items():
        if any((q + dq, r + dr) in cell_set for dq, dr in _AXIAL_NEIGHBOR_DIRS):
            adjacent_cells += 1

        ring, center_lat, center_lon = _hex_polygon_ring_wgs84(q, r, res_km, cos_ref_lat)
        scores = [it["score"] for it in items]
        uncertainties = [it["uncertainty"] for it in items if it["uncertainty"] is not None]
        q_counts = Counter(it["quartile"] for it in items)
        dominant_q = max(
            q_counts.items(),
            key=lambda kv: (kv[1], quartile_priority.get(kv[0], 0)),
        )[0]

        hex_id = f"hex_{q}_{r}"
        features.append(
            {
                "type": "Feature",
                "id": hex_id,
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [ring],
                },
                "properties": {
                    "hex_id": hex_id,
                    "q": q,
                    "r": r,
                    "center_lat": round(center_lat, 6),
                    "center_lon": round(center_lon, 6),
                    "count": len(items),
                    "mean_score": round(float(np.mean(scores)), 2),
                    "max_score": round(float(np.max(scores)), 2),
                    "dominant_quartile": dominant_q,
                    "mean_uncertainty": round(float(np.mean(uncertainties)), 4) if uncertainties else None,
                    "sample_ids": [it["sample_id"] for it in items[:25]],
                },
            }
        )

    features.sort(
        key=lambda feat: (
            -float(feat["properties"]["mean_score"]),
            -int(feat["properties"]["count"]),
            str(feat["id"]),
        )
    )

    adjacency = adjacent_cells / len(features) if features else 0.0
    return {
        "type": "FeatureCollection",
        "metadata": {
            "crs": "EPSG:4326",
            "hex_orientation": "pointy_top",
            "resolution_km": round(res_km, 3),
            "cell_count": len(features),
            "target_count": len(records),
            "adjacency_fraction": round(adjacency, 3),
        },
        "features": features,
    }
