"""Ambiente Alembic da OrenAI (compatível com SQLite local/CI e PostgreSQL/PostGIS).

- Resolve a URL dinamicamente a partir de `DATABASE_URL` (env), opção `sqlalchemy.url`
  passada ao objeto `Config`, ou fallback `backend.config.get_settings().database_url`.
- Usa `Base.metadata` de `backend.db` como `target_metadata` para suporte a `autogenerate`.
"""

from __future__ import annotations

import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import create_engine, pool

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend.config import get_settings  # noqa: E402
from backend.db import Base  # noqa: E402

config = context.config

if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _resolve_database_url() -> str:
    """Determina a URL do banco sem depender de credenciais hardcoded no alembic.ini."""
    env_url = os.environ.get("DATABASE_URL", "").strip()
    if env_url:
        return env_url
    ini_url = (config.get_main_option("sqlalchemy.url") or "").strip()
    if ini_url:
        return ini_url
    return get_settings().database_url


def run_migrations_offline() -> None:
    """Executa migrações em modo offline (--sql) emitindo DDL sem abrir conexão."""
    url = _resolve_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        render_as_batch=url.startswith("sqlite"),
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Executa migrações em modo online conectando diretamente ao banco alvo."""
    url = _resolve_database_url()
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    connectable = create_engine(
        url,
        connect_args=connect_args,
        poolclass=pool.NullPool,
        future=True,
    )
    try:
        with connectable.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
                render_as_batch=url.startswith("sqlite"),
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
