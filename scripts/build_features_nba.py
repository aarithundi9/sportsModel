"""NBA game-state feature panel for the model upgrade (see reports/PREREG_NBA_MODEL.md).

From ESPN rich play-by-play, one row per game per 30s grid point (regulation, tau > 0):
  M, P_now (total points), secs_left, period
  poss       +1 home has the ball, -1 away, 0 unknown (period starts, jump balls)
  fouls_h/a  team fouls in the current period; bonus_h/a = opponent fouls >= 5 in period
             (home in bonus means the away team has committed >= 5 fouls)
  to_h/a     timeouts remaining (7 per game; ESPN Full Timeout plays)
  late_close secs_left <= 120 and |M| <= 6
Targets: M_reg, M_final, P_final. Pregame: p_pre (Kalshi), L (Kalshi line, else book, else
mean). Split: train / validation / holdout per the pre-registration.
-> data/model/nba_features.parquet
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sportsmodel.backtest import data as D

RICH = D.DATA / "espn" / "nba_plays_rich"
GRID = np.arange(2880 - 30, 0, -30)


def split(tip):
    d = tip.tz_convert("US/Eastern").tz_localize(None)
    if d >= pd.Timestamp("2026-10-20"):
        return "holdout"
    if d >= pd.Timestamp("2026-03-01"):
        return "validation"
    return "train"


def home_team_id(p):
    s = p[p.scoring.fillna(False).astype(bool) & p.team_id.notna()]
    dh = s.home.astype(float).diff().fillna(s.home.astype(float))
    votes = s.assign(h=dh > 0).groupby("team_id").h.mean()
    return votes.idxmax() if len(votes) else None


def possession(p, hid):
    """Who has the ball after each play (team id or None)."""
    out, cur = [], None
    for typ, txt, tid in zip(p.type_, p.text.fillna(""), p.team_id):
        other = None
        if tid is not None and tid == tid:
            other = "__away__" if tid == hid else hid
        t = typ
        if "Rebound" in t:
            cur = tid
        elif "Turnover" in t:
            cur = other
        elif t.startswith("Free Throw"):
            last = any(x in t for x in ["1 of 1", "2 of 2", "3 of 3"])
            if last and "makes" in txt:
                cur = other
            elif not last:
                cur = tid
        elif p_shot(t) and "makes" in txt:
            cur = other
        elif p_shot(t):
            cur = tid  # missed: still theirs until the rebound
        elif "Jumpball" in t or "End Period" in t or "End of" in t:
            cur = None
        out.append(cur)
    return out


def p_shot(t):
    return any(x in t for x in ["Shot", "Layup", "Dunk", "Jumper", "Hook", "Tip"]) and "Free Throw" not in t


def one(args):
    key, espn_id = args
    f = RICH / f"{espn_id}.parquet"
    if not f.exists():
        return None
    p = pd.read_parquet(f).dropna(subset=["wallclock", "period"])
    if len(p) < 50:
        return None
    p = p.sort_values("wallclock", kind="stable").reset_index(drop=True)
    p["home"] = pd.to_numeric(p.home, errors="coerce").ffill().fillna(0)
    p["away"] = pd.to_numeric(p.away, errors="coerce").ffill().fillna(0)
    p["clock"] = pd.to_numeric(p.clock, errors="coerce").ffill()
    p["type_"] = p.type.fillna("").str.replace("\n", " ")
    p["team_id"] = p.team_id.where(p.team_id.notna(), None)
    hid = home_team_id(p)
    if hid is None:
        return None
    poss = possession(p, hid)
    p["poss"] = [1 if x == hid else (0 if x is None else -1) for x in poss]
    per = p.period.astype(int)
    isfoul = p.type_.str.contains("Foul") & ~p.type_.str.contains("Offensive|Technical")
    p["fh"] = (isfoul & (p.team_id == hid)).groupby(per).cumsum()
    p["fa"] = (isfoul & (p.team_id != hid) & p.team_id.notna()).groupby(per).cumsum()
    isto = p.type_.str.contains("Timeout") & p.team_id.notna()
    p["toh"] = 7 - (isto & (p.team_id == hid)).cumsum()
    p["toa"] = 7 - (isto & (p.team_id != hid)).cumsum()
    reg = p[per <= 4].copy()
    reg["secs_left"] = (4 - reg.period.astype(int)) * 720 + reg.clock
    sl = np.minimum.accumulate(reg.secs_left.values)
    idx = np.searchsorted(-sl, -GRID, side="right") - 1
    ok = idx >= 0
    r = reg.iloc[idx[ok]]
    M = (r.home - r.away).values
    out = pd.DataFrame({
        "game": key, "secs_left": GRID[ok], "period": r.period.values.astype(int), "M": M,
        "P_now": (r.home + r.away).values, "poss": r.poss.values,
        "fouls_h": r.fh.values, "fouls_a": r.fa.values,
        "bonus_h": (r.fa.values >= 5).astype(int), "bonus_a": (r.fh.values >= 5).astype(int),
        "to_h": r.toh.values.clip(0), "to_a": r.toa.values.clip(0),
    })
    out["late_close"] = ((out.secs_left <= 120) & (np.abs(out.M) <= 6)).astype(int)
    out["M_reg"] = float((reg.home - reg.away).iloc[-1])
    out["M_final"] = float((p.home - p.away).iloc[-1])
    out["P_final"] = float((p.home + p.away).iloc[-1])
    out["tip"] = p.wallclock.iloc[0]
    return out


def main():
    st = pd.read_parquet(D.DATA / "model" / "nba_states.parquet").drop_duplicates("game")
    tg = pd.read_parquet(D.DATA / "model" / "nba_totals_games.parquet").set_index("game")
    g = D.games("nba")
    jobs = [(k, g.loc[k].espn_id if not isinstance(g.loc[k], pd.DataFrame) else g.loc[k].iloc[0].espn_id)
            for k in st.game if k in g.index]
    with ProcessPoolExecutor(4) as ex:
        res = [r for r in ex.map(one, jobs, chunksize=16) if r is not None]
    df = pd.concat(res, ignore_index=True)
    df = df.merge(st[["game", "p_pre"]], on="game", how="left")
    L = tg.line_kalshi.fillna(tg.line_book)
    df["L"] = df.game.map(L)
    df["L"] = df.L.fillna(df.L.mean())
    df["split"] = df.tip.map(split)
    df = df.dropna(subset=["p_pre"])
    df.to_parquet(D.DATA / "model" / "nba_features.parquet", index=False)
    gm = df.drop_duplicates("game")
    print("games", len(gm), gm.split.value_counts().to_dict(), "rows", len(df))
    print("poss known share", (df.poss != 0).mean().round(3), "home poss share", (df.poss == 1).mean().round(3))
    print(df.describe().T[["mean", "min", "max"]].round(2).to_string())


if __name__ == "__main__":
    main()
