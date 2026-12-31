"""Study 5 (reports/PREREG_SELECTION.md): S2 checked against NBA seasons before Kalshi.

State: first Q4 play with <=180 s on the clock and |lead| >= 10, one per game.
Outcome: leader wins (OT included). Primary: leader win rate W with a 95% CI vs 0.9831.
Secondary: logistic P(blow) ~ lead + seconds left, used to price Kalshi B1 discovery entries.
"""
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

ROOT = Path(__file__).resolve().parents[1]
H = ROOT / "data" / "espn"
BE = 0.9818 + 0.07 * 0.9818 * 0.0182  # break-even from the pre-registration


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def main():
    g = pd.read_parquet(H / "nba_hist_games.parquet")
    n0 = len(g)
    drops = {}
    keep = g.season_type.isin([2, 3])
    drops["preseason / play-in / other"] = int((~keep).sum())
    g = g[keep]
    nba = g.home_id.astype(int).le(30) & g.away_id.astype(int).le(30)
    drops["non-NBA teams (All-Star etc.)"] = int((~nba).sum())
    g = g[nba]

    rows, bad, nostate = [], 0, 0
    for r in g.itertuples():
        f = H / "nba_hist_plays" / f"{r.espn_id}.parquet"
        if not f.exists():
            bad += 1
            continue
        p = pd.read_parquet(f)
        if p.empty or p.period.max() < 4:
            bad += 1
            continue
        # ESPN sometimes lists plays that share a clock time out of order (a free throw
        # before its foul), so the raw score can dip for one row. Use the running max.
        # A game is broken only if the running max does not end at the final score.
        p = p.assign(home=p.home.cummax(), away=p.away.cummax())
        if p.home.iloc[-1] != r.home_score or p.away.iloc[-1] != r.away_score \
                or r.home_score == r.away_score:
            bad += 1
            continue
        q4 = p[(p.period == 4) & (p.clock <= 180) & ((p.home - p.away).abs() >= 10)]
        if q4.empty:
            nostate += 1
            continue
        s = q4.iloc[0]
        m = s.home - s.away
        home_won = r.home_score > r.away_score
        rows.append(dict(espn_id=r.espn_id, season=r.season, season_type=r.season_type,
                         lead=abs(m), secs=s.clock, win=(m > 0) == home_won,
                         ot=p.period.max() > 4))
    drops["missing or broken score sequence"] = bad
    d = pd.DataFrame(rows)
    d.to_csv(ROOT / "reports" / "selection_s2_history_states.csv", index=False)

    n, k = len(d), int(d.win.sum())
    lo, hi = wilson(k, n)
    # game bootstrap as a check on the Wilson interval
    rng = np.random.default_rng(0)
    bs = rng.binomial(n, k / n, 10000) / n
    out = [f"games in file: {n0}", *[f"dropped, {a}: {b}" for a, b in drops.items()],
           f"games with no trigger: {nostate}", f"states: {n}", f"leader losses: {n - k}",
           f"W = {k / n:.4f}  95% CI (Wilson) [{lo:.4f}, {hi:.4f}]  "
           f"(bootstrap [{np.quantile(bs, .025):.4f}, {np.quantile(bs, .975):.4f}])",
           f"break-even {BE:.4f} -> " + ("SUPPORTS S2" if lo > BE else
                                         "AGAINST S2" if k / n < BE else "INCONCLUSIVE")]

    # by season and by lead (descriptive)
    by = d.groupby("season").win.agg(["size", "sum"])
    by["W"] = by["sum"] / by["size"]
    bl = d.assign(lb=pd.cut(d.lead, [9, 10, 11, 12, 14, 99], labels=["10", "11", "12", "13-14", "15+"])) \
        .groupby("lb", observed=True).win.agg(["size", "sum"])
    bl["W"] = bl["sum"] / bl["size"]

    # secondary: logistic model of a blown lead
    X = sm.add_constant(d[["lead", "secs"]].astype(float))
    fit = sm.Logit((~d.win).astype(float), X).fit(disp=0)
    out.append("logit P(blow): " + ", ".join(f"{a}={b:.3f} (se {s:.3f})"
                                             for a, b, s in zip(fit.params.index, fit.params, fit.bse)))

    b = pd.read_parquet(ROOT / "reports" / "b1_entries_nba.parquet")
    b = b[(b.lag == 15) & (b["T"] == 180) & (b.D == 10) & (~b.preseason) & (b["sample"] == "discovery")]
    Xb = sm.add_constant(b[["lead", "secs_left"]].rename(columns={"secs_left": "secs"}).astype(float),
                         has_constant="add")
    b = b.assign(fair=1 - fit.predict(Xb))
    b["fee"] = 0.07 * b.q * (1 - b.q)
    b["edge"] = b.fair - b.q - b.fee
    out += [f"Kalshi B1 discovery entries: {len(b)}",
            f"  mean price {b.q.mean():.4f}, mean model fair {b.fair.mean():.4f}, "
            f"mean model edge after fee {b.edge.mean() * 100:+.2f}c",
            f"  entries with model edge > 0: {(b.edge > 0).sum()}  (their realized win rate "
            f"{b[b.edge > 0].o.mean():.4f}, n={int((b.edge > 0).sum())})",
            f"  corr(price, model fair) = {np.corrcoef(b.q, b.fair)[0, 1]:.3f}"]
    txt = "\n".join(out) + "\n\nby season\n" + by.to_string() + "\n\nby lead\n" + bl.to_string()
    print(txt)
    (ROOT / "reports" / "selection_s2_history.txt").write_text(txt + "\n")


if __name__ == "__main__":
    main()
