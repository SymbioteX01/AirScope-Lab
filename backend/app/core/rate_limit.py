"""Thread-safe outbound OpenAQ token-bucket limiter and inbound API rate limiter."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass

from app.core.exceptions import UpstreamRateLimitError


@dataclass(slots=True)
class RateLimitSnapshot:
    """Latest observed upstream OpenAQ and client-side rate-limit state."""

    configured_max_per_minute: int
    upstream_limit: int | None = None
    upstream_remaining: int | None = None
    upstream_used: int | None = None
    upstream_reset_seconds: int | None = None
    paused_until_monotonic: float = 0.0


class TokenBucketRateLimiter:
    """Client-side token bucket enforcing OpenAQ API v3 rate limits responsibly."""

    def __init__(
        self,
        max_per_minute: int = 50,
        *,
        max_wait_seconds: float = 5.0,
        min_remaining_buffer: int = 2,
    ) -> None:
        self.max_per_minute = max(1, max_per_minute)
        self.max_wait_seconds = max(0.0, max_wait_seconds)
        self.min_remaining_buffer = max(0, min_remaining_buffer)

        self._capacity = float(self.max_per_minute)
        self._tokens = float(self.max_per_minute)
        self._refill_per_second = float(self.max_per_minute) / 60.0
        self._last_refill = time.monotonic()
        self._lock = threading.Lock()
        self._snapshot = RateLimitSnapshot(configured_max_per_minute=self.max_per_minute)

    def acquire(self) -> None:
        """Consume one request token, waiting up to `max_wait_seconds` or raising 429."""
        while True:
            with self._lock:
                now = time.monotonic()
                if self._snapshot.paused_until_monotonic > now:
                    wait_needed = self._snapshot.paused_until_monotonic - now
                    if wait_needed > self.max_wait_seconds:
                        raise UpstreamRateLimitError(
                            "OpenAQ upstream rate-limit buffer reached; retry after reset.",
                            details={"retry_after_seconds": round(wait_needed, 2)},
                        )
                    sleep_for = wait_needed
                else:
                    elapsed = max(0.0, now - self._last_refill)
                    self._tokens = min(
                        self._capacity,
                        self._tokens + elapsed * self._refill_per_second,
                    )
                    self._last_refill = now
                    if self._tokens >= 1.0:
                        self._tokens -= 1.0
                        return
                    sleep_for = (1.0 - self._tokens) / self._refill_per_second
                    if sleep_for > self.max_wait_seconds:
                        raise UpstreamRateLimitError(
                            "Client-side OpenAQ rate limit reached; please slow down requests.",
                            details={"retry_after_seconds": round(sleep_for, 2)},
                        )
            time.sleep(min(sleep_for, 0.25))

    def update_from_headers(
        self,
        *,
        limit: int | None,
        remaining: int | None,
        used: int | None,
        reset_seconds: int | None,
    ) -> None:
        """Update limiter state using OpenAQ `x_ratelimit_*` response headers."""
        with self._lock:
            self._snapshot.upstream_limit = limit
            self._snapshot.upstream_remaining = remaining
            self._snapshot.upstream_used = used
            self._snapshot.upstream_reset_seconds = reset_seconds
            if (
                remaining is not None
                and reset_seconds is not None
                and remaining <= self.min_remaining_buffer
                and reset_seconds > 0
            ):
                self._snapshot.paused_until_monotonic = time.monotonic() + float(reset_seconds)

    def snapshot(self) -> dict[str, int | float | None]:
        """Return a safe dictionary snapshot of current rate-limit telemetry."""
        with self._lock:
            now = time.monotonic()
            pause_remaining = max(0.0, self._snapshot.paused_until_monotonic - now)
            return {
                "configured_max_per_minute": self._snapshot.configured_max_per_minute,
                "upstream_limit": self._snapshot.upstream_limit,
                "upstream_remaining": self._snapshot.upstream_remaining,
                "upstream_used": self._snapshot.upstream_used,
                "upstream_reset_seconds": self._snapshot.upstream_reset_seconds,
                "client_pause_remaining_seconds": round(pause_remaining, 2),
            }


class InboundSlidingWindowLimiter:
    """Per-client sliding-window rate limiter protecting backend routes."""

    def __init__(self, max_requests_per_minute: int = 120) -> None:
        self.max_requests_per_minute = max(1, max_requests_per_minute)
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, client_key: str) -> tuple[bool, int]:
        """Return `(allowed, retry_after_seconds)` for the given client key."""
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            bucket = self._hits[client_key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests_per_minute:
                retry_after = max(1, int(60.0 - (now - bucket[0])) + 1)
                return False, retry_after
            bucket.append(now)
            return True, 0
