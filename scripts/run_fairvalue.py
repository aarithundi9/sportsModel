"""Evaluate the margin fair-value model against Kalshi in-game prices.

Model fit on discovery ESPN states only (build_states.py). Evaluation uses Kalshi live trades
(moneyline + spread markets), thinned to the last trade per ticker per minute, regulation only.

1. Information test: does the model add anything to the market price?
   - log loss of market price vs model vs a blend logit(p) = a*logit(price) + b*logit(model) + c
     (blend weights fit on discovery, scored on holdout); game-clustered bootstrap of differences.
2. Gap trading: first time |model - price| > thr on a ticker, take the cheap side at that trade
   price as a taker (pay fee), hold to settlement. Game-clustered bootstrap CI of ROI.
Outputs reports/fairvalue_{league}_*.csv, data/model/{league}_eval.parquet
"""
import os, sys, json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.special import logit, expit
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sportsmodel.backtest import data as D
from sportsmodel.backtest.fees import fee_per_contract, TAKER
from sportsmodel.fairvalue.margin import MarginModel

OUT = Path(os.environ.get("SM_OUT", D.ROOT / "reports"))
SERIES = {"nba": ["KXNBAGAME", "KXNBASPREAD"], "nfl": ["KXNFLGAME", "KXNFLSPREAD"]}
THR = [0.03, 0.05, 0.08, 0.12]
B = 10_000
rng = np.random.default_rng(7)


def load_eval(league, model, states):
    g = states.drop_duplicates("game").set_index("game")
    frames = []
    for series in SERIES[league]:
        for key, r in g.iterrows():
            f = D.DATA / "enriched" / series / f"{key}.parquet"
            if not f.exists() or np.isnan(r.p_pre):
                continue
            e = pd.read_parquet(f, columns=["ticker", "team_espn", "k", "y", "ts", "yes_price",
                                            "phase", "secs_left", "ot", "lead"])
            e = e[(e.phase == "live") & (e.ot == 0) & (e.secs_left > 0)]
            if e.empty:
                continue
            e["minute"] = e.ts.dt.floor("min")
            e = e.groupby(["ticker", "minute"], sort=False).tail(1).copy()
            d_home = model.d_from_p(r.p_pre)
            d = np.where(e.team_espn == r.home, d_home, -d_home)
            k = e.k.fillna(0.0).values  # spread: team wins by > k ; moneyline: > 0
            e["p_model"] = model.p_over(e.lead.values, e.secs_left.values, d, k)
            e["game"], e["sample"], e["series"] = key, r["sample"], series
            frames.append(e.drop(columns=["phase", "ot", "minute"]))
    return pd.concat(frames, ignore_index=True)


def ll(y, p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def boot_mean_diff(df, col_a, col_b):
    """game-clustered bootstrap of mean(col_a - col_b)."""
    g = df.groupby("game").agg(s=(col_a, "sum"), t=(col_b, "sum"), n=(col_a, "size"))
    diff, n = (g.s - g.t).values, g.n.values
    idx = rng.integers(0, len(g), (B, len(g)))
    bs = diff[idx].sum(1) / n[idx].sum(1)
    return diff.sum() / n.sum(), np.percentile(bs, [2.5, 97.5])


def info_test(ev, league):
    ev = ev[(ev.yes_price > 0.01) & (ev.yes_price < 0.99)].copy()
    lp, lm = logit(ev.yes_price.clip(.01, .99)), logit(ev.p_model.clip(.001, .999))
    ev["lp"], ev["lm"] = lp, lm
    disc = ev[ev["sample"] == "discovery"]

    def nll(v):
        return ll(disc.y.values, expit(v[0] * disc.lp + v[1] * disc.lm + v[2])).mean()

    w = minimize(nll, [1, 0, 0], method="Nelder-Mead").x
    ev["p_blend"] = expit(w[0] * ev.lp + w[1] * ev.lm + w[2])
    rows = []
    for (s, series), x in ev.groupby(["sample", "series"]):
        x = x.copy()
        x["ll_mkt"], x["ll_mod"], x["ll_bl"] = ll(x.y, x.yes_price), ll(x.y, x.p_model), ll(x.y, x.p_blend)
        d1, c1 = boot_mean_diff(x, "ll_mod", "ll_mkt")
        d2, c2 = boot_mean_diff(x, "ll_bl", "ll_mkt")
        rows.append(dict(sample=s, series=series, games=x.game.nunique(), obs=len(x),
                         ll_market=x.ll_mkt.mean(), ll_model=x.ll_mod.mean(), ll_blend=x.ll_bl.mean(),
                         model_minus_mkt=d1, mm_lo=c1[0], mm_hi=c1[1],
                         blend_minus_mkt=d2, bm_lo=c2[0], bm_hi=c2[1]))
    r = pd.DataFrame(rows)
    r.attrs["blend_w"] = w.tolist()
    return r


def gap_trades(ev, league):
    rows = []
    ev = ev[(ev.yes_price >= 0.03) & (ev.yes_price <= 0.97)].sort_values("ts")
    gap = ev.p_model - ev.yes_price
    for thr in THR:
        sig = ev[gap.abs() > thr].groupby("ticker", sort=False).head(1).copy()
        buy_yes = sig.p_model > sig.yes_price
        sig["px"] = np.where(buy_yes, sig.yes_price, 1 - sig.yes_price)
        sig["win"] = np.where(buy_yes, sig.y, 1 - sig.y)
        sig["fee"] = fee_per_contract(sig.px.values, TAKER)
        sig["pnl"] = sig.win - sig.px - sig.fee
        sig["thr"] = thr
        rows.append(sig)
    t = pd.concat(rows)
    out = []
    for (s, series, thr), x in t.groupby(["sample", "series", "thr"]):
        g = x.groupby("game").agg(p=("pnl", "sum"), c=("px", "sum"))
        idx = rng.integers(0, len(g), (B, len(g)))
        bs = g.p.values[idx].sum(1) / g.c.values[idx].sum(1)
        out.append(dict(sample=s, series=series, thr=thr, games=len(g), bets=len(x),
                        avg_px=x.px.mean(), win=x.win.mean(), roi=g.p.sum() / g.c.sum(),
                        lo=np.percentile(bs, 2.5), hi=np.percentile(bs, 97.5)))
    return pd.DataFrame(out), t


def main(league):
    states = pd.read_parquet(D.DATA / "model" / f"{league}_states.parquet")
    model = MarginModel.fit(states[states["sample"] == "discovery"], league)
    print(league, model.to_dict(), flush=True)
    (D.DATA / "model" / f"{league}_margin_params.json").write_text(json.dumps(model.to_dict(), indent=1))
    ev = load_eval(league, model, states)
    ev.to_parquet(D.DATA / "model" / f"{league}_eval.parquet", index=False)
    print("eval obs", len(ev), flush=True)
    it = info_test(ev, league)
    print("blend weights (price, model, const):", np.round(it.attrs["blend_w"], 3))
    print(it.round(4).to_string())
    it.to_csv(OUT / f"fairvalue_{league}_info.csv", index=False)
    gt, trades = gap_trades(ev, league)
    print(gt.round(4).to_string())
    gt.to_csv(OUT / f"fairvalue_{league}_gap_trades.csv", index=False)


if __name__ == "__main__":
    for lg in sys.argv[1:] or ["nba", "nfl"]:
        main(lg)
