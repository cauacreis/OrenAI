"""Rotas de revisão humana (HITL) persistidas por tenant."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.auth import AuthContext, get_current_auth
from backend.db import HitlFeedback, PredictionRun, PredictionTarget, get_db
from backend.schemas import FeedbackCreateRequest, FeedbackResponse

router = APIRouter(prefix="/api/v1", tags=["feedback"])


@router.post("/feedback", response_model=FeedbackResponse)
def submit_feedback(
    payload: FeedbackCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> FeedbackResponse:
    """Registra decisão do geólogo e atualiza o status do alvo no banco."""
    run = db.scalar(
        select(PredictionRun).where(
            PredictionRun.id == payload.prediction_id,
            PredictionRun.tenant_id == auth.tenant_id,
        )
    )
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Execução de predição não encontrada para este tenant.",
        )

    clean_sample_id = payload.sample_id.strip()
    target = db.scalar(
        select(PredictionTarget).where(
            PredictionTarget.prediction_id == payload.prediction_id,
            PredictionTarget.tenant_id == auth.tenant_id,
            PredictionTarget.sample_id == clean_sample_id,
        )
    )
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Amostra '{clean_sample_id}' não pertence a esta predição.",
        )

    target.status = payload.status
    entry = HitlFeedback(
        prediction_id=payload.prediction_id,
        tenant_id=auth.tenant_id,
        sample_id=clean_sample_id,
        status=payload.status,
        notes=payload.notes.strip(),
        geologist_id=payload.geologist_id.strip(),
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)

    return FeedbackResponse(
        id=entry.id,
        prediction_id=entry.prediction_id,
        tenant_id=entry.tenant_id,
        sample_id=entry.sample_id,
        status=entry.status,  # type: ignore[arg-type]
        notes=entry.notes,
        geologist_id=entry.geologist_id,
        created_at=entry.created_at,
    )


@router.get("/feedback", response_model=list[FeedbackResponse])
def list_feedback(
    prediction_id: str | None = Query(default=None),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[FeedbackResponse]:
    """Lista histórico HITL filtrado estritamente para o tenant ativo."""
    stmt = select(HitlFeedback).where(HitlFeedback.tenant_id == auth.tenant_id)
    if prediction_id:
        stmt = stmt.where(HitlFeedback.prediction_id == prediction_id)
    rows = db.scalars(stmt.order_by(desc(HitlFeedback.id)).limit(200)).all()
    return [
        FeedbackResponse(
            id=r.id,
            prediction_id=r.prediction_id,
            tenant_id=r.tenant_id,
            sample_id=r.sample_id,
            status=r.status,  # type: ignore[arg-type]
            notes=r.notes,
            geologist_id=r.geologist_id,
            created_at=r.created_at,
        )
        for r in rows
    ]
