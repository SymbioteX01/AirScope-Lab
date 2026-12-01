"""Thread-safe TTL cache with optional JSON disk persistence for OpenAQ responses."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any


class TTLCache:
    """Deterministic TTL cache backed by memory and optional JSON files on disk."""

    def __init__(self, *, cache_dir: Path | None = None, ttl_seconds: int = 900) -> None:
        self.ttl_seconds = max(0, ttl_seconds)
        self.cache_dir = cache_dir
        self._lock = threading.Lock()
        self._memory: dict[str, tuple[float, Any]] = {}
        if self.cache_dir is not None and self.ttl_seconds > 0:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def build_key(namespace: str, params: dict[str, Any]) -> str:
        """Build a deterministic SHA-256 cache key from endpoint namespace and params."""
        canonical = json.dumps(
            {"namespace": namespace, "params": params},
            sort_keys=True,
            default=str,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def get(self, key: str) -> Any | None:
        """Return cached payload if present and unexpired, else None."""
        if self.ttl_seconds <= 0:
            return None
        now = time.time()
        with self._lock:
            entry = self._memory.get(key)
            if entry is not None:
                expires_at, payload = entry
                if expires_at > now:
                    return payload
                del self._memory[key]

            if self.cache_dir is not None:
                disk_path = self.cache_dir / f"{key}.json"
                if disk_path.exists():
                    try:
                        raw = json.loads(disk_path.read_text(encoding="utf-8"))
                        expires_at = float(raw.get("expires_at", 0.0))
                        if expires_at > now:
                            payload = raw["payload"]
                            self._memory[key] = (expires_at, payload)
                            return payload
                        disk_path.unlink(missing_ok=True)
                    except (OSError, ValueError, KeyError, TypeError):
                        disk_path.unlink(missing_ok=True)
        return None

    def set(self, key: str, payload: Any) -> None:
        """Store JSON-serializable payload with configured TTL."""
        if self.ttl_seconds <= 0:
            return
        expires_at = time.time() + float(self.ttl_seconds)
        with self._lock:
            self._memory[key] = (expires_at, payload)
            if self.cache_dir is not None:
                disk_path = self.cache_dir / f"{key}.json"
                serialized = json.dumps(
                    {"expires_at": expires_at, "payload": payload},
                    default=str,
                )
                disk_path.write_text(serialized, encoding="utf-8")

    def clear(self) -> None:
        """Clear both in-memory and on-disk cached entries."""
        with self._lock:
            self._memory.clear()
            if self.cache_dir is not None and self.cache_dir.exists():
                for item in self.cache_dir.glob("*.json"):
                    item.unlink(missing_ok=True)

    def stats(self) -> dict[str, int | bool]:
        """Return cache configuration and active entry count."""
        with self._lock:
            now = time.time()
            active_memory = sum(1 for exp, _ in self._memory.values() if exp > now)
            return {
                "enabled": self.ttl_seconds > 0,
                "ttl_seconds": self.ttl_seconds,
                "memory_entries": active_memory,
                "disk_enabled": self.cache_dir is not None and self.ttl_seconds > 0,
            }
