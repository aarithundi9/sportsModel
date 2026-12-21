"""Enumerate every settled market in the given series (live + historical) -> parquet."""
import json, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sportsmodel.kalshi.client import KalshiPublic

SERIES = sys.argv[1:] or ["KXNBAGAME", "KXNBASPREAD", "KXNFLGAME", "KXNFLSPREAD"]
OUT = Path(__file__).resolve().parents[1] / "data" / "markets"
OUT.mkdir(parents=True, exist_ok=True)
k = KalshiPublic()
for s in SERIES:
    rows = []
    for hist in (True, False):
        for m in k.markets(s, hist):
            m["_historical"] = hist
            rows.append(m)
    df = pd.DataFrame(rows)
    for c in df.columns:
        if df[c].map(lambda v: isinstance(v, (dict, list))).any():
            df[c] = df[c].map(lambda v: json.dumps(v) if isinstance(v, (dict, list)) else v)
    df = df.drop_duplicates("ticker")
    df.to_parquet(OUT / f"{s}.parquet")
    print(s, len(df), "markets;", df["event_ticker"].nunique(), "events;",
          df["open_time"].min(), "->", df["close_time"].max(), flush=True)
