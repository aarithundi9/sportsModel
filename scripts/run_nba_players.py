"""Pre-registered player-feature variants (reports/PREREG_NBA_PLAYERS.md).

Default: fit P1-P3 (and M1) on train, select on validation. Never touches holdout data.
  --holdout   one-shot reused-holdout tests H3/H4 (marker file prevents re-runs)
  --forward   forward-holdout tests H3-F/H4-F on games from 2026-12-22 (needs >= 150 games)
"""
import sys, json, datetime
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
from scipy.special import logit, expit
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sportsmodel.backtest import data as D
from sportsmodel.fairvalue import nba_v2 as V
import run_nba_v2 as R

OUT = D.ROOT / "reports"
PF = ["trouble_h", "trouble_a", "depl_h", "depl_a", "absent_h", "absent_a"]
rng = np.random.default_rng(31)


class PM(V.Margin):
    """M1 plus pre-registered player terms in the mean."""
    EXTRA = {"M1": 0, "P1": 1, "P2": 2, "P3": 3}

    def init(self):
        base = V.Margin("M1", self.sigma0).init()
        return np.concatenate([base, np.zeros(self.EXTRA[self.name])])

    def loc_scale(self, x, v):
        m1 = V.Margin("M1", self.sigma0)
        loc, s = m1.loc_scale(x, v[:5])
        tau = V.tau_of(x)
        n = self.EXTRA[self.name]
        if n >= 1:
            loc = loc + v[5] * (x.trouble_a.values - x.trouble_h.values) * tau
        if n >= 2:
            loc = loc + v[6] * (x.depl_a.values - x.depl_h.values) * tau
        if n >= 3:
            loc = loc + v[7] * (x.absent_a.values - x.absent_h.values) * tau
        return loc, s


def load():
    df = R.load()
    pf = pd.read_parquet(D.DATA / "model" / "nba_player_features.parquet")
    df = df.merge(pf, on=["game", "secs_left"], how="left")
    df[PF] = df[PF].fillna(0.0)
    fwd = df.tip >= pd.Timestamp("2026-12-22", tz="US/Eastern")
    df.loc[fwd, "split"] = "forward"
    return df


def boot(a, b, game, q=(2.5, 97.5), nb=2000):
    g = pd.DataFrame({"d": a - b, "g": game}).groupby("g").d.agg(["sum", "size"])
    idx = rng.integers(0, len(g), (nb, len(g)))
    bs = g["sum"].values[idx].sum(1) / g["size"].values[idx].sum(1)
    return g["sum"].sum() / g["size"].sum(), np.percentile(bs, q[0]), np.percentile(bs, q[1])


def validate():
    df = load()
    tr = df[df.split == "train"]
    va = df[(df.split == "validation") & (df.secs_left % 60 == 30)].reset_index(drop=True)
    s0 = V.sigma0_fit(tr)
    sc, params = {}, {}
    for n in ["M1", "P1", "P2", "P3"]:
        m = PM(n, s0).fit(tr)
        params[n] = m.v.tolist()
        sc[n] = V.rps(m.cdf(va, R.KM), va.M_reg.values, R.KM)
        print(n, np.round(m.v, 3), "val RPS %.4f" % sc[n].mean(), flush=True)
    chain, sel = [], "M1"
    for a, b in [("M1", "P1"), ("P1", "P2"), ("P2", "P3")]:
        if a != sel:
            break
        d, lo, hi = boot(sc[b], sc[a], va.game.values)
        chain.append(dict(step=f"{b} vs {a}", diff=d, lo=lo, hi=hi, adopt=hi < 0))
        if hi < 0:
            sel = b
    ch = pd.DataFrame(chain)
    print(ch.round(4).to_string(index=False), "\nselected:", sel)
    ch.to_csv(OUT / "nba_players_selection.csv", index=False)
    pd.DataFrame({"model": list(sc), "val_rps": [v.mean() for v in sc.values()],
                  "params": [" ".join(f"{x:.4f}" for x in params[k]) for k in sc]}).to_csv(
        OUT / "nba_players_validation.csv", index=False)
    (D.DATA / "model" / "nba_players_selected.json").write_text(json.dumps({"selected": sel, "params_train": params}))


if __name__ == "__main__":
    if "--holdout" in sys.argv or "--forward" in sys.argv:
        raise SystemExit("holdout steps: run only if a variant is selected; see PREREG_NBA_PLAYERS.md")
    validate()
