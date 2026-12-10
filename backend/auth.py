"""Autenticação multi-tenant via API Key e JWT HS256 + rate limit por tenant."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, Request, status

from backend.config import Settings, get_settings
from backend.security import rate_limiter

DEFAULT_DEV_KEYS: dict[str, dict[str, str]] = {
    "orenai-dev-crixas-key": {"tenant_id": "crixas-pilot", "subject": "crixas_geologist", "role": "geologist"},
    "orenai-dev-goias-key": {"tenant_id": "goias-partner", "subject": "goias_geologist", "role": "geologist"},
}


@dataclass(frozen=True)
class AuthContext:
    """Identidade autenticada vinculada estritamente a um tenant."""

    tenant_id: str
    subject: str
    role: str = "geologist"


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_access_token(ctx: AuthContext, secret: str, ttl_seconds: int = 3600) -> str:
    """Gera JWT HS256 com tenant_id, subject, role e expiração."""
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    now = int(time.time())
    payload_dict = {
        "sub": ctx.subject,
        "tenant_id": ctx.tenant_id,
        "role": ctx.role,
        "iat": now,
        "exp": now + ttl_seconds,
    }
    payload = _b64url_encode(json.dumps(payload_dict, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = _b64url_encode(hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


def decode_access_token(token: str, secret: str) -> AuthContext:
    """Valida assinatura HS256 e expiração do JWT."""
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Token JWT malformado.")
    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = _b64url_encode(hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest())
    if not hmac.compare_digest(sig_b64, expected_sig):
        raise ValueError("Assinatura JWT inválida.")
    payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    if int(payload.get("exp", 0)) < int(time.time()):
        raise ValueError("Token JWT expirado.")
    tenant_id = str(payload.get("tenant_id", "")).strip()
    subject = str(payload.get("sub", "")).strip()
    role = str(payload.get("role", "geologist")).strip()
    if not tenant_id or not subject:
        raise ValueError("Token JWT sem tenant_id ou sub.")
    return AuthContext(tenant_id=tenant_id, subject=subject, role=role)


def resolve_api_keys() -> dict[str, dict[str, str]]:
    """Carrega chaves de API configuradas por ambiente com fallback controlado de dev."""
    raw = os.getenv("ORENAI_API_KEYS_JSON")
    if not raw:
        return dict(DEFAULT_DEV_KEYS)
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("ORENAI_API_KEYS_JSON deve ser um objeto JSON.")
    return parsed


def _authenticate_credentials(
    x_api_key: str | None,
    authorization: str | None,
    settings: Settings,
) -> AuthContext:
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Cabeçalho Authorization inválido. Use 'Bearer <token>'.",
            )
        try:
            return decode_access_token(token.strip(), settings.jwt_secret)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Token inválido ou expirado: {exc}",
            ) from exc

    if x_api_key:
        registry = resolve_api_keys()
        for candidate_key, meta in registry.items():
            if hmac.compare_digest(x_api_key.strip(), candidate_key):
                return AuthContext(
                    tenant_id=meta["tenant_id"],
                    subject=meta.get("subject", meta["tenant_id"]),
                    role=meta.get("role", "geologist"),
                )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API Key inválida.",
        )

    if not settings.auth_required:
        return AuthContext(tenant_id="public-demo", subject="local_demo", role="geologist")

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Autenticação obrigatória: envie X-API-Key ou Authorization Bearer.",
    )


def get_current_auth(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    authorization: str | None = Header(default=None, alias="Authorization"),
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    """Valida credenciais do requisitante e aplica rate limit por tenant."""
    ctx = _authenticate_credentials(x_api_key, authorization, settings)
    client_ip = request.client.host if request.client else "unknown"
    bucket_key = f"{ctx.tenant_id}:{client_ip}"
    allowed, _ = rate_limiter.check_and_consume(bucket_key, limit_override=settings.rate_limit_per_min)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Limite de requisições excedido para este tenant. Tente novamente em instantes.",
        )
    return ctx
