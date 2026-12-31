"""Study 10 (reports/PREREG_SELECTION.md): what drives an NBA player's points, and does the
Polymarket US prop market already price it?

Part A: nested OLS models of points (given the player plays), fit on discovery seasons
2016-2021, scored once on holdout seasons 2022-2026. Game-clustered bootstrap CI for the
drop in MSE at each step.
Part B: negative-binomial P(points >= N) from the model vs the pregame mid of recorded
"Player N+ points" markets (Brier scores; exploration only).

Inputs: data/espn/nba_box/*.parquet (scripts/collect_espn_boxscores.py), the game tables in
data/espn/, data/live (recorded Polymarket quotes and outcomes).
Output: reports/study10_nba_player_points.txt
"""
import sys, json, re, glob, unicodedata
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.stats import nbinom

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
OUT = ROOT / "reports/study10_nba_player_points.txt"
K = 5          # shrinkage weight, games
NB = 2000
rng = np.random.default_rng(10)
lines = []


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    lines.append(s)


# ---------------------------------------------------------------- data
def games():
    h = pd.read_parquet(ROOT / "data/espn/nba_hist_games.parquet")
    h = h[h.season_type.isin([2, 3])]
    k = pd.read_parquet(ROOT / "data/espn/nba_games.parquet")
    k = k[k.completed.astype(bool)].copy()
    d = pd.to_datetime(k.date, utc=True)
    k["season"] = np.where(d.dt.month >= 8, d.dt.year + 1, d.dt.year)
    k = k[~((d >= "2025-10-01") & (d < "2025-10-21")) & (d < "2026-10-01")]   # 2025-26 preseason; 2026-27 from scoreboard file
    r = pd.read_parquet(ROOT / "data/espn/nba_recent_games.parquet")
    r = r[r.season_type.isin([2, 3])]
    cols = ["espn_id", "date", "season", "home", "away", "home_score", "away_score"]
    g = pd.concat([h[cols], k[cols], r[cols]], ignore_index=True)
    g["espn_id"] = g.espn_id.astype(str)
    g = g.drop_duplicates("espn_id")
    for c in ["season", "home_score", "away_score"]:
        g[c] = pd.to_numeric(g[c], errors="coerce")
    g = g.dropna(subset=["home_score", "away_score"])
    g["season"] = g.season.astype(int)
    g["ts"] = pd.to_datetime(g.date, utc=True)
    g["day"] = (g.ts - pd.Timedelta(hours=5)).dt.normalize().dt.tz_localize(None)   # ET date
    teams = g.home.value_counts().head(30).index
    g = g[g.home.isin(teams) & g.away.isin(teams)]
    # pregame lines (spread < 0 = home favored)
    o1 = pd.read_parquet(ROOT / "data/espn/nba_hist_odds.parquet")[["espn_id", "spread", "over_under"]]
    o1 = o1.rename(columns={"over_under": "total"})
    o2 = pd.read_parquet(ROOT / "data/espn/nba_odds.parquet")[["espn_id", "spread", "total"]]
    o = pd.concat([o1, o2]).dropna()
    o["espn_id"] = o.espn_id.astype(str)
    g = g.merge(o.drop_duplicates("espn_id"), on="espn_id", how="left")
    return g


def team_games(g):
    a = g.assign(team=g.home, opp=g.away, pf=g.home_score, pa=g.away_score, home=1)
    b = g.assign(team=g.away, opp=g.home, pf=g.away_score, pa=g.home_score, home=0)
    t = pd.concat([a, b], ignore_index=True)[["espn_id", "ts", "day", "season", "team", "opp", "pf", "pa", "home",
                                              "spread", "total"]]
    t = t.sort_values("ts")
    t["team_spread"] = np.where(t.home == 1, t.spread, -t.spread)
    t["b2b"] = (t.groupby("team").day.diff() == pd.Timedelta(days=1)).astype(int)
    # opponent defense: points allowed per game to date minus league average to date, shrunk
    t["n_t"] = t.groupby(["team", "season"]).cumcount()
    t["pa_cum"] = t.groupby(["team", "season"]).pa.cumsum() - t.pa
    s = t.groupby("season")
    t["lg_cum"] = (s.pa.cumsum() - t.pa) / s.cumcount().replace(0, np.nan)
    prev = t.groupby(["team", "season"]).pa.mean().reset_index()
    prev["rel_prev"] = prev.pa - prev.season.map(t.groupby("season").pa.mean())
    prev = prev[["team", "season", "rel_prev"]]
    prev["season"] += 1
    t = t.merge(prev, on=["team", "season"], how="left")
    t["rel_prev"] = t.rel_prev.fillna(0)
    rel_cur = (t.pa_cum / t.n_t.replace(0, np.nan) - t.lg_cum).fillna(0)
    t["def_allowed"] = (t.n_t * rel_cur + K * t.rel_prev) / (t.n_t + K)
    return t


def panel():
    g = games()
    t = team_games(g)
    fs = sorted(glob.glob(str(ROOT / "data/espn/nba_box/*.parquet")))
    b = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
    b["espn_id"] = b.espn_id.astype(str)
    b["min"] = pd.to_numeric(b["min"], errors="coerce")
    b = b[~b.dnp & (b["min"] > 0) & b.pts.notna()]
    b = b.merge(t[["espn_id", "team", "opp", "ts", "day", "season", "home", "b2b", "team_spread", "total"]],
                on=["espn_id", "team"], how="inner")
    od = t[["espn_id", "team", "def_allowed"]].rename(columns={"team": "opp", "def_allowed": "opp_def"})
    b = b.merge(od, on=["espn_id", "opp"], how="left")
    for c in ["fga", "fta", "tov"]:
        b[c] = b[c].fillna(0)
    b["poss"] = b.fga + 0.44 * b.fta + b.tov
    b["shots"] = b.fga + 0.44 * b.fta
    b = b.sort_values(["athlete_id", "ts"]).reset_index(drop=True)
    gp = b.groupby(["athlete_id", "season"])
    b["n"] = gp.cumcount()
    for c in ["pts", "min", "poss", "shots"]:
        b["c_" + c] = gp[c].cumsum() - b[c]
    # previous-season per-game values and rates
    ps = gp[["pts", "min", "poss", "shots"]].sum()
    ps["g"] = gp.size()
    prev = pd.DataFrame({"p_pts": ps.pts / ps.g, "p_min": ps["min"] / ps.g, "p_ppm": ps.pts / ps["min"],
                         "p_usg": ps.poss / ps["min"], "p_ts": ps.pts / ps.shots.replace(0, np.nan)}).reset_index()
    prev["season"] += 1
    b = b.merge(prev, on=["athlete_id", "season"], how="left")
    lg = b.groupby("season")[["pts", "min", "poss", "shots"]].sum()
    lgn = b.groupby("season").size()
    lgv = pd.DataFrame({"p_pts": lg.pts / lgn, "p_min": lg["min"] / lgn, "p_ppm": lg.pts / lg["min"],
                        "p_usg": lg.poss / lg["min"], "p_ts": lg.pts / lg.shots})
    for c in lgv:
        b[c] = b[c].fillna(b.season.map(lgv[c]))
    n = b.n
    sh = lambda cur, pr: (n * cur.fillna(0) + K * pr) / (n + K)
    b["pts_s"] = sh(b.c_pts / n.replace(0, np.nan), b.p_pts)
    b["min_s"] = sh(b.c_min / n.replace(0, np.nan), b.p_min)
    b["ppm_s"] = sh(b.c_pts / b.c_min.replace(0, np.nan), b.p_ppm)
    b["usg_s"] = sh(b.c_poss / b.c_min.replace(0, np.nan), b.p_usg)
    b["ts_s"] = sh(b.c_pts / b.c_shots.replace(0, np.nan), b.p_ts)
    gp = b.groupby(["athlete_id", "season"])
    b["min_l5"] = gp["min"].transform(lambda x: x.shift().rolling(5, min_periods=1).mean())
    b["pts_l5"] = gp["pts"].transform(lambda x: x.shift().rolling(5, min_periods=1).mean())
    b["starter_last"] = gp["starter"].shift().astype(float)
    b["exp_pts"] = b.min_l5 * b.ppm_s
    b["abs_spread"] = b.team_spread.abs()
    b["fav"] = (b.team_spread < 0).astype(float)
    b["opp_def"] = b.opp_def.fillna(0)
    return b[b.n >= 3].copy()


# ---------------------------------------------------------------- part A
STEPS = [("M0", ["pts_s"]),
         ("M1", ["min_s", "min_l5"]),
         ("M2", ["ppm_s", "usg_s", "ts_s", "exp_pts"]),
         ("M3", ["pts_l5"]),
         ("M4", ["home", "b2b", "opp_def", "starter_last"]),
         ("M5", ["total", "abs_spread", "fav"])]


def feats(i):
    return [c for _, cs in STEPS[:i + 1] for c in cs]


def fit(d, cols):
    X = np.column_stack([np.ones(len(d))] + [d[c].values for c in cols])
    beta, *_ = np.linalg.lstsq(X, d.pts.values, rcond=None)
    return beta


def pred(d, cols, beta):
    X = np.column_stack([np.ones(len(d))] + [d[c].values for c in cols])
    return X @ beta


def boot_dmse(e_old, e_new, gid):
    d = pd.DataFrame({"a": e_old ** 2 - e_new ** 2, "g": gid}).groupby("g").a.agg(["sum", "size"])
    s, c, m = d["sum"].values, d["size"].values, len(d)
    st = np.empty(NB)
    for i in range(0, NB, 250):
        idx = rng.integers(0, m, size=(250, m))
        st[i:i + 250] = s[idx].sum(1) / c[idx].sum(1)
    return s.sum() / c.sum(), np.quantile(st, .025), np.quantile(st, .975)


def part_a(b):
    disc = b[b.season.between(2016, 2021)].dropna(subset=feats(4))
    hold = b[b.season.between(2022, 2026)].dropna(subset=feats(4))
    say("Part A. rows: discovery %d (%d games), holdout %d (%d games)" % (
        len(disc), disc.espn_id.nunique(), len(hold), hold.espn_id.nunique()))
    say("holdout points: mean %.2f, sd %.2f" % (hold.pts.mean(), hold.pts.std()))
    say("")
    say("%-4s %-40s %7s %6s %28s" % ("step", "adds", "R2", "MAE", "MSE drop vs previous [95% CI]"))
    betas, prev_err = {}, None
    var = hold.pts.var(ddof=0)
    for i, (name, cs) in enumerate(STEPS[:5]):
        beta = fit(disc, feats(i))
        betas[name] = beta
        err = hold.pts.values - pred(hold, feats(i), beta)
        r2 = 1 - (err ** 2).mean() / var
        ci = "" if prev_err is None else "%+.3f [%+.3f, %+.3f]" % boot_dmse(prev_err, err, hold.espn_id.values)
        say("%-4s %-40s %7.4f %6.3f %28s" % (name, "+".join(cs), r2, np.abs(err).mean(), ci))
        prev_err = err
    # M5 vs M4 on rows with lines
    d5, h5 = disc.dropna(subset=feats(5)), hold.dropna(subset=feats(5))
    b4, b5 = fit(d5, feats(4)), fit(d5, feats(5))
    betas["M4L"], betas["M5"] = b4, b5
    e4, e5 = h5.pts.values - pred(h5, feats(4), b4), h5.pts.values - pred(h5, feats(5), b5)
    v5 = h5.pts.var(ddof=0)
    say("on rows with a pregame line (holdout %d rows, %d games):" % (len(h5), h5.espn_id.nunique()))
    say("%-4s %-40s %7.4f %6.3f" % ("M4", "(refit on these rows)", 1 - (e4 ** 2).mean() / v5, np.abs(e4).mean()))
    say("%-4s %-40s %7.4f %6.3f %28s" % ("M5", "+".join(STEPS[5][1]), 1 - (e5 ** 2).mean() / v5, np.abs(e5).mean(),
                                         "%+.3f [%+.3f, %+.3f]" % boot_dmse(e4, e5, h5.espn_id.values)))
    say("")
    say("Single features alone (fit on discovery, holdout R2):")
    for c in feats(5):
        hh, dd = hold.dropna(subset=[c]), disc.dropna(subset=[c])
        e = hh.pts.values - pred(hh, [c], fit(dd, [c]))
        say("  %-13s %.4f   corr with points %+.3f" % (c, 1 - (e ** 2).mean() / hh.pts.var(ddof=0),
                                                       np.corrcoef(hh[c], hh.pts)[0, 1]))
    say("")
    say("M5 coefficients (discovery fit; points per unit):")
    for c, v in zip(["const"] + feats(5), b5):
        say("  %-13s %+.4f" % (c, v))
    # standardized: change in points for a 1-sd change of the feature
    say("M5 effect of a 1-sd change (holdout sd):")
    for c, v in zip(feats(5), b5[1:]):
        say("  %-13s %+.3f pts (sd %.3f)" % (c, v * h5[c].std(), h5[c].std()))
    return betas, disc


# ---------------------------------------------------------------- part B
def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z ]", "", s)
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", s)
    return " ".join(s.split())


def predict_mu(d, betas):
    has = d[feats(5)].notna().all(axis=1)
    mu = pd.Series(np.nan, index=d.index)
    ok4 = d[feats(4)].notna().all(axis=1)
    mu[ok4] = pred(d[ok4], feats(4), betas["M4"])
    mu[has] = pred(d[has], feats(5), betas["M5"])
    return mu.clip(lower=0.5)


def fit_alpha(disc, betas):
    mu = predict_mu(disc, betas).values
    y = disc.pts.values

    def nll(la):
        a = np.exp(la)
        r = 1 / a
        return -nbinom.logpmf(y, r, r / (r + mu)).sum()

    res = minimize_scalar(nll, bounds=(-6, 2), method="bounded")
    return float(np.exp(res.x))


def part_b(b, betas, disc):
    from paper_report import load
    alpha = fit_alpha(disc, betas)
    say("")
    say("Part B. negative-binomial dispersion alpha = %.4f (var = mu + alpha*mu^2), fit on discovery" % alpha)
    root = ROOT / "data/live"
    q = load(root, "pm_quotes")
    q = q[q.event.str.startswith("nba-") & (q.type == "basketball_player_points")].copy()
    ev = load(root, "pm_events").sort_values("ts")
    start = pd.to_datetime(ev.groupby("event").start.first(), utc=True)
    y = {m: v for e in json.loads((root / "outcomes_cache.json").read_text()).values() for m, v in e.items()}
    q["y"] = q.market.map(y)
    q["start"] = q.event.map(start)
    q = q[q.y.isin([0.0, 1.0]) & q.bid.notna() & q.ask.notna() & (q.ask > q.bid) & (q.ts < q.start)]
    pre = q.sort_values("ts").groupby("market").tail(1)
    pre = pre[(pre.ask - pre.bid) <= 0.10].copy()
    pre["mid"] = (pre.bid + pre.ask) / 2
    pre["N"] = pre.line.astype(float).round().astype(int)
    pre["player"] = pre.title.str.extract(r"^(.*?)\s+\d+\+\s*points", flags=re.I)[0].map(norm)
    pre["day"] = pd.to_datetime(pre.event.str[-10:])
    say("settled points markets with a pregame two-sided quote (spread <= 10c): %d in %d games" % (
        len(pre), pre.event.nunique()))
    cur = b[b.season == 2027].copy()
    cur["player"] = cur.name.map(norm)
    cur["mu"] = predict_mu(cur, betas)
    m = pre.merge(cur[["day", "player", "mu", "pts", "n"]], on=["day", "player"], how="left")
    say("matched to a box score with >= 3 earlier games: %d; unmatched or too few games: %d" % (
        m.mu.notna().sum(), m.mu.isna().sum()))
    m = m.dropna(subset=["mu"])
    r = 1 / alpha
    m["p_model"] = nbinom.sf(m.N - 1, r, r / (r + m.mu))
    m["p_blend"] = (m.p_model + m.mid) / 2
    chk = ((m.pts >= m.N).astype(float) == m.y).mean()
    say("sanity: box-score points agree with settlement on %.1f%% of markets" % (100 * chk))
    say("markets %d, games %d, players %d" % (len(m), m.event.nunique(), m.player.nunique()))
    for c in ["mid", "p_model", "p_blend"]:
        say("  Brier %-8s %.4f" % (c, ((m[c] - m.y) ** 2).mean()))
    for c in ["p_model", "p_blend"]:
        dm, lo, hi = boot_dmse((m.mid - m.y).values, (m[c] - m.y).values, m.event.values)
        say("  Brier(market) - Brier(%s) = %+.4f [%+.4f, %+.4f]  (positive = %s better)" % (c, dm, lo, hi, c))
    say("  correlation(mid, p_model) = %.3f; mean mid %.3f, mean p_model %.3f, mean outcome %.3f" % (
        np.corrcoef(m.mid.astype(float), m.p_model.astype(float))[0, 1], m.mid.mean(), m.p_model.mean(), m.y.mean()))
    # where they disagree most
    m["gap"] = m.p_model - m.mid
    for lo_, hi_ in [(-1, -0.10), (-0.10, -0.03), (-0.03, 0.03), (0.03, 0.10), (0.10, 1)]:
        s = m[(m.gap > lo_) & (m.gap <= hi_)]
        if len(s):
            say("  model - mid in (%+.2f, %+.2f]: n %4d  mean mid %.3f  mean model %.3f  won %.3f" % (
                lo_, hi_, len(s), s.mid.mean(), s.p_model.mean(), s.y.mean()))
    m.to_csv(ROOT / "reports/study10_partB_markets.csv", index=False)


def main():
    b = panel()
    say("Study 10: NBA player points. player-games in panel (>= 3 earlier games): %d" % len(b))
    say("by season: " + ", ".join("%d:%d" % kv for kv in b.groupby("season").size().items()))
    say("")
    betas, disc = part_a(b)
    part_b(b, betas, disc)
    OUT.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
