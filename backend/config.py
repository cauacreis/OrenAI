"""Configurações centrais do backend OrenAI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MODEL_PATH = ROOT_DIR / "experiments" / "models" / "orenai_mapda_goias_gold.joblib"


def _parse_bool(raw: str | None, default: bool) -> bool:
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    """Parâmetros imutáveis lidos de variáveis de ambiente."""

    database_url: str
    model_path: Path
    auth_required: bool
    jwt_secret: str
    jwt_ttl_seconds: int
    rate_limit_per_min: int
    max_upload_bytes: int
    cors_origins: tuple[str, ...]


def get_settings() -> Settings:
    """Lê configurações atuais de ambiente em tempo de execução."""
    max_mb = int(os.getenv("ORENAI_MAX_UPLOAD_MB", "15"))
    raw_origins = os.getenv(
        "ORENAI_CORS_ORIGINS",
        "http://localhost:8787,http://127.0.0.1:8787,http://localhost:3000,http://127.0.0.1:3000",
    )
    origins = tuple(o.strip() for o in raw_origins.split(",") if o.strip())
    return Settings(
        database_url=os.getenv("DATABASE_URL", f"sqlite:///{(ROOT_DIR / 'orenai_local.db').as_posix()}"),
        model_path=Path(os.getenv("ORENAI_MODEL_PATH", str(DEFAULT_MODEL_PATH))),
        auth_required=_parse_bool(os.getenv("ORENAI_AUTH_REQUIRED"), True),
        jwt_secret=os.getenv("ORENAI_JWT_SECRET", "orenai-local-dev-secret-change-in-prod"),
        jwt_ttl_seconds=int(os.getenv("ORENAI_JWT_TTL_SECONDS", "3600")),
        rate_limit_per_min=int(os.getenv("ORENAI_RATE_LIMIT_PER_MIN", "120")),
        max_upload_bytes=max_mb * 1024 * 1024,
        cors_origins=origins,
    )
