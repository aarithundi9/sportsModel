"""Build per-event enriched trade tables: data/enriched/<SERIES>/<event>.parquet
(ESPN state lagged 30s — ESPN wallclock leads Kalshi price reaction by ~0-10s, see check_alignment.py;
strategy simulations re-derive state from plays with explicit lags)."""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sportsmodel.backtest import data as D

COLS = ["event", "ticker", "team_espn", "k", "y", "ts", "yes_price", "count", "taker_yes",
        "phase", "secs_left", "period", "ot", "lead"]


def one(args):
    series, league, ev = args
    out = D.DATA / "enriched" / series / f"{D.game_key(ev)}.parquet"
    if out.exists():
        return 0
    mk = D.markets(series); mk = mk[mk.event_ticker == ev]
    if not all((D.DATA / "trades" / series / f"{t}.parquet").exists() for t in mk.ticker):
        return 0  # incomplete download: build later
    r = D.enriched_event(series, league, ev, lag_s=30.0 if league == "nba" else 60.0)
    if r is None:
        return 0
    tr = r[0]
    tr = tr[~tr["block"]]
    tr["team_espn"] = tr["team_espn"].astype(str)
    tr[COLS].to_parquet(out, index=False)
    return len(tr)


if __name__ == "__main__":
    for series in sys.argv[1:]:
        league = "nba" if "NBA" in series else "nfl"
        (D.DATA / "enriched" / series).mkdir(parents=True, exist_ok=True)
        evs = D.markets(series)["event_ticker"].unique()
        with ProcessPoolExecutor(3) as ex:
            n = sum(ex.map(one, [(series, league, e) for e in evs], chunksize=8))
        print(series, "rows", n, flush=True)
