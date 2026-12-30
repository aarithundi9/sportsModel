"""Study 1 of reports/PREREG_SELECTION.md: which games / moments carry S1's edge.

S1 = maker fade of in-game longshots. On Kalshi history, for live trades where the taker
bought the cheap side at 3-11c, compare maker ROI between the in and out groups of four
pre-registered filters (F1 attention, F2 slot, F3 late game, F4 cheaper), per league.

Discovery is computed first. Only filters that pass discovery are evaluated on the holdout,
and the holdout numbers of the others are never computed.
"""
import sys
from pathlib import Path
import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sportsmodel.backtest import data as D
from sportsmodel.backtest.common import tips, label_sample
from sportsmodel.backtest.fees import MAKER

OUT = ROOT / "reports"
LEAGUES = {"nba": ["KXNBAGAME", "KXNBASPREAD"], "nfl": ["KXNFLGAME", "KXNFLSPREAD"]}
N_BOOT = 10_000
FEE = f"(ceil(round({MAKER}*100*q*(1-q)*100, 6))/100/100)"   # same per-order rounding as run_longshot.py


def trades(series: str) -> pd.DataFrame:
    """Per (event, late, cheap): maker P&L and cost of live longshot trades (taker paid 3-11c)."""
    glob = str(D.DATA / "enriched" / series / "*.parquet")
    return duckdb.sql(f"""
        with t as (
          select event, period, count::double c,
                 case when taker_yes=1 then yes_price else 1-yes_price end::double q,
                 case when taker_yes=1 then y else 1-y end::double o
          from read_parquet('{glob}')
          where phase = 'live' and yes_price > 0 and yes_price < 1)
        select event, (period >= 4) late, (round(q*100) <= 6) cheap,
               sum(c*(q-o-{FEE})) m_pnl, sum(c*(1-q)) m_cost, count(*) n
        from t where round(q*100) between 3 and 11
        group by 1, 2, 3""").df()


def pregame_volume(series: str) -> pd.Series:
    glob = str(D.DATA / "enriched" / series / "*.parquet")
    return duckdb.sql(f"select event, sum(count) v from read_parquet('{glob}') where phase='pre' group by 1"
                      ).df().set_index("event").v


def build(lg: str) -> pd.DataFrame:
    game, spread = LEAGUES[lg]
    t = pd.concat([trades(game), trades(spread)])
    tp = tips(lg)
    t = t.join(tp[["tip"]], on="event", how="inner")
    t = label_sample(t, lg)
    t = t[~t.preseason].copy()
    et = t.tip.dt.tz_convert("US/Eastern")
    # F1: pregame moneyline volume above the league's median for that calendar month
    v = pregame_volume(game)
    gv = pd.DataFrame({"tip": tp.tip}).join(v.rename("v")).fillna({"v": 0})
    gv["month"] = gv.tip.dt.tz_convert("US/Eastern").dt.strftime("%Y-%m")
    gv["hi"] = gv.v > gv.groupby("month").v.transform("median")
    t["F1"] = t.event.map(gv.hi).fillna(False).astype(bool)
    # F2: NBA weekend (Fri-Sun, ET date); NFL primetime (start 19:00 ET or later)
    t["F2"] = et.dt.dayofweek.isin([4, 5, 6]) if lg == "nba" else (et.dt.hour >= 19)
    t["F3"] = t.late.astype(bool)
    t["F4"] = t.cheap.astype(bool)
    return t


def boot(t: pd.DataFrame, f: str, seed: int) -> dict:
    """ROI in, ROI out, D = in - out, with a game-clustered bootstrap (games resampled jointly)."""
    g = t.assign(grp=np.where(t[f], "in", "out")).pivot_table(
        index="event", columns="grp", values=["m_pnl", "m_cost"], aggfunc="sum", fill_value=0.0)
    a_in, b_in = g[("m_pnl", "in")].values, g[("m_cost", "in")].values
    a_out, b_out = g[("m_pnl", "out")].values, g[("m_cost", "out")].values
    rng = np.random.default_rng(seed)
    n = len(g)
    ri, ro = np.empty(N_BOOT), np.empty(N_BOOT)
    for i in range(0, N_BOOT, 500):
        idx = rng.integers(0, n, size=(500, n))
        ri[i:i + 500] = a_in[idx].sum(1) / b_in[idx].sum(1)
        ro[i:i + 500] = a_out[idx].sum(1) / b_out[idx].sum(1)
    d = ri - ro
    pi, po = a_in.sum() / b_in.sum(), a_out.sum() / b_out.sum()
    return dict(games=n, games_in=int((b_in > 0).sum()), games_out=int((b_out > 0).sum()),
                cost_in=b_in.sum(), cost_out=b_out.sum(),
                roi_in=pi, roi_in_lo=np.quantile(ri, .025), roi_in_hi=np.quantile(ri, .975),
                roi_out=po, D=pi - po, D_lo=np.quantile(d, .025), D_hi=np.quantile(d, .975),
                p_one_sided=float((d <= 0).mean()))


if __name__ == "__main__":
    data = {lg: build(lg) for lg in LEAGUES}
    rows = []
    for lg, t in data.items():
        dsc = t[t["sample"] == "discovery"]
        for k, f in enumerate(["F1", "F2", "F3", "F4"]):
            r = boot(dsc, f, seed=10 * k + (lg == "nfl"))
            rows.append(dict(league=lg, filter=f, sample="discovery", **r))
    res = pd.DataFrame(rows)
    res["candidate"] = res.p_one_sided < 0.05
    cands = res[res.candidate]
    alpha = 0.05 / max(len(cands), 1)
    hold = []
    for _, c in cands.iterrows():
        t = data[c.league]
        r = boot(t[t["sample"] == "holdout"], c["filter"], seed=1000 + len(hold))
        hold.append(dict(league=c.league, filter=c["filter"], sample="holdout", **r,
                         alpha=alpha, passes=r["p_one_sided"] < alpha, tradeable=r["roi_in_lo"] > 0))
    res = pd.concat([res, pd.DataFrame(hold)], ignore_index=True)
    # unfiltered reference (S1 as it is), both samples
    ref = []
    for lg, t in data.items():
        for smp in ("discovery", "holdout"):
            g = t[t["sample"] == smp].groupby("event")[["m_pnl", "m_cost"]].sum()
            ref.append(dict(league=lg, sample=smp, games=len(g), roi=g.m_pnl.sum() / g.m_cost.sum()))
    pd.DataFrame(ref).to_csv(OUT / "selection_s1_reference.csv", index=False)
    res.to_csv(OUT / "selection_s1.csv", index=False)
    pd.set_option("display.width", 250)
    print(pd.DataFrame(ref).to_string(index=False))
    print(res[["league", "filter", "sample", "games_in", "games_out", "roi_in", "roi_in_lo", "roi_in_hi",
               "roi_out", "D", "D_lo", "D_hi", "p_one_sided", "candidate"] +
              [c for c in ("alpha", "passes", "tradeable") if c in res]].round(4).to_string(index=False))
