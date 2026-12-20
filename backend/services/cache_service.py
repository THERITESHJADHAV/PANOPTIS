"""Thread-safe in-memory cache with freshness metadata and in-flight deduplication."""

import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable


class CacheService:
    """Thread-safe in-memory cache storing data, timestamps, refresh state, and errors."""

    def __init__(self):
        self._lock = threading.Lock()
        self._entries: dict[str, dict[str, Any]] = {}
        self._inflight: dict[str, threading.Event] = {}

    def set(self, key: str, data: Any, error: str | None = None) -> None:
        """Store a fresh value in the cache."""
        now = time.time()
        with self._lock:
            self._entries[key] = {
                "data": data,
                "collected_at": now,
                "collected_at_iso": datetime.now(timezone.utc).isoformat(),
                "refreshing": False,
                "error": error,
            }

    def set_error(self, key: str, error: str) -> None:
        """Record a collection error while preserving any previously cached data."""
        with self._lock:
            existing = self._entries.get(key)
            if existing:
                existing["error"] = error
                existing["refreshing"] = False
            else:
                self._entries[key] = {
                    "data": None,
                    "collected_at": None,
                    "collected_at_iso": None,
                    "refreshing": False,
                    "error": error,
                }

    def set_refreshing(self, key: str, refreshing: bool) -> None:
        with self._lock:
            if key in self._entries:
                self._entries[key]["refreshing"] = refreshing

    def get(self, key: str, max_age_seconds: float | None = None) -> dict[str, Any] | None:
        """Return cached entry with age and staleness metadata, or None if missing."""
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            collected_at = entry["collected_at"]
            age = round(time.time() - collected_at, 2) if collected_at is not None else None
            is_stale = (
                age is None
                or (max_age_seconds is not None and age > max_age_seconds)
            )
            return {
                "data": entry["data"],
                "collected_at": collected_at,
                "collected_at_iso": entry["collected_at_iso"],
                "age_seconds": age,
                "is_stale": is_stale,
                "refreshing": entry["refreshing"],
                "error": entry["error"],
            }

    def get_or_compute(
        self,
        key: str,
        max_age_seconds: float,
        fetcher: Callable[[], Any],
    ) -> dict[str, Any]:
        """Return fresh cached data or compute once, sharing in-flight work across callers."""
        cached = self.get(key, max_age_seconds=max_age_seconds)
        if cached is not None and cached["data"] is not None and not cached["is_stale"]:
            return cached

        leader = False
        with self._lock:
            # Re-check inside lock
            entry = self._entries.get(key)
            if entry is not None and entry["data"] is not None and entry["collected_at"] is not None:
                if (time.time() - entry["collected_at"]) <= max_age_seconds:
                    return self.get(key, max_age_seconds=max_age_seconds)  # type: ignore[return-value]

            event = self._inflight.get(key)
            if event is None:
                event = threading.Event()
                self._inflight[key] = event
                leader = True
                if entry is not None:
                    entry["refreshing"] = True

        if not leader:
            # Wait for the in-flight leader to finish, then return shared result
            event.wait(timeout=30.0)
            result = self.get(key, max_age_seconds=max_age_seconds)
            if result is not None:
                return result

        try:
            data = fetcher()
            self.set(key, data)
        except Exception as exc:
            self.set_error(key, str(exc))
        finally:
            if leader:
                with self._lock:
                    ev = self._inflight.pop(key, None)
                    if ev is not None:
                        ev.set()

        return self.get(key, max_age_seconds=max_age_seconds) or {
            "data": None,
            "collected_at": None,
            "collected_at_iso": None,
            "age_seconds": None,
            "is_stale": True,
            "refreshing": False,
            "error": "Collection failed.",
        }

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
