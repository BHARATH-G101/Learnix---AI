"""API key pools: use several keys per AI provider in turn, rest keys that hit limits, skip keys that stop working.

Keys are taken round-robin, so usage is spread across all of them (e.g. keys from different people's accounts).
- rate limited (HTTP 429)     -> that key rests for the time the provider asks (default 60 s), the next key is used
- rejected (401/403, invalid) -> that key is skipped for an hour (fix or remove it in .env)
- temporary error (5xx, timeout, network) -> that key rests 20 s, the next key is used
- the request itself is wrong (same for every key) -> stop trying keys for this provider
Key values are never logged or shown; status uses "#2 ...ab12" labels.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable
from typing import TypeVar

log = logging.getLogger("learnix.llm.keys")
T = TypeVar("T")


class KeyAuthError(Exception):
    """The key is invalid, revoked or not allowed."""


class KeyRateLimited(Exception):
    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class KeyTransient(Exception):
    """Temporary provider problem (5xx, overloaded, timeout)."""


class RequestRejected(Exception):
    """The provider rejected the request itself (it would fail with every key)."""


class AllKeysFailed(RuntimeError):
    pass


def split_keys(*values: str | None) -> list[str]:
    """Merge single keys and comma/space separated lists, keeping order and dropping duplicates."""
    out: list[str] = []
    for v in values:
        for part in re.split(r"[,\s;]+", v or ""):
            part = part.strip().strip('"').strip("'")
            if part and part not in out:
                out.append(part)
    return out


class KeyPool:
    def __init__(self, provider: str, keys: list[str]):
        self.provider = provider
        self.keys = list(keys)
        self._until = [0.0] * len(keys)
        self._reason = [""] * len(keys)
        self._next = 0
        self._lock = threading.Lock()

    def label(self, i: int) -> str:
        k = self.keys[i]
        return f"#{i + 1} ...{k[-4:]}" if len(k) > 8 else f"#{i + 1}"

    def order(self) -> list[int]:
        """Ready keys for one request, starting with the next key in turn (round-robin)."""
        now = time.monotonic()
        with self._lock:
            n = len(self.keys)
            if not n:
                return []
            start = self._next
            self._next = (self._next + 1) % n
            return [(start + j) % n for j in range(n) if self._until[(start + j) % n] <= now]

    def rest(self, i: int, seconds: float, reason: str) -> None:
        with self._lock:
            self._until[i] = time.monotonic() + seconds
            self._reason[i] = reason
        log.warning("%s key %s: %s - resting %.0fs", self.provider, self.label(i), reason, seconds)

    def ok(self, i: int) -> None:
        with self._lock:
            self._until[i] = 0.0
            self._reason[i] = ""

    def status(self) -> dict:
        now = time.monotonic()
        with self._lock:
            resting = [{"key": self.label(i), "reason": self._reason[i], "seconds_left": int(self._until[i] - now) + 1}
                       for i in range(len(self.keys)) if self._until[i] > now]
        return {"keys": len(self.keys), "ready": len(self.keys) - len(resting), "resting": resting}

    def run(self, call: Callable[[str], T]) -> tuple[T, int]:
        """Call with each ready key in turn until one works. Returns (result, key index)."""
        errors: list[str] = []
        for i in self.order():
            try:
                result = call(self.keys[i])
            except KeyRateLimited as exc:
                self.rest(i, max(5.0, min(exc.retry_after or 60.0, 3600.0)), "rate limited")
                errors.append(f"key {self.label(i)} rate limited")
            except KeyAuthError as exc:
                self.rest(i, 3600.0, f"rejected: {exc}"[:120])
                errors.append(f"key {self.label(i)} rejected: {exc}")
            except KeyTransient as exc:
                self.rest(i, 20.0, f"temporary error: {exc}"[:120])
                errors.append(f"key {self.label(i)} temporary error: {exc}")
            except RequestRejected:
                raise
            else:
                self.ok(i)
                return result, i
        if not errors:
            why = "; ".join(sorted({r for r in self._reason if r})) or "recent errors"
            raise AllKeysFailed(f"all {self.provider} keys are resting ({why})")
        raise AllKeysFailed("; ".join(errors))


_pools: dict[str, KeyPool] = {}
_pools_lock = threading.Lock()


def get_pool(provider: str, keys: list[str]) -> KeyPool:
    """One pool per provider; rebuilt when the configured keys change."""
    with _pools_lock:
        pool = _pools.get(provider)
        if pool is None or pool.keys != keys:
            pool = _pools[provider] = KeyPool(provider, keys)
        return pool


def reset_pools() -> None:
    with _pools_lock:
        _pools.clear()


def retry_after_seconds(headers, body: dict | None = None) -> float | None:
    """Read how long to wait from a Retry-After header or Google's RetryInfo ('30s')."""
    try:
        v = headers.get("retry-after") if headers else None
        if v:
            return float(v)
    except (TypeError, ValueError):
        pass
    try:
        for d in (body or {}).get("error", {}).get("details", []) or []:
            delay = d.get("retryDelay")
            if delay:
                return float(str(delay).rstrip("s"))
    except (TypeError, ValueError, AttributeError):
        pass
    return None
