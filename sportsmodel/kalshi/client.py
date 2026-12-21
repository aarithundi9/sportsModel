"""Minimal public (unauthenticated) Kalshi market-data client.

Kalshi splits data at a "historical cutoff": markets settled / trades created
before the cutoff are served only from /historical/* endpoints; newer ones from
the live endpoints. This client hides that split.
"""
from __future__ import annotations

import threading
import time
from typing import Iterator

import requests

BASE = "https://api.elections.kalshi.com/trade-api/v2"


class RateLimiter:
    def __init__(self, per_sec: float):
        self.min_interval = 1.0 / per_sec
        self.lock = threading.Lock()
        self.next_t = 0.0

    def wait(self) -> None:
        with self.lock:
            now = time.monotonic()
            if now < self.next_t:
                time.sleep(self.next_t - now)
                now = time.monotonic()
            self.next_t = now + self.min_interval


class TokenBucket:
    """Kalshi rate limit: 600-token bucket refilling ~200/s; live /markets/trades
    costs 50 tokens per call, /historical/* 10 (from x-ratelimit-* headers)."""
    def __init__(self, rate: float = 170.0, capacity: float = 550.0):
        self.rate, self.cap = rate, capacity
        self.tokens = capacity
        self.t = time.monotonic()
        self.lock = threading.Lock()

    def take(self, cost: float) -> None:
        while True:
            with self.lock:
                now = time.monotonic()
                elapsed = min(max(now - self.t, 0.0), 10.0)  # robust to clock jumps (VM pause/migration)
                self.tokens = max(0.0, min(self.cap, self.tokens + elapsed * self.rate))
                self.t = now
                if self.tokens >= cost:
                    self.tokens -= cost
                    return
                wait = min((cost - self.tokens) / self.rate, 1.0)
            time.sleep(wait)


def call_cost(path: str) -> int:
    return 50 if path.startswith("/markets/trades") else 10


class KalshiPublic:
    def __init__(self, per_sec: float = 8.0):
        self.s = requests.Session()
        self.bucket = TokenBucket()

    def get(self, path: str, params: dict | None = None) -> dict:
        backoff = 0.5
        for attempt in range(12):
            self.bucket.take(call_cost(path))
            try:
                r = self.s.get(BASE + path, params=params, timeout=30)
            except requests.RequestException:
                time.sleep(backoff); backoff = min(backoff * 2, 60); continue
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return {}
            if r.status_code == 429:
                self.n429 = getattr(self, "n429", 0) + 1
                time.sleep(backoff); backoff = min(backoff * 1.5, 20); continue
            if r.status_code in (500, 502, 503, 504):
                time.sleep(backoff); backoff = min(backoff * 2, 60); continue
            r.raise_for_status()
        raise RuntimeError(f"giving up on {path} {params}")

    def paginate(self, path: str, key: str, params: dict) -> Iterator[dict]:
        params = dict(params)
        while True:
            d = self.get(path, params)
            for row in d.get(key, []) or []:
                yield row
            cur = d.get("cursor")
            if not cur or not d.get(key):
                return
            params["cursor"] = cur

    def cutoff(self) -> dict:
        return self.get("/historical/cutoff")

    def markets(self, series_ticker: str, historical: bool) -> Iterator[dict]:
        path = "/historical/markets" if historical else "/markets"
        p = {"series_ticker": series_ticker, "limit": 1000}
        if not historical:
            p["status"] = "settled"
        yield from self.paginate(path, "markets", p)

    def trades(self, ticker: str, historical: bool) -> Iterator[dict]:
        path = "/historical/trades" if historical else "/markets/trades"
        yield from self.paginate(path, "trades", {"ticker": ticker, "limit": 1000})
