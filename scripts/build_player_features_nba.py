"""Player-level NBA features, exactly as pre-registered in reports/PREREG_NBA_PLAYERS.md.

Pass 1 (per game): lineups from substitutions (period-start lineup = players whose first event
  in the period is not entering), minutes, points/rebounds/assists, personal fouls over time.
  Snapshots at each 30s grid point: on-court sets, fouls, time each off-court player left.
Pass 2: causal player rating = (pts+reb+ast) per minute over previous games only;
  < 5 games or < 60 minutes -> league median.
Pass 3: F1 trouble, F2 depletion, F3 star absence for home/away at each grid point.
-> data/model/nba_player_features.parquet (game, secs_left, trouble_h/a, depl_h/a, absent_h/a)
"""
import sys
from pathlib import Path
from collections import defaultdict
import numpy as np
import pandas as pd
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sportsmodel.backtest import data as D
import build_features_nba as BF

THR = {1: 2, 2: 3, 3: 4, 4: 5}
FOUL_EXCL = ("Technical", "Turnover", "Double Technical")


def is_foul(t):
    return "Foul" in t and not any(x in t for x in FOUL_EXCL)


def parse(args):
    key, espn_id = args
    f = BF.RICH / f"{espn_id}.parquet"
    if not f.exists():
        return None
    p = pd.read_parquet(f).dropna(subset=["wallclock", "period"])
    if len(p) < 50:
        return None
    p = p.sort_values("wallclock", kind="stable").reset_index(drop=True)
    p["home"] = pd.to_numeric(p.home, errors="coerce").ffill().fillna(0)
    p["clock"] = pd.to_numeric(p.clock, errors="coerce").ffill().fillna(0)
    p["type_"] = p.type.fillna("").str.replace("\n", " ")
    p["team_id"] = p.team_id.where(p.team_id.notna(), None)
    hid = BF.home_team_id(p)
    if hid is None:
        return None
    p = p[p.period.astype(int) <= 4].copy()
    p["sl"] = np.minimum.accumulate(((4 - p.period.astype(int)) * 720 + p.clock).values)
    ath = p.athletes.fillna("").str.split(",")
    team_of = {}
    for a, t in zip(ath, p.team_id):
        if t is not None and a and a[0]:
            for x in a[:1]:
                team_of.setdefault(x, "h" if t == hid else "a")
    # assisters: second athlete on a made FG belongs to the same team
    for a, t, typ, txt in zip(ath, p.team_id, p.type_, p.text.fillna("")):
        if len(a) > 1 and t is not None and "makes" in txt and "Free Throw" not in typ and "enters" not in txt:
            team_of.setdefault(a[1], "h" if t == hid else "a")
        if "enters the game" in txt and t is not None and len(a) > 1:
            for x in a[:2]:
                team_of.setdefault(x, "h" if t == hid else "a")
    stats = defaultdict(lambda: [0.0, 0, 0, 0])  # minutes, pts, reb, ast
    fouls = defaultdict(int)
    oncourt = {"h": set(), "a": set()}
    left_at = {}  # pid -> secs_left when last went off court
    starters = None
    snaps = []
    grid = list(BF.GRID)
    gi = 0
    prev_sl = 2880.0
    for per, grp in p.groupby(p.period.astype(int), sort=True):
        first = {}
        for a, txt in zip(grp.athletes.fillna("").str.split(","), grp.text.fillna("")):
            if "enters the game" in txt and len(a) > 1:
                first.setdefault(a[0], "in"); first.setdefault(a[1], "other")
            else:
                for x in a:
                    if x:
                        first.setdefault(x, "other")
        new = {"h": set(), "a": set()}
        for x, ev in first.items():
            if ev == "other" and x in team_of:
                new[team_of[x]].add(x)
        for s in ("h", "a"):
            for x in oncourt[s] - new[s]:
                left_at[x] = prev_sl
            for x in new[s] - oncourt[s]:
                left_at.pop(x, None)
            oncourt[s] = new[s]
        if starters is None:
            starters = {s: set(oncourt[s]) for s in ("h", "a")}
            for x, s in team_of.items():
                if x not in oncourt[s]:
                    left_at[x] = 2880.0
        for r in grp.itertuples():
            sl = r.sl
            dt = max(prev_sl - sl, 0) / 60.0
            for s in ("h", "a"):
                for x in oncourt[s]:
                    stats[x][0] += dt
            # snapshots for grid points passed
            while gi < len(grid) and sl <= grid[gi]:
                snaps.append((grid[gi], frozenset(oncourt["h"]), frozenset(oncourt["a"]),
                              {k: v for k, v in fouls.items() if v >= 2}, dict(left_at), per))
                gi += 1
            prev_sl = sl
            a = [x for x in (r.athletes if isinstance(r.athletes, str) else "").split(",") if x]
            txt = r.text if isinstance(r.text, str) else ""
            if "enters the game" in txt and len(a) > 1 and r.team_id is not None:
                s = "h" if r.team_id == hid else "a"
                oncourt[s].discard(a[1]); left_at[a[1]] = sl
                oncourt[s].add(a[0]); left_at.pop(a[0], None)
                continue
            if r.scoring and a:
                stats[a[0]][1] += int(r.score_value or 0)
                if len(a) > 1 and "Free Throw" not in r.type_:
                    stats[a[1]][3] += 1
            if "Rebound" in r.type_ and a:
                stats[a[0]][2] += 1
            if is_foul(r.type_) and a:
                fouls[a[0]] += 1
    tip = p.wallclock.iloc[0]
    pstats = pd.DataFrame([(x, team_of.get(x), v[0], v[1], v[2], v[3]) for x, v in stats.items()],
                          columns=["pid", "side", "min", "pts", "reb", "ast"])
    pstats["game"], pstats["tip"] = key, tip
    return key, tip, pstats, snaps, {s: sorted(starters[s]) for s in ("h", "a")} if starters else None, team_of


def main():
    feat = pd.read_parquet(D.DATA / "model" / "nba_features.parquet")
    g = D.games("nba")
    keys = feat.drop_duplicates("game")[["game", "tip"]].sort_values("tip")
    jobs = []
    for k in keys.game:
        r = g.loc[k] if not isinstance(g.loc[k], pd.DataFrame) else g.loc[k].iloc[0]
        jobs.append((k, r.espn_id))
    with ProcessPoolExecutor(4) as ex:
        res = [r for r in ex.map(parse, jobs, chunksize=8) if r is not None]
    res.sort(key=lambda r: r[1])
    allstats = pd.concat([r[2] for r in res], ignore_index=True)
    allstats = allstats[allstats["min"] > 0]
    allstats["prod"] = allstats.pts + allstats.reb + allstats.ast
    # causal rating: cumulative over previous games
    allstats = allstats.sort_values("tip")
    gp = allstats.groupby("pid")
    allstats["c_min"] = gp["min"].cumsum() - allstats["min"]
    allstats["c_prod"] = gp["prod"].cumsum() - allstats["prod"]
    allstats["c_g"] = gp.cumcount()
    ok = (allstats.c_g >= 5) & (allstats.c_min >= 60)
    allstats["rating"] = np.where(ok, allstats.c_prod / allstats.c_min.clip(lower=1), np.nan)
    med = np.nanmedian(allstats.rating)
    allstats["rating"] = allstats.rating.fillna(med)
    rating = allstats.set_index(["game", "pid"]).rating
    rows = []
    for key, tip, ps, snaps, starters, team_of in res:
        if not starters:
            continue
        rt = lambda x: rating.get((key, x), med)
        st_sum = {s: sum(rt(x) for x in starters[s]) or 1.0 for s in ("h", "a")}
        star = {}
        for s in ("h", "a"):
            cand = [x for x, t in team_of.items() if t == s]
            star[s] = max(cand, key=rt) if cand else None
        for sl, onh, ona, fl, left, per in snaps:
            row = {"game": key, "secs_left": sl}
            for s, on in (("h", onh), ("a", ona)):
                tm = [x for x, t in team_of.items() if t == s]
                trouble_players = {x for x in tm if fl.get(x, 0) >= THR[per]}
                row[f"trouble_{s}"] = sum(rt(x) for x in trouble_players)
                row[f"depl_{s}"] = (st_sum[s] - sum(rt(x) for x in on)) / st_sum[s]
                sx = star[s]
                absent = 0
                if sx and per >= 3 and sx not in on and sx not in trouble_players:
                    if sx in left and left[sx] - sl > 720:
                        absent = 1
                row[f"absent_{s}"] = absent
            rows.append(row)
    out = pd.DataFrame(rows)
    out.to_parquet(D.DATA / "model" / "nba_player_features.parquet", index=False)
    print("rows", len(out), "games", out.game.nunique())
    print(out.describe().T[["mean", "std", "min", "max"]].round(3).to_string())
    lineup_sizes = [len(s[1]) for r in res for s in r[3]] + [len(s[2]) for r in res for s in r[3]]
    print("on-court size distribution:", pd.Series(lineup_sizes).value_counts(normalize=True).round(3).head(6).to_dict())
    print("rating median %.3f" % med, allstats.groupby("pid").rating.last().describe().round(3).to_dict())


if __name__ == "__main__":
    main()
