"""Collect Polymarket US (gateway.polymarket.us) NBA/NFL game markets and 1-minute price history.

Public gateway, no key needed. Two steps:
  1. events: page through every event (closed and open), keep NBA/NFL games,
     flatten their markets -> data/polymarket/markets.parquet
  2. history: for each market, pull 1-minute book-derived prices for the window
     [start - 2h, start + 5h] -> data/polymarket/history/{slug}.parquet
     longPrice ~ best ask for the long (YES) side, shortPrice ~ 1 - best bid.

Resumable: history files that exist are skipped. Env: PM_STEP=events|history|all.
"""
import os, sys, time, json, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("SM_DATA", ROOT / "data")) / "polymarket"
BASE = "https://gateway.polymarket.us/v1"
LEAGUES = ("nba-", "nfl-")


class Limiter:
    """Simple spacing limiter: public limit is 20 req/s/IP; stay well under."""
    def __init__(self, per_sec=12):
        self.gap, self.lock, self.next = 1.0 / per_sec, threading.Lock(), 0.0

    def wait(self):
        with self.lock:
            now = time.monotonic()
            t = max(now, self.next)
            self.next = t + self.gap
        time.sleep(max(0.0, t - now))


LIM = Limiter()
S = requests.Session()


def get(path, **params):
    for i in range(10):
        LIM.wait()
        try:
            r = S.get(f"{BASE}{path}", params=params, timeout=30)
        except requests.RequestException:
            time.sleep(min(2 ** i, 30)); continue
        if r.status_code == 200:
            return r.json()
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(min(2 ** i, 30)); continue
        return {"_error": r.status_code, "_body": r.text[:200]}
    return {"_error": "retries"}


def collect_events():
    rows, seen = [], set()
    for closed in ("true", "false"):
        off = 0
        while True:
            d = get("/events", limit=500, offset=off, closed=closed)
            evs = d.get("events", [])
            if not evs:
                break
            for e in evs:
                ss = e.get("seriesSlug") or ""
                if not ss.startswith(LEAGUES) or e["slug"] in seen:
                    continue
                seen.add(e["slug"])
                for m in e.get("markets") or []:
                    rows.append({
                        "event_slug": e["slug"], "series": ss, "league": ss.split("-")[0],
                        "title": e.get("title"), "start": e.get("startTime"),
                        "game_id": e.get("gameId"), "sportradar_id": e.get("sportradarGameId"),
                        "slug": m.get("slug"), "type": m.get("sportsMarketType"),
                        "line": m.get("line"), "question": m.get("question"),
                        "closed": m.get("closed"), "outcome_prices": m.get("outcomePrices"),
                        "outcomes": m.get("outcomes"),
                        "sides": json.dumps(m.get("marketSides")) if m.get("marketSides") else None,
                    })
            off += len(evs)
            print(f"closed={closed} offset={off} kept_markets={len(rows)}", flush=True)
    df = pd.DataFrame(rows)
    df["start"] = pd.to_datetime(df["start"], utc=True, errors="coerce")
    DATA.mkdir(parents=True, exist_ok=True)
    df.to_parquet(DATA / "markets.parquet", index=False)
    print(df.groupby(["league", "type"]).size().to_string())
    return df


def pull_history(row):
    out = DATA / "history" / f"{row.slug}.parquet"
    if out.exists():
        return "skip"
    st = int(row.start.timestamp())
    d = get("/price-history", symbol=row.slug, fidelity=1,
            **{"timestamp.startTimestamp": st - 7200, "timestamp.endTimestamp": st + 5 * 3600})
    if "_error" in d:
        return f"err {d['_error']}"
    h = pd.DataFrame(d.get("history", []))
    if h.empty:
        h = pd.DataFrame(columns=["timestamp", "longPrice", "shortPrice"])
    h.to_parquet(out, index=False)  # empty file marks "done, no data"
    return len(h)


def collect_history(df):
    (DATA / "history").mkdir(parents=True, exist_ok=True)
    now = pd.Timestamp.now(tz="UTC")
    todo = df[df.start.notna() & (df.start < now - pd.Timedelta(hours=5))]
    print(f"history: {len(todo)} markets", flush=True)
    n = 0
    with ThreadPoolExecutor(6) as ex:
        for res in ex.map(pull_history, todo.itertuples()):
            n += 1
            if n % 500 == 0 or (isinstance(res, str) and res.startswith("err")):
                print(n, res, flush=True)
    print("history done", n)


if __name__ == "__main__":
    step = os.environ.get("PM_STEP", "all")
    if step in ("events", "all"):
        df = collect_events()
    else:
        df = pd.read_parquet(DATA / "markets.parquet")
    if step in ("history", "all"):
        collect_history(df)
