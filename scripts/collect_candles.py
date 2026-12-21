"""Fetch 1-minute candlesticks (yes bid/ask OHLC) for markets traded by the
strategy simulations, to re-price fills at the quoted ask rather than at the
next print. data/candles/<ticker>.parquet. Usage: collect_candles.py entries.parquet [...]"""
import sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from sportsmodel.kalshi.client import KalshiPublic, TokenBucket

k = KalshiPublic(); k.bucket = TokenBucket(rate=float(__import__("os").environ.get("CANDLE_RATE", 165)))
OUT = ROOT / "data" / "candles"; OUT.mkdir(parents=True, exist_ok=True)
mk = pd.concat([pd.read_parquet(ROOT / "data/markets" / f"{s}.parquet").assign(series=s)
                for s in ["KXNBAGAME", "KXNBASPREAD", "KXNFLGAME", "KXNFLSPREAD"]]).set_index("ticker")
tickers = sorted(set().union(*[set(pd.read_parquet(f).ticker.dropna()) for f in sys.argv[1:]]))
tickers = [t for t in tickers if not (OUT / f"{t}.parquet").exists()]
print("to fetch", len(tickers), flush=True)


def f(t):
    m = mk.loc[t]
    st = int(pd.Timestamp(m.open_time).timestamp()); en = int(pd.Timestamp(m.close_time).timestamp()) + 60
    path = (f"/historical/markets/{t}/candlesticks" if m._historical
            else f"/series/{m.series}/markets/{t}/candlesticks")
    rows = []
    # API caps candles per call; walk forward in 4000-minute chunks
    s0 = st
    while s0 < en:
        e0 = min(en, s0 + 4000 * 60)
        d = k.get(path, {"start_ts": s0, "end_ts": e0, "period_interval": 1})
        for c in d.get("candlesticks", []) or []:
            ya, yb = c.get("yes_ask") or {}, c.get("yes_bid") or {}
            g = lambda d, k: d.get(k, d.get(k + "_dollars"))
            rows.append(dict(end_ts=c["end_period_ts"],
                             ask_open=g(ya, "open"), ask_close=g(ya, "close"), ask_high=g(ya, "high"),
                             bid_open=g(yb, "open"), bid_close=g(yb, "close"), bid_low=g(yb, "low")))
        s0 = e0
    df = pd.DataFrame(rows)
    for c in df.columns:
        if c != "end_ts": df[c] = pd.to_numeric(df[c], errors="coerce")
    df.to_parquet(OUT / f"{t}.parquet")


t0 = time.time()
with ThreadPoolExecutor(4) as ex:
    for i, _ in enumerate(ex.map(f, tickers)):
        if i % 500 == 0: print(i, f"{time.time()-t0:.0f}s", flush=True)
print("done", flush=True)
