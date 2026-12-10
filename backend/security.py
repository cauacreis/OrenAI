"""Utilitários de segurança defensiva: path traversal, CSV injection e rate limiting."""

from __future__ import annotations

import re
import threading
import time
from collections import defaultdict, deque
from pathlib import PurePosixPath

_FILENAME_SAFE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_NUMERIC_RE = re.compile(r"^[+-]?\d+(\.\d+)?([eE][+-]?\d+)?$")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def sanitize_filename(raw_name: str | None) -> str:
    """Valida e normaliza nome de arquivo contra path traversal e caracteres inválidos."""
    if not raw_name or not isinstance(raw_name, str):
        raise ValueError("Nome de arquivo ausente.")
    if "\x00" in raw_name or "/" in raw_name or "\\" in raw_name or ".." in raw_name:
        raise ValueError("Nome de arquivo inválido: caminho não permitido.")
    leaf = PurePosixPath(raw_name.strip()).name
    if not leaf or leaf.startswith(".") or not _FILENAME_SAFE_RE.match(leaf):
        raise ValueError("Nome de arquivo inválido: use apenas letras, números, ponto, hífen ou underscore.")
    return leaf


def neutralize_csv_cell(value: object) -> str:
    """Protege textos contra formula injection ao exportar ou serializar planilhas/GIS."""
    if value is None:
        return ""
    text = str(value)
    if not text:
        return ""
    stripped = text.lstrip()
    if stripped and stripped[0] in _FORMULA_PREFIXES and not _NUMERIC_RE.match(stripped):
        return f"'{text}"
    return text


class SlidingWindowRateLimiter:
    """Limitador simples por janela deslizante em memória (seguro para múltiplas threads)."""

    def __init__(self, max_requests: int = 120, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def reset(self) -> None:
        """Limpa contadores armazenados (útil em suítes de teste)."""
        with self._lock:
            self._hits.clear()

    def check_and_consume(self, key: str, limit_override: int | None = None) -> tuple[bool, int]:
        """Registra tentativa e informa se está dentro do limite e quanto resta."""
        limit = limit_override if limit_override is not None else self.max_requests
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                return False, 0
            bucket.append(now)
            return True, max(0, limit - len(bucket))


rate_limiter = SlidingWindowRateLimiter()
