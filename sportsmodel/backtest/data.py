"""Join Kalshi trades with ESPN game state.

For every trade we attach:
  y          settlement outcome of the YES side (1/0)
  phase      'pre' (before tip), 'live' (tip..final play), 'post' (after final play)
  period, secs_left (seconds left in regulation; 0 in OT), ot flag
  lead       score margin from the perspective of the market's team (team named in the YES side)
  k          spread strike (NaN for moneyline markets)
State is the latest ESPN play with wallclock <= trade time - lag_s.
"""
from __future__ import annotations
import json, os
from functools import lru_cache
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("SM_DATA", ROOT / "data"))
ALIAS = {
    "nba": {"GSW": "GS", "NYK": "NY", "SAS": "SA", "NOP": "NO", "UTA": "UTAH", "WAS": "WSH"},
    "nfl": {"WAS": "WSH", "JAC": "JAX", "LA": "LAR"},
}
REG_PERIODS = 4
PERIOD_SEC = {"nba": 720, "nfl": 900}


@lru_cache(None)
def markets(series: str) -> pd.DataFrame:
    return pd.read_parquet(DATA / "markets" / f"{series}.parquet")


@lru_cache(None)
def games(league: str) -> pd.DataFrame:
    g = pd.read_parquet(DATA / "espn" / f"{league}_games.parquet").dropna(subset=["espn_id"])
    g["game_key"] = g["event_ticker"].str.split("-").str[1]  # e.g. 26MAR10MEMPHI
    return g.set_index("game_key")


def game_key(event_ticker: str) -> str:
    return event_ticker.split("-")[1]


def load_plays(league: str, espn_id: str) -> pd.DataFrame | None:
    f = DATA / "espn" / f"{league}_plays" / f"{espn_id}.parquet"
    if not f.exists():
        return None
    p = pd.read_parquet(f)
    if "wallclock" not in p.columns or "period" not in p.columns:
        return None
    p = p.dropna(subset=["wallclock", "period"]).copy()
    if len(p) < 20:
        return None
    p["home"] = pd.to_numeric(p["home"], errors="coerce").ffill().fillna(0)
    p["away"] = pd.to_numeric(p["away"], errors="coerce").ffill().fillna(0)
    p["clock"] = pd.to_numeric(p["clock"], errors="coerce").ffill()
    ps = PERIOD_SEC[league]
    per = p["period"].astype(int)
    p["secs_left"] = np.where(per <= REG_PERIODS, (REG_PERIODS - per) * ps + p["clock"], 0.0)
    p["ot"] = (per > REG_PERIODS).astype(np.int8)
    # ESPN wallclocks are occasionally non-monotone; state must be causal in wallclock order
    p = p.sort_values(["wallclock"], kind="stable").reset_index(drop=True)
    return p


def team_from_ticker(ticker: str, event_ticker: str) -> str:
    """KXNBASPREAD-26DEC20WASBKN-WAS9 -> WAS ; KXNBAGAME-...-PHX -> PHX"""
    suf = ticker.split("-")[-1]
    return suf.rstrip("0123456789")


def attach_state(tr: pd.DataFrame, plays: pd.DataFrame, team_is_home: np.ndarray | bool,
                 lag_s: float = 0.0) -> pd.DataFrame:
    tip = plays["wallclock"].iloc[0]
    end = plays["wallclock"].iloc[-1]
    t = tr["ts"].values.astype("datetime64[ns]")
    look = (tr["ts"] - pd.Timedelta(seconds=lag_s)).values.astype("datetime64[ns]")
    pw = plays["wallclock"].values.astype("datetime64[ns]")
    idx = np.searchsorted(pw, look, side="right") - 1
    valid = idx >= 0
    idx = np.clip(idx, 0, len(plays) - 1)
    home = plays["home"].values[idx]; away = plays["away"].values[idx]
    margin_home = np.where(valid, home - away, 0.0)
    out = tr.copy()
    out["lead"] = np.where(team_is_home, margin_home, -margin_home)
    out["secs_left"] = np.where(valid, plays["secs_left"].values[idx], np.nan)
    out["period"] = np.where(valid, plays["period"].values[idx], 0)
    out["ot"] = np.where(valid, plays["ot"].values[idx], 0)
    tipv = np.datetime64(tip.tz_convert(None)); endv = np.datetime64(end.tz_convert(None))
    out["phase"] = np.where(t < tipv, "pre", np.where(t <= endv, "live", "post"))
    return out


def load_event_trades(series: str, event_ticker: str) -> pd.DataFrame:
    mk = markets(series)
    mk = mk[(mk["event_ticker"] == event_ticker) & mk["result"].isin(["yes", "no"])]
    frames = []
    for m in mk.itertuples():
        f = DATA / "trades" / series / f"{m.ticker}.parquet"
        if not f.exists():
            continue
        d = pd.read_parquet(f)
        if not len(d):
            continue
        d["ticker"] = m.ticker
        d["y"] = np.int8(1 if m.result == "yes" else 0)
        d["k"] = float(m.floor_strike) if pd.notna(getattr(m, "floor_strike", np.nan)) and "SPREAD" in series else np.nan
        d["team"] = team_from_ticker(m.ticker, event_ticker)
        frames.append(d)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def enriched_event(series: str, league: str, event_ticker: str, lag_s: float = 0.0):
    g = games(league)
    key = game_key(event_ticker)
    if key not in g.index:
        return None
    gr = g.loc[key]
    if isinstance(gr, pd.DataFrame):
        gr = gr.iloc[0]
    plays = load_plays(league, gr["espn_id"])
    if plays is None:
        return None
    tr = load_event_trades(series, event_ticker)
    if not len(tr):
        return None
    al = ALIAS[league]
    tr["team_espn"] = tr["team"].map(lambda c: al.get(c, c))
    tr = tr[tr["team_espn"].isin([gr["home"], gr["away"]])]
    is_home = (tr["team_espn"] == gr["home"]).values
    tr = attach_state(tr, plays, is_home, lag_s)
    tr["event"] = key
    tr["game_date"] = pd.Timestamp(plays["wallclock"].iloc[0])
    return tr, plays, gr
