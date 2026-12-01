"""Domain exception hierarchy with safe, non-secret HTTP error mapping."""

from __future__ import annotations


class AirScopeError(Exception):
    """Base exception for AirScope Lab domain and integration errors."""

    status_code: int = 500
    error_code: str = "internal_error"

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: str | None = None,
        details: dict[str, object] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code
        self.details = details or {}


class ConfigurationError(AirScopeError):
    """Raised when required server-side configuration (e.g. API key) is missing or invalid."""

    status_code = 503
    error_code = "configuration_error"


class ValidationInputError(AirScopeError):
    """Raised when caller input fails domain or OpenAQ parameter validation."""

    status_code = 422
    error_code = "validation_error"


class ResourceNotFoundError(AirScopeError):
    """Raised when a requested OpenAQ resource does not exist."""

    status_code = 404
    error_code = "not_found"


class UpstreamAuthError(AirScopeError):
    """Raised when OpenAQ rejects authentication or forbids access."""

    status_code = 502
    error_code = "upstream_auth_error"


class UpstreamRateLimitError(AirScopeError):
    """Raised when client-side or upstream OpenAQ rate limits are exceeded."""

    status_code = 429
    error_code = "rate_limit_exceeded"


class UpstreamTimeoutError(AirScopeError):
    """Raised when an OpenAQ API request times out."""

    status_code = 504
    error_code = "upstream_timeout"


class UpstreamAPIError(AirScopeError):
    """Raised for unexpected upstream OpenAQ API errors."""

    status_code = 502
    error_code = "upstream_api_error"
