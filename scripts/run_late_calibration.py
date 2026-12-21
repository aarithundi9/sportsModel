"""Yogi-Berra test with full trade sample: are longshots overpriced LATE in games?
Trade-level, ESPN state lagged 30s, taker-side price bins x time-remaining buckets.
Maker ROI in cheap bins = return to fading longshot buyers. Game-clustered bootstrap."""
import sys
from pathlib import Path
import duckdb, numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from sportsmodel.backtest import data as D
from sportsmodel.backtest.common import tips, label_sample, league_of
from sportsmodel.backtest.fees import TAKER, MAKER
from sportsmodel.backtest.bootstrap import cluster_ratio
OUT = ROOT / "reports"
TB = {"nba": [(1440, 99999, "Q1-Q2"), (720, 1440, "Q3"), (360, 720, "Q4 12-6min"), (120, 360, "Q4 6-2min"), (0, 120, "last 2min")],
      "nfl": [(1800, 99999, "H1"), (900, 1800, "Q3"), (480, 900, "Q4 15-8min"), (120, 480, "Q4 8-2min"), (0, 120, "last 2min")]}
QB = [(0, .05), (.05, .10), (.10, .20), (.20, .35), (.35, .50)]
rows = []
for series in sys.argv[1:]:
    lg = league_of(series); tp = tips(lg)
    glob = str(D.DATA / "enriched" / series / "*.parquet")
    fee = lambda r: f"(ceil(round({r}*100*q*(1-q)*100, 6))/100/100)"
    df = duckdb.sql(f"""
      with t as (select event, secs_left, ot, count::double c,
            case when taker_yes=1 then yes_price else 1-yes_price end::double q,
            case when taker_yes=1 then y else 1-y end::double o
          from read_parquet('{glob}') where phase='live' and yes_price>0 and yes_price<1)
      select event, ot, cast(secs_left/60 as int) smin, cast(round(q*100) as int) qc,
        sum(c) c, sum(c*q) cq, sum(c*o) co,
        sum(c*(o-q-{fee(TAKER)})) t_pnl, sum(c*q) t_cost,
        sum(c*(q-o-{fee(MAKER)})) m_pnl, sum(c*(1-q)) m_cost
      from t group by 1,2,3,4""").df()
    df = label_sample(df.join(tp[["tip"]], on="event", how="inner"), lg)
    df = df[~df.preseason]
    df["q"] = df.qc / 100; df["s"] = df.smin * 60
    for smp in ("discovery", "holdout"):
        for lo_s, hi_s, name in TB[lg] + [(None, None, "OT")]:
            for qa, qb in QB:
                if name == "OT":
                    g = df[(df["sample"] == smp) & (df.ot == 1)]
                else:
                    g = df[(df["sample"] == smp) & (df.ot == 0) & (df.s >= lo_s) & (df.s < hi_s)]
                g = g[(g.q > qa) & (g.q <= qb + 1e-9)]
                if g.c.sum() == 0: continue
                m = cluster_ratio(g, "m_pnl", "m_cost", seed=11); t = cluster_ratio(g, "t_pnl", "t_cost", seed=12)
                rows.append(dict(series=series, sample=smp, time=name, taker_price=f"({qa:.2f},{qb:.2f}]",
                                 n_games=m["n_clusters"], contracts=g.c.sum(), avg_price=g.cq.sum() / g.c.sum(),
                                 win_rate=g.co.sum() / g.c.sum(), taker_roi=t["point"], maker_roi=m["point"],
                                 maker_lo=m["lo"], maker_hi=m["hi"], maker_p_le0=m["p_le0"]))
    print(series, "done", flush=True)
pd.DataFrame(rows).to_csv(OUT / "late_game_calibration.csv", index=False)
