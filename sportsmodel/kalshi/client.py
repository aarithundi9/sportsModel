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


class KalshiPublic:
    def __init__(self, per_sec: float = 8.0):
        self.s = requests.Session()
        self.rl = RateLimiter(per_sec)

    def get(self, path: str, params: dict | None = None) -> dict:
        backoff = 1.0
        for attempt in range(8):
            self.rl.wait()
            try:
                r = self.s.get(BASE + path, params=params, timeout=30)
            except requests.RequestException:
                time.sleep(backoff); backoff = min(backoff * 2, 60); continue
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return {}
            if r.status_code in (429, 500, 502, 503, 504):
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
