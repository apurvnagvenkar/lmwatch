"""In-memory per-client rate limiting for public, unauthenticated endpoints.

A lightweight sliding-window limiter keyed by client IP. It exists to stop bots
from flooding public submission forms (e.g. POST /api/feedback) without adding a
captcha dependency or a per-request DB write for every spam attempt.

Architecture note: this is in-process state, which matches how the rest of this
app already works on a single reserved-VM worker (in-process APScheduler, the
in-process enrich locks). On Replit Autoscale / multi-instance deployments the
window is per-instance rather than global; move to a shared store (Redis or a DB
ledger like `enrich_usage`) if you scale out horizontally.
"""
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple

from fastapi import Request


def client_ip(request: Request) -> str:
    """Resolve the real client IP behind the Replit reverse proxy.

    The app sits behind a shared proxy, so `request.client.host` is the proxy's
    address and would lump every visitor into one bucket. Trust the left-most
    `X-Forwarded-For` entry (the original client) and fall back to the socket
    peer only when the header is absent.
    """
    xff = request.headers.get("x-forwarded-for", "")
    if xff:
        first = xff.split(",")[0].strip()
        if first:
            return first
    return request.client.host if request.client else "unknown"


class SlidingWindowRateLimiter:
    """Allow at most `max_requests` per `window_seconds` per key.

    Thread-safe. Records a hit only when the request is allowed, so a blocked
    request does not extend the window (it can't be used to keep a client locked
    out forever). Empty buckets are pruned opportunistically to bound memory.
    """

    def __init__(self, max_requests: int, window_seconds: float):
        self.max_requests = max(1, int(max_requests))
        self.window_seconds = float(window_seconds)
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._last_sweep = time.monotonic()

    def check(self, key: str) -> Tuple[bool, float]:
        """Return (allowed, retry_after_seconds).

        When allowed, the hit is recorded and retry_after is 0. When blocked,
        retry_after is the number of seconds until the oldest hit in the window
        expires and a slot frees up.
        """
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            dq = self._hits[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()

            if len(dq) >= self.max_requests:
                retry_after = self.window_seconds - (now - dq[0])
                allowed, retry = False, max(0.0, retry_after)
            else:
                dq.append(now)
                allowed, retry = True, 0.0

            if not dq:
                del self._hits[key]

            self._maybe_sweep(now)
            return allowed, retry

    def _maybe_sweep(self, now: float) -> None:
        """Drop keys whose windows have fully expired. Caller holds the lock."""
        if now - self._last_sweep < self.window_seconds:
            return
        self._last_sweep = now
        cutoff = now - self.window_seconds
        stale = [
            k for k, dq in self._hits.items()
            if not dq or dq[-1] <= cutoff
        ]
        for k in stale:
            del self._hits[k]
