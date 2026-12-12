"""Rotas de laudo técnico imutável com hash SHA-256 (TASK-C6)."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.auth import AuthContext, get_current_auth
from backend.db import PredictionRun, PredictionTarget, ReportArtifact, get_db
from backend.schemas import ReportResponse, ReportSummaryStats, ReportVerifyResponse, TargetPrediction
from backend.services.pdf_report import build_pdf_from_report_artifact

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])


def _compute_canonical_hash(payload: dict[str, Any]) -> str:
    serialized = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _target_row_to_schema(t: PredictionTarget) -> TargetPrediction:
    return TargetPrediction(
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


@router.post("/{prediction_id}", response_model=ReportResponse)
def create_immutable_report(
    prediction_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ReportResponse:
    """Congela o snapshot da predição + decisões HITL e emite hash SHA-256 verificável."""
    run = db.scalar(
        select(PredictionRun).where(
            PredictionRun.id == prediction_id,
            PredictionRun.tenant_id == auth.tenant_id,
        )
    )
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Predição não encontrada para este tenant.",
        )

    target_rows = db.scalars(
        select(PredictionTarget)
        .where(
            PredictionTarget.prediction_id == prediction_id,
            PredictionTarget.tenant_id == auth.tenant_id,
        )
        .order_by(desc(PredictionTarget.score))
    ).all()

    targets_out = [_target_row_to_schema(t) for t in target_rows]
    summary = ReportSummaryStats(
        total_targets=len(targets_out),
        confirmed_count=sum(1 for t in targets_out if t.status == "confirmado"),
        rejected_count=sum(1 for t in targets_out if t.status == "rejeitado"),
        pending_count=sum(1 for t in targets_out if t.status == "pendente"),
        top_score=max((t.score for t in targets_out), default=0.0),
        q4_count=sum(1 for t in targets_out if t.quartile == "Q4"),
        high_uncertainty_count=sum(1 for t in targets_out if t.uncertainty_level == "ALTA"),
    )

    canonical_payload = {
        "prediction_id": run.id,
        "tenant_id": auth.tenant_id,
        "project_name": run.project_name,
        "dataset_name": run.dataset_name,
        "model_version": run.model_version,
        "engine_used": run.engine_used,
        "summary": summary.model_dump(),
        "targets": [t.model_dump() for t in targets_out],
    }
    digest = _compute_canonical_hash(canonical_payload)

    report = ReportArtifact(
        id=f"rep_{uuid.uuid4().hex[:12]}",
        prediction_id=run.id,
        tenant_id=auth.tenant_id,
        project_name=run.project_name,
        generated_by=auth.subject,
        sha256_hash=digest,
        summary_json=summary.model_dump(),
        canonical_payload_json=canonical_payload,
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    return ReportResponse(
        report_id=report.id,
        prediction_id=report.prediction_id,
        tenant_id=report.tenant_id,
        project_name=report.project_name,
        sha256_hash=report.sha256_hash,
        generated_by=report.generated_by,
        summary=summary,
        targets=targets_out,
        created_at=report.created_at,
    )


@router.get("/{report_id}", response_model=ReportResponse)
def get_immutable_report(
    report_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ReportResponse:
    """Recupera um laudo congelado isolado ao tenant proprietário."""
    report = db.scalar(
        select(ReportArtifact).where(
            ReportArtifact.id == report_id,
            ReportArtifact.tenant_id == auth.tenant_id,
        )
    )
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Laudo não encontrado para este tenant.",
        )

    raw_targets = report.canonical_payload_json.get("targets", [])
    return ReportResponse(
        report_id=report.id,
        prediction_id=report.prediction_id,
        tenant_id=report.tenant_id,
        project_name=report.project_name,
        sha256_hash=report.sha256_hash,
        generated_by=report.generated_by,
        summary=ReportSummaryStats(**report.summary_json),
        targets=[TargetPrediction(**t) for t in raw_targets],
        created_at=report.created_at,
    )


@router.get("/{report_id}/verify", response_model=ReportVerifyResponse)
def verify_report_integrity(
    report_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ReportVerifyResponse:
    """Recalcula o SHA-256 canônico e confirma se o laudo não foi adulterado."""
    report = db.scalar(
        select(ReportArtifact).where(
            ReportArtifact.id == report_id,
            ReportArtifact.tenant_id == auth.tenant_id,
        )
    )
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Laudo não encontrado para este tenant.",
        )

    expected = _compute_canonical_hash(report.canonical_payload_json)
    is_valid = hmac.compare_digest(expected, report.sha256_hash)
    return ReportVerifyResponse(
        report_id=report.id,
        prediction_id=report.prediction_id,
        tenant_id=report.tenant_id,
        valid=is_valid,
        sha256_hash=report.sha256_hash,
        expected_hash=expected,
    )


@router.get("/{report_id}/pdf")
def download_report_pdf(
    report_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> Response:
    """Renderiza e retorna o laudo técnico imutável em PDF A4 nativo (ReportLab)."""
    report = db.scalar(
        select(ReportArtifact).where(
            ReportArtifact.id == report_id,
            ReportArtifact.tenant_id == auth.tenant_id,
        )
    )
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Laudo não encontrado para este tenant.",
        )

    pdf_bytes = build_pdf_from_report_artifact(report)
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "", report.id) or "report"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="orenai_laudo_{safe_id}.pdf"',
            "X-Report-SHA256": report.sha256_hash,
        },
    )
