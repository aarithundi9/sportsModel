"""Study 12 (reports/PREREG_SELECTION.md): NBA referee crews vs fouls, free throws and the
total.

Part A: per-official means and even/odd-season stability; crew value (earlier seasons only,
shrunk by 50 games) vs free-throw attempts and (points - closing total), fit 2015-2020,
scored 2021-2026.
Part B: crew lean >= +1.5 -> over, <= -1.5 -> under, at -110.
Output: reports/study12_nba_refs.txt
"""
import sys, json, glob
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from study10_nba_player_points import games

H = ROOT / "data/espn"
OUT = ROOT / "reports/study12_nba_refs.txt"
rng = np.random.default_rng(12)
K = 50
lines = []


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    lines.append(s)


def load():
    g = games()
    g = g[g.season.between(2015, 2026)].copy()
    refs = {}
    for f in glob.glob(str(H / "nba_gameinfo/*.json")):
        gi = (json.load(open(f)).get("gameInfo") or {})
        names = [o.get("displayName") for o in gi.get("officials") or [] if o.get("displayName")]
        if len(names) >= 3:
            refs[Path(f).stem] = names[:3]
    g = g[g.espn_id.isin(refs)]
    box = []
    for gid in g.espn_id:
        f = H / "nba_box" / f"{gid}.parquet"
        if f.exists():
            b = pd.read_parquet(f, columns=["pf", "fta"])
            box.append((gid, b.pf.sum(), b.fta.sum()))
    bx = pd.DataFrame(box, columns=["espn_id", "fouls", "fta"])
    g = g.merge(bx, on="espn_id")
    g["pts"] = g.home_score + g.away_score
    g["diff"] = g.pts - g.total
    g["refs"] = g.espn_id.map(refs)
    return g.sort_values("ts").reset_index(drop=True)


def long(g):
    return g[["espn_id", "season", "fouls", "fta", "pts", "diff", "refs"]].explode("refs").rename(columns={"refs": "ref"})


def crew_value(g, L, col):
    """Average over the 3 officials of sum(col)/(n+K) from earlier seasons only
    (col centered on the earlier seasons' league mean)."""
    out = pd.Series(np.nan, index=g.index)
    for s in sorted(g.season.unique()):
        past = L[(L.season < s)].dropna(subset=[col])
        if past.empty:
            continue
        mu = past.drop_duplicates("espn_id")[col].mean()
        agg = past.assign(c=past[col] - mu).groupby("ref").c.agg(["sum", "size"])
        v = agg["sum"] / (agg["size"] + K)
        m = g.season == s
        out[m] = g.loc[m, "refs"].map(lambda rs: np.mean([v.get(r, 0.0) for r in rs]))
    return out


def main():
    g = load()
    L = long(g)
    say("games with 3 officials and a box score: %d (%d-%d); officials: %d" % (
        len(g), g.season.min(), g.season.max(), L.ref.nunique()))
    say("per game: fouls %.1f, FTA %.1f, points %.1f; points - closing total %+.2f (games with a line: %d)" % (
        g.fouls.mean(), g.fta.mean(), g.pts.mean(), g["diff"].mean(), g["diff"].notna().sum()))
    say("")
    say("Stability: each official's average in even vs odd seasons (>= 100 games total)")
    for c, lab in [("fouls", "fouls per game"), ("fta", "free-throw attempts"), ("pts", "total points"),
                   ("diff", "points - closing total")]:
        x = L.dropna(subset=[c])
        ev = x[x.season % 2 == 0].groupby("ref")[c].agg(["mean", "size"])
        od = x[x.season % 2 == 1].groupby("ref")[c].agg(["mean", "size"])
        j = ev.join(od, lsuffix="_e", rsuffix="_o").dropna()
        j = j[(j.size_e + j.size_o) >= 100]
        r = np.corrcoef(j.mean_e, j.mean_o)[0, 1]
        bs = []
        for _ in range(2000):
            k = j.iloc[rng.integers(0, len(j), len(j))]
            bs.append(np.corrcoef(k.mean_e, k.mean_o)[0, 1])
        say("  %-24s r = %+.2f [%+.2f, %+.2f]  (%d officials)" % (lab, r, np.quantile(bs, .025), np.quantile(bs, .975), len(j)))
    rf = L.groupby("ref").agg(games=("fta", "size"), fouls=("fouls", "mean"), fta=("fta", "mean"),
                              pts=("pts", "mean"), diff=("diff", "mean"))
    rf = rf[rf.games >= 300].sort_values("fta")
    say("")
    say("Officials with >= 300 games: 5 lowest and 5 highest free-throw games")
    say(pd.concat([rf.head(5), rf.tail(5)]).round(2).to_string())
    # crew value -> outcomes
    say("")
    say("Crew value (earlier seasons only, shrunk by %d games) vs tonight's game, holdout 2021-2026:" % K)
    for c in ["fta", "fouls", "diff"]:
        g["cv_" + c] = crew_value(g, L, c)
        d = g.dropna(subset=["cv_" + c, c])
        disc, hold = d[d.season.between(2016, 2020)], d[d.season.between(2021, 2026)]
        X = np.column_stack([np.ones(len(disc)), disc["cv_" + c]])
        beta, *_ = np.linalg.lstsq(X, disc[c].values, rcond=None)
        e = hold[c].values - (beta[0] + beta[1] * hold["cv_" + c].values)
        e0 = hold[c].values - disc[c].mean()
        say("  %-6s slope %+.2f (1.0 = crew value fully carries over); holdout R2 %.4f; sd of crew value %.2f" % (
            c, beta[1], 1 - (e ** 2).mean() / (e0 ** 2).mean(), hold["cv_" + c].std()))
    # Part B
    d = g.dropna(subset=["cv_diff", "total"])
    b = d[d.cv_diff.abs() >= 1.5].copy()
    b["side"] = np.where(b.cv_diff > 0, "over", "under")
    win = np.where(b.side == "over", b.pts > b.total, b.pts < b.total)
    b["pnl"] = np.where(b.pts == b.total, 0.0, np.where(win, 100 / 110, -1.0))
    say("")
    say("Part B: crew lean |lean| >= 1.5 (share of games with a lean that big: %.3f)" % (
        (d.cv_diff.abs() >= 1.5).mean()))
    x = b[b.season.between(2015, 2020)]
    if len(x) < 20:
        say("  discovery: only %d bets, not testable" % len(x))
    else:
        p = x.pnl.values
        bs = p[rng.integers(0, len(p), size=(10000, len(p)))].mean(1)
        pv = (bs <= 0).mean()
        say("  discovery 2015-2020: bets %d (over %d), win %.3f, ROI %+.3f [%+.3f, %+.3f], p %.3f" % (
            len(p), (x.side == "over").sum(), (p > 0).mean(), p.mean(), np.quantile(bs, .025), np.quantile(bs, .975), pv))
        if pv < 0.05:
            h = b[b.season.between(2021, 2026)].pnl.values
            bs = h[rng.integers(0, len(h), size=(10000, len(h)))].mean(1)
            say("  HOLDOUT 2021-2026: bets %d, ROI %+.3f [%+.3f, %+.3f] -> %s" % (
                len(h), h.mean(), np.quantile(bs, .025), np.quantile(bs, .975), "PASS" if np.quantile(bs, .025) > 0 else "FAIL"))
        else:
            say("  fails discovery: holdout not computed")
    OUT.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
