from collections import defaultdict
from datetime import datetime, timedelta, timezone
from threading import Lock


class RateLimiter:
    """Thread-safe sliding-window in-memory rate limiter."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._events: dict[str, list[datetime]] = defaultdict(list)

    def check_and_record(self, key: str, max_requests: int, window_seconds: int) -> tuple[bool, int]:
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(seconds=window_seconds)
        with self._lock:
            recent = [ts for ts in self._events[key] if ts > cutoff]
            if len(recent) >= max_requests:
                retry_after = max(1, int((recent[0] + timedelta(seconds=window_seconds) - now).total_seconds()))
                self._events[key] = recent
                return False, retry_after
            recent.append(now)
            self._events[key] = recent
            return True, 0

    def reset(self, prefix: str | None = None) -> None:
        with self._lock:
            if prefix is None:
                self._events.clear()
            else:
                for key in list(self._events.keys()):
                    if key.startswith(prefix):
                        del self._events[key]


rate_limiter = RateLimiter()
