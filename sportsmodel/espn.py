"""ESPN public site API: scoreboards and play-by-play with wall-clock timestamps."""
from __future__ import annotations
import time
import requests
from .kalshi.client import RateLimiter

SPORT = {"nba": "basketball/nba", "nfl": "football/nfl"}
BASE = "https://site.api.espn.com/apis/site/v2/sports/"


class ESPN:
    def __init__(self, per_sec: float = 4.0):
        self.s = requests.Session()
        self.rl = RateLimiter(per_sec)

    def _get(self, url, params):
        backoff = 1.0
        for _ in range(8):
            self.rl.wait()
            try:
                r = self.s.get(url, params=params, timeout=30)
                if r.status_code == 200:
                    return r.json()
                if r.status_code == 404:
                    return {}
            except requests.RequestException:
                pass
            time.sleep(backoff); backoff = min(backoff * 2, 60)
        raise RuntimeError(f"ESPN failed {url} {params}")

    def scoreboard(self, league: str, yyyymmdd: str) -> dict:
        return self._get(BASE + SPORT[league] + "/scoreboard", {"dates": yyyymmdd, "limit": 100})

    def summary(self, league: str, event_id: str) -> dict:
        return self._get(BASE + SPORT[league] + "/summary", {"event": event_id})
