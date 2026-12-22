"""Fit and select the pre-registered NBA variants (reports/PREREG_NBA_MODEL.md).

Default: fit on train, score on validation, apply the selection rule. Never reads holdout.
  --holdout   one-shot holdout tests H1/H2 for the selected models (refit on train+val).
Outputs reports/nba_v2_*.csv, data/model/nba_v2_selected.json
"""
import sys, json, time
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.ensemble import HistGradientBoostingClassifier

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sportsmodel.backtest import data as D
from sportsmodel.fairvalue import nba_v2 as V

OUT = D.ROOT / "reports"
KM = np.arange(-60.5, 61, 1.0)
KT = np.arange(150.5, 321, 1.0)
KSEC = [-10.5, -5.5, -2.5, 2.5, 5.5, 10.5]
NB = 2000
rng = np.random.default_rng(23)
FEATS = ["secs_left", "M", "d", "poss", "fouls_h", "fouls_a", "bonus_h", "bonus_a", "to_h", "to_a",
         "late_close", "L", "period"]


def load():
    df = pd.read_parquet(D.DATA / "model" / "nba_features.parquet")
    bad = df.groupby("game").P_final.transform("first") < 150   # truncated play-by-play
    return df[~bad].reset_index(drop=True)


def boot_diff(a, b, game):
    """mean(a - b) with game-clustered bootstrap CI."""
    g = pd.DataFrame({"d": a - b, "g": game}).groupby("g").d.agg(["sum", "size"])
    idx = rng.integers(0, len(g), (NB, len(g)))
    bs = g["sum"].values[idx].sum(1) / g["size"].values[idx].sum(1)
    return g["sum"].sum() / g["size"].sum(), np.percentile(bs, 2.5), np.percentile(bs, 97.5)


def ll(y, p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def gbm_fit(tr, sigma0):
    tr = tr.assign(d=sigma0 * stats.norm.ppf(np.clip(tr.p_pre, .01, .99)))
    # Bug fix (post hoc, documented): the first version let each game contribute ~760 nearly
    # identical rows, so trees memorised game outcomes from the game-constant inputs (d, L).
    # Now: at most 12 grid rows per game, and leaves must pool many games.
    rows = tr.groupby("game", group_keys=False).apply(lambda g: g.sample(min(len(g), 12), random_state=1))
    rep = 8
    X = rows.loc[rows.index.repeat(rep)].reset_index(drop=True)
    X["k"] = np.round(X.M + rng.uniform(-30, 30, len(X))) + 0.5
    y = (X.M_reg <= X.k).astype(int)
    X["k_minus_M"] = X.k - X.M
    clf = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31,
                                         min_samples_leaf=1500, l2_regularization=1.0,
                                         random_state=0)
    clf.fit(X[FEATS + ["k_minus_M"]], y)
    return clf


def gbm_cdf(clf, x, sigma0):
    x = x.assign(d=sigma0 * stats.norm.ppf(np.clip(x.p_pre, .01, .99)))
    n = len(x)
    X = x.loc[x.index.repeat(len(KM))].reset_index(drop=True)
    X["k_minus_M"] = np.tile(KM, n) - X.M.values
    p = clf.predict_proba(X[FEATS + ["k_minus_M"]])[:, 1].reshape(n, len(KM))
    return np.maximum.accumulate(p, axis=1)


def p_win(cdf):
    i0, i1 = np.searchsorted(KM, -0.5), np.searchsorted(KM, 0.5)
    tie = cdf[:, i1] - cdf[:, i0]
    return 1 - cdf[:, i1] + 0.5 * tie


def score_margin(name, cdf, va):
    y = va.M_reg.values
    out = {"model": name, "rps": V.rps(cdf, y, KM)}
    out["ll_win"] = ll((va.M_final.values > 0).astype(float), p_win(cdf))
    for k in KSEC:
        j = np.searchsorted(KM, k)
        out[f"ll_gt{k}"] = ll((y > k).astype(float), 1 - cdf[:, j])
    # randomised PIT
    lo = np.array([np.interp(v - 0.5, KM, c, left=0, right=1) for v, c in zip(y, cdf)])
    hi = np.array([np.interp(v + 0.5, KM, c, left=0, right=1) for v, c in zip(y, cdf)])
    out["pit"] = lo + rng.uniform(size=len(y)) * (hi - lo)
    return out


def main():
    df = load()
    tr, va = df[df.split == "train"], df[df.split == "validation"]
    va = va[va.secs_left % 60 == 30].reset_index(drop=True)   # thin validation to every 60s
    print("train rows", len(tr), "val rows", len(va), "val games", va.game.nunique(), flush=True)
    sigma0 = V.sigma0_fit(tr)
    res, params = {}, {"sigma0": sigma0}
    for name in ["M0", "M1", "M2", "M3"]:
        t0 = time.time()
        m = V.Margin(name, sigma0).fit(tr)
        params[name] = m.v.tolist()
        res[name] = score_margin(name, m.cdf(va, KM), va)
        print(name, "params", np.round(m.v, 3), "val RPS %.4f" % res[name]["rps"].mean(),
              "(%.0fs)" % (time.time() - t0), flush=True)
    t0 = time.time()
    clf = gbm_fit(tr, sigma0)
    res["G"] = score_margin("G", gbm_cdf(clf, va, sigma0), va)
    print("G val RPS %.4f (%.0fs)" % (res["G"]["rps"].mean(), time.time() - t0), flush=True)

    # summary + CIs vs M0, and the pre-registered chain
    rows = []
    for n, r in res.items():
        row = {"model": n, "rps": r["rps"].mean(), "ll_win": r["ll_win"].mean()}
        row.update({k: r[k].mean() for k in r if k.startswith("ll_gt")})
        d, lo, hi = boot_diff(r["rps"], res["M0"]["rps"], va.game.values)
        row.update(rps_vs_M0=d, lo=lo, hi=hi)
        h, _ = np.histogram(r["pit"], bins=10, range=(0, 1))
        row["pit_deciles"] = " ".join(f"{x / len(va):.3f}" for x in h)
        rows.append(row)
    summ = pd.DataFrame(rows)
    chain = []
    sel = "M0"
    for simple, complex_ in [("M0", "M1"), ("M1", "M2"), ("M2", "M3")]:
        if simple != sel:
            break
        d, lo, hi = boot_diff(res[complex_]["rps"], res[simple]["rps"], va.game.values)
        ok = hi < 0
        chain.append(dict(step=f"{complex_} vs {simple}", diff=d, lo=lo, hi=hi, adopt=ok))
        if ok:
            sel = complex_
    d, lo, hi = boot_diff(res["G"]["rps"], res[sel]["rps"], va.game.values)
    chain.append(dict(step=f"G vs {sel} (benchmark only)", diff=d, lo=lo, hi=hi, adopt=False))
    chain = pd.DataFrame(chain)
    print(summ.drop(columns="pit_deciles").round(4).to_string(index=False))
    print(summ[["model", "pit_deciles"]].to_string(index=False))
    print(chain.round(4).to_string(index=False), "\nselected margin model:", sel, flush=True)

    # totals
    tres = {}
    for name in ["T0", "T1"]:
        m = V.Total(name).fit(tr)
        params[name] = m.v.tolist()
        tres[name] = V.rps(m.cdf(va, KT), va.P_final.values, KT)
        print(name, np.round(m.v, 3), "val RPS %.4f" % tres[name].mean(), flush=True)
    d, lo, hi = boot_diff(tres["T1"], tres["T0"], va.game.values)
    tsel = "T1" if hi < 0 else "T0"
    tchain = pd.DataFrame([dict(step="T1 vs T0", diff=d, lo=lo, hi=hi, adopt=hi < 0)])
    print(tchain.round(4).to_string(index=False), "\nselected total model:", tsel)

    summ.to_csv(OUT / "nba_v2_validation.csv", index=False)
    pd.concat([chain, tchain]).to_csv(OUT / "nba_v2_selection.csv", index=False)
    (D.DATA / "model" / "nba_v2_selected.json").write_text(json.dumps(
        {"margin": sel, "total": tsel, "params_train": params}, indent=1))


if __name__ == "__main__":
    if "--holdout" in sys.argv:
        raise SystemExit("holdout step is run separately: scripts/run_nba_v2_holdout.py")
    main()
