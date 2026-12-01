"""Unit tests for configuration, credential redaction, and rate limiters."""

from __future__ import annotations

import logging

import pytest
from app.core.config import Settings
from app.core.exceptions import UpstreamRateLimitError
from app.core.logging import CredentialRedactingFilter, redact_sensitive_text
from app.core.rate_limit import InboundSlidingWindowLimiter, TokenBucketRateLimiter

FAKE_HEX64_KEY = "a" * 64


def test_settings_rejects_placeholder_api_key() -> None:
    settings = Settings(openaq_api_key="your_openaq_api_key_here", _env_file=None)
    assert settings.has_openaq_api_key is False
    assert settings.has_valid_openaq_key_format is False
    with pytest.raises(ValueError, match="not configured"):
        settings.get_openaq_api_key_secret()


def test_settings_accepts_valid_key_without_leaking_in_repr() -> None:
    settings = Settings(openaq_api_key=FAKE_HEX64_KEY, _env_file=None)
    assert settings.has_openaq_api_key is True
    assert settings.has_valid_openaq_key_format is True
    assert FAKE_HEX64_KEY not in repr(settings)
    assert FAKE_HEX64_KEY not in str(settings)
    assert settings.get_openaq_api_key_secret() == FAKE_HEX64_KEY


def test_redact_sensitive_text_scrubs_headers_tokens_and_hex64() -> None:
    raw = (
        f"Failed calling X-API-Key: {FAKE_HEX64_KEY} "
        "Authorization=Bearer secret_tok_123 custom=mysecretval99"
    )
    scrubbed = redact_sensitive_text(raw, extra_secrets=["mysecretval99"])
    assert FAKE_HEX64_KEY not in scrubbed
    assert "secret_tok_123" not in scrubbed
    assert "mysecretval99" not in scrubbed
    assert "[REDACTED]" in scrubbed


def test_logging_filter_redacts_api_key_in_record() -> None:
    logger = logging.getLogger("airscope.test.redact")
    logger.handlers.clear()
    logger.propagate = False
    records: list[str] = []

    class _CaptureHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record.getMessage())

    handler = _CaptureHandler()
    handler.addFilter(CredentialRedactingFilter(secrets=[FAKE_HEX64_KEY]))
    logger.addHandler(handler)
    logger.warning("Request failed with api_key=%s", FAKE_HEX64_KEY)

    assert len(records) == 1
    assert FAKE_HEX64_KEY not in records[0]
    assert "[REDACTED]" in records[0]


def test_token_bucket_rate_limiter_respects_upstream_reset_pause() -> None:
    limiter = TokenBucketRateLimiter(
        max_per_minute=50,
        max_wait_seconds=0.05,
        min_remaining_buffer=2,
    )
    limiter.acquire()
    limiter.update_from_headers(limit=60, remaining=1, used=59, reset_seconds=30)
    snap = limiter.snapshot()
    assert snap["upstream_remaining"] == 1
    assert snap["client_pause_remaining_seconds"] > 0

    with pytest.raises(UpstreamRateLimitError):
        limiter.acquire()


def test_inbound_sliding_window_limiter_blocks_burst_over_limit() -> None:
    limiter = InboundSlidingWindowLimiter(max_requests_per_minute=2)
    assert limiter.allow("127.0.0.1")[0] is True
    assert limiter.allow("127.0.0.1")[0] is True
    allowed, retry_after = limiter.allow("127.0.0.1")
    assert allowed is False
    assert retry_after >= 1
