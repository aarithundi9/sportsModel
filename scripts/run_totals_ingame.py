"""In-game totals: does the market over- or under-react to early scoring pace?

Pace model (fit on discovery ESPN states only; the pregame line L is the Kalshi pregame
line from run_totals.py, else the book line):
    P_now = points scored so far, tau = fraction of regulation left,
    surprise = P_now - L*(1 - tau)            (points above the pregame pace so far)
    remaining R = P_final - P_now ~ Normal(mu, s^2)  (P_final incl. OT, as Kalshi settles)
    mu = alpha*L*tau + beta*surprise*tau/(1 - tau) * ... see below, s = sigma*tau**gamma + s_ot
The term beta*surprise*tau/(1-tau) is the extra remaining points if the scoring rate so far
persists (beta = 1: full persistence, beta = 0: pace is pure noise).
beta itself answers "does pace persist?". The market test asks whether Kalshi live totals
prices are more extreme than the model (overreaction) or less (underreaction):
  - log loss of Kalshi vs model vs blend (blend fit on discovery)
  - gap trades: first |model - price| > thr per ticker, taker at trade price, to settlement
  - overreaction regression: y - price on (price - model): negative slope => market overreacts
Game-clustered bootstrap CIs. Outputs reports/totals_ingame_{league}_*.csv
"""
import os, sys, json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import norm
from scipy.optimize import minimize
from scipy.special import logit, expit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sportsmodel.backtest import data as D
from sportsmodel.backtest.fees import fee_per_contract, TAKER

OUT = Path(os.environ.get("SM_OUT", D.ROOT / "reports"))
SER = {"nba": "KXNBATOTAL", "nfl": "KXNFLTOTAL"}
LAG = {"nba": 30, "nfl": 60}
REG = {"nba": 2880, "nfl": 3600}
STEP = {"nba": 30, "nfl": 60}
B = 10_000
rng = np.random.default_rng(5)


def panel(league, games):
    rows = []
    for r in games.itertuples():
        p = D.load_plays(league, r.espn_id)
        if p is None:
            continue
        reg = p[p.period <= 4]
        if reg.empty:
            continue
        tot = (p.home + p.away).values
        sl = np.minimum.accumulate(reg.secs_left.values)
        tr = (reg.home + reg.away).values
        grid = np.arange(REG[league] - STEP[league], 0, -STEP[league])
        idx = np.searchsorted(-sl, -grid, side="right") - 1
        P = np.where(idx >= 0, tr[np.clip(idx, 0, None)], 0.0)
        for s, pn in zip(grid, P):
            rows.append((r.game, r.sample, r.L, s, pn, float(tot[-1])))
    return pd.DataFrame(rows, columns=["game", "sample", "L", "secs_left", "P_now", "P_final"])


class Pace:
    def __init__(self, league, v=None):
        self.league, self.v = league, v

    def dist(self, L, P_now, secs_left):
        a, b, ls, g, lo = self.v
        tau = np.clip(np.asarray(secs_left, float) / REG[self.league], 1e-4, 1)
        sur = P_now - L * (1 - tau)
        mu = a * L * tau + b * sur * tau / np.maximum(1 - tau, 0.05)
        s = np.sqrt((np.exp(ls) * tau ** g) ** 2 + np.exp(lo) ** 2)
        return P_now + mu, s

    def p_over(self, L, P_now, secs_left, k):
        loc, s = self.dist(L, P_now, secs_left)
        return 1 - norm.cdf((np.asarray(k, float) - loc) / s)

    def fit(self, d):
        L, P, sl, y = d.L.values, d.P_now.values, d.secs_left.values, d.P_final.values

        def nll(v):
            self.v = v
            loc, s = self.dist(L, P, sl)
            return -norm.logpdf(y, loc, s).mean()

        r = minimize(nll, [1.0, 0.3, np.log(15), 0.5, np.log(2)], method="Nelder-Mead",
                     options={"maxiter": 6000, "xatol": 1e-5, "fatol": 1e-6})
        self.v = r.x
        return self


def live_trades(league, games, model):
    frames = []
    mk = D.markets(SER[league])
    mk = mk[mk.result.isin(["yes", "no"])]
    mk["game"] = mk.event_ticker.map(D.game_key)
    gi = games.set_index("game")
    for key, grp in mk[mk.game.isin(gi.index)].groupby("game"):
        r = gi.loc[key]
        p = D.load_plays(league, r.espn_id)
        if p is None:
            continue
        pw = p.wallclock.values.astype("datetime64[ns]")
        tot = (p.home + p.away).values
        for m in grp.itertuples():
            f = D.DATA / "trades" / SER[league] / f"{m.ticker}.parquet"
            if not f.exists():
                continue
            t = pd.read_parquet(f, columns=["ts", "yes_price"])
            t = t[(t.ts > p.wallclock.iloc[0]) & (t.ts <= p.wallclock.iloc[-1])]
            if t.empty:
                continue
            t["minute"] = t.ts.dt.floor("min")
            t = t.groupby("minute").tail(1).copy()
            look = (t.ts - pd.Timedelta(seconds=LAG[league])).values.astype("datetime64[ns]")
            i = np.searchsorted(pw, look, side="right") - 1
            ok = i >= 0
            t, i = t[ok], i[ok]
            t["secs_left"] = p.secs_left.values[i]
            t["ot"] = p.ot.values[i]
            t["P_now"] = tot[i]
            t = t[(t.ot == 0) & (t.secs_left > 0)]
            t["k"] = m.floor_strike
            t["y"] = int(m.result == "yes")
            t["ticker"], t["game"], t["sample"] = m.ticker, key, r["sample"]
            t["p_mod"] = model.p_over(r.L, t.P_now.values, t.secs_left.values, m.floor_strike)
            frames.append(t.drop(columns=["minute", "ot"]))
    return pd.concat(frames, ignore_index=True)


def ll(y, p):
    p = np.clip(p, 1e-3, 1 - 1e-3)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def cluster_ci(num, den, game):
    g = pd.DataFrame({"n": num, "d": den, "g": game}).groupby("g").sum()
    idx = rng.integers(0, len(g), (B, len(g)))
    bs = g.n.values[idx].sum(1) / g.d.values[idx].sum(1)
    return g.n.sum() / g.d.sum(), np.percentile(bs, 2.5), np.percentile(bs, 97.5)


def main(league):
    tg = pd.read_parquet(D.DATA / "model" / f"{league}_totals_games.parquet")
    tg["L"] = tg.line_kalshi.fillna(tg.line_book)
    tg = tg.dropna(subset=["L"])
    pan = panel(league, tg)
    model = Pace(league).fit(pan[pan["sample"] == "discovery"])
    a, b, ls, g, lo = model.v
    print(league, "pace params alpha=%.3f beta=%.3f sigma=%.2f gamma=%.3f s_ot=%.2f" % (a, b, np.exp(ls), g, np.exp(lo)))
    # bootstrap beta (persistence) on each sample by game
    rows = []
    for s, x in pan.groupby("sample"):
        games = x.game.unique()
        gx = {k: v for k, v in x.groupby("game")}
        bb = []
        for _ in range(200):
            sm = pd.concat([gx[k] for k in rng.choice(games, len(games))])
            bb.append(Pace(league).fit(sm).v[1])
        mfit = Pace(league).fit(x).v
        rows.append(dict(sample=s, games=len(games), alpha=mfit[0], beta=mfit[1],
                         beta_lo=np.percentile(bb, 2.5), beta_hi=np.percentile(bb, 97.5)))
    par = pd.DataFrame(rows)
    print(par.round(3).to_string(index=False), flush=True)
    par.to_csv(OUT / f"totals_ingame_{league}_params.csv", index=False)
    (D.DATA / "model" / f"{league}_pace_params.json").write_text(json.dumps(list(map(float, model.v))))

    ev = live_trades(league, tg, model)
    ev = ev[(ev.yes_price > 0.01) & (ev.yes_price < 0.99)]
    print("live obs", len(ev), flush=True)
    disc = ev[ev["sample"] == "discovery"]
    lp, lm = logit(disc.yes_price), logit(disc.p_mod.clip(.001, .999))
    w = minimize(lambda v: ll(disc.y.values, expit(v[0] * lp + v[1] * lm + v[2])).mean(), [1, 0, 0],
                 method="Nelder-Mead").x
    ev["p_bl"] = expit(w[0] * logit(ev.yes_price) + w[1] * logit(ev.p_mod.clip(.001, .999)) + w[2])
    info = []
    for s, x in ev.groupby("sample"):
        for what in ["p_mod", "p_bl"]:
            v, lo_, hi_ = cluster_ci((ll(x.y, x[what]) - ll(x.y, x.yes_price)).values, np.ones(len(x)), x.game.values)
            info.append(dict(sample=s, what=what, games=x.game.nunique(), obs=len(x),
                             ll_mkt=ll(x.y, x.yes_price).mean(), diff=v, lo=lo_, hi=hi_))
        # overreaction slope: regress (y - price) on (price - model)
        z = x.yes_price - x.p_mod
        sl = ((x.y - x.yes_price) * (z - z.mean())).sum() / ((z - z.mean()) ** 2).sum()
        gg = {k: v for k, v in x.assign(z=z).groupby("game")}
        keys = list(gg)
        bs = []
        for _ in range(500):
            sm = pd.concat([gg[k] for k in rng.choice(keys, len(keys))])
            zz = sm.z - sm.z.mean()
            bs.append(((sm.y - sm.yes_price) * zz).sum() / (zz ** 2).sum())
        info.append(dict(sample=s, what="overreaction_slope", games=len(keys), obs=len(x), diff=sl,
                         lo=np.percentile(bs, 2.5), hi=np.percentile(bs, 97.5)))
    info = pd.DataFrame(info)
    print("blend w (price, model, c):", np.round(w, 3))
    print(info.round(4).to_string(index=False))
    info.to_csv(OUT / f"totals_ingame_{league}_info.csv", index=False)
    ev = ev[(ev.yes_price >= 0.03) & (ev.yes_price <= 0.97)].sort_values("ts")
    gap = ev.p_mod - ev.yes_price
    rows = []
    for thr in [0.03, 0.05, 0.08, 0.12]:
        sig = ev[gap.abs() > thr].groupby("ticker", sort=False).head(1).copy()
        yes = sig.p_mod > sig.yes_price
        sig["px"] = np.where(yes, sig.yes_price, 1 - sig.yes_price)
        sig["win"] = np.where(yes, sig.y, 1 - sig.y)
        sig["pnl"] = sig.win - sig.px - fee_per_contract(sig.px.values, TAKER)
        for s, x in sig.groupby("sample"):
            v, lo_, hi_ = cluster_ci(x.pnl.values, x.px.values, x.game.values)
            rows.append(dict(thr=thr, sample=s, games=x.game.nunique(), bets=len(x),
                             avg_px=x.px.mean(), win=x.win.mean(), roi=v, lo=lo_, hi=hi_))
    gt = pd.DataFrame(rows)
    print(gt.round(4).to_string(index=False))
    gt.to_csv(OUT / f"totals_ingame_{league}_gap_trades.csv", index=False)


if __name__ == "__main__":
    for lg in sys.argv[1:] or ["nba", "nfl"]:
        main(lg)
