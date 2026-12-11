"""Rotas de predição MAPDA + orquestração MAS + histórico por tenant."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from agents.orchestrator import run_mas_analysis
from backend.auth import AuthContext, get_current_auth
from backend.config import get_settings
from backend.db import AgentAuditLog, PredictionRun, PredictionTarget, get_db
from backend.schemas import (
    BboxSummary,
    ClusterSummary,
    PredictJsonRequest,
    PredictResponse,
    PredictionSummaryItem,
    TargetPrediction,
)
from backend.security import neutralize_csv_cell, sanitize_filename
from backend.services.predictor import PredictionValidationError, parse_csv_rows, run_prediction

router = APIRouter(prefix="/api/v1", tags=["predict"])


def _persist_prediction(
    db: Session,
    auth: AuthContext,
    dataset_name: str,
    project_name: str,
    intent_text: str,
    pred_result: dict[str, Any],
    mas_result: dict[str, Any],
) -> PredictResponse:
    prediction_id = f"pred_{uuid.uuid4().hex[:12]}"
    enriched_targets: list[dict[str, Any]] = mas_result["targets"]
    lats = [t["latitude"] for t in enriched_targets]
    lons = [t["longitude"] for t in enriched_targets]

    cluster = ClusterSummary(
        top_score=max((t["score"] for t in enriched_targets), default=0.0),
        strong_count=sum(1 for t in enriched_targets if t["score"] >= 80.0),
        bbox=BboxSummary(
            min_lat=min(lats),
            max_lat=max(lats),
            min_lon=min(lons),
            max_lon=max(lons),
        ),
    )

    clean_project = (project_name or "default").strip()[:120] or "default"
    run_row = PredictionRun(
        id=prediction_id,
        tenant_id=auth.tenant_id,
        project_name=clean_project,
        dataset_name=neutralize_csv_cell(dataset_name)[:255],
        mineral_target=mas_result["intent"]["commodity"],
        model_version=pred_result["model_version"],
        engine_used=pred_result["engine"],
        sample_count=len(enriched_targets),
        summary_json=cluster.model_dump(),
    )
    db.add(run_row)

    for t in enriched_targets:
        raw_features = t.pop("raw_features", {})
        db.add(
            PredictionTarget(
                prediction_id=prediction_id,
                tenant_id=auth.tenant_id,
                sample_id=t["sample_id"],
                region=t["region"],
                latitude=t["latitude"],
                longitude=t["longitude"],
                score=t["score"],
                percentile=t.get("percentile", 50.0),
                quartile=t.get("quartile", "Q2"),
                uncertainty=t.get("uncertainty", 0.25),
                uncertainty_level=t.get("uncertainty_level", "BAIXA"),
                confidence=t["confidence"],
                risk=t["risk"],
                risk_level=t["risk_level"],
                shap_factors_json=t["shap_factors"],
                shap_breakdown_json=t["shap_breakdown"],
                data_warnings_json=t["data_warnings"],
                raw_features_json=raw_features,
                geologist_rationale=t["geologist_rationale"],
                status=t["status"],
            )
        )

    db.add(
        AgentAuditLog(
            prediction_id=prediction_id,
            tenant_id=auth.tenant_id,
            intent_text=intent_text[:500],
            commodity=mas_result["intent"]["commodity"],
            specialist_used=mas_result["intent"]["specialist_active"],
            agent_summary_json=mas_result["agent_summary"],
        )
    )
    db.commit()

    return PredictResponse(
        prediction_id=prediction_id,
        tenant_id=auth.tenant_id,
        project_name=clean_project,
        dataset_name=dataset_name,
        model_version=pred_result["model_version"],
        engine=pred_result["engine"],
        intent=mas_result["intent"],
        sample_count=len(enriched_targets),
        cluster_summary=cluster,
        targets=[TargetPrediction(**t) for t in enriched_targets],
    )


@router.post("/predict", response_model=PredictResponse)
async def predict_prospectivity(
    request: Request,
    file: UploadFile | None = File(default=None),
    dataset_name: str | None = Form(default=None),
    project_name: str | None = Form(default=None),
    intent: str | None = Form(default=None),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> PredictResponse:
    """Aceita CSV multipart ou JSON no contrato v1 e devolve alvos com TreeSHAP + MAS."""
    settings = get_settings()
    content_type = (request.headers.get("content-type") or "").lower()

    if file is not None or "multipart/form-data" in content_type:
        if file is None:
            raise HTTPException(status_code=422, detail="Arquivo CSV não enviado.")
        try:
            safe_name = sanitize_filename(dataset_name or file.filename)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        raw = await file.read()
        if len(raw) > settings.max_upload_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Arquivo CSV excede o limite máximo permitido.",
            )
        try:
            rows = parse_csv_rows(raw)
        except PredictionValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        resolved_name = safe_name
        resolved_project = project_name or "default"
        resolved_intent = intent or "Exploração de ouro em Goiás"
    else:
        try:
            raw_json = await request.json()
            parsed = PredictJsonRequest.model_validate(raw_json)
        except Exception as exc:
            raise HTTPException(
                status_code=422,
                detail=f"Payload JSON inválido para predição: {exc}",
            ) from exc
        try:
            resolved_name = sanitize_filename(parsed.dataset_name)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        resolved_project = parsed.project_name
        resolved_intent = parsed.intent
        rows = [s.model_dump() for s in parsed.samples]

    try:
        pred_result = run_prediction(rows)
    except PredictionValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    mas_result = run_mas_analysis(pred_result["targets"], intent_text=resolved_intent)
    return _persist_prediction(db, auth, resolved_name, resolved_project, resolved_intent, pred_result, mas_result)


@router.get("/predictions", response_model=list[PredictionSummaryItem])
def list_predictions(
    project_name: str | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[PredictionSummaryItem]:
    """Lista execuções apenas do tenant autenticado (com filtro opcional por projeto)."""
    stmt = select(PredictionRun).where(PredictionRun.tenant_id == auth.tenant_id)
    if project_name:
        stmt = stmt.where(PredictionRun.project_name == project_name.strip())
    rows = db.scalars(stmt.order_by(desc(PredictionRun.created_at)).limit(50)).all()
    return [
        PredictionSummaryItem(
            prediction_id=r.id,
            tenant_id=r.tenant_id,
            project_name=r.project_name,
            dataset_name=r.dataset_name,
            model_version=r.model_version,
            engine=r.engine_used,
            sample_count=r.sample_count,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/predictions/{prediction_id}", response_model=PredictResponse)
def get_prediction_detail(
    prediction_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> PredictResponse:
    """Recupera uma execução isolada ao tenant solicitante."""
    run = db.scalar(
        select(PredictionRun).where(PredictionRun.id == prediction_id, PredictionRun.tenant_id == auth.tenant_id)
    )
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Predição não encontrada para este tenant.")

    target_rows = db.scalars(
        select(PredictionTarget)
        .where(PredictionTarget.prediction_id == prediction_id, PredictionTarget.tenant_id == auth.tenant_id)
        .order_by(desc(PredictionTarget.score))
    ).all()
    audit = db.scalar(
        select(AgentAuditLog).where(AgentAuditLog.prediction_id == prediction_id, AgentAuditLog.tenant_id == auth.tenant_id)
    )
    targets_out = [
        TargetPrediction(
            sample_id=t.sample_id,
            region=t.region,
            latitude=t.latitude,
            longitude=t.longitude,
            score=t.score,
            percentile=t.percentile,
            quartile=t.quartile,
            uncertainty=t.uncertainty,
            uncertainty_level=t.uncertainty_level,
            confidence=t.confidence,
            risk=t.risk,
            risk_level=t.risk_level,
            shap_factors=t.shap_factors_json,
            shap_breakdown=t.shap_breakdown_json,
            data_warnings=t.data_warnings_json,
            geologist_rationale=t.geologist_rationale,
            status=t.status,  # type: ignore[arg-type]
        )
        for t in target_rows
    ]
    return PredictResponse(
        prediction_id=run.id,
        tenant_id=run.tenant_id,
        project_name=run.project_name,
        dataset_name=run.dataset_name,
        model_version=run.model_version,
        engine=run.engine_used,
        intent={
            "commodity": run.mineral_target,
            "specialist_active": audit.specialist_used if audit else "subagent_ouro_orogenico",
            "silo_isolated": True,
            "warning": None,
        },
        sample_count=run.sample_count,
        cluster_summary=ClusterSummary(**run.summary_json),
        targets=targets_out,
    )
