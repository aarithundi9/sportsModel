"""NBA late-game possession simulator S0, as pre-registered in reports/PREREG_LATE_SIM.md.

    python scripts/late_sim.py validation     # fit on train, score validation (selection)
    python scripts/late_sim.py holdout        # one shot, only if validation passed

Possessions from ESPN rich play-by-play: a possession starts at the play that gives a team the
ball and ends at the play that gives it to the other team. Its "change in offense lead" and
"seconds used" are measured between those two plays.
"""
import sys, json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from sportsmodel.backtest import data as D
from fv_upgrade import play_states, Model, ll, boot_diff, fmt, T

WINDOW = 180
LEAD_EDGES = [-10, -4, -1, 0, 1, 4, 7, 10]       # bins: <=-10 | -9..-4 | -3..-1 | 0 | 1..3 | 4..6 | 7..9 | >=10
TIME_EDGES = [24, 60, 120]                        # bins: 0-24 | 24-60 | 60-120 | 120-180
ZERO_BIN, MIN_N, PATHS, SEED = 3, 30, 4000, 0
OUT = D.DATA / "model"


def lead_bin(L):
    L = np.asarray(L)
    b = np.select([L <= -10, L <= -4, L <= -1, L == 0, L <= 3, L <= 6, L <= 9], [0, 1, 2, 3, 4, 5, 6], 7)
    return b


def time_bin(t):
    return np.searchsorted(TIME_EDGES, np.asarray(t), side="left")


def game_possessions(espn_id):
    p = play_states("nba", espn_id)
    if p is None:
        return []
    p = p[p.reg].reset_index(drop=True)
    poss, M, sl, per = p.poss.values, p.M.values, p.secs_left.values, p.period.values.astype(int)
    starts = [i for i in range(len(p)) if poss[i] != 0 and (i == 0 or poss[i] != poss[i - 1])]
    out = []
    for a, b in zip(starts, starts[1:] + [None]):
        if sl[a] > WINDOW or per[a] != 4:
            continue
        if b is None:                                   # last possession: runs to the end of regulation
            Mend, tend = M[-1], 0.0
        else:
            if poss[b] != -poss[a] or 0 in poss[a:b] or per[b] != 4:
                continue
            Mend, tend = M[b], sl[b]
        o = poss[a]
        out.append((o * M[a], sl[a], o * (Mend - M[a]), max(1.0, sl[a] - tend)))
    return out


def possession_table(games):
    G = D.games("nba")
    rows = []
    for g in games:
        if g in G.index:
            rows += game_possessions(G.loc[g].espn_id)
    t = pd.DataFrame(rows, columns=["L", "t", "dL", "dur"])
    t["lb"], t["tb"] = lead_bin(t.L), time_bin(t.t)
    return t


def bin_arrays(tab):
    """For each (lead bin, time bin): arrays of (dL, dur), pooling toward the 0-lead bin if < MIN_N."""
    raw = {k: g[["dL", "dur"]].values for k, g in tab.groupby(["lb", "tb"])}
    out, pooled = {}, []
    for tb in range(4):
        for lb in range(8):
            cur, arr = lb, raw.get((lb, tb), np.empty((0, 2)))
            while len(arr) < MIN_N and cur != ZERO_BIN:
                cur += 1 if cur < ZERO_BIN else -1
                arr = np.vstack([arr, raw.get((cur, tb), np.empty((0, 2)))])
            if cur != lb:
                pooled.append((lb, tb, cur))
            out[(lb, tb)] = arr
    return out, pooled


def simulate(M0, t0, poss0, arrays, rng):
    """Final regulation margin (home perspective) for PATHS paths from one batch of states.
    M0, t0, poss0: shape (n,). Returns array (n, PATHS)."""
    n = len(M0)
    M = np.repeat(np.asarray(M0, float)[:, None], PATHS, 1)
    t = np.repeat(np.asarray(t0, float)[:, None], PATHS, 1)
    ps = np.repeat(np.asarray(poss0, float)[:, None], PATHS, 1)
    unk = ps == 0
    ps[unk] = rng.choice([-1.0, 1.0], size=unk.sum())
    keys = np.array([(lb, tb) for tb in range(4) for lb in range(8)])
    while True:
        act = t > 0
        if not act.any():
            break
        L = (M * ps)[act]
        bid = lead_bin(L) + 8 * time_bin(t[act])
        dL, dur = np.empty(len(L)), np.empty(len(L))
        for b in np.unique(bid):
            arr = arrays[tuple(keys[b])]
            sel = bid == b
            k = rng.integers(0, len(arr), sel.sum())
            dL[sel], dur[sel] = arr[k, 0], arr[k, 1]
        tt = t[act]
        dL = np.where(dur <= tt + 1, dL, 0.0)            # a possession cut off by the buzzer scores nothing
        M[act] += ps[act] * dL
        t[act] = tt - dur
        ps[act] = -ps[act]
    return M


def p_home_s0(x, mdl, arrays, seed=SEED, batch=150):
    """P(home wins). Ties: final margin smoothed with sd 0.5 (as N0's s_eff floor), so a
    regulation tie with no pregame edge is exactly 1/2 and the pregame drift beta*d*tau decides
    how overtime leans."""
    rng = np.random.default_rng(seed)
    drift = mdl.v[0] * mdl.d(x) * (x.secs_left.values / T["nba"])
    out = np.empty(len(x))
    for i in range(0, len(x), batch):
        s = slice(i, i + batch)
        Mf = simulate(x.M.values[s], x.secs_left.values[s], x.poss.values[s], arrays, rng)
        out[s] = norm.cdf((Mf + drift[s, None]) / 0.5).mean(1)
    return out


def report(x, pN, pS, label):
    g, y = x.game.values, x.y.values
    LN, LS, LM = ll(pN, y), ll(pS, y), ll(x.p_mkt.values, y)
    r = boot_diff(LS, LN, g)
    last60 = x.secs_left.values <= 60
    print(f"\n{label}: rows {len(x)}, games {x.game.nunique()}")
    print("  S0 - N0          :", fmt(r), "->", "PASS" if r[2] < 0 else "FAIL")
    print("  info S0 - market :", fmt(boot_diff(LS, LM, g)))
    print("  info N0 - market :", fmt(boot_diff(LN, LM, g)))
    print("  info last 60 s  S0 - N0:", fmt(boot_diff(LS[last60], LN[last60], g[last60])),
          "| S0 - market:", fmt(boot_diff(LS[last60], LM[last60], g[last60])))
    print("  mean log loss: N0 %.4f  S0 %.4f  market %.4f" % (LN.mean(), LS.mean(), LM.mean()))
    return r


def validation():
    F = pd.read_parquet(OUT / "nba_fvu_fit_discovery.parquet")
    S = pd.read_parquet(OUT / "nba_fvu_score_discovery.parquet")
    tr = F[F.split == "train"]
    va = S[(S.split == "validation") & (S.secs_left > 0) & (S.secs_left <= WINDOW)].reset_index(drop=True)
    mdl = Model("nba", "N0", False).fit(tr)
    tab = possession_table(tr.game.unique())
    tab.to_parquet(OUT / "nba_late_poss_train.parquet", index=False)
    arrays, pooled = bin_arrays(tab)
    print(f"train possessions {len(tab)} from {tr.game.nunique()} games; pooled bins (lead, time -> lead): {pooled}")
    print(tab.groupby(["tb", "lb"]).agg(n=("dL", "size"), dL=("dL", "mean"), dur=("dur", "mean")).round(2).unstack(0).to_string())
    pN, pS = mdl.p_home(va), p_home_s0(va, mdl, arrays)
    r = report(va, pN, pS, "H-S0 validation")
    json.dump(dict(result="PASS" if r[2] < 0 else "FAIL", diff=r[0], lo=r[1], hi=r[2], games=r[3],
                   n0_params=[float(v) for v in mdl.v], possessions=len(tab)),
              open(OUT / "nba_late_sim_validation.json", "w"), indent=1)


def holdout():
    v = json.load(open(OUT / "nba_late_sim_validation.json"))
    if v["result"] != "PASS":
        sys.exit("H-S0 failed on validation: no holdout run (pre-registered).")
    flag = OUT / "nba_late_sim_holdout_RUN"
    if flag.exists():
        sys.exit("already run: " + flag.read_text())
    F = pd.read_parquet(OUT / "nba_fvu_fit_discovery.parquet")
    from fv_upgrade import build
    _, S = build("nba", "holdout")
    x = S[(S.secs_left > 0) & (S.secs_left <= WINDOW)].reset_index(drop=True)
    mdl = Model("nba", "N0", False).fit(F)
    arrays, _ = bin_arrays(possession_table(F.game.unique()))
    r = report(x, mdl.p_home(x), p_home_s0(x, mdl, arrays), "H-S0 holdout")
    flag.write_text(f"{pd.Timestamp.now('UTC')} {'PASS' if r[2] < 0 else 'FAIL'} {fmt(r)}")


if __name__ == "__main__":
    {"validation": validation, "holdout": holdout}[sys.argv[1]]()
