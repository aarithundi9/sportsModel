"""Polymarket US vs Kalshi vs fair-value model on the same NBA/NFL moneylines.

Per matched game and per Polymarket 1-minute snapshot of the long side (one team):
  pm_ask = longPrice (cost to buy the team), pm_bid = 1 - shortPrice (what selling it gets)
  k_px   = last Kalshi trade on the same team at or before the snapshot (<= 120s old)
  p_mod  = margin-model win probability from the game state Kalshi's trade row carries
Only information at or before the snapshot timestamp is used, so there is no lookahead.

Analyses (discovery/holdout split as elsewhere; game-clustered bootstrap, 10k resamples):
  1. quoted width and venue disagreement
  2. log loss of pm_mid vs Kalshi vs model, live minutes where all three exist
  3. lead-lag: does one venue's minute change predict the other's next change?
  4. cross-venue taker signal: buy on PM when PM is cheaper than Kalshi (or the model) by thr
     after the PM taker fee; first signal per game-side; hold to settlement.
Outputs reports/pm_compare_*.csv, data/model/pm_compare_{league}.parquet
"""
import os, sys, json
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sportsmodel.backtest import data as D
from sportsmodel.backtest.common import label_sample
from sportsmodel.fairvalue.margin import MarginModel

OUT = Path(os.environ.get("SM_OUT", D.ROOT / "reports"))
PM = D.DATA / "polymarket"
FIX = {"nba": {"pho": "phx", "uta": "utah", "was": "wsh"}, "nfl": {"was": "wsh"}}
GAME_SERIES = {"nba": "KXNBAGAME", "nfl": "KXNFLGAME"}
PM_THETA = 0.0695  # Polymarket US taker fee coefficient (tier 4): fee = theta * p * (1-p)
THR = [0.0, 0.02, 0.04, 0.06]
TS_SWITCH = pd.Timestamp("2026-05-20", tz="UTC")
B = 10_000
rng = np.random.default_rng(11)


def match_games(league):
    m = pd.read_parquet(PM / "markets.parquet")
    m = m[(m.league == league) & m.type.str.endswith(("moneyline", "full_game_winner"))]
    m = m[~m.slug.str.contains("nbasl")]
    parts = m.event_slug.str.replace("aec-", "", regex=False).str.split("-")
    fx = FIX[league]
    m = m.assign(c1=parts.str[1].map(lambda c: fx.get(c, c)), c2=parts.str[2].map(lambda c: fx.get(c, c)))
    g = D.games(league).reset_index()
    g = g.dropna(subset=["home"])
    g["t"] = pd.to_datetime(g["date"], utc=True)
    g["pair"] = g.apply(lambda r: frozenset([r.home.lower(), r.away.lower()]), axis=1)
    rows = []
    for r in m.itertuples():
        c = g[(g.pair == frozenset([r.c1, r.c2])) & ((g.t - r.start).abs() < pd.Timedelta(hours=12))]
        if len(c) != 1:
            continue
        c = c.iloc[0]
        rows.append(dict(slug=r.slug, game=c.game_key, espn_id=c.espn_id, home=c.home, away=c.away,
                         long_team=r.c1.upper(), start=r.start))
    out = pd.DataFrame(rows)
    out["long_team"] = out.apply(lambda r: r.home if r.long_team.lower() == r.home.lower() else r.away, axis=1)
    return out


def build(league):
    mp = match_games(league)
    states = pd.read_parquet(D.DATA / "model" / f"{league}_states.parquet")
    pre = states.drop_duplicates("game").set_index("game")["p_pre"]
    model = MarginModel(**json.loads((D.DATA / "model" / f"{league}_margin_params.json").read_text()))
    frames = []
    for r in mp.itertuples():
        hf = PM / "history" / f"{r.slug}.parquet"
        kf = D.DATA / "enriched" / GAME_SERIES[league] / f"{r.game}.parquet"
        if not hf.exists() or not kf.exists():
            continue
        h = pd.read_parquet(hf)
        if h.empty:
            continue
        h["ts"] = pd.to_datetime(h.timestamp, unit="s", utc=True)
        # From ~2026-05-20 the gateway labels each 1-min bar with its start time but reports
        # the price at the bar's end (cross-correlation with Kalshi peaks at +1 min; before
        # that date it peaks at 0). Re-stamp so each price is known only when it existed.
        h.loc[h.ts >= TS_SWITCH, "ts"] += pd.Timedelta(seconds=60)
        h["pm_ask"] = h.longPrice.astype(float)
        h["pm_bid"] = 1 - h.shortPrice.astype(float)
        k = pd.read_parquet(kf, columns=["team_espn", "ts", "yes_price", "y", "phase", "secs_left",
                                         "ot", "lead"])
        k = k[k.team_espn == r.long_team].sort_values("ts")
        if k.empty:
            continue
        x = pd.merge_asof(h.sort_values("ts"), k, on="ts", direction="backward",
                          tolerance=pd.Timedelta(seconds=120))
        x = x.dropna(subset=["yes_price"]).rename(columns={"yes_price": "k_px"})
        if x.empty:
            continue
        x["y"] = k.y.iloc[0]
        pp = pre.get(r.game, np.nan)
        d_home = model.d_from_p(pp) if pd.notna(pp) else np.nan
        d = d_home if r.long_team == r.home else -d_home
        live = (x.phase == "live") & (x.ot == 0) & (x.secs_left > 0)
        x["p_mod"] = np.where(live, model.p_over(x.lead, x.secs_left.fillna(0), d), np.nan)
        x["game"], x["slug"], x["tip"] = r.game, r.slug, r.start
        frames.append(x[["game", "slug", "tip", "ts", "pm_bid", "pm_ask", "k_px", "p_mod", "y",
                         "phase", "secs_left", "lead"]])
    df = pd.concat(frames, ignore_index=True)
    df = label_sample(df, league)
    df = df[~df.preseason].drop(columns="preseason")
    df = df[(df.pm_ask > df.pm_bid) & (df.pm_ask <= 1) & (df.pm_bid >= 0)]
    df["pm_mid"] = (df.pm_ask + df.pm_bid) / 2
    df["width"] = df.pm_ask - df.pm_bid
    df.to_parquet(D.DATA / "model" / f"pm_compare_{league}.parquet", index=False)
    print(league, "matched markets", len(mp), "with data", df.slug.nunique(), "rows", len(df), flush=True)
    return df


def ll(y, p):
    p = np.clip(p, 1e-3, 1 - 1e-3)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def boot_ratio(num, den, game):
    g = pd.DataFrame({"n": num, "d": den, "g": game}).groupby("g").sum()
    idx = rng.integers(0, len(g), (B, len(g)))
    bs = g.n.values[idx].sum(1) / g.d.values[idx].sum(1)
    return g.n.sum() / g.d.sum(), np.percentile(bs, 2.5), np.percentile(bs, 97.5)


def analyze(df, league):
    res = {}
    # 1. width / disagreement
    w = df.groupby(["sample", "phase"]).agg(games=("game", "nunique"), rows=("ts", "size"),
                                            width_med=("width", "median"),
                                            absdiff_med=("pm_mid", lambda s: np.nan))
    w["absdiff_med"] = df.assign(a=(df.pm_mid - df.k_px).abs()).groupby(["sample", "phase"]).a.median()
    w["pm_mid_minus_k_mean"] = df.assign(a=df.pm_mid - df.k_px).groupby(["sample", "phase"]).a.mean()
    res["width"] = w.reset_index()
    # 2. log loss on live minutes with all three
    L = df[(df.phase == "live") & df.p_mod.notna() & (df.width <= 0.10)].copy()
    rows = []
    for s, x in L.groupby("sample"):
        for name, col in [("pm_mid", "pm_mid"), ("model", "p_mod")]:
            diff = ll(x.y, x[col]) - ll(x.y, x.k_px)
            v, lo, hi = boot_ratio(diff.values, np.ones(len(x)), x.game.values)
            rows.append(dict(sample=s, games=x.game.nunique(), rows=len(x), vs="kalshi", what=name,
                             ll=ll(x.y, x[col]).mean(), ll_kalshi=ll(x.y, x.k_px).mean(),
                             diff=v, lo=lo, hi=hi))
    res["logloss"] = pd.DataFrame(rows)
    # 3. lead-lag on live minutes (per game, consecutive minutes)
    z = df[df.phase == "live"].sort_values(["game", "ts"]).copy()
    z["dpm"] = z.groupby("game").pm_mid.diff()
    z["dk"] = z.groupby("game").k_px.diff()
    z["dpm_next"] = z.groupby("game").dpm.shift(-1)
    z["dk_next"] = z.groupby("game").dk.shift(-1)
    z = z.dropna(subset=["dpm", "dk", "dpm_next", "dk_next"])
    ld = []
    for s, x in z.groupby("sample"):
        b1 = np.polyfit(x.dk, x.dpm_next, 1)[0]   # Kalshi move -> next PM move
        b2 = np.polyfit(x.dpm, x.dk_next, 1)[0]   # PM move -> next Kalshi move
        ld.append(dict(sample=s, rows=len(x), kalshi_leads_beta=b1, pm_leads_beta=b2,
                       corr_k_to_pm=np.corrcoef(x.dk, x.dpm_next)[0, 1],
                       corr_pm_to_k=np.corrcoef(x.dpm, x.dk_next)[0, 1]))
    res["leadlag"] = pd.DataFrame(ld)
    # 4. taker signal on PM
    df = df.sort_values(["game", "ts"]).copy()
    df["ask_next"] = df.groupby("game").pm_ask.shift(-1)
    df["bid_next"] = df.groupby("game").pm_bid.shift(-1)
    T = df[(df.phase.isin(["pre", "live"])) & (df.pm_ask.between(0.03, 0.97))].dropna(
        subset=["ask_next"]).sort_values("ts")
    out = []
    for ref in ["k_px", "p_mod"]:
        R = T.dropna(subset=[ref])
        for phase in ["pre", "live"]:
            P = R[R.phase == phase]
            for thr in THR:
                fee_buy = PM_THETA * P.pm_ask * (1 - P.pm_ask)
                sell_px = 1 - P.pm_bid
                fee_sell = PM_THETA * sell_px * (1 - sell_px)
                buy = P[(P[ref] - P.pm_ask - fee_buy) > thr].assign(
                    px=lambda a: a.pm_ask, px_next=lambda a: a.ask_next, win=lambda a: a.y, side="buy")
                sel = P[(P.pm_bid - P[ref] - fee_sell) > thr].assign(
                    px=lambda a: 1 - a.pm_bid, px_next=lambda a: 1 - a.bid_next,
                    win=lambda a: 1 - a.y, side="sell")
                sig = pd.concat([buy, sel]).sort_values("ts").groupby(["game", "side"]).head(1)
                if sig.empty:
                    continue
                for fill in ["px", "px_next"]:
                    q = sig[fill]
                    pnl = sig.win - q - PM_THETA * q * (1 - q)
                    for s, x in sig.assign(pnl=pnl, q=q).groupby("sample"):
                        v, lo, hi = boot_ratio(x.pnl.values, x.q.values, x.game.values)
                        out.append(dict(ref=ref, phase=phase, thr=thr, fill=fill, sample=s,
                                        games=x.game.nunique(), bets=len(x), avg_px=x.q.mean(),
                                        win=x.win.mean(), roi=v, lo=lo, hi=hi))
    res["signal"] = pd.DataFrame(out)
    for k, v in res.items():
        print(f"\n== {league} {k}\n" + v.round(4).to_string(index=False))
        v.to_csv(OUT / f"pm_compare_{league}_{k}.csv", index=False)


if __name__ == "__main__":
    for lg in sys.argv[1:] or ["nba", "nfl"]:
        analyze(build(lg), lg)
