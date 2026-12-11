"""Serviço de Active Learning por tenant usando mapda/active_learning.py (RN-003)."""

from __future__ import annotations

import uuid
from typing import Any

import pandas as pd
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db import HitlFeedback, PredictionRun, PredictionTarget, TenantCalibrationRun
from backend.services.predictor import _load_bundle
from mapda.active_learning import parse_hitl_feedback, recalibrate_ensemble_weights
from mapda.features import build_feature_matrix


class RetrainValidationError(ValueError):
    """Erro de validação durante recalibração HITL."""


def run_tenant_recalibration(
    db: Session,
    tenant_id: str,
    triggered_by: str,
    commodity: str = "ouro",
    project_name: str | None = None,
    top_k: int = 20,
) -> TenantCalibrationRun:
    """Executa recalibração isolada por tenant e commodity usando decisões HITL salvas."""
    clean_commodity = commodity.strip().lower()
    if clean_commodity != "ouro":
        raise RetrainValidationError(
            f"Violação RN-003: não há modelo base treinado para '{clean_commodity}' (pesos de ouro são isolados)."
        )

    stmt = (
        select(HitlFeedback, PredictionTarget, PredictionRun)
        .join(
            PredictionTarget,
            (HitlFeedback.prediction_id == PredictionTarget.prediction_id)
            & (HitlFeedback.sample_id == PredictionTarget.sample_id)
            & (HitlFeedback.tenant_id == PredictionTarget.tenant_id),
        )
        .join(PredictionRun, PredictionRun.id == HitlFeedback.prediction_id)
        .where(
            HitlFeedback.tenant_id == tenant_id,
            PredictionRun.tenant_id == tenant_id,
        )
        .order_by(desc(HitlFeedback.id))
    )
    if project_name:
        stmt = stmt.where(PredictionRun.project_name == project_name.strip())

    joined_rows = db.execute(stmt).all()
    if not joined_rows:
        raise RetrainValidationError("Nenhum feedback HITL encontrado para recalibrar este tenant.")

    # Mantém a decisão mais recente por (prediction_id, sample_id)
    latest_by_sample: dict[tuple[str, str], tuple[HitlFeedback, PredictionTarget, PredictionRun]] = {}
    for fb, target, run in joined_rows:
        key = (fb.prediction_id, fb.sample_id)
        if key not in latest_by_sample:
            latest_by_sample[key] = (fb, target, run)

    feedback_records: list[dict[str, Any]] = []
    feature_rows: list[dict[str, Any]] = []

    for fb, target, run in latest_by_sample.values():
        if fb.status not in {"confirmado", "rejeitado"}:
            continue
        feedback_records.append(
            {
                "sample_id": fb.sample_id,
                "status": fb.status,
                "commodity": run.mineral_target or clean_commodity,
            }
        )
        raw_feats = dict(target.raw_features_json or {})
        raw_feats.setdefault("FONTE", "HITL_FEEDBACK")
        raw_feats.setdefault("unidade_litologica", target.region or "N/D")
        raw_feats["latitude"] = target.latitude
        raw_feats["longitude"] = target.longitude
        feature_rows.append(raw_feats)

    parsed_df = parse_hitl_feedback(feedback_records, expected_commodity=clean_commodity)
    if parsed_df.empty:
        raise RetrainValidationError(
            "É necessário ao menos 1 feedback HITL resolvido ('confirmado' ou 'rejeitado') para recalibrar."
        )

    bundle = _load_bundle(str(get_settings().model_path))
    if bundle is None:
        raise RetrainValidationError("Bundle MAPDA (.joblib) indisponível para recalibração.")

    feature_cols = list(bundle["feature_cols"])
    eval_df = pd.DataFrame(feature_rows)
    _, X_eval = build_feature_matrix(eval_df, feature_cols=feature_cols)

    result = recalibrate_ensemble_weights(
        models=bundle["models"],
        X_eval=X_eval,
        y_eval=parsed_df["label"].to_numpy(),
        commodity=clean_commodity,
        top_k=top_k,
    )

    calibration_row = TenantCalibrationRun(
        id=f"cal_{uuid.uuid4().hex[:12]}",
        tenant_id=tenant_id,
        project_name=(project_name or "default").strip()[:120] or "default",
        commodity=result.commodity,
        weights_json=[float(w) for w in result.weights],
        recall_before=float(result.recall_at_top20_before),
        recall_after=float(result.recall_at_top20_after),
        n_feedback_samples=int(result.n_feedback_samples),
        weights_checksum=result.weights_checksum,
        triggered_by=triggered_by,
    )
    db.add(calibration_row)
    db.commit()
    db.refresh(calibration_row)
    return calibration_row
