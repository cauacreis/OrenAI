"""Aplicação FastAPI principal da OrenAI."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.auth import AuthContext, create_access_token, get_current_auth
from backend.config import get_settings
from backend.db import check_database_health, configure_database
from backend.routers import export, feedback, predict, reports, retrain
from backend.schemas import HealthResponse, TokenResponse
from backend.services.predictor import is_mapda_package_available, is_model_available


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_database()
    yield


def create_app() -> FastAPI:
    """Constrói e configura a instância FastAPI com CORS, DB e routers v1."""
    settings = get_settings()
    app = FastAPI(
        title="OrenAI MAPDA & MAS API",
        version="1.0.0",
        description="API para inferência geoquímica, explicabilidade TreeSHAP, revisão HITL e exportação GIS.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health", response_model=HealthResponse, tags=["health"])
    def health_check() -> HealthResponse:
        current = get_settings()
        db_ok = check_database_health()
        return HealthResponse(
            status="ok" if db_ok else "degraded",
            service="orenai-api",
            version="1.0.0",
            model_loaded=is_model_available(),
            mapda_package_available=is_mapda_package_available(),
            auth_required=current.auth_required,
            db_ok=db_ok,
        )

    @app.post("/api/v1/auth/token", response_model=TokenResponse, tags=["auth"])
    def issue_token(auth: AuthContext = Depends(get_current_auth)) -> TokenResponse:
        current = get_settings()
        token = create_access_token(auth, current.jwt_secret, ttl_seconds=current.jwt_ttl_seconds)
        return TokenResponse(
            access_token=token,
            token_type="bearer",
            tenant_id=auth.tenant_id,
            role=auth.role,
            expires_in=current.jwt_ttl_seconds,
        )

    app.include_router(predict.router)
    app.include_router(feedback.router)
    app.include_router(export.router)
    app.include_router(retrain.router)
    app.include_router(reports.router)
    return app


app = create_app()
