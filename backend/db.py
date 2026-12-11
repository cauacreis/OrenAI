"""Persistência SQLAlchemy compatível com SQLite (local/CI) e PostgreSQL/PostGIS."""

from __future__ import annotations

from collections.abc import Generator
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text, create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from backend.config import get_settings


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Base declarativa SQLAlchemy para os modelos da OrenAI."""


class PredictionRun(Base):
    __tablename__ = "prediction_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    dataset_name: Mapped[str] = mapped_column(String(255))
    mineral_target: Mapped[str] = mapped_column(String(64), default="ouro")
    model_version: Mapped[str] = mapped_column(String(120))
    engine_used: Mapped[str] = mapped_column(String(80))
    sample_count: Mapped[int] = mapped_column(Integer)
    summary_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class PredictionTarget(Base):
    __tablename__ = "prediction_targets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prediction_id: Mapped[str] = mapped_column(String(64), ForeignKey("prediction_runs.id", ondelete="CASCADE"), index=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    sample_id: Mapped[str] = mapped_column(String(120), index=True)
    region: Mapped[str] = mapped_column(String(180))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    score: Mapped[float] = mapped_column(Float)
    percentile: Mapped[float] = mapped_column(Float, default=50.0)
    quartile: Mapped[str] = mapped_column(String(8), default="Q2")
    uncertainty: Mapped[float] = mapped_column(Float, default=0.25)
    uncertainty_level: Mapped[str] = mapped_column(String(16), default="BAIXA")
    confidence: Mapped[str] = mapped_column(String(32))
    risk: Mapped[int] = mapped_column(Integer)
    risk_level: Mapped[str] = mapped_column(String(32))
    shap_factors_json: Mapped[list] = mapped_column(JSON, default=list)
    shap_breakdown_json: Mapped[list] = mapped_column(JSON, default=list)
    data_warnings_json: Mapped[list] = mapped_column(JSON, default=list)
    geologist_rationale: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default="pendente")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class HitlFeedback(Base):
    __tablename__ = "hitl_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prediction_id: Mapped[str] = mapped_column(String(64), ForeignKey("prediction_runs.id", ondelete="CASCADE"), index=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    sample_id: Mapped[str] = mapped_column(String(120), index=True)
    status: Mapped[str] = mapped_column(String(32))
    notes: Mapped[str] = mapped_column(Text, default="")
    geologist_id: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AgentAuditLog(Base):
    __tablename__ = "agent_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prediction_id: Mapped[str] = mapped_column(String(64), ForeignKey("prediction_runs.id", ondelete="CASCADE"), index=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    intent_text: Mapped[str] = mapped_column(Text, default="")
    commodity: Mapped[str] = mapped_column(String(64))
    specialist_used: Mapped[str] = mapped_column(String(120))
    agent_summary_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None
_active_db_url: str | None = None


def _ensure_sqlite_columns(engine: Engine) -> None:
    """Garante migração leve de colunas novas em bancos SQLite locais já existentes."""
    with engine.begin() as conn:
        existing = {row[1] for row in conn.execute(text("PRAGMA table_info(prediction_targets)")).fetchall()}
        migrations = {
            "percentile": "ALTER TABLE prediction_targets ADD COLUMN percentile FLOAT DEFAULT 50.0",
            "quartile": "ALTER TABLE prediction_targets ADD COLUMN quartile VARCHAR(8) DEFAULT 'Q2'",
            "uncertainty": "ALTER TABLE prediction_targets ADD COLUMN uncertainty FLOAT DEFAULT 0.25",
            "uncertainty_level": "ALTER TABLE prediction_targets ADD COLUMN uncertainty_level VARCHAR(16) DEFAULT 'BAIXA'",
        }
        for col, ddl in migrations.items():
            if col not in existing:
                conn.execute(text(ddl))


def configure_database(database_url: str | None = None) -> Engine:
    """Inicializa engine e tabelas para o banco especificado."""
    global _engine, _SessionLocal, _active_db_url
    url = database_url or get_settings().database_url
    if _engine is not None and _active_db_url == url:
        return _engine
    if _engine is not None:
        _engine.dispose()

    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    _engine = create_engine(url, connect_args=connect_args, future=True)
    _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    _active_db_url = url
    Base.metadata.create_all(bind=_engine)
    if url.startswith("sqlite"):
        _ensure_sqlite_columns(_engine)
    return _engine


def dispose_database() -> None:
    """Fecha o pool de conexões atual (permite validar reinício limpo em testes)."""
    global _engine, _SessionLocal, _active_db_url
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None
    _active_db_url = None


def get_db() -> Generator[Session, None, None]:
    """Fornece sessão SQLAlchemy por requisição."""
    if _SessionLocal is None:
        configure_database()
    assert _SessionLocal is not None
    session = _SessionLocal()
    try:
        yield session
    finally:
        session.close()
