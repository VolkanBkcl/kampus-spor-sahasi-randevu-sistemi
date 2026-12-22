"""Basit, bellek içi başarısız giriş sınırlayıcı (tek süreçli kurulum için)."""
import threading
import time
from collections import defaultdict, deque

from .config import settings

_failures: dict[str, deque[float]] = defaultdict(deque)
_lock = threading.Lock()


def _prune(key: str, now: float) -> deque[float]:
    window = settings.login_lock_minutes * 60
    q = _failures[key]
    while q and now - q[0] > window:
        q.popleft()
    return q


def is_locked(key: str, limit: int | None = None) -> bool:
    with _lock:
        return len(_prune(key, time.monotonic())) >= (limit or settings.login_max_failures)


def record_failure(key: str) -> None:
    with _lock:
        now = time.monotonic()
        _prune(key, now).append(now)


def reset(key: str) -> None:
    with _lock:
        _failures.pop(key, None)
