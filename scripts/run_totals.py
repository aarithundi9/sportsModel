"""Totals study (NBA/NFL): does the pregame total lag scoring trends, league-wide or by team?

Line sources (both studied):
  book    DraftKings closing total from ESPN pickcenter
  kalshi  pregame Kalshi line: fit P(over k) = 1 - Phi((k - L)/s) to the volume-weighted
          prices of each strike's trades in the 60 min before tip (weighted least squares)
Residual e = actual total (incl. OT, as Kalshi settles) - line.

T1  league drift: mean e by month; does the league's recent residual (previous 7 days of
    games, strictly before the game day) predict e?  e_g = a + b * ebar_league_7d
T2  team-level difference-in-differences / two-way fixed effects:
    e_g = date FE + b * (team A's mean e over its previous 5 games + team B's)
    Date fixed effects difference out any league-wide drift that day, so b measures whether
    the line under-reacts to team-specific scoring changes (b > 0 = under-reaction).
Coefficients: fit on discovery and re-estimated on holdout, with game-clustered bootstrap CIs
(games are the unit; dates resampled as clusters for T2 so the FE stay intact).
Trading check (holdout): bet over/under at the Kalshi strike nearest the line, pregame VWAP
price plus taker fee, when the discovery-fit prediction |b * x| exceeds a threshold.
Outputs reports/totals_*.csv, data/model/{league}_totals_games.parquet
"""
import os, sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import norm
from scipy.optimize import least_squares

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sportsmodel.backtest import data as D
from sportsmodel.backtest.common import label_sample
from sportsmodel.backtest.fees import fee_per_contract, TAKER

OUT = Path(os.environ.get("SM_OUT", D.ROOT / "reports"))
SER = {"nba": "KXNBATOTAL", "nfl": "KXNFLTOTAL"}
B = 10_000
rng = np.random.default_rng(3)


def kalshi_pregame(league):
    mk = D.markets(SER[league])
    mk = mk[mk.result.isin(["yes", "no"])]
    g = D.games(league)
    st = pd.read_parquet(D.DATA / "model" / f"{league}_states.parquet").drop_duplicates("game")
    tip = st.set_index("game").tip
    rows = []
    for ev, grp in mk.groupby("event_ticker"):
        key = D.game_key(ev)
        if key not in tip.index:
            continue
        t0 = tip[key]
        ks, ps, ws, strikes = [], [], [], {}
        for m in grp.itertuples():
            f = D.DATA / "trades" / SER[league] / f"{m.ticker}.parquet"
            if not f.exists():
                continue
            tr = pd.read_parquet(f, columns=["ts", "yes_price", "count"])
            tr = tr[(tr.ts < t0) & (tr.ts >= t0 - pd.Timedelta(minutes=60))]
            if tr["count"].sum() < 20:
                continue
            p = np.average(tr.yes_price, weights=tr["count"])
            ks.append(m.floor_strike); ps.append(p); ws.append(tr["count"].sum())
            strikes[m.floor_strike] = (p, m.result == "yes")
        if len(ks) < 3:
            continue
        ks, ps, ws = map(np.asarray, (ks, ps, ws))
        sw = np.sqrt(ws / ws.max())
        f0 = ks[np.argmin(np.abs(ps - 0.5))]
        r = least_squares(lambda v: sw * (1 - norm.cdf((ks - v[0]) / abs(v[1])) - ps),
                          [f0, 15 if league == "nba" else 10])
        rows.append(dict(game=key, line_kalshi=r.x[0], sd_kalshi=abs(r.x[1]), n_strikes=len(ks),
                         strikes=strikes))
    return pd.DataFrame(rows, columns=["game", "line_kalshi", "sd_kalshi", "n_strikes", "strikes"])


def build(league):
    st = pd.read_parquet(D.DATA / "model" / f"{league}_states.parquet").drop_duplicates("game")
    g = D.games(league).reset_index()
    odds = pd.read_parquet(D.DATA / "espn" / f"{league}_odds.parquet")
    df = st[["game", "tip", "home", "away", "sample"]].merge(
        g[["game_key", "espn_id", "home_score", "away_score"]], left_on="game", right_on="game_key")
    df = df.merge(odds[["espn_id", "total"]], on="espn_id", how="left").rename(columns={"total": "line_book"})
    df["actual"] = df.home_score.astype(float) + df.away_score.astype(float)
    kp = kalshi_pregame(league)
    df = df.merge(kp, on="game", how="left")
    df["date"] = df.tip.dt.tz_convert("US/Eastern").dt.normalize()
    df = df.sort_values("tip").reset_index(drop=True)
    df.drop(columns=["strikes"]).to_parquet(D.DATA / "model" / f"{league}_totals_games.parquet", index=False)
    return df


def add_features(df, line):
    df = df.copy()
    df["e"] = df.actual - df[line]
    ok = df.e.notna()
    # league: mean residual of games on the previous 7 calendar days (strictly before today)
    daily = df[ok].groupby("date").e.agg(["sum", "count"])
    roll = daily.rolling("7D", closed="left").sum() if False else None
    dates = daily.index
    lag = []
    for d in df.date:
        w = daily[(dates < d) & (dates >= d - pd.Timedelta(days=7))]
        lag.append(w["sum"].sum() / w["count"].sum() if w["count"].sum() >= 10 else np.nan)
    df["x_league"] = lag
    # team: mean residual over each team's previous 5 games
    long = pd.concat([df[ok][["tip", "home", "e"]].rename(columns={"home": "team"}),
                      df[ok][["tip", "away", "e"]].rename(columns={"away": "team"})]).sort_values("tip")
    long["prev5"] = long.groupby("team").e.transform(lambda s: s.shift(1).rolling(5, min_periods=5).mean())
    pm = long.set_index(["tip", "team"]).prev5
    pm = pm[~pm.index.duplicated()]
    df["x_home"] = [pm.get((t, h), np.nan) for t, h in zip(df.tip, df.home)]
    df["x_away"] = [pm.get((t, a), np.nan) for t, a in zip(df.tip, df.away)]
    df["x_team"] = df.x_home + df.x_away
    return df


def ols_b(y, x):
    x = x - x.mean(); y = y - y.mean()
    return (x * y).sum() / (x * x).sum()


def test_t1(df):
    d = df.dropna(subset=["e", "x_league"])
    out = []
    for s, x in d.groupby("sample"):
        b = ols_b(x.e.values, x.x_league.values)
        idx = rng.integers(0, len(x), (B, len(x)))
        bs = [ols_b(x.e.values[i], x.x_league.values[i]) for i in idx[:2000]]
        out.append(dict(sample=s, games=len(x), mean_e=x.e.mean(), sd_e=x.e.std(), b=b,
                        lo=np.percentile(bs, 2.5), hi=np.percentile(bs, 97.5)))
    return pd.DataFrame(out)


def test_t2(df):
    d = df.dropna(subset=["e", "x_team"]).copy()
    out = []
    for s, x in d.groupby("sample"):
        # date fixed effects: demean within date (dates with one game drop out)
        x = x[x.groupby("date").e.transform("size") >= 2].copy()
        x["ed"] = x.e - x.groupby("date").e.transform("mean")
        x["xd"] = x.x_team - x.groupby("date").x_team.transform("mean")
        b = (x.ed * x.xd).sum() / (x.xd ** 2).sum()
        dates = x.date.unique()
        grp = {d_: v for d_, v in x.groupby("date")[["ed", "xd"]]}
        bs = []
        for _ in range(2000):
            sm = pd.concat([grp[d_] for d_ in rng.choice(dates, len(dates))])
            bs.append((sm.ed * sm.xd).sum() / (sm.xd ** 2).sum())
        # also without FE, for comparison
        b_nofe = ols_b(x.e.values, x.x_team.values)
        out.append(dict(sample=s, games=len(x), dates=len(dates), b_fe=b, lo=np.percentile(bs, 2.5),
                        hi=np.percentile(bs, 97.5), b_no_fe=b_nofe))
    return pd.DataFrame(out)


def trade_check(df, raw, league, line, b_league, b_team):
    """Bet at the Kalshi strike nearest the line when predicted residual > thr."""
    strikes = raw.set_index("game").strikes
    d = df.dropna(subset=["e"]).copy()
    d["pred"] = b_league * (d.x_league - d.x_league.mean()).fillna(0) + b_team * d.x_team.fillna(0)
    rows = []
    for thr in [1, 2, 3, 4] if league == "nba" else [0.5, 1, 1.5, 2]:
        sig = d[d.pred.abs() > thr]
        bets = []
        for r in sig.itertuples():
            sk = strikes.get(r.game)
            if not isinstance(sk, dict) or pd.isna(getattr(r, line)):
                continue
            k = min(sk, key=lambda k_: abs(k_ - getattr(r, line)))
            p_over, over_won = sk[k]
            over = r.pred > 0
            px = p_over if over else 1 - p_over
            win = over_won if over else (not over_won)
            pnl = win - px - fee_per_contract(np.array([px]), TAKER)[0]
            bets.append((r.game, r.sample, px, win, pnl))
        bt = pd.DataFrame(bets, columns=["game", "sample", "px", "win", "pnl"])
        for s, x in bt.groupby("sample"):
            idx = rng.integers(0, len(x), (B, len(x)))
            bs = x.pnl.values[idx].sum(1) / x.px.values[idx].sum(1)
            rows.append(dict(thr=thr, sample=s, bets=len(x), avg_px=x.px.mean(), win=x.win.mean(),
                             roi=x.pnl.sum() / x.px.sum(), lo=np.percentile(bs, 2.5),
                             hi=np.percentile(bs, 97.5)))
    return pd.DataFrame(rows)


def main(league):
    raw = build(league)
    print(league, "games", len(raw), "book line", raw.line_book.notna().sum(),
          "kalshi line", raw.line_kalshi.notna().sum(), flush=True)
    both = raw.dropna(subset=["line_book", "line_kalshi"])
    print("kalshi - book line: mean %.2f, sd %.2f (n=%d)" % ((both.line_kalshi - both.line_book).mean(),
          (both.line_kalshi - both.line_book).std(), len(both)))
    for line in ["line_book", "line_kalshi"]:
        if raw[line].notna().sum() < 100:
            continue
        df = add_features(raw, line)
        mo = df.dropna(subset=["e"]).groupby([df.tip.dt.strftime("%Y-%m")]).e.agg(["size", "mean", "std"])
        mo["se"] = mo["std"] / np.sqrt(mo["size"])
        print(f"\n== {league} {line} residual by month\n", mo.round(2).to_string())
        t1, t2 = test_t1(df), test_t2(df)
        print(f"== T1 league drift\n{t1.round(3).to_string(index=False)}")
        print(f"== T2 team DiD/TWFE\n{t2.round(3).to_string(index=False)}")
        mo.to_csv(OUT / f"totals_{league}_{line}_monthly.csv")
        t1.to_csv(OUT / f"totals_{league}_{line}_t1.csv", index=False)
        t2.to_csv(OUT / f"totals_{league}_{line}_t2.csv", index=False)
        disc1 = t1[t1["sample"] == "discovery"].b.iloc[0]
        disc2 = t2[t2["sample"] == "discovery"].b_fe.iloc[0]
        tc = trade_check(df, raw, league, line, disc1, disc2)
        print(f"== trade check (coefs from discovery)\n{tc.round(3).to_string(index=False)}", flush=True)
        tc.to_csv(OUT / f"totals_{league}_{line}_trades.csv", index=False)


if __name__ == "__main__":
    for lg in sys.argv[1:] or ["nba", "nfl"]:
        main(lg)
