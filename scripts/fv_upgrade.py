"""Fair-value model upgrade, as pre-registered in reports/PREREG_FV_UPGRADE.md.

Stage "validation" fits on train and scores on validation (discovery seasons only).
Stage "holdout" refits on train+validation and scores the selected variants on the holdout
files (data/model/{lg}_minutes_holdout.parquet); run it only after the selection is recorded.

Fitting rows: game-clock grid states (NBA every 30 s, NFL every 60 s) of games that have a
Kalshi minute series. Scoring rows: the Kalshi minute grid (state at mid-minute), regulation
only, secs_left > 0. Metric: log loss of P(home wins), probabilities clipped to [0.01, 0.99].
"""
import sys, json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import norm
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from sportsmodel.backtest import data as D
from build_features_nba import possession, home_team_id

T = {"nba": 2880.0, "nfl": 3600.0}
PS = {"nba": 720, "nfl": 900}
STEP = {"nba": 30, "nfl": 60}
SERIES = {"nba": "KXNBAGAME", "nfl": "KXNFLGAME"}
TRAIN_END = {"nba": "2026-03-01", "nfl": "2025-12-01"}
NB = 10_000
NOT_SCRIM = ("Timeout", "End", "Two-minute", "Kickoff")


def split_of(lg, tip, sample):
    if sample == "holdout":
        return "holdout"
    d = tip.tz_convert("US/Eastern").tz_localize(None)
    return "train" if d < pd.Timestamp(TRAIN_END[lg]) else "validation"


def p_tip(lg, game, home, tip, fallback):
    e = pd.read_parquet(D.DATA / "enriched" / SERIES[lg] / f"{game}.parquet",
                        columns=["team_espn", "ts", "yes_price", "phase"])
    w = e[(e.phase == "pre") & (e.ts >= tip - pd.Timedelta(minutes=15)) & (e.ts < tip)]
    if len(w) < 10:
        return fallback
    return float(np.median(np.where(w.team_espn == home, w.yes_price, 1 - w.yes_price)))


def play_states(lg, espn_id):
    """Per-play table sorted by wallclock with secs_left, M and the possession state after the
    play. NBA: poss. NFL: poss, z, late_down, scrim (whether a scrimmage state is known)."""
    f = D.DATA / "espn" / f"{lg}_plays_rich" / f"{espn_id}.parquet"
    if not f.exists():
        return None
    p = pd.read_parquet(f).dropna(subset=["wallclock", "period"])
    if len(p) < 50:
        return None
    p = p.sort_values("wallclock", kind="stable").reset_index(drop=True)
    p["home"] = pd.to_numeric(p.home, errors="coerce").ffill().fillna(0)
    p["away"] = pd.to_numeric(p.away, errors="coerce").ffill().fillna(0)
    p["clock"] = pd.to_numeric(p.clock, errors="coerce").ffill()
    per = p.period.astype(int)
    p["secs_left"] = np.where(per <= 4, (4 - per) * PS[lg] + p.clock, 0.0)
    p["reg"] = per <= 4
    p["M"] = p.home - p.away
    if lg == "nba":
        p["type_"] = p.type.fillna("").str.replace("\n", " ")
        p["team_id"] = p.team_id.where(p.team_id.notna(), None)
        hid = home_team_id(p)
        if hid is None:
            return None
        ps = possession(p, hid)
        p["poss"] = [1 if x == hid else (0 if x is None else -1) for x in ps]
    else:
        tm = pd.read_parquet(D.DATA / "espn" / "nfl_teams.parquet")
        tm = tm[tm.espn_id == str(espn_id)]
        if tm.home.sum() != 1:
            return None
        hid = tm[tm.home].team_id.iloc[0]
        typ = p.type.fillna("")
        ok = (p.down.between(1, 4) & p.yardline.between(1, 99) & p.pos_team_id.notna()
              & ~typ.str.contains("|".join(NOT_SCRIM)))
        # state after play i = start state of the next scrimmage play j > i
        n = len(p); nxt = np.full(n, -1); cur = -1
        okv = ok.values
        for i in range(n - 1, -1, -1):
            nxt[i] = cur
            if okv[i]:
                cur = i
        j = nxt
        has = j >= 0
        jj = np.where(has, j, 0)
        p["scrim"] = has.astype(int)
        p["poss"] = np.where(has, np.where(p.pos_team_id.values[jj] == hid, 1, -1), 0)
        p["z"] = np.where(has, 1 - p.yardline.values[jj] / 100.0, 0.0)
        p["late_down"] = np.where(has, (p.down.values[jj] >= 3).astype(int), 0)
    return p


def cols(lg):
    return ["poss"] if lg == "nba" else ["poss", "z", "late_down", "scrim"]


def build(lg, sample):
    mins = pd.read_parquet(D.DATA / "model" / f"{lg}_minutes_{sample}.parquet")
    st = pd.read_parquet(D.DATA / "model" / f"{lg}_states.parquet").drop_duplicates("game").set_index("game")
    G = D.games(lg)
    grid = np.arange(int(T[lg]) - STEP[lg], 0, -STEP[lg])
    fit_rows, score_rows = [], []
    for game, m in mins.groupby("game", sort=False):
        if game not in st.index or game not in G.index:
            continue
        s = st.loc[game]
        if not np.isfinite(s.p_pre):
            continue
        p = play_states(lg, G.loc[game].espn_id)
        if p is None:
            continue
        reg = p[p.reg]
        if reg.empty or reg.period.max() < 4:
            continue
        M_reg = float(reg.M.iloc[-1])
        y = int(m.y.iloc[0])
        ptip = p_tip(lg, game, s.home, s.tip, s.p_pre)
        sp = split_of(lg, s.tip, sample)
        base = dict(game=game, split=sp, p_pre=s.p_pre, p_tip=ptip, M_reg=M_reg, y=y)
        # game-clock grid
        sl = np.minimum.accumulate(reg.secs_left.values)
        idx = np.searchsorted(-sl, -grid, side="right") - 1
        ok = idx >= 0
        r = reg.iloc[idx[ok]]
        fr = pd.DataFrame({"secs_left": grid[ok], "M": r.M.values, **{c: r[c].values for c in cols(lg)}})
        fit_rows.append(fr.assign(**base))
        # minute grid: state at mid-minute by wallclock
        t = (m.minute + pd.Timedelta(seconds=30)).values.astype("datetime64[ns]")
        pw = p.wallclock.values.astype("datetime64[ns]")
        k = np.searchsorted(pw, t, side="right") - 1
        okm = k >= 0
        q = p.iloc[k[okm]]
        sr = pd.DataFrame({"minute": m.minute.values[okm], "p_mkt": m.p.values[okm],
                           "secs_left": q.secs_left.values, "reg": q.reg.values, "M": q.M.values,
                           **{c: q[c].values for c in cols(lg)}})
        sr = sr[sr.reg & (sr.secs_left > 0)].drop(columns="reg")
        score_rows.append(sr.assign(**base))
    return pd.concat(fit_rows, ignore_index=True), pd.concat(score_rows, ignore_index=True)


class Model:
    """mu = beta*d*tau - kappa*M*tau + extra ; s = exp(ls)*tau^gamma ; s_eff = sqrt(s^2+0.25)"""

    def __init__(self, lg, name, anchor):
        self.lg, self.name, self.anchor = lg, name, anchor
        self.n_extra = {"N0": 1, "F0": 0, "F1": 4}[name]

    def d(self, x):
        p = x.p_tip.values if self.anchor else x.p_pre.values
        return self.sigma0 * norm.ppf(np.clip(p, 0.01, 0.99))

    def loc_scale(self, x, v):
        tau = np.clip(x.secs_left.values / T[self.lg], 1e-4, 1)
        M = x.M.values
        mu = v[0] * self.d(x) * tau - v[1] * M * tau
        if self.name == "N0":
            mu = mu + v[4] * x.poss.values * np.minimum(1, x.secs_left.values / 24)
        if self.name == "F1":
            g = v[4] + v[5] * x.z.values + v[6] * x.z.values ** 2 + v[7] * x.late_down.values
            mu = mu + x.scrim.values * x.poss.values * g * np.minimum(1, x.secs_left.values / 120)
        s = np.exp(v[2]) * tau ** v[3]
        return M + mu, np.sqrt(s ** 2 + 0.25)

    def fit(self, x):
        tip = x.drop_duplicates("game")
        z = norm.ppf(np.clip((tip.p_tip if self.anchor else tip.p_pre).values, 0.01, 0.99))
        yv = tip.M_reg.values
        r = minimize(lambda a: -norm.logpdf(yv, np.exp(a[0]) * z, np.exp(a[0])).sum(), [np.log(12)])
        self.sigma0 = float(np.exp(r.x[0]))
        R = x.M_reg.values

        def nll(v):
            loc, s = self.loc_scale(x, v)
            return -norm.logpdf(x.M_reg.values, loc, s).sum()
        v0 = np.array([1.0, 0.4, np.log(13.0), 0.45] + [0.0] * self.n_extra)
        r = minimize(nll, v0, method="Nelder-Mead", options={"maxiter": 20000, "xatol": 1e-5, "fatol": 1e-4})
        r = minimize(nll, r.x, method="BFGS")
        self.v = r.x
        return self

    def p_home(self, x):
        loc, s = self.loc_scale(x, self.v)
        return norm.cdf(loc / s)


def ll(p, y):
    p = np.clip(p, 0.01, 0.99)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def boot_diff(a, b, g, alpha=0.05, seed=0):
    d = pd.DataFrame({"d": a - b, "g": g}).groupby("g").d.agg(["sum", "size"])
    s, n_, n = d["sum"].values, d["size"].values, len(d)
    rng = np.random.default_rng(seed)
    st = np.empty(NB)
    for i in range(0, NB, 500):
        idx = rng.integers(0, n, size=(500, n))
        st[i:i + 500] = s[idx].sum(1) / n_[idx].sum(1)
    return s.sum() / n_.sum(), np.quantile(st, alpha / 2), np.quantile(st, 1 - alpha / 2), n


def fmt(r):
    return "%+.4f [%+.4f, %+.4f] (games %d)" % r


def validation(lg):
    F, S = build(lg, "discovery")
    F.to_parquet(D.DATA / "model" / f"{lg}_fvu_fit_discovery.parquet", index=False)
    S.to_parquet(D.DATA / "model" / f"{lg}_fvu_score_discovery.parquet", index=False)
    tr, va = F[F.split == "train"], S[S.split == "validation"]
    print(f"\n===== {lg.upper()} validation: train games {tr.game.nunique()}, "
          f"validation games {va.game.nunique()}, scoring minutes {len(va)}")
    print("p_tip differs from p_pre: mean |diff| %.4f" % (va.drop_duplicates('game').eval('abs(p_tip-p_pre)').mean()))
    base = "N0" if lg == "nba" else "F0"
    res, L = {}, {}
    names = [(base, False)] + ([("F1", False)] if lg == "nfl" else [])
    for nm, anc in names:
        mdl = Model(lg, nm, anc).fit(tr)
        L[(nm, anc)] = ll(mdl.p_home(va), va.y.values)
        res[(nm, anc)] = dict(sigma0=mdl.sigma0, v=[round(float(t), 4) for t in mdl.v])
        print(nm, "anchor" if anc else "", "params", res[(nm, anc)])
    sel = base
    if lg == "nfl":
        r = boot_diff(L[("F1", False)], L[("F0", False)], va.game.values)
        print("Step 1  F1 - F0:", fmt(r), "->", "ADOPT F1" if r[2] < 0 else "keep F0")
        if r[2] < 0:
            sel = "F1"
    mdl = Model(lg, sel, True).fit(tr)
    L[(sel, True)] = ll(mdl.p_home(va), va.y.values)
    res[(sel, True)] = dict(sigma0=mdl.sigma0, v=[round(float(t), 4) for t in mdl.v])
    r = boot_diff(L[(sel, True)], L[(sel, False)], va.game.values)
    print(f"Step 2  {sel}+A - {sel}:", fmt(r), "->", "ADOPT A" if r[2] < 0 else "no anchor change")
    anc = bool(r[2] < 0)
    lm = ll(va.p_mkt.values, va.y.values)
    late = (va.secs_left.values / T[lg]) <= 0.05
    for key in L:
        print("  info %s%s - market: all %s | last 5%% %s" % (
            key[0], "+A" if key[1] else "", fmt(boot_diff(L[key], lm, va.game.values)),
            fmt(boot_diff(L[key][late], lm[late], va.game.values[late]))))
    out = dict(league=lg, selected=sel, anchor=anc, params=res and {f"{k[0]}{'+A' if k[1] else ''}": v for k, v in res.items()})
    json.dump(out, open(D.DATA / "model" / f"{lg}_fvu_selected.json", "w"), indent=1)
    print("selected:", sel + ("+A" if anc else ""))


def holdout_nfl():
    """One-shot H-F1 (PREREG_FV_UPGRADE.md, addition 2026-12-27)."""
    flag = D.DATA / "model" / "nfl_fvu_holdout_RUN"
    if flag.exists():
        sys.exit("H-F1 already run once: " + flag.read_text())
    F = pd.read_parquet(D.DATA / "model" / "nfl_fvu_fit_discovery.parquet")
    _, S = build("nfl", "holdout")
    S.to_parquet(D.DATA / "model" / "nfl_fvu_score_holdout.parquet", index=False)
    print(f"NFL holdout: fit games {F.game.nunique()}, scored games {S.game.nunique()}, minutes {len(S)}")
    L = {}
    for nm in ("F0", "F1"):
        mdl = Model("nfl", nm, False).fit(F)
        L[nm] = ll(mdl.p_home(S), S.y.values)
        print(nm, "params", [round(float(t), 4) for t in mdl.v])
    g = S.game.values
    r = boot_diff(L["F1"], L["F0"], g)
    res = "PASS" if r[2] < 0 else "FAIL"
    print("H-F1  F1 - F0:", fmt(r), "->", res)
    late = (S.secs_left.values / T["nfl"]) <= 0.05
    print("  last 5%%  F1 - F0: %s" % fmt(boot_diff(L["F1"][late], L["F0"][late], g[late])))
    lm = ll(S.p_mkt.values, S.y.values)
    for nm in ("F0", "F1"):
        print("  info %s - market: all %s | last 5%% %s" % (nm, fmt(boot_diff(L[nm], lm, g)),
              fmt(boot_diff(L[nm][late], lm[late], g[late]))))
    flag.write_text(f"{pd.Timestamp.now('UTC')} {res} {fmt(r)}")


if __name__ == "__main__":
    stage = sys.argv[1]
    if stage == "holdout":
        holdout_nfl()
    for lg in (sys.argv[2:] or ["nba", "nfl"]) if stage == "validation" else []:
        validation(lg)
