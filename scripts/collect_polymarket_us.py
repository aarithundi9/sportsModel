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
    def __init__(self, per_sec=15):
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


KEEP = ("moneyline", "full_game_winner", "full_game_spread", "full_game_total",
        "game_winning_margin", "first_half_spread", "first_half_total", "first_half_winner")


def list_events():
    """Event list endpoint only embeds each event's main market; we just need slugs here."""
    evs, seen = [], set()
    for tag, closed in [(t, c) for t in ("nba", "nfl") for c in ("true", "false")]:
        off = 0
        while True:
            d = get("/events", limit=100, offset=off, closed=closed, tagSlug=tag)
            page = d.get("events", [])
            if "_error" in d:
                print("list error", tag, closed, off, d, flush=True)
            if not page:
                break
            for e in page:
                ss = e.get("seriesSlug") or ""
                if ss.startswith(LEAGUES) and e.get("gameId") and e["slug"] not in seen:
                    seen.add(e["slug"])
                    evs.append({"event_slug": e["slug"], "series": ss, "start": e.get("startTime")})
            off += len(page)
        print(f"tag={tag} closed={closed} events={len(evs)}", flush=True)
    return pd.DataFrame(evs)


def event_markets(slug):
    """Event detail carries every market (spreads, totals, props); keep game-level ones."""
    d = get(f"/events/slug/{slug}")
    e = d.get("event")
    if not e:
        return []
    rows = []
    for m in e.get("markets") or []:
        t = m.get("sportsMarketType") or ""
        if not t.endswith(KEEP):
            continue
        sides = m.get("marketSides") or []
        rows.append({
            "event_slug": slug, "series": e.get("seriesSlug"), "title": e.get("title"),
            "start": e.get("startTime"), "game_id": e.get("gameId"),
            "sportradar_id": e.get("sportradarGameId"),
            "slug": m.get("slug"), "type": t, "line": m.get("line"),
            "question": m.get("question"), "closed": m.get("closed"),
            "outcomes": m.get("outcomes"), "outcome_prices": m.get("outcomePrices"),
            "long_side": next((x.get("description") for x in sides if x.get("long")), None),
            "short_side": next((x.get("description") for x in sides if not x.get("long")), None),
        })
    return rows


def collect_events():
    ev = list_events()
    DATA.mkdir(parents=True, exist_ok=True)
    rows = []
    with ThreadPoolExecutor(4) as ex:
        for i, r in enumerate(ex.map(event_markets, ev.event_slug)):
            rows += r
            if i % 200 == 0:
                print(f"detail {i}/{len(ev)} markets={len(rows)}", flush=True)
    df = pd.DataFrame(rows)
    df["start"] = pd.to_datetime(df["start"], utc=True, errors="coerce")
    df["league"] = df["series"].str.split("-").str[0]
    df.to_parquet(DATA / "markets.parquet", index=False)
    print(df.groupby(["league", "type"]).size().to_string(), flush=True)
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
    todo = df[df.start.notna() & (df.start < now - pd.Timedelta(hours=5))].copy()
    # moneylines first, then full-game spreads/totals, then the rest
    pri = {"moneyline": 0, "full_game_winner": 0, "full_game_spread": 1, "full_game_total": 1}
    todo["pri"] = todo["type"].map(lambda t: next((v for k, v in pri.items() if t.endswith(k)), 2))
    todo = todo.sort_values(["pri", "start"])
    print(f"history: {len(todo)} markets", flush=True)
    n = 0
    with ThreadPoolExecutor(16) as ex:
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
