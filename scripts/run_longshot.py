"""Strategy A: favorite-longshot bias on Kalshi NBA/NFL game + spread markets.

A1  Calibration / who-wins table: every (non-block) trade, from the taker's side.
    Taker ROI  = (outcome - price - taker_fee) / price
    Maker ROI  = (price - outcome - maker_fee) / (1 - price)   [the resting order on the other side]
    -> "maker fade of longshots" = maker ROI in the cheap taker-price bins.
A2  Executable pregame taker fade: at tip - {60,10} min, if a contract's last price <= X,
    buy the other side at the first actual taker fill on that side within 15 minutes
    (and before tip); $100 per entry; taker fee with per-order rounding.
All CIs: 10,000-resample game-clustered bootstrap. Discovery vs holdout reported separately.
"""
import sys, json
from pathlib import Path
import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sportsmodel.backtest import data as D
from sportsmodel.backtest.common import tips, label_sample, league_of
from sportsmodel.backtest.fees import fee_per_contract, TAKER, MAKER
from sportsmodel.backtest.bootstrap import cluster_ratio, fair_price_null

OUT = Path(__import__("os").environ.get("SM_OUT", ROOT / "reports")); OUT.mkdir(exist_ok=True)
SERIES = sys.argv[1:] or ["KXNBAGAME", "KXNBASPREAD", "KXNFLGAME", "KXNFLSPREAD"]
BINS = [0, .05, .10, .15, .20, .30, .40, .50, .60, .70, .80, .85, .90, .95, 1.0001]


def cent_table(series):
    """Aggregate every pre/live trade to (event, phase, taker-side price in cents).
    All per-trade quantities (taker / maker pnl incl. fees) are summed in SQL."""
    glob = str(D.DATA / "enriched" / series / "*.parquet")
    fee = lambda r: f"(ceil(round({r}*{100}*q*(1-q)*100, 6))/100/{100})"
    return duckdb.sql(f"""
        with t as (
          select event, phase, count::double c,
                 case when taker_yes=1 then yes_price else 1-yes_price end::double q,
                 case when taker_yes=1 then y else 1-y end::double o
          from read_parquet('{glob}')
          where phase in ('pre','live') and yes_price > 0 and yes_price < 1)
        select event, phase, cast(round(q*100) as int) qc,
               count(*) n, sum(c) c, sum(c*q) cq, sum(c*o) co,
               sum(c*(o-q-{fee(TAKER)})) t_pnl, sum(c*q) t_cost,
               sum(c*(q-o-{fee(MAKER)})) m_pnl, sum(c*(1-q)) m_cost
        from t group by 1,2,3""").df()


def a1(series, tp):
    lg = league_of(series)
    df = cent_table(series)
    df = df.join(tp[["tip"]], on="event", how="inner")
    df = label_sample(df, lg)
    df = df[~df["preseason"]]
    df["q"] = df.qc / 100
    df["bin"] = pd.cut(df["q"], BINS, right=True, include_lowest=True)
    df.drop(columns="bin").to_parquet(OUT / f"a1_cents_{series}.parquet")
    rows = []
    for (smp, ph, b), g in df.groupby(["sample", "phase", "bin"], observed=True):
        if g["c"].sum() == 0:
            continue
        r = dict(series=series, sample=smp, phase=ph, bin=str(b), n_trades=int(g.n.sum()),
                 contracts=g.c.sum(), avg_price=g.cq.sum() / g.c.sum(), win_rate=g.co.sum() / g.c.sum())
        t = cluster_ratio(g, "t_pnl", "t_cost"); m = cluster_ratio(g, "m_pnl", "m_cost", seed=1)
        r.update(n_games=t["n_clusters"], taker_roi=t["point"], taker_lo=t["lo"], taker_hi=t["hi"],
                 maker_roi=m["point"], maker_lo=m["lo"], maker_hi=m["hi"], maker_p_le0=m["p_le0"])
        rows.append(r)
    pooled = []
    for X in (0.05, 0.10, 0.15, 0.20, 0.30):
        for smp in ("discovery", "holdout"):
            for ph in ("pre", "live", "both"):
                g = df[(df["sample"] == smp) & (df.q <= X + 1e-9) & ((df.phase == ph) | (ph == "both"))]
                if not len(g):
                    continue
                m = cluster_ratio(g, "m_pnl", "m_cost", seed=2)
                pooled.append(dict(series=series, X=X, sample=smp, phase=ph, n_games=m["n_clusters"],
                                   contracts=g.c.sum(), maker_roi=m["point"], lo=m["lo"], hi=m["hi"],
                                   p_le0=m["p_le0"]))
    return pd.DataFrame(rows), pd.DataFrame(pooled)


def a2(series, tp, X_grid=(0.05, 0.10, 0.15, 0.20, 0.30), deltas=(60, 10), stake=100.0):
    lg = league_of(series)
    is_game = "GAME" in series
    ents = []
    files = sorted((D.DATA / "enriched" / series).glob("*.parquet"))
    for f in files:
        ev = f.stem
        if ev not in tp.index:
            continue
        tip = tp.loc[ev, "tip"]
        d = pd.read_parquet(f, columns=["ticker", "y", "ts", "yes_price", "count", "taker_yes"])
        d = d[d.ts < tip]
        if not len(d):
            continue
        for tk, g in d.groupby("ticker"):
            g = g.sort_values("ts")
            for dm in deltas:
                S = tip - pd.Timedelta(minutes=dm)
                before = g[(g.ts <= S) & (g.ts >= S - pd.Timedelta(minutes=30))]
                if not len(before):
                    continue
                ref = float(before.yes_price.iloc[-1])
                for X in X_grid:
                    if ref <= X:
                        side = 0  # buy NO
                    elif ref >= 1 - X and not is_game:
                        side = 1  # buy YES (fade the cheap NO); skipped for game markets (mirror market covers it)
                    else:
                        continue
                    after = g[(g.ts > S) & (g.ts <= S + pd.Timedelta(minutes=15)) & (g.taker_yes == side)]
                    if not len(after):
                        continue
                    yp = float(after.yes_price.iloc[0])
                    ypm = float(after.yes_price.median())  # conservative: median taker fill in window
                    q = yp if side == 1 else 1 - yp
                    qm = ypm if side == 1 else 1 - ypm
                    o = float(g.y.iloc[0]) if side == 1 else 1 - float(g.y.iloc[0])
                    fee = float(fee_per_contract(q, TAKER)); feem = float(fee_per_contract(qm, TAKER))
                    ents.append(dict(event=ev, ticker=tk, delta=dm, X=X, ref=ref, q=q, o=o,
                                     pnl=stake / q * (o - q - fee), pnl_med=stake / qm * (o - qm - feem),
                                     cost=stake, tip=tip))
    e = pd.DataFrame(ents)
    if not len(e):
        return e, pd.DataFrame()
    e = label_sample(e, lg)
    e = e[~e.preseason]
    is_game = "GAME" in series
    res = []
    for (dm, X, smp), g in e.groupby(["delta", "X", "sample"]):
        b = cluster_ratio(g, "pnl", "cost", seed=3)
        bm = cluster_ratio(g, "pnl_med", "cost", seed=4)
        res.append(dict(series=series, delta_min=dm, X=X, sample=smp, n_entries=len(g), n_games=b["n_clusters"],
                        avg_price=g.q.mean(), win_rate=g.o.mean(), roi=b["point"], lo=b["lo"], hi=b["hi"],
                        p_le0=b["p_le0"], total_pnl_at_100=g.pnl.sum(),
                        roi_medfill=bm["point"], lo_medfill=bm["lo"], hi_medfill=bm["hi"],
                        p_fair_null=(fair_price_null(g.q.values, g.pnl.sum(), fee_per_contract(g.q.values, TAKER))
                                     if is_game else np.nan)))
    return e, pd.DataFrame(res)


if __name__ == "__main__":
    allc, allp, alla = [], [], []
    tp_cache = {}
    for s in SERIES:
        lg = league_of(s)
        if lg not in tp_cache:
            tp_cache[lg] = tips(lg)
        tp = tp_cache[lg]
        c, p = a1(s, tp); allc.append(c); allp.append(p)
        e, a = a2(s, tp); alla.append(a)
        e.to_parquet(OUT / f"a2_entries_{s}.parquet")
        print(s, "done", flush=True)
    pd.concat(allc).to_csv(OUT / "a1_calibration.csv", index=False)
    pd.concat(allp).to_csv(OUT / "a1_maker_fade.csv", index=False)
    pd.concat(alla).to_csv(OUT / "a2_pregame_taker_fade.csv", index=False)
