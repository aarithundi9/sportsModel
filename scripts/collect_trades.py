"""Download every trade for every settled market of the given series.

One parquet per market under data/trades/<SERIES>/<TICKER>.parquet. Resumable:
markets that already have a file are skipped. Markets that straddle the
historical cutoff are fetched from both endpoints and de-duplicated.
"""
import sys, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sportsmodel.kalshi.client import KalshiPublic

SERIES = sys.argv[1:] or ["KXNBAGAME", "KXNFLGAME", "KXNBASPREAD", "KXNFLSPREAD"]
k = KalshiPublic(per_sec=12.0)
CUTOFF = pd.Timestamp(k.cutoff()["trades_created_ts"])


def to_frame(rows):
    if not rows:
        return pd.DataFrame({"trade_id": pd.Series(dtype=str), "ts": pd.Series(dtype="datetime64[ns, UTC]"),
                             "yes_price": pd.Series(dtype="float32"), "count": pd.Series(dtype="float32"),
                             "taker_yes": pd.Series(dtype="int8"), "block": pd.Series(dtype=bool)})
    df = pd.DataFrame(rows)
    out = pd.DataFrame({
        "trade_id": df["trade_id"].astype(str),
        "ts": pd.to_datetime(df["created_time"], utc=True, format="ISO8601"),
        "yes_price": pd.to_numeric(df["yes_price_dollars"]).astype("float32"),
        "count": pd.to_numeric(df["count_fp"]).astype("float32"),
        "taker_yes": (df["taker_side"] == "yes").astype("int8"),
        "block": df.get("is_block_trade", False).astype(bool),
    })
    return out.drop_duplicates("trade_id").sort_values("ts").reset_index(drop=True)


def fetch(series, row):
    out = ROOT / "data" / "trades" / series / f"{row.ticker}.parquet"
    if out.exists():
        return 0
    rows = []
    open_t = pd.Timestamp(row.open_time)
    if row.hist or open_t < CUTOFF:
        rows += list(k.trades(row.ticker, True))
    if not row.hist:
        rows += list(k.trades(row.ticker, False))
    df = to_frame(rows)
    tmp = out.with_suffix(".tmp")
    df.to_parquet(tmp, index=False)
    tmp.rename(out)
    return len(df)


for s in SERIES:
    mk = pd.read_parquet(ROOT / "data" / "markets" / f"{s}.parquet")
    mk["hist"] = mk["_historical"]
    mk["vol"] = pd.to_numeric(mk["volume_fp"], errors="coerce").fillna(0)
    (ROOT / "data" / "trades" / s).mkdir(parents=True, exist_ok=True)
    mode = __import__("os").environ.get("MODE", "all")  # all | hist | live
    if mode == "hist":
        mk = mk[mk["hist"]]
    elif mode == "live":
        mk = mk[~mk["hist"]]
    todo = list(mk.itertuples())
    t0 = time.time(); n_done = 0; n_tr = 0
    with ThreadPoolExecutor(8) as ex:
        futs = [ex.submit(fetch, s, r) for r in todo]
        for f in as_completed(futs):
            n_tr += f.result(); n_done += 1
            if n_done % 200 == 0 or n_done == len(todo):
                print(f"{s} {n_done}/{len(todo)} markets, {n_tr:,} trades, {time.time()-t0:.0f}s, 429s={getattr(k, 'n429', 0)}", flush=True)
