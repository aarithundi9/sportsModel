"""Game-state panel for the fair-value model (NBA and NFL).

One row per (game, game-clock grid point). Columns:
  secs_left   regulation seconds left at the grid point
  M           home margin at that point (last play with clock <= grid)
  M_reg       home margin at end of regulation
  M_final     final home margin (incl. OT)
  p_pre       pregame home win probability from Kalshi: volume-weighted price of trades in
              the 60 min before tip (the only market input; in-game prices are never used to fit)
  sample      discovery / holdout (preseason games dropped)
Output: data/model/{league}_states.parquet
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sportsmodel.backtest import data as D
from sportsmodel.backtest.common import label_sample

GRID_STEP = {"nba": 30, "nfl": 60}
GAME_SERIES = {"nba": "KXNBAGAME", "nfl": "KXNFLGAME"}


def pregame_prob(league, key, home, tip):
    f = D.DATA / "enriched" / GAME_SERIES[league] / f"{key}.parquet"
    if not f.exists():
        return np.nan, 0
    e = pd.read_parquet(f, columns=["team_espn", "ts", "yes_price", "count", "phase"])
    w = e[(e.phase == "pre") & (e.ts >= tip - pd.Timedelta(minutes=60))]
    if w["count"].sum() < 50:
        return np.nan, 0
    p_home = np.where(w.team_espn == home, w.yes_price, 1 - w.yes_price)
    return float(np.average(p_home, weights=w["count"])), float(w["count"].sum())


def build(league):
    g = D.games(league)
    ps = D.PERIOD_SEC[league]
    grid = np.arange(4 * ps, -1, -GRID_STEP[league])
    rows = []
    for key, r in g.iterrows():
        if not r.get("completed", True):
            continue
        p = D.load_plays(league, r["espn_id"])
        if p is None:
            continue
        reg = p[p.period <= 4]
        if reg.empty or reg.period.max() < 4:
            continue
        tip = p.wallclock.iloc[0]
        m = (p.home - p.away).values
        m_reg = float((reg.home - reg.away).iloc[-1])
        m_fin = float(m[-1])
        if m_fin == 0:
            continue
        pp, vol = pregame_prob(league, key, r["home"], tip)
        # state at each grid point: last regulation play whose clock has reached the grid value.
        # Plays are wallclock-sorted; secs_left is non-increasing in regulation up to ESPN noise,
        # so use the running minimum to make it monotone.
        sl = np.minimum.accumulate(reg.secs_left.values)
        mr = (reg.home - reg.away).values
        idx = np.searchsorted(-sl, -grid, side="right") - 1
        M = np.where(idx >= 0, mr[np.clip(idx, 0, None)], 0.0)
        for s, mm in zip(grid, M):
            rows.append((key, tip, r["home"], r["away"], s, mm, m_reg, m_fin, pp, vol))
    df = pd.DataFrame(rows, columns=["game", "tip", "home", "away", "secs_left", "M", "M_reg",
                                     "M_final", "p_pre", "pre_vol"])
    df = label_sample(df, league)
    df = df[~df.preseason].drop(columns="preseason")
    out = D.DATA / "model"
    out.mkdir(exist_ok=True)
    df.to_parquet(out / f"{league}_states.parquet", index=False)
    gm = df.drop_duplicates("game")
    print(league, "games", len(gm), "with p_pre", gm.p_pre.notna().sum(),
          gm.groupby("sample").size().to_dict())


if __name__ == "__main__":
    for lg in sys.argv[1:] or ["nba", "nfl"]:
        build(lg)
