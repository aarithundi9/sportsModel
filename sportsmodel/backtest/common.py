from __future__ import annotations
import numpy as np
import pandas as pd
from . import data as D
from .fees import fee_per_contract, TAKER, MAKER

# Sample definition (fixed before looking at results).
# Preseason excluded; holdout = most recent season, never used for choosing configs.
PRESEASON = {
    "nba": [("2025-10-01", "2025-10-21"), ("2026-10-01", "2026-10-20")],
    "nfl": [("2025-07-25", "2025-09-04"), ("2026-07-25", "2026-09-09")],
}
HOLDOUT_START = {"nba": "2026-10-20", "nfl": "2026-09-09"}


def league_of(series: str) -> str:
    return "nba" if "NBA" in series else "nfl"


def tips(league: str) -> pd.DataFrame:
    """event key -> tip / final wallclock from ESPN plays."""
    g = D.games(league)
    rows = []
    for key, r in g.iterrows():
        p = D.load_plays(league, r["espn_id"])
        if p is None:
            continue
        rows.append(dict(event=key, tip=p["wallclock"].iloc[0], final=p["wallclock"].iloc[-1]))
    t = pd.DataFrame(rows).set_index("event")
    return t


def label_sample(df: pd.DataFrame, league: str, date_col: str = "tip") -> pd.DataFrame:
    d = df[date_col].dt.tz_convert("US/Eastern").dt.tz_localize(None)
    pre = np.zeros(len(df), bool)
    for a, b in PRESEASON[league]:
        pre |= (d >= a) & (d < b)
    df = df.copy()
    df["preseason"] = pre
    df["sample"] = np.where(d >= HOLDOUT_START[league], "holdout", "discovery")
    return df


def side_price(yes_price, taker_yes):
    """price paid by the taker for the side they bought"""
    return np.where(taker_yes == 1, yes_price, 1 - yes_price)


def side_outcome(y, taker_yes):
    return np.where(taker_yes == 1, y, 1 - y)
