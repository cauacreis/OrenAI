"""Rotas de exportação GIS (GeoJSON, Shapefile .zip, OGC GeoPackage .gpkg)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.auth import AuthContext, get_current_auth
from backend.db import PredictionRun, PredictionTarget, get_db
from backend.schemas import GisCrs, GisFormat, HitlStatus
from backend.services.gis_export import (
    build_geojson_bytes,
    build_geopackage_bytes,
    build_shapefile_zip_bytes,
)

router = APIRouter(prefix="/api/v1", tags=["export"])


@router.get("/export")
def export_gis(
    format: GisFormat = Query(default="geojson"),
    crs: GisCrs = Query(default="epsg4326"),
    prediction_id: str | None = Query(default=None),
    status_filter: HitlStatus | None = Query(default=None, alias="status"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> Response:
    """Exporta alvos do tenant ativo em GeoJSON, Shapefile (.zip) ou GeoPackage (.gpkg)."""
    target_pred_id = prediction_id
    if not target_pred_id:
        latest_run = db.scalar(
            select(PredictionRun)
            .where(PredictionRun.tenant_id == auth.tenant_id)
            .order_by(desc(PredictionRun.created_at))
        )
        if latest_run is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Nenhuma predição disponível para exportação neste tenant.",
            )
        target_pred_id = latest_run.id
    else:
        run = db.scalar(
            select(PredictionRun).where(
                PredictionRun.id == target_pred_id,
                PredictionRun.tenant_id == auth.tenant_id,
            )
        )
        if run is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Predição não encontrada para este tenant.",
            )

    stmt = select(PredictionTarget).where(
        PredictionTarget.prediction_id == target_pred_id,
        PredictionTarget.tenant_id == auth.tenant_id,
    )
    if status_filter:
        stmt = stmt.where(PredictionTarget.status == status_filter)
    rows = db.scalars(stmt.order_by(desc(PredictionTarget.score))).all()

    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nenhum alvo encontrado com os filtros aplicados.",
        )

    targets = [
        {
            "sample_id": r.sample_id,
            "region": r.region,
            "latitude": r.latitude,
            "longitude": r.longitude,
            "score": r.score,
            "percentile": r.percentile,
            "quartile": r.quartile,
            "uncertainty": r.uncertainty,
            "uncertainty_level": r.uncertainty_level,
            "confidence": r.confidence,
            "risk": r.risk,
            "shap_factors": r.shap_factors_json,
            "status": r.status,
            "geologist_rationale": r.geologist_rationale,
        }
        for r in rows
    ]

    if format == "gpkg":
        data = build_geopackage_bytes(targets, crs=crs)
        return Response(
            content=data,
            media_type="application/geopackage+sqlite3",
            headers={"Content-Disposition": f'attachment; filename="orenai_{target_pred_id}.gpkg"'},
        )

    if format == "shp":
        data = build_shapefile_zip_bytes(targets, crs=crs)
        return Response(
            content=data,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="orenai_{target_pred_id}_shp.zip"'},
        )

    data = build_geojson_bytes(targets, crs=crs)
    return Response(
        content=data,
        media_type="application/geo+json",
        headers={"Content-Disposition": f'attachment; filename="orenai_{target_pred_id}.geojson"'},
    )
