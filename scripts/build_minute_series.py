"""Per-game, home-perspective Kalshi moneyline series for in-game studies.

Both team markets of a game are folded into one series, p = P(home wins):
  home ticker print at price x  -> p = x
  away ticker print at price x  -> p = 1 - x
A print is a "home buy" when the taker bought home exposure: taker bought home YES, or
taker sold away YES. Its price is then an ask-side price for home.

Outputs (live phase only, regulation and OT):
  data/model/{lg}_mltrades_{sample}.parquet : one row per print (ts, p, home_buy, count, state)
  data/model/{lg}_minutes_{sample}.parquet  : one row per wall-clock minute with the median
      print price (ffilled when a minute has no prints) and the latest ESPN state.
Discovery and holdout go to separate files, so exploration code can't touch the holdout by
accident. Usage: build_minute_series.py {nba|nfl} {discovery|holdout}
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from sportsmodel.backtest import data as D
from sportsmodel.backtest.common import label_sample

lg, want = sys.argv[1], sys.argv[2]
series = {"nba": "KXNBAGAME", "nfl": "KXNFLGAME"}[lg]
G = D.games(lg)
pre = pd.read_parquet(ROOT / "data/model" / f"{lg}_states.parquet").groupby("game").p_pre.first()

trades, mins = [], []
for f in sorted((D.DATA / "enriched" / series).glob("*.parquet")):
    key = f.stem
    if key not in G.index:
        continue
    g = G.loc[key]
    home = D.ALIAS[lg].get(g.home, g.home)
    t = pd.read_parquet(f)
    t = t[t.phase == "live"]
    if len(t) < 50 or t.team_espn.nunique() != 2:
        continue
    teams = set(t.team_espn)
    if home not in teams:
        home = g.home if g.home in teams else None
        if home is None:
            continue
    tip = t.ts.min()
    s = label_sample(pd.DataFrame({"tip": [tip]}), lg)
    if s.preseason.iloc[0] or s["sample"].iloc[0] != want:
        continue
    ish = (t.team_espn == home).values
    p = np.where(ish, t.yes_price, 1 - t.yes_price)
    hb = np.where(ish, t.taker_yes == 1, t.taker_yes == 0)
    M = np.where(ish, t.lead, -t.lead)
    yh = int(t.y[ish].iloc[0]) if ish.any() else 1 - int(t.y.iloc[0])
    d = pd.DataFrame(dict(game=key, ts=t.ts.values, p=p.astype(float), home_buy=hb.astype(np.int8),
                          count=t["count"].values, secs_left=t.secs_left.values, period=t.period.values,
                          ot=t.ot.values, M=M, y=yh)).sort_values("ts", kind="stable")
    trades.append(d)
    # minute grid
    d["minute"] = d.ts.dt.floor("min")
    m = d.groupby("minute").agg(p=("p", "median"), n=("p", "size"), secs_left=("secs_left", "last"),
                                period=("period", "last"), ot=("ot", "last"), M=("M", "last"))
    idx = pd.date_range(m.index.min(), m.index.max(), freq="min")
    m = m.reindex(idx)
    m["n"] = m.n.fillna(0)
    m[["p", "secs_left", "period", "ot", "M"]] = m[["p", "secs_left", "period", "ot", "M"]].ffill()
    m = m.rename_axis("minute").reset_index()
    m["game"], m["y"], m["p_pre"], m["home"] = key, yh, pre.get(key, np.nan), home
    mins.append(m)

out = ROOT / "data/model"
tr = pd.concat(trades, ignore_index=True)
mn = pd.concat(mins, ignore_index=True)
tr.to_parquet(out / f"{lg}_mltrades_{want}.parquet", index=False)
mn.to_parquet(out / f"{lg}_minutes_{want}.parquet", index=False)
print(lg, want, "games", mn.game.nunique(), "prints", len(tr), "minutes", len(mn))
