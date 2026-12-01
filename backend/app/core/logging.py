"""Structured logging with mandatory credential and header redaction."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterable
from datetime import UTC, datetime

_REDACTED = "[REDACTED]"

_HEADER_SECRET_RE = re.compile(
    r"(?i)\b(x-api-key|openaq_api_key|api_key|apikey|authorization)\b(\s*[:=]\s*|\s+)([^\s,;\"'\}]+)"
)
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*")
_HEX64_RE = re.compile(r"\b[0-9a-f]{64}\b")


def redact_sensitive_text(text: str, extra_secrets: Iterable[str] = ()) -> str:
    """Redact credentials, auth headers, and 64-char hex keys from arbitrary log text."""
    sanitized = text
    for secret in extra_secrets:
        if secret and len(secret) >= 6:
            sanitized = sanitized.replace(secret, _REDACTED)
    sanitized = _BEARER_RE.sub(f"Bearer {_REDACTED}", sanitized)
    sanitized = _HEADER_SECRET_RE.sub(rf"\1\2{_REDACTED}", sanitized)
    sanitized = _HEX64_RE.sub(_REDACTED, sanitized)
    return sanitized


class CredentialRedactingFilter(logging.Filter):
    """Logging filter that scrubs credentials from messages, args, and extra fields."""

    def __init__(self, secrets: Iterable[str] = ()) -> None:
        super().__init__()
        self._secrets = tuple(s for s in secrets if s)

    def update_secrets(self, secrets: Iterable[str]) -> None:
        """Update explicit secret values to redact."""
        self._secrets = tuple(s for s in secrets if s)

    def filter(self, record: logging.LogRecord) -> bool:
        """Sanitize record message and arguments in place."""
        rendered = record.getMessage()
        record.msg = redact_sensitive_text(rendered, self._secrets)
        record.args = ()
        return True


class StructuredJsonFormatter(logging.Formatter):
    """Compact JSON formatter for structured server logs."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = redact_sensitive_text(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO", secrets: Iterable[str] = ()) -> logging.Logger:
    """Configure AirScope Lab root logger with redaction and structured JSON formatting."""
    logger = logging.getLogger("airscope")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.handlers.clear()
    logger.propagate = False

    handler = logging.StreamHandler()
    handler.setFormatter(StructuredJsonFormatter())
    handler.addFilter(CredentialRedactingFilter(secrets=secrets))
    logger.addHandler(handler)
    return logger
