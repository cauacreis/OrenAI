"""Schema inicial OrenAI: 6 tabelas núcleo (predições, alvos, HITL, auditoria, calibração e laudos).

Revision ID: 0001_initial_orenai
Revises:
Create Date: 2026-12-12
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_orenai"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "prediction_runs",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("project_name", sa.String(length=120), nullable=False, server_default=sa.text("'default'")),
        sa.Column("dataset_name", sa.String(length=255), nullable=False),
        sa.Column("mineral_target", sa.String(length=64), nullable=False, server_default=sa.text("'ouro'")),
        sa.Column("model_version", sa.String(length=120), nullable=False),
        sa.Column("engine_used", sa.String(length=80), nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("summary_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_prediction_runs_tenant_id", "prediction_runs", ["tenant_id"])
    op.create_index("ix_prediction_runs_project_name", "prediction_runs", ["project_name"])

    op.create_table(
        "prediction_targets",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "prediction_id",
            sa.String(length=64),
            sa.ForeignKey("prediction_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("sample_id", sa.String(length=120), nullable=False),
        sa.Column("region", sa.String(length=180), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("percentile", sa.Float(), nullable=False, server_default=sa.text("50.0")),
        sa.Column("quartile", sa.String(length=8), nullable=False, server_default=sa.text("'Q2'")),
        sa.Column("uncertainty", sa.Float(), nullable=False, server_default=sa.text("0.25")),
        sa.Column("uncertainty_level", sa.String(length=16), nullable=False, server_default=sa.text("'BAIXA'")),
        sa.Column("confidence", sa.String(length=32), nullable=False),
        sa.Column("risk", sa.Integer(), nullable=False),
        sa.Column("risk_level", sa.String(length=32), nullable=False),
        sa.Column("shap_factors_json", sa.JSON(), nullable=False),
        sa.Column("shap_breakdown_json", sa.JSON(), nullable=False),
        sa.Column("data_warnings_json", sa.JSON(), nullable=False),
        sa.Column("raw_features_json", sa.JSON(), nullable=False),
        sa.Column("geologist_rationale", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default=sa.text("'pendente'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_prediction_targets_prediction_id", "prediction_targets", ["prediction_id"])
    op.create_index("ix_prediction_targets_tenant_id", "prediction_targets", ["tenant_id"])
    op.create_index("ix_prediction_targets_sample_id", "prediction_targets", ["sample_id"])

    op.create_table(
        "hitl_feedback",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "prediction_id",
            sa.String(length=64),
            sa.ForeignKey("prediction_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("sample_id", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("geologist_id", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_hitl_feedback_prediction_id", "hitl_feedback", ["prediction_id"])
    op.create_index("ix_hitl_feedback_tenant_id", "hitl_feedback", ["tenant_id"])
    op.create_index("ix_hitl_feedback_sample_id", "hitl_feedback", ["sample_id"])

    op.create_table(
        "agent_audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "prediction_id",
            sa.String(length=64),
            sa.ForeignKey("prediction_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("intent_text", sa.Text(), nullable=False),
        sa.Column("commodity", sa.String(length=64), nullable=False),
        sa.Column("specialist_used", sa.String(length=120), nullable=False),
        sa.Column("agent_summary_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_agent_audit_logs_prediction_id", "agent_audit_logs", ["prediction_id"])
    op.create_index("ix_agent_audit_logs_tenant_id", "agent_audit_logs", ["tenant_id"])

    op.create_table(
        "tenant_calibration_runs",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("project_name", sa.String(length=120), nullable=False, server_default=sa.text("'default'")),
        sa.Column("commodity", sa.String(length=64), nullable=False, server_default=sa.text("'ouro'")),
        sa.Column("weights_json", sa.JSON(), nullable=False),
        sa.Column("recall_before", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column("recall_after", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column("n_feedback_samples", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("weights_checksum", sa.String(length=64), nullable=False),
        sa.Column("triggered_by", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_tenant_calibration_runs_tenant_id", "tenant_calibration_runs", ["tenant_id"])

    op.create_table(
        "report_artifacts",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column(
            "prediction_id",
            sa.String(length=64),
            sa.ForeignKey("prediction_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("project_name", sa.String(length=120), nullable=False, server_default=sa.text("'default'")),
        sa.Column("generated_by", sa.String(length=120), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("summary_json", sa.JSON(), nullable=False),
        sa.Column("canonical_payload_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_report_artifacts_prediction_id", "report_artifacts", ["prediction_id"])
    op.create_index("ix_report_artifacts_tenant_id", "report_artifacts", ["tenant_id"])
    op.create_index("ix_report_artifacts_sha256_hash", "report_artifacts", ["sha256_hash"])


def downgrade() -> None:
    op.drop_index("ix_report_artifacts_sha256_hash", table_name="report_artifacts")
    op.drop_index("ix_report_artifacts_tenant_id", table_name="report_artifacts")
    op.drop_index("ix_report_artifacts_prediction_id", table_name="report_artifacts")
    op.drop_table("report_artifacts")

    op.drop_index("ix_tenant_calibration_runs_tenant_id", table_name="tenant_calibration_runs")
    op.drop_table("tenant_calibration_runs")

    op.drop_index("ix_agent_audit_logs_tenant_id", table_name="agent_audit_logs")
    op.drop_index("ix_agent_audit_logs_prediction_id", table_name="agent_audit_logs")
    op.drop_table("agent_audit_logs")

    op.drop_index("ix_hitl_feedback_sample_id", table_name="hitl_feedback")
    op.drop_index("ix_hitl_feedback_tenant_id", table_name="hitl_feedback")
    op.drop_index("ix_hitl_feedback_prediction_id", table_name="hitl_feedback")
    op.drop_table("hitl_feedback")

    op.drop_index("ix_prediction_targets_sample_id", table_name="prediction_targets")
    op.drop_index("ix_prediction_targets_tenant_id", table_name="prediction_targets")
    op.drop_index("ix_prediction_targets_prediction_id", table_name="prediction_targets")
    op.drop_table("prediction_targets")

    op.drop_index("ix_prediction_runs_project_name", table_name="prediction_runs")
    op.drop_index("ix_prediction_runs_tenant_id", table_name="prediction_runs")
    op.drop_table("prediction_runs")
