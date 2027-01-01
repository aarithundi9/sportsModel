"""Study 11 (reports/PREREG_SELECTION.md): NFL referees and weather vs the closing total.

Part A: referee penalty/points tendencies and their even/odd-season stability; weather
buckets vs (total - closing total).
Part B: R1 referee lean, R2 wind >= 15 mph under; discovery 2016-2021, holdout 2022-2025.
Output: reports/study11_nfl_refs_weather.txt
"""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports/study11_nfl_refs_weather.txt"
rng = np.random.default_rng(11)
NB = 10000
lines = []


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    lines.append(s)


def payout(odds):
    """Profit per 1 staked at American odds."""
    o = odds.fillna(-110)
    return np.where(o < 0, 100 / -o, o / 100)


def boot_roi(pnl):
    pnl = np.asarray(pnl, float)
    n = len(pnl)
    st = pnl[rng.integers(0, n, size=(NB, n))].mean(1)
    return pnl.mean(), np.quantile(st, .025), np.quantile(st, .975), (st <= 0).mean()


def load():
    g = pd.read_csv(ROOT / "data/nflverse/games.csv")
    g = g[g.season.between(2015, 2025) & g.result.notna()].copy()
    g["diff"] = g.total - g.total_line
    pens = []
    for s in range(2015, 2026):
        p = pd.read_parquet(ROOT / f"data/nflverse/pbp_{s}.parquet", columns=["game_id", "penalty", "penalty_yards"])
        pens.append(p.groupby("game_id").agg(n_flags=("penalty", "sum"), pen_yds=("penalty_yards", "sum")))
    g = g.merge(pd.concat(pens), left_on="game_id", right_index=True, how="left")
    g["outdoor"] = g.roof.isin(["outdoors", "open"])
    return g.sort_values(["season", "week", "gameday"]).reset_index(drop=True)


def part_a(g):
    say("Part A. games %d (2015-2025)" % len(g))
    say("mean flags per game %.2f, penalty yards %.1f; mean total - closing total %+.2f" % (
        g.n_flags.mean(), g.pen_yds.mean(), g["diff"].mean()))
    say("")
    say("Referee stability: correlation of each referee's average in even vs odd seasons")
    say("(referees with >= 40 games; the higher, the more it's a real habit, not luck)")
    for c, lab in [("n_flags", "flags per game"), ("pen_yds", "penalty yards"), ("total", "total points"),
                   ("diff", "total - closing total")]:
        ev = g[g.season % 2 == 0].groupby("referee")[c].agg(["mean", "size"])
        od = g[g.season % 2 == 1].groupby("referee")[c].agg(["mean", "size"])
        j = ev.join(od, lsuffix="_e", rsuffix="_o").dropna()
        j = j[(j.size_e + j.size_o) >= 40]
        r = np.corrcoef(j.mean_e, j.mean_o)[0, 1]
        # bootstrap over referees
        st = []
        for _ in range(2000):
            k = j.sample(len(j), replace=True, random_state=rng.integers(1e9))
            st.append(np.corrcoef(k.mean_e, k.mean_o)[0, 1])
        say("  %-22s r = %+.2f [%+.2f, %+.2f]  (%d referees)" % (lab, r, np.quantile(st, .025),
                                                                 np.quantile(st, .975), len(j)))
    rf = g.groupby("referee").agg(games=("n_flags", "size"), flags=("n_flags", "mean"), total=("total", "mean"),
                                  diff=("diff", "mean"), over=("diff", lambda x: (x > 0).mean()))
    rf = rf[rf.games >= 40].sort_values("flags")
    say("")
    say("Referees with >= 40 games, fewest to most flags:")
    say(rf.round(2).to_string())
    say("")
    say("Weather (total - closing total; >0 = went over):")
    o = g[g.outdoor & g.wind.notna()]
    for lab, m in [("wind 0-9", o.wind < 10), ("wind 10-14", o.wind.between(10, 14)), ("wind 15+", o.wind >= 15)]:
        d = o[m]
        say("  %-12s games %4d  mean %+.2f  over rate %.3f" % (lab, len(d), d["diff"].mean(), (d["diff"] > 0).mean()))
    for lab, m in [("temp <32F", o.temp < 32), ("temp 32-59", o.temp.between(32, 59)), ("temp 60+", o.temp >= 60)]:
        d = o[m]
        say("  %-12s games %4d  mean %+.2f  over rate %.3f" % (lab, len(d), d["diff"].mean(), (d["diff"] > 0).mean()))
    d = g[~g.outdoor]
    say("  %-12s games %4d  mean %+.2f  over rate %.3f" % ("dome/closed", len(d), d["diff"].mean(), (d["diff"] > 0).mean()))
    # does the closing total already move for wind? mean closing total by wind bucket
    say("  closing total by wind bucket: " + ", ".join("%s %.1f" % (lab, o[m].total_line.mean()) for lab, m in [
        ("0-9", o.wind < 10), ("10-14", o.wind.between(10, 14)), ("15+", o.wind >= 15)]))


def part_b(g):
    # R1 referee lean from earlier seasons only
    lean = []
    for s, d in g.groupby("season"):
        past = g[g.season < s].groupby("referee")["diff"].agg(["sum", "size"])
        L = d.referee.map(past["sum"] / (past["size"] + 32)).fillna(0)
        lean.append(L)
    g["lean"] = pd.concat(lean)
    bets = {}
    r1 = g[g.lean.abs() >= 1].copy()
    r1["side"] = np.where(r1.lean > 0, "over", "under")
    bets["R1 referee lean"] = r1
    r2 = g[g.outdoor & (g.wind >= 15)].copy()
    r2["side"] = "under"
    bets["R2 wind 15+ under"] = r2
    say("")
    say("Part B (ROI per 1 staked; p = one-sided bootstrap P(ROI <= 0))")
    res = {}
    for name, b in bets.items():
        win = np.where(b.side == "over", b.total > b.total_line, b.total < b.total_line)
        push = b.total == b.total_line
        odds = np.where(b.side == "over", b.over_odds, b.under_odds)
        pnl = np.where(push, 0.0, np.where(win, payout(pd.Series(odds)), -1.0))
        b = b.assign(pnl=pnl)
        for ph, rng_ in [("discovery", (2016, 2021))]:
            d = b[b.season.between(*rng_)]
            m, lo, hi, p = boot_roi(d.pnl)
            res[name] = (p, b)
            say("  %-18s %s: bets %4d  over share %.2f  win %.3f  ROI %+.3f [%+.3f, %+.3f]  p %.3f" % (
                name, ph, len(d), (d.side == "over").mean(), (d.pnl > 0).mean(), m, lo, hi, p))
    passing = {k: v for k, v in res.items() if v[0] < 0.025}
    if not passing:
        say("  no rule passes discovery (p < 0.025): holdout not computed")
        return
    k = min(passing, key=lambda x: passing[x][0])
    d = passing[k][1]
    d = d[d.season.between(2022, 2025)]
    m, lo, hi, p = boot_roi(d.pnl)
    say("  HOLDOUT %-18s bets %d  ROI %+.3f [%+.3f, %+.3f]  -> %s" % (k, len(d), m, lo, hi,
                                                                     "PASS" if lo > 0 else "FAIL"))


def main():
    g = load()
    part_a(g)
    part_b(g)
    OUT.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
