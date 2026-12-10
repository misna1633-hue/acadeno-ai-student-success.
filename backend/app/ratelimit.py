"""In-memory sliding-window rate limiter and login lockout (single-process; use Redis for multi-worker deployments)."""
import os
import time
from collections import defaultdict, deque
from typing import Callable


class RateLimiter:
    def __init__(self, limit: int, window_s: float, clock: Callable[[], float] = time.monotonic):
        self.limit, self.window, self.clock = limit, window_s, clock
        self._hits = defaultdict(deque)

    def _prune(self, key):
        q, now = self._hits[key], self.clock()
        while q and now - q[0] >= self.window:
            q.popleft()
        return q

    def allow(self, key: str) -> bool:
        """Record a hit; False when the key already used its budget in the window."""
        q = self._prune(key)
        if len(q) >= self.limit:
            return False
        q.append(self.clock())
        return True

    def retry_after(self, key: str) -> int:
        q = self._prune(key)
        return 0 if len(q) < self.limit else max(1, int(self.window - (self.clock() - q[0])) + 1)


class LoginLockout:
    """Lock an identifier for `lock_s` after `max_failures` consecutive failures."""

    def __init__(self, max_failures: int = 5, lock_s: float = 900, clock: Callable[[], float] = time.monotonic):
        self.max, self.lock, self.clock = max_failures, lock_s, clock
        self._fails, self._locked_until = defaultdict(int), {}

    def is_locked(self, key: str) -> int:
        """Seconds remaining (0 = not locked)."""
        until = self._locked_until.get(key)
        if until is None:
            return 0
        left = until - self.clock()
        if left <= 0:
            self._locked_until.pop(key, None)
            self._fails.pop(key, None)
            return 0
        return int(left) + 1

    def failure(self, key: str):
        self._fails[key] += 1
        if self._fails[key] >= self.max:
            self._locked_until[key] = self.clock() + self.lock

    def success(self, key: str):
        self._fails.pop(key, None)
        self._locked_until.pop(key, None)


login_limiter = RateLimiter(limit=int(os.getenv("LOGIN_RATE_LIMIT", "20")), window_s=60)            # per client IP per minute
activation_limiter = RateLimiter(limit=int(os.getenv("ACTIVATION_RATE_LIMIT", "10")), window_s=300)  # per client IP per 5 min
lockout = LoginLockout()
