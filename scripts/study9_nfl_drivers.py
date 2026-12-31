"""Study 9 (reports/PREREG_SELECTION.md): what drives NFL results, and does an EPA rating
beat the closing spread? Data: nflverse (scripts/collect_nflverse.sh).

Part A: margin ~ home-minus-away entering team stat (season-to-date, shrunk to previous
season with weight 4 games); out-of-sample R^2 on the holdout (2022-2025).
Part B: bet against the closing spread when |EPA-model margin - spread| >= T, T in {1.5, 3}.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
NV = ROOT / "data" / "nflverse"
OUT = ROOT / "reports"
DISC, HOLD = range(2016, 2022), range(2022, 2026)
TS = [1.5, 3.0]
K = 4  # shrinkage weight, in games
MOVE = {"OAK": "LV", "SD": "LAC", "STL": "LA"}
STATS = ["pts", "epa", "sr", "pass_epa", "rush_epa"]
NAMES = dict(pts="Points per game", epa="EPA per play", sr="Success rate",
             pass_epa="Pass EPA per dropback", rush_epa="Rush EPA per rush")


def team_games():
    cols = ["game_id", "posteam", "defteam", "pass", "rush", "qb_kneel", "qb_spike", "epa", "qb_dropback"]
    rows = []
    for y in range(2015, 2026):
        d = pd.read_parquet(NV / f"pbp_{y}.parquet", columns=cols)
        d = d[((d["pass"] == 1) | (d.rush == 1)) & (d.qb_kneel != 1) & (d.qb_spike != 1) & d.epa.notna()]
        d = d.assign(succ=(d.epa > 0).astype(float),
                     pe=np.where(d.qb_dropback == 1, d.epa, np.nan),
                     re=np.where((d.rush == 1) & (d.qb_dropback != 1), d.epa, np.nan))
        rows.append(d.groupby(["game_id", "posteam", "defteam"]).agg(
            epa=("epa", "mean"), sr=("succ", "mean"), pass_epa=("pe", "mean"), rush_epa=("re", "mean")).reset_index())
    o = pd.concat(rows, ignore_index=True)
    # defense value = what the opponent's offense did in the same game
    m = o.merge(o, left_on=["game_id", "posteam"], right_on=["game_id", "defteam"], suffixes=("", "_d"))
    for s in ["epa", "sr", "pass_epa", "rush_epa"]:
        m[s] = m[s] - m[f"{s}_d"]
    return m[["game_id", "posteam", "epa", "sr", "pass_epa", "rush_epa"]].rename(columns={"posteam": "team"})


def games():
    g = pd.read_csv(NV / "games.csv")
    g = g[g.season.between(2015, 2025) & g.result.notna()].copy()
    for c in ["home_team", "away_team"]:
        g[c] = g[c].replace(MOVE)
    return g


def entering(g, tg):
    h = g[["game_id", "season", "gameday", "home_team", "home_score", "away_score"]].rename(
        columns={"home_team": "team"}).assign(pts=lambda x: x.home_score - x.away_score)
    a = g[["game_id", "season", "gameday", "away_team", "home_score", "away_score"]].rename(
        columns={"away_team": "team"}).assign(pts=lambda x: x.away_score - x.home_score)
    t = pd.concat([h, a])[["game_id", "season", "gameday", "team", "pts"]]
    tg = tg.assign(team=tg.team.replace(MOVE))
    t = t.merge(tg, on=["game_id", "team"], how="left").sort_values(["team", "gameday", "game_id"])
    prev = t.groupby(["team", "season"])[STATS].mean()
    out = []
    for (team, season), x in t.groupby(["team", "season"], sort=False):
        n = np.arange(len(x))
        cur = x[STATS].expanding().mean().shift(1)
        p = prev.loc[(team, season - 1)] if (team, season - 1) in prev.index else None
        e = pd.DataFrame(index=x.index)
        for s in STATS:
            pv = p[s] if p is not None else 0.0
            c = cur[s].fillna(0.0).values
            e[s] = (n * c + K * pv) / (n + K)
        e["game_id"], e["team"] = x.game_id.values, team
        out.append(e)
    return pd.concat(out)


def ols(X, y):
    X1 = np.column_stack([np.ones(len(X)), X])
    b, *_ = np.linalg.lstsq(X1, y, rcond=None)
    return b, X1


def american_payout(odds):
    o = np.where(np.isnan(odds), -110, odds)
    return np.where(o > 0, o / 100, 100 / -o)  # profit per $1 staked on a win


def boot(pnl, stake, n=10000, seed=0):
    r = np.random.default_rng(seed)
    i = r.integers(0, len(pnl), (n, len(pnl)))
    roi = pnl[i].sum(1) / stake[i].sum(1)
    return np.quantile(roi, [.025, .975]), float((roi <= 0).mean())


def main():
    log = []
    g = games()
    e = entering(g, team_games())
    d = g.merge(e.add_prefix("h_"), left_on=["game_id", "home_team"], right_on=["h_game_id", "h_team"]) \
         .merge(e.add_prefix("a_"), left_on=["game_id", "away_team"], right_on=["a_game_id", "a_team"])
    for s in STATS:
        d[s] = d[f"h_{s}"] - d[f"a_{s}"]
    d = d[d.season >= 2016]
    disc, hold = d[d.season.isin(DISC)], d[d.season.isin(HOLD)]
    log.append(f"games: discovery {len(disc)}, holdout {len(hold)}")

    # ---- Part A
    rows = []
    sst = ((hold.result - hold.result.mean()) ** 2).sum()
    for name, cols in [(NAMES[s], [s]) for s in STATS] + [("Pass + rush EPA", ["pass_epa", "rush_epa"]),
                                                           ("Points + EPA", ["pts", "epa"])]:
        b, X1 = ols(disc[cols].values, disc.result.values)
        r2_in = 1 - ((disc.result - X1 @ b) ** 2).sum() / ((disc.result - disc.result.mean()) ** 2).sum()
        ph = np.column_stack([np.ones(len(hold)), hold[cols].values]) @ b
        r2_out = 1 - ((hold.result - ph) ** 2).sum() / sst
        rows.append(dict(model=name, coefs=np.round(b, 2).tolist(), r2_discovery=r2_in, r2_holdout=r2_out))
    sp = hold.spread_line.values
    rows.append(dict(model="Closing spread (benchmark)", coefs=[], r2_discovery=np.nan,
                     r2_holdout=1 - ((hold.result - sp) ** 2).sum() / sst))
    A = pd.DataFrame(rows)
    log.append("PART A: margin explained (R^2), fitted on discovery\n" + A.to_string(index=False))

    # ---- Part B
    b, _ = ols(disc[["epa"]].values, disc.result.values)
    pred = b[0] + b[1] * disc.epa.values
    edge = pred - disc.spread_line.values
    home_side = edge > 0
    cover = np.sign(disc.result.values - disc.spread_line.values)  # +1 home covers, -1 away, 0 push
    win = np.where(home_side, cover, -cover)
    odds = np.where(home_side, disc.home_spread_odds.values, disc.away_spread_odds.values).astype(float)
    pay = american_payout(odds)
    rows = []
    for T in TS:
        m = np.abs(edge) >= T
        pnl = np.where(win[m] > 0, pay[m], np.where(win[m] < 0, -1.0, 0.0))
        stake = np.ones(m.sum())
        (lo, hi), p = boot(pnl, stake, seed=int(T * 10))
        rows.append(dict(T=T, bets=int(m.sum()), win_rate=float((win[m] > 0).sum() / max((win[m] != 0).sum(), 1)),
                         roi=float(pnl.sum() / stake.sum()), lo=lo, hi=hi, p=p, passes=p < 0.05 / len(TS)))
    B = pd.DataFrame(rows)
    log.append(f"PART B (discovery only; holdout computed only if a threshold passes)\n"
               f"rating: margin = {b[0]:.2f} + {b[1]:.2f} * EPA-per-play difference\n" + B.to_string(index=False))
    txt = "\n\n".join(log)
    print(txt)
    (OUT / "study9_nfl_drivers.txt").write_text(txt + "\n")


if __name__ == "__main__":
    main()
