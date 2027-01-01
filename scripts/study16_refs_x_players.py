"""Study 16 (reports/PREREG_SELECTION.md): do free-throw-heavy referee crews lift the points
of free-throw-heavy players beyond Study 10's M4 prediction?
Output: reports/study16_refs_x_players.txt
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import study10_nba_player_points as S10
import study12_nba_refs as S12

OUT = ROOT / "reports/study16_refs_x_players.txt"
rng = np.random.default_rng(16)
lines = []


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    lines.append(s)


def design(d):
    return np.column_stack([np.ones(len(d)), d.cv_fta, d.fta_pg, d.cv_fta * d.fta_pg])


def main():
    b = S10.panel()
    gp = b.groupby(["athlete_id", "season"])
    b["fta_pg"] = (gp.fta.cumsum() - b.fta) / b.n
    g = S12.load()
    L = S12.long(g)
    g["cv_fta"] = S12.crew_value(g, L, "fta")
    b = b.merge(g[["espn_id", "cv_fta"]], on="espn_id", how="inner").dropna(subset=["cv_fta"] + S10.feats(4))
    disc = b[b.season.between(2016, 2021)].copy()
    hold = b[b.season.between(2022, 2026)].copy()
    beta4 = S10.fit(disc, S10.feats(4))
    for d in (disc, hold):
        d["resid"] = d.pts - S10.pred(d, S10.feats(4), beta4)
    say("player-games with a crew value: discovery %d (%d games), holdout %d (%d games)" % (
        len(disc), disc.espn_id.nunique(), len(hold), hold.espn_id.nunique()))
    say("sd of crew FTA value %.3f; players' FTA per game: mean %.2f, 90th pct %.2f" % (
        disc.cv_fta.std(), disc.fta_pg.mean(), disc.fta_pg.quantile(.9)))
    X = design(disc)
    beta, *_ = np.linalg.lstsq(X, disc.resid.values, rcond=None)
    ev = disc.espn_id.values
    uniq, inv = np.unique(ev, return_inverse=True)
    rows = [np.where(inv == i)[0] for i in range(len(uniq))]
    bs = []
    for _ in range(500):
        k = np.concatenate([rows[i] for i in rng.integers(0, len(uniq), len(uniq))])
        bb, *_ = np.linalg.lstsq(X[k], disc.resid.values[k], rcond=None)
        bs.append(bb)
    bs = np.array(bs)
    say("")
    say("resid ~ cv_fta + fta_pg + cv_fta x fta_pg (discovery 2016-2021), game-clustered 95% CI:")
    for name, v, c in zip(["const", "cv_fta", "fta_pg", "cv_fta x fta_pg"], beta, bs.T):
        say("  %-16s %+.4f [%+.4f, %+.4f]" % (name, v, np.quantile(c, .025), np.quantile(c, .975)))
    sd = disc.cv_fta.std()
    eff = lambda bb, f: bb[1] * sd + bb[3] * sd * f
    say("extra points with a +1 sd crew: player at 8 FTA/game %+.3f [%+.3f, %+.3f]; at 2 FTA/game %+.3f" % (
        eff(beta, 8), np.quantile(eff(bs.T, 8), .025), np.quantile(eff(bs.T, 8), .975), eff(beta, 2)))
    lo = np.quantile(bs[:, 3], .025)
    if lo > 0:
        e0 = hold.resid.values
        e1 = hold.resid.values - design(hold) @ beta
        dm = S10.boot_dmse(e0, e1, hold.espn_id.values)
        say("HOLDOUT 2022-2026: MSE drop %+.4f [%+.4f, %+.4f] (positive = the crew term helps)" % dm)
    else:
        say("interaction CI includes 0 (or is negative): holdout not computed")
    OUT.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
