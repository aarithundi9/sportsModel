"""Study 14 (reports/PREREG_SELECTION.md): NBA schedule and travel vs the spread.

Part A: OLS of home margin on home-minus-away rest/b2b/3in4/miles/tz_east and away altitude,
with and without the closing spread. Discovery 2015-2020, holdout 2021-2027.
Part B: rested team ATS vs an opponent on a b2b after >= 500 miles of travel.
Output: reports/study14_nba_schedule.txt
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from study10_nba_player_points import games

OUT = ROOT / "reports/study14_nba_schedule.txt"
rng = np.random.default_rng(14)
lines = []

# home arena (lat, lon, UTC offset in standard time)
ARENA = {
    "ATL": (33.757, -84.396, -5), "BOS": (42.366, -71.062, -5), "BKN": (40.683, -73.975, -5),
    "CHA": (35.225, -80.839, -5), "CHI": (41.881, -87.674, -6), "CLE": (41.496, -81.688, -5),
    "DAL": (32.790, -96.810, -6), "DEN": (39.749, -105.008, -7), "DET": (42.341, -83.055, -5),
    "GS": (37.768, -122.388, -8), "HOU": (29.751, -95.362, -6), "IND": (39.764, -86.156, -5),
    "LAC": (33.945, -118.343, -8), "LAL": (34.043, -118.267, -8), "MEM": (35.138, -90.051, -6),
    "MIA": (25.781, -80.188, -5), "MIL": (43.045, -87.917, -6), "MIN": (44.980, -93.276, -6),
    "NO": (29.949, -90.082, -6), "NY": (40.751, -73.994, -5), "OKC": (35.463, -97.515, -6),
    "ORL": (28.539, -81.384, -5), "PHI": (39.901, -75.172, -5), "PHX": (33.446, -112.071, -7),
    "POR": (45.532, -122.667, -8), "SA": (29.427, -98.438, -6), "SAC": (38.580, -121.500, -8),
    "TOR": (43.643, -79.379, -5), "UTAH": (40.768, -111.901, -7), "WSH": (38.898, -77.021, -5),
}


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    lines.append(s)


def miles(a, b):
    la1, lo1, _ = ARENA[a]; la2, lo2, _ = ARENA[b]
    p1, p2 = np.radians(la1), np.radians(la2)
    d = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lo2 - lo1) / 2) ** 2
    return 3958.8 * 2 * np.arcsin(np.sqrt(d))


def build():
    g = games()
    g = g[g.home.isin(ARENA) & g.away.isin(ARENA)].sort_values("ts").reset_index(drop=True)
    t = pd.concat([g.assign(team=g.home, site=g.home, side="h"), g.assign(team=g.away, site=g.home, side="a")])
    t = t.sort_values("ts")
    grp = t.groupby("team")
    t["prev_day"] = grp.day.shift()
    t["prev_site"] = grp.site.shift()
    t["prev2_day"] = grp.day.shift(2)
    t["rest"] = ((t.day - t.prev_day).dt.days - 1).clip(upper=4).fillna(4)
    t["b2b"] = (t.rest == 0).astype(int)
    t["3in4"] = ((t.day - t.prev2_day).dt.days <= 3).astype(int)
    new = t.prev_site.isna() | ((t.day - t.prev_day).dt.days > 10)
    t["miles"] = [0.0 if n else miles(a, b) for n, a, b in zip(new, t.prev_site.fillna("ATL"), t.site)]
    t["tz_east"] = [0 if n else max(0, ARENA[b][2] - ARENA[a][2]) for n, a, b in
                    zip(new, t.prev_site.fillna("ATL"), t.site)]
    h = t[t.side == "h"].set_index("espn_id")
    a = t[t.side == "a"].set_index("espn_id")
    d = g.set_index("espn_id")
    for c in ["rest", "b2b", "3in4", "miles", "tz_east"]:
        d["d_" + c] = h[c] - a[c]
        d["h_" + c], d["a_" + c] = h[c], a[c]
    d["d_miles"] = d.d_miles / 1000          # per 1,000 miles
    d["altitude"] = d.home.isin(["DEN", "UTAH"]).astype(int)
    d["margin"] = d.home_score - d.away_score
    d["line"] = -d.spread                     # expected home margin from the market
    return d.reset_index()


FE = ["d_rest", "d_b2b", "d_3in4", "d_miles", "d_tz_east", "altitude"]


def ols(d, cols):
    X = np.column_stack([np.ones(len(d))] + [d[c].values.astype(float) for c in cols])
    beta, *_ = np.linalg.lstsq(X, d.margin.values.astype(float), rcond=None)
    res = d.margin.values - X @ beta
    # game-level iid SEs (each row is a game)
    s2 = (res ** 2).sum() / (len(d) - X.shape[1])
    se = np.sqrt(np.diag(s2 * np.linalg.inv(X.T @ X)))
    return beta, se


def r2(d, cols, beta):
    X = np.column_stack([np.ones(len(d))] + [d[c].values.astype(float) for c in cols])
    e = d.margin.values - X @ beta
    return 1 - (e ** 2).mean() / d.margin.var(ddof=0)


def part_a(d):
    disc, hold = d[d.season.between(2015, 2020)], d[d.season.between(2021, 2027)]
    say("games: discovery %d, holdout %d" % (len(disc), len(hold)))
    say("share of team-games on a back-to-back: %.1f%%; median miles between games %.0f" % (
        100 * pd.concat([d.h_b2b, d.a_b2b]).mean(), pd.concat([d.h_miles, d.a_miles]).median()))
    say("")
    for lab, cols, dd, hh in [("schedule only", FE, disc, hold),
                              ("closing spread only", ["line"], disc.dropna(subset=["line"]), hold.dropna(subset=["line"])),
                              ("spread + schedule", ["line"] + FE, disc.dropna(subset=["line"]), hold.dropna(subset=["line"]))]:
        beta, se = ols(dd, cols)
        say("%s: holdout R2 %.4f (n %d)" % (lab, r2(hh, cols, beta), len(hh)))
        for c, b, s in zip(["const"] + cols, beta, se):
            say("   %-10s %+7.3f  (se %.3f)" % (c, b, s))
    say("")
    say("Raw: mean home margin minus the line (ATS residual) by situation, all seasons with a line:")
    x = d.dropna(subset=["line"]).assign(res=lambda z: z.margin - z.line)
    for lab, m in [("home on b2b, away not", (x.h_b2b == 1) & (x.a_b2b == 0)),
                   ("away on b2b, home not", (x.a_b2b == 1) & (x.h_b2b == 0)),
                   ("away at altitude (DEN/UTAH)", x.altitude == 1),
                   ("away crossed 2+ zones east", x.a_tz_east >= 2)]:
        s = x[m].res
        bs = s.values[rng.integers(0, len(s), size=(4000, len(s)))].mean(1)
        say("   %-30s games %5d  residual %+.2f [%+.2f, %+.2f]" % (lab, len(s), s.mean(), np.quantile(bs, .025),
                                                                  np.quantile(bs, .975)))


def part_b(d):
    x = d.dropna(subset=["line"]).copy()
    home_tired = (x.h_b2b == 1) & (x.a_rest >= 1) & (x.h_miles >= 500)
    away_tired = (x.a_b2b == 1) & (x.h_rest >= 1) & (x.a_miles >= 500)
    b = pd.concat([x[away_tired].assign(bet="home"), x[home_tired].assign(bet="away")])
    res = b.margin - b.line
    cover = np.where(b.bet == "home", res > 0, res < 0)
    push = res == 0
    b["pnl"] = np.where(push, 0.0, np.where(cover, 100 / 110, -1.0))
    say("")
    say("Part B: rested team ATS vs opponent on b2b after 500+ miles (-110)")
    for lab, m in [("discovery 2015-2020", b.season.between(2015, 2020))]:
        p = b[m].pnl.values
        bs = p[rng.integers(0, len(p), size=(10000, len(p)))].mean(1)
        pv = (bs <= 0).mean()
        say("   %s: bets %d (home %d / away %d), cover %.3f, ROI %+.3f [%+.3f, %+.3f], p %.3f" % (
            lab, len(p), (b[m].bet == "home").sum(), (b[m].bet == "away").sum(), (p > 0).mean(), p.mean(),
            np.quantile(bs, .025), np.quantile(bs, .975), pv))
    if pv >= 0.05:
        say("   fails discovery: holdout not computed")
        return
    p = b[b.season.between(2021, 2027)].pnl.values
    bs = p[rng.integers(0, len(p), size=(10000, len(p)))].mean(1)
    say("   HOLDOUT 2021-2027: bets %d, ROI %+.3f [%+.3f, %+.3f] -> %s" % (
        len(p), p.mean(), np.quantile(bs, .025), np.quantile(bs, .975), "PASS" if np.quantile(bs, .025) > 0 else "FAIL"))


def main():
    d = build()
    part_a(d)
    part_b(d)
    OUT.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
