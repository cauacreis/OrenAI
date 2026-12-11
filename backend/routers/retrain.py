"""Rotas de Active Learning (/api/v1/retrain) por tenant."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.auth import AuthContext, get_current_auth
from backend.db import TenantCalibrationRun, get_db
from backend.schemas import RetrainRequest, RetrainResponse
from backend.services.retrainer import RetrainValidationError, run_tenant_recalibration

router = APIRouter(prefix="/api/v1", tags=["retrain"])

_RETRAIN_ALLOWED_ROLES = {"geologist", "manager"}


def _to_response(row: TenantCalibrationRun) -> RetrainResponse:
    return RetrainResponse(
        calibration_id=row.id,
        tenant_id=row.tenant_id,
        project_name=row.project_name,
        commodity=row.commodity,
        weights=list(row.weights_json),
        recall_at_top20_before=row.recall_before,
        recall_at_top20_after=row.recall_after,
        n_feedback_samples=row.n_feedback_samples,
        weights_checksum=row.weights_checksum,
        triggered_by=row.triggered_by,
        created_at=row.created_at,
    )


@router.post("/retrain", response_model=RetrainResponse)
def retrain_from_hitl(
    payload: RetrainRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> RetrainResponse:
    """Recalibra pesos do ensemble para o tenant usando feedbacks HITL salvos."""
    if auth.role not in _RETRAIN_ALLOWED_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas usuários com papel 'geologist' ou 'manager' podem recalibrar o modelo.",
        )

    try:
        row = run_tenant_recalibration(
            db=db,
            tenant_id=auth.tenant_id,
            triggered_by=auth.subject,
            commodity=payload.commodity,
            project_name=payload.project_name,
            top_k=payload.top_k,
        )
    except (RetrainValidationError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return _to_response(row)


@router.get("/retrain/history", response_model=list[RetrainResponse])
def list_retrain_history(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[RetrainResponse]:
    """Lista histórico de recalibrações apenas do tenant autenticado."""
    rows = db.scalars(
        select(TenantCalibrationRun)
        .where(TenantCalibrationRun.tenant_id == auth.tenant_id)
        .order_by(desc(TenantCalibrationRun.created_at))
        .limit(50)
    ).all()
    return [_to_response(r) for r in rows]
