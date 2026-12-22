"""ONE-SHOT holdout tests for the NBA model upgrade (reports/PREREG_NBA_MODEL.md).

Run once, after selection on validation (data/model/nba_v2_selected.json). Selected models
are refit on train + validation. Two tests, each at alpha = 0.05/2 (97.5% CIs: 1.25-98.75 pct):
  H1  selected margin model beats M0 on holdout ranked probability score
  H2  blend(selected model, Kalshi price) beats the Kalshi price alone on holdout log loss,
      KXNBAGAME + KXNBASPREAD live trades (last trade per ticker-minute, regulation);
      blend weights fit on train + validation trades
Secondary (reported, not tested): the same for M0, and the total model T-selected vs T0 RPS.
Writes a marker file so a second run is visible: data/model/nba_v2_holdout_RUN
"""
import sys, json, datetime
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.special import logit, expit
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sportsmodel.backtest import data as D
from sportsmodel.fairvalue import nba_v2 as V
import run_nba_v2 as R
import build_features_nba as BF

OUT = D.ROOT / "reports"
NB = 10_000
rng = np.random.default_rng(99)
LAG = 30


def ci(a, b, game):
    g = pd.DataFrame({"d": a - b, "g": game}).groupby("g").d.agg(["sum", "size"])
    idx = rng.integers(0, len(g), (NB, len(g)))
    bs = g["sum"].values[idx].sum(1) / g["size"].values[idx].sum(1)
    return g["sum"].sum() / g["size"].sum(), np.percentile(bs, 1.25), np.percentile(bs, 98.75)


def plays_with_poss(espn_id):
    f = BF.RICH / f"{espn_id}.parquet"
    if not f.exists():
        return None
    p = pd.read_parquet(f).dropna(subset=["wallclock", "period"])
    if len(p) < 50:
        return None
    p = p.sort_values("wallclock", kind="stable").reset_index(drop=True)
    p["home"] = pd.to_numeric(p.home, errors="coerce").ffill().fillna(0)
    p["away"] = pd.to_numeric(p.away, errors="coerce").ffill().fillna(0)
    p["clock"] = pd.to_numeric(p.clock, errors="coerce").ffill()
    p["type_"] = p.type.fillna("").str.replace("\n", " ")
    p["team_id"] = p.team_id.where(p.team_id.notna(), None)
    hid = BF.home_team_id(p)
    if hid is None:
        return None
    p["poss"] = [1 if x == hid else (0 if x is None else -1) for x in BF.possession(p, hid)]
    per = p.period.astype(int)
    p["secs_left"] = np.where(per <= 4, (4 - per) * 720 + p.clock, 0.0)
    p["ot"] = (per > 4).astype(int)
    return p


def trade_panel(feat, models):
    gm = feat.drop_duplicates("game").set_index("game")
    g = D.games("nba")
    frames = []
    for key, r in gm.iterrows():
        if key not in g.index:
            continue
        gr = g.loc[key] if not isinstance(g.loc[key], pd.DataFrame) else g.loc[key].iloc[0]
        p = plays_with_poss(gr.espn_id)
        if p is None:
            continue
        pw = p.wallclock.values.astype("datetime64[ns]")
        for series in ["KXNBAGAME", "KXNBASPREAD"]:
            f = D.DATA / "enriched" / series / f"{key}.parquet"
            if not f.exists():
                continue
            e = pd.read_parquet(f, columns=["ticker", "team_espn", "k", "y", "ts", "yes_price", "phase"])
            e = e[e.phase == "live"]
            if e.empty:
                continue
            e = e.groupby(["ticker", e.ts.dt.floor("min")], sort=False).tail(1).copy()
            look = (e.ts - pd.Timedelta(seconds=LAG)).values.astype("datetime64[ns]")
            i = np.searchsorted(pw, look, side="right") - 1
            e, i = e[i >= 0].copy(), i[i >= 0]
            e["secs_left"], e["ot"] = p.secs_left.values[i], p.ot.values[i]
            e["M"] = (p.home - p.away).values[i]
            e["poss"] = p.poss.values[i]
            e = e[(e.ot == 0) & (e.secs_left > 0)]
            if e.empty:
                continue
            e["late_close"] = ((e.secs_left <= 120) & (e.M.abs() <= 6)).astype(int)
            e["p_pre"], e["L"] = r.p_pre, r.L
            is_home = (e.team_espn == gr.home).values
            k = e.k.fillna(0.0).values
            for name, m in models.items():
                loc, s = m.loc_scale(e, m.v)
                from scipy.stats import norm
                # P(team margin > k): home -> 1 - F(k); away -> F(-k)
                e[f"p_{name}"] = np.where(is_home, 1 - norm.cdf((k - loc) / s), norm.cdf((-k - loc) / s))
            e["game"], e["split"], e["series"] = key, r.split, series
            frames.append(e)
    return pd.concat(frames, ignore_index=True)


def ll(y, p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def main():
    marker = D.DATA / "model" / "nba_v2_holdout_RUN"
    if marker.exists() and "--force" not in sys.argv:
        raise SystemExit(f"holdout already run at {marker.read_text()}; one shot only")
    marker.write_text(datetime.datetime.utcnow().isoformat())
    sel = json.loads((D.DATA / "model" / "nba_v2_selected.json").read_text())
    df = R.load()
    fit = df[df.split.isin(["train", "validation"])]
    ho = df[(df.split == "holdout") & (df.secs_left % 60 == 30)].reset_index(drop=True)
    s0 = V.sigma0_fit(fit)
    names = sorted({"M0", sel["margin"]})
    models = {n: V.Margin(n, s0).fit(fit) for n in names}
    out = []
    # H1
    sc = {n: V.rps(m.cdf(ho, R.KM), ho.M_reg.values, R.KM) for n, m in models.items()}
    d, lo, hi = ci(sc[sel["margin"]], sc["M0"], ho.game.values)
    out.append(dict(test=f"H1: {sel['margin']} vs M0, holdout RPS", games=ho.game.nunique(),
                    diff=d, lo=lo, hi=hi, passed=hi < 0))
    # totals (secondary)
    tm = {n: V.Total(n).fit(fit) for n in sorted({"T0", sel["total"]})}
    ts = {n: V.rps(m.cdf(ho, R.KT), ho.P_final.values, R.KT) for n, m in tm.items()}
    d, lo, hi = ci(ts[sel["total"]], ts["T0"], ho.game.values)
    out.append(dict(test=f"secondary: {sel['total']} vs T0, holdout RPS", games=ho.game.nunique(),
                    diff=d, lo=lo, hi=hi, passed=hi < 0))
    # H2
    tp = trade_panel(df, models)
    tp = tp[(tp.yes_price > 0.01) & (tp.yes_price < 0.99)]
    for n in names:
        a = tp[tp.split != "holdout"]
        lp, lm = logit(a.yes_price), logit(a[f"p_{n}"].clip(1e-3, 1 - 1e-3))
        w = minimize(lambda v: ll(a.y.values, expit(v[0] * lp + v[1] * lm + v[2])).mean(), [1, 0, 0],
                     method="Nelder-Mead").x
        h = tp[tp.split == "holdout"]
        pb = expit(w[0] * logit(h.yes_price) + w[1] * logit(h[f"p_{n}"].clip(1e-3, 1 - 1e-3)) + w[2])
        d, lo, hi = ci(ll(h.y.values, pb.values), ll(h.y.values, h.yes_price.values), h.game.values)
        tag = "H2" if n == sel["margin"] else "secondary"
        out.append(dict(test=f"{tag}: blend({n}, price) vs price, holdout log loss",
                        games=h.game.nunique(), diff=d, lo=lo, hi=hi, passed=hi < 0,
                        weights=" ".join(f"{x:.3f}" for x in w)))
        d, lo, hi = ci(ll(h.y.values, h[f"p_{n}"].values), ll(h.y.values, h.yes_price.values), h.game.values)
        out.append(dict(test=f"info: {n} alone vs price, holdout log loss", games=h.game.nunique(),
                        diff=d, lo=lo, hi=hi, passed=hi < 0))
    res = pd.DataFrame(out)
    print(res.round(4).to_string(index=False))
    res.to_csv(OUT / "nba_v2_holdout.csv", index=False)


if __name__ == "__main__":
    main()
