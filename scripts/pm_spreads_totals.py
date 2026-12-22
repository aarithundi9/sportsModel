"""Polymarket US full-game spreads and totals vs the fair-value models (NBA, NFL).

Is Polymarket, being newer, still where Kalshi was last season (spread mispricing and totals
pace overreaction)? Uses the PM 1-minute book history (timestamps re-stamped as in
compare_polymarket.py), ESPN state at snapshot time minus the usual lag, the margin model
(spreads) and the pace model (totals). Both models are fit on discovery ESPN data only.

Tests per market type and sample, game-clustered bootstrap CIs (10k):
  1. gap trades: first snapshot per market where |model - PM| beyond thr after the PM taker
     fee; buy at the ask (or sell = buy short at 1 - bid); fill at this snapshot ("now") and at
     the next one ("next"); hold to settlement
  2. overreaction slope: regress (y - pm_mid) on (pm_mid - model); negative = PM overreacts
  3. monthly ROI at thr = 0.05, to see decay
Outputs reports/pm_st_*.csv
"""
import os, sys, json
from pathlib import Path
import numpy as np
import pandas as pd
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sportsmodel.backtest import data as D
from sportsmodel.backtest.common import label_sample
from sportsmodel.fairvalue.margin import MarginModel
import run_totals_ingame as TI

OUT = Path(os.environ.get("SM_OUT", D.ROOT / "reports"))
PM = D.DATA / "polymarket"
FIX = {"nba": {"pho": "phx", "uta": "utah", "was": "wsh"}, "nfl": {"was": "wsh"}}
LAG = {"nba": 30, "nfl": 60}
TS_SWITCH = pd.Timestamp("2026-05-20", tz="UTC")
THETA = 0.0695
THR = [0.02, 0.05, 0.08, 0.12]
B = 10_000


def markets(league):
    m = pd.read_parquet(PM / "markets.parquet")
    m = m[(m.league == league) & m.type.str.endswith(("team_full_game_spread", "game_total"))
          & ~m.type.str.contains("points_full_game|first_half")]
    m = m[~m.slug.str.contains("nbasl")]
    ev = m.event_slug.str.replace("aec-", "", regex=False).str.split("-")
    fx = FIX[league]
    m["c1"] = ev.str[1].map(lambda c: fx.get(c, c))
    m["c2"] = ev.str[2].map(lambda c: fx.get(c, c))
    first = m.title.str.split(" vs. ").str[0]
    q = m.question.str.replace("Will the ", "", regex=False)
    m["cover_c1"] = [qq.startswith(f) for qq, f in zip(q, first)]
    m["kind"] = np.where(m.type.str.contains("spread"), "spread", "total")
    op = m.outcome_prices.map(lambda s: json.loads(s) if isinstance(s, str) else None)
    m["y"] = op.map(lambda v: 1 if v and v[0] == "1" else (0 if v and v[1] == "1" else np.nan))
    return m.dropna(subset=["y"])


def game_map(league, m):
    g = D.games(league).reset_index().dropna(subset=["home"])
    g["t"] = pd.to_datetime(g["date"], utc=True)
    g["pair"] = [frozenset([h.lower(), a.lower()]) for h, a in zip(g.home, g.away)]
    out = {}
    for ev, r in m.drop_duplicates("event_slug").set_index("event_slug").iterrows():
        c = g[(g.pair == frozenset([r.c1, r.c2])) & ((g.t - r.start).abs() < pd.Timedelta(hours=12))]
        if len(c) == 1:
            out[ev] = c.iloc[0]
    return out


def one_game(args):
    league, gr, mk, mm_params, pace_v, L, d_home = args
    mm = MarginModel(**mm_params)
    pace = TI.Pace(league, np.array(pace_v))
    p = D.load_plays(league, gr["espn_id"])
    if p is None:
        return None
    pw = p.wallclock.values.astype("datetime64[ns]")
    frames = []
    for r in mk.itertuples():
        f = PM / "history" / f"{r.slug}.parquet"
        if not f.exists():
            continue
        h = pd.read_parquet(f)
        if h.empty:
            continue
        h["ts"] = pd.to_datetime(h.timestamp, unit="s", utc=True)
        h.loc[h.ts >= TS_SWITCH, "ts"] += pd.Timedelta(seconds=60)
        h = h[(h.ts > p.wallclock.iloc[0]) & (h.ts <= p.wallclock.iloc[-1])]
        if h.empty:
            continue
        look = (h.ts - pd.Timedelta(seconds=LAG[league])).values.astype("datetime64[ns]")
        i = np.searchsorted(pw, look, side="right") - 1
        h = h[i >= 0]; i = i[i >= 0]
        sl, ot = p.secs_left.values[i], p.ot.values[i]
        home, away = p.home.values[i], p.away.values[i]
        x = pd.DataFrame({"ts": h.ts.values, "pm_ask": h.longPrice.astype(float).values,
                          "pm_bid": 1 - h.shortPrice.astype(float).values, "secs_left": sl})
        keep = (ot == 0) & (sl > 0)
        if r.kind == "spread":
            team = r.c1 if r.cover_c1 else r.c2
            is_home = team.lower() == gr["home"].lower()
            lead = np.where(is_home, home - away, away - home)
            d = d_home if is_home else -d_home
            if np.isnan(d):
                continue
            # covers line l: margin + l > 0  <=>  margin > -l
            x["p_mod"] = mm.p_over(lead, sl, d, -r.line)
        else:
            if np.isnan(L):
                continue
            x["p_mod"] = pace.p_over(L, home + away, sl, r.line)
        x = x[keep]
        x["slug"], x["kind"], x["y"] = r.slug, r.kind, r.y
        frames.append(x)
    if not frames:
        return None
    out = pd.concat(frames)
    out["game"] = gr["game_key"]
    out["tip"] = p.wallclock.iloc[0]
    return out


def build(league):
    m = markets(league)
    gm = game_map(league, m)
    st = pd.read_parquet(D.DATA / "model" / f"{league}_states.parquet").drop_duplicates("game").set_index("game")
    tg = pd.read_parquet(D.DATA / "model" / f"{league}_totals_games.parquet").set_index("game")
    mm_params = json.loads((D.DATA / "model" / f"{league}_margin_params.json").read_text())
    mm = MarginModel(**mm_params)
    pace_v = json.loads((D.DATA / "model" / f"{league}_pace_params.json").read_text())
    jobs = []
    for ev, mk in m[m.event_slug.isin(gm)].groupby("event_slug"):
        gr = gm[ev]
        key = gr["game_key"]
        pp = st.p_pre.get(key, np.nan)
        d_home = mm.d_from_p(pp) if pd.notna(pp) else np.nan
        L = np.nan
        if key in tg.index:
            L = tg.line_kalshi.get(key, np.nan)
            if pd.isna(L):
                L = tg.line_book.get(key, np.nan)
        jobs.append((league, gr, mk, mm_params, pace_v, float(L), float(d_home)))
    with ProcessPoolExecutor(4) as ex:
        res = [r for r in ex.map(one_game, jobs, chunksize=8) if r is not None]
    df = pd.concat(res, ignore_index=True)
    df = label_sample(df, league)
    df = df[~df.preseason].drop(columns="preseason")
    df = df[(df.pm_ask > df.pm_bid) & (df.pm_ask <= 1) & (df.pm_bid >= 0)]
    df["pm_mid"] = (df.pm_ask + df.pm_bid) / 2
    df.to_parquet(D.DATA / "model" / f"pm_st_{league}.parquet", index=False)
    print(league, "events", len(jobs), "markets", df.slug.nunique(), "rows", len(df), flush=True)
    return df


def ci(num, den, game, rng):
    g = pd.DataFrame({"n": num, "d": den, "g": game}).groupby("g").sum()
    idx = rng.integers(0, len(g), (B, len(g)))
    bs = g.n.values[idx].sum(1) / g.d.values[idx].sum(1)
    return g.n.sum() / g.d.sum(), np.percentile(bs, 2.5), np.percentile(bs, 97.5)


def analyze(df, league):
    rng = np.random.default_rng(17)
    df = df.sort_values(["slug", "ts"]).copy()
    df["ask_next"] = df.groupby("slug").pm_ask.shift(-1)
    df["bid_next"] = df.groupby("slug").pm_bid.shift(-1)
    T = df[df.pm_ask.between(0.03, 0.97)].dropna(subset=["ask_next"]).sort_values("ts")
    rows, monthly = [], []
    for kind, K in T.groupby("kind"):
        for thr in THR:
            fb = THETA * K.pm_ask * (1 - K.pm_ask)
            sp = 1 - K.pm_bid
            fs = THETA * sp * (1 - sp)
            buy = K[K.p_mod - K.pm_ask - fb > thr].assign(px=lambda a: a.pm_ask, pxn=lambda a: a.ask_next,
                                                          win=lambda a: a.y, side="long")
            sel = K[K.pm_bid - K.p_mod - fs > thr].assign(px=lambda a: 1 - a.pm_bid, pxn=lambda a: 1 - a.bid_next,
                                                          win=lambda a: 1 - a.y, side="short")
            sig = pd.concat([buy, sel]).sort_values("ts").groupby("slug").head(1)
            for fill in ["px", "pxn"]:
                q = sig[fill]
                pnl = sig.win - q - THETA * q * (1 - q)
                z = sig.assign(pnl=pnl, q=q)
                for s, x in z.groupby("sample"):
                    v, lo, hi = ci(x.pnl.values, x.q.values, x.game.values, rng)
                    rows.append(dict(kind=kind, thr=thr, fill="now" if fill == "px" else "next", sample=s,
                                     games=x.game.nunique(), bets=len(x), avg_px=x.q.mean(),
                                     win=x.win.mean(), roi=v, lo=lo, hi=hi))
                if thr == 0.05 and fill == "pxn":
                    z["mo"] = z.tip.dt.strftime("%Y-%m")
                    for (mo,), x in z.groupby(["mo"]):
                        monthly.append(dict(kind=kind, month=mo, games=x.game.nunique(), bets=len(x),
                                            roi=x.pnl.sum() / x.q.sum()))
    gt = pd.DataFrame(rows)
    # overreaction slope
    sl = []
    for (kind, s), x in df[df.pm_mid.between(0.02, 0.98)].groupby(["kind", "sample"]):
        zz = x.pm_mid - x.p_mod
        gg = {k: v for k, v in x.assign(z=zz).groupby("game")}
        keys = list(gg)

        def slope(d):
            c = d.z - d.z.mean()
            return ((d.y - d.pm_mid) * c).sum() / (c ** 2).sum()

        bs = [slope(pd.concat([gg[k] for k in rng.choice(keys, len(keys))])) for _ in range(300)]
        sl.append(dict(kind=kind, sample=s, games=len(keys), rows=len(x), width_med=(x.pm_ask - x.pm_bid).median(),
                       slope=slope(x.assign(z=zz)), lo=np.percentile(bs, 2.5), hi=np.percentile(bs, 97.5)))
    sl = pd.DataFrame(sl)
    mo = pd.DataFrame(monthly)
    for name, t in [("gap_trades", gt), ("overreaction", sl), ("monthly", mo)]:
        print(f"\n== {league} {name}\n" + t.round(4).to_string(index=False), flush=True)
        t.to_csv(OUT / f"pm_st_{league}_{name}.csv", index=False)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    for lg in sys.argv[1:] or ["nba", "nfl"]:
        analyze(build(lg), lg)
