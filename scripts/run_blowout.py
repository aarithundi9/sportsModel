"""Strategy B: in-game state-conditioned mispricing (NBA / NFL).

B1  Late-game comeback fade ("Yogi Berra" bias). Trigger: first play with
    secs_left <= T (regulation) and |margin| >= D. Buy the LEADER to win.
B2  Blowout spread ladder. Trigger: first play with |margin| >= D. For every
    spread rung on the leader ("leader wins by > k") buy YES and, separately,
    buy NO; group rungs by k - L (L = lead at trigger). Trailer rungs reported
    as their own group.

Execution realism
  * ESPN state is only acted on at trigger_wallclock + lag (default 30s;
    sensitivity 15/60/120). check_alignment.py shows Kalshi reacts 0-10s AFTER
    ESPN wallclock, so lag 0 would leak information.
  * Fill = first real taker trade on our side after the decision time, within a
    window (B1 120s, B2 180s) and before the final whistle. We pay that price
    plus the Kalshi taker fee (per-order rounding, 100-lot).
  * $100 stake per fill, hold to settlement. One trigger per game per config.
  * Game-clustered bootstrap (10k) CIs; discovery / holdout split by season.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sportsmodel.backtest import data as D
from sportsmodel.backtest.common import label_sample
from sportsmodel.backtest.fees import fee_per_contract, TAKER
from sportsmodel.backtest.bootstrap import cluster_ratio, fair_price_null

OUT = Path(__import__("os").environ.get("SM_OUT", ROOT / "reports")); OUT.mkdir(exist_ok=True)
CFG = {
    "nba": dict(B1_T=[720, 360, 180, 60], B1_D=[5, 10, 15, 20], B2_D=[15, 20, 25]),
    "nfl": dict(B1_T=[900, 480, 240, 120], B1_D=[7, 9, 14, 17], B2_D=[14, 17, 21]),
}
LAGS = [15, 30, 60, 120]
B1_ONLY = bool(__import__("os").environ.get("B1_ONLY"))
STAKE = 100.0
REL_BINS = [-np.inf, -10, -5, 0, 5, 10, np.inf]


def load_trades(series, key):
    f = D.DATA / "trades_by_event" / series / f"{key}.parquet"
    return None


def first_fill(tr, ticker, side, t0, t1):
    g = tr[(tr.ticker == ticker) & (tr.taker_yes == side) & (tr.ts > t0) & (tr.ts <= t1)]
    if not len(g):
        return None
    r = g.iloc[0]
    yp = float(r.yes_price); ypm = float(g.yes_price.median())
    q = yp if side == 1 else 1 - yp
    qm = ypm if side == 1 else 1 - ypm
    o = float(r.y) if side == 1 else 1 - float(r.y)
    return q, o, r.ts, qm


def entry(q, o):
    fee = float(fee_per_contract(q, TAKER))
    return STAKE / q * (o - q - fee)


def run_event(league, key, gr, plays, gm, sp):
    """gm / sp: raw (un-enriched) trades for the game / spread series of this event, with team_espn."""
    out1, out2 = [], []
    final = plays.wallclock.iloc[-1]
    mh = (plays.home - plays.away).values
    sl = plays.secs_left.values
    ot = plays.ot.values
    cfg = CFG[league]
    home, away = gr["home"], gr["away"]
    for lag in LAGS:
        # ---- B1
        if gm is not None and len(gm):
            for T in cfg["B1_T"]:
                for Dd in cfg["B1_D"]:
                    idx = np.where((ot == 0) & (sl <= T) & (np.abs(mh) >= Dd))[0]
                    if not len(idx):
                        continue
                    i = idx[0]
                    leader = home if mh[i] > 0 else away
                    trailer = away if leader == home else home
                    t0 = plays.wallclock.iloc[i] + pd.Timedelta(seconds=lag)
                    t1 = min(t0 + pd.Timedelta(seconds=120), final)
                    if t0 >= final:
                        continue
                    f = None; via = None
                    lt = gm[gm.team_espn == leader].ticker.unique()
                    tt = gm[gm.team_espn == trailer].ticker.unique()
                    if len(lt):
                        f = first_fill(gm, lt[0], 1, t0, t1); via = "leader_yes"
                    if f is None and len(tt):
                        f = first_fill(gm, tt[0], 0, t0, t1); via = "trailer_no"
                    if f is None:
                        continue
                    q, o, ts, qm = f
                    out1.append(dict(event=key, lag=lag, T=T, D=Dd, lead=abs(mh[i]), secs_left=sl[i], via=via,
                                     ticker=(lt[0] if via == "leader_yes" else tt[0]), t0=t0,
                                     q=q, o=o, pnl=entry(q, o), pnl_med=entry(qm, o), cost=STAKE,
                                     fill_delay=(ts - t0).total_seconds()))
        # ---- B2
        if sp is not None and len(sp):
            for Dd in cfg["B2_D"]:
                idx = np.where((ot == 0) & (sl > 0) & (np.abs(mh) >= Dd))[0]
                if not len(idx):
                    continue
                i = idx[0]
                L = abs(mh[i])
                leader = home if mh[i] > 0 else away
                t0 = plays.wallclock.iloc[i] + pd.Timedelta(seconds=lag)
                t1 = min(t0 + pd.Timedelta(seconds=180), final)
                if t0 >= final:
                    continue
                period = int(plays.period.iloc[i])
                for (tk, team, k), _ in sp.groupby(["ticker", "team_espn", "k"]):
                    grp = "leader" if team == leader else "trailer"
                    for side in (1, 0):
                        f = first_fill(sp, tk, side, t0, t1)
                        if f is None:
                            continue
                        q, o, ts, qm = f
                        out2.append(dict(event=key, lag=lag, D=Dd, L=L, period=period, secs_left=sl[i],
                                         ticker=tk, t0=t0,
                                         team_grp=grp, k=k, rel=k - L, side="yes" if side else "no",
                                         q=q, o=o, pnl=entry(q, o), pnl_med=entry(qm, o), cost=STAKE))
    return out1, out2


def raw_event(series, league, ev_ticker, gr):
    tr = D.load_event_trades(series, ev_ticker)
    if not len(tr):
        return None
    tr = tr[~tr["block"]]
    al = D.ALIAS[league]
    tr["team_espn"] = tr["team"].map(lambda c: al.get(c, c))
    return tr.sort_values("ts").reset_index(drop=True)


def summarize(df, keys, tag):
    rows = []
    for kv, g in df.groupby(keys):
        b = cluster_ratio(g, "pnl", "cost", seed=7)
        bm = cluster_ratio(g, "pnl_med", "cost", seed=8)
        r = dict(zip(keys, kv if isinstance(kv, tuple) else (kv,)))
        r.update(n_fills=len(g), n_games=b["n_clusters"], avg_price=g.q.mean(), win_rate=g.o.mean(),
                 implied_edge=(g.o - g.q).mean(), roi=b["point"], lo=b["lo"], hi=b["hi"], p_le0=b["p_le0"],
                 total_pnl_at_100=g.pnl.sum(), roi_medfill=bm["point"], lo_medfill=bm["lo"], hi_medfill=bm["hi"])
        if tag == "B1":  # one entry per game -> fair-price null is valid
            r["p_fair_null"] = fair_price_null(g.q.values, g.pnl.sum(), fee_per_contract(g.q.values, TAKER))
        rows.append(r)
    return pd.DataFrame(rows)


def main(league):
    g = D.games(league)
    gm_s, sp_s = f"KX{league.upper()}GAME", f"KX{league.upper()}SPREAD"
    mk_g = D.markets(gm_s); mk_s = D.markets(sp_s)
    ev_g = dict(zip(mk_g.event_ticker.str.split("-").str[1], mk_g.event_ticker))
    ev_s = dict(zip(mk_s.event_ticker.str.split("-").str[1], mk_s.event_ticker))
    b1, b2 = [], []
    for n, (key, gr) in enumerate(g.iterrows()):
        plays = D.load_plays(league, gr["espn_id"])
        if plays is None:
            continue
        gm = raw_event(gm_s, league, ev_g[key], gr) if key in ev_g else None
        sp = raw_event(sp_s, league, ev_s[key], gr) if (key in ev_s and not B1_ONLY) else None
        o1, o2 = run_event(league, key, gr, plays, gm, sp)
        tip = plays.wallclock.iloc[0]
        for r in o1: r["tip"] = tip
        for r in o2: r["tip"] = tip
        b1 += o1; b2 += o2
        if n % 200 == 0:
            print(league, n, len(b1), len(b2), flush=True)
    b1 = label_sample(pd.DataFrame(b1), league); b1 = b1[~b1.preseason]
    b1.to_parquet(OUT / f"b1_entries_{league}.parquet")
    s1 = summarize(b1, ["sample", "lag", "T", "D"], "B1")
    s1.insert(0, "league", league)
    if not b2:
        return s1, pd.DataFrame(), pd.DataFrame()
    b2 = label_sample(pd.DataFrame(b2), league); b2 = b2[~b2.preseason]
    b2.to_parquet(OUT / f"b2_entries_{league}.parquet")
    b2["rel_bin"] = pd.cut(b2.rel, REL_BINS).astype(str)
    b2.loc[b2.team_grp == "trailer", "rel_bin"] = "trailer_rungs"
    s2 = summarize(b2, ["sample", "lag", "D", "side", "rel_bin"], "B2")
    s2p = summarize(b2[b2.lag == 30].assign(qtr=lambda x: x.period.clip(upper=4)),
                    ["sample", "D", "qtr", "side", "rel_bin"], "B2q")
    s2.insert(0, "league", league); s2p.insert(0, "league", league)
    return s1, s2, s2p


if __name__ == "__main__":
    res = [main(lg) for lg in (sys.argv[1:] or ["nba", "nfl"])]
    tag = "_".join(sys.argv[1:]) if sys.argv[1:] else "all"
    pd.concat([r[0] for r in res]).to_csv(OUT / f"b1_comeback_fade_{tag}.csv", index=False)
    if B1_ONLY:
        sys.exit(0)
    pd.concat([r[1] for r in res]).to_csv(OUT / f"b2_blowout_ladder_{tag}.csv", index=False)
    pd.concat([r[2] for r in res]).to_csv(OUT / f"b2_blowout_ladder_by_quarter_{tag}.csv", index=False)
