"""Matchup explorer over ESPN box scores (scripts/collect_boxscores.py).

Players: game logs, averages and how often a line was cleared, overall / recent / against one
opponent. Teams: head-to-head meetings and scoring.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from . import store as S

NBA_STATS = [("pts", "Points"), ("reb", "Rebounds"), ("ast", "Assists"), ("fg3m", "Threes made"),
             ("pra", "Pts + Reb + Ast"), ("stl", "Steals"), ("blk", "Blocks"), ("min", "Minutes")]
NFL_STATS = [("passing_yds", "Passing yards"), ("passing_td", "Passing TDs"), ("rushing_yds", "Rushing yards"),
             ("rushing_car", "Carries"), ("receiving_rec", "Receptions"), ("receiving_yds", "Receiving yards"),
             ("receiving_td", "Receiving TDs"), ("rushing_td", "Rushing TDs")]


@S.cached(S.BOX / "nba_players.parquet", S.BOX / "nfl_players.parquet", ttl=300)
def players(lg: str) -> pd.DataFrame:
    f = S.BOX / f"{lg}_players.parquet"
    if not f.exists():
        return pd.DataFrame()
    p = pd.read_parquet(f)
    p["date"] = pd.to_datetime(p.date, utc=True)
    p = p[~p.dnp.fillna(False).astype(bool)]
    if lg == "nba":
        p = p[p["min"].fillna(0) > 0]
        p["pra"] = p.pts.fillna(0) + p.reb.fillna(0) + p.ast.fillna(0)
    return p.sort_values("date")


@S.cached(S.BOX / "nba_games.parquet", S.BOX / "nfl_games.parquet", ttl=300)
def games(lg: str) -> pd.DataFrame:
    f = S.BOX / f"{lg}_games.parquet"
    if not f.exists():
        return pd.DataFrame()
    g = pd.read_parquet(f).dropna(subset=["home_score", "away_score"])
    g["date"] = pd.to_datetime(g.date, utc=True)
    g["total"] = g.home_score + g.away_score
    return g.sort_values("date")


def season_label(lg, s):
    s = int(s)
    return f"{s - 1}-{str(s)[2:]}" if lg == "nba" else str(s)


def stat_list(lg):
    return [dict(key=k, label=v) for k, v in (NBA_STATS if lg == "nba" else NFL_STATS)]


def search(lg: str, q: str, limit: int = 15) -> list[dict]:
    p = players(lg)
    if p.empty or len(q) < 2:
        return []
    m = p[p.player.str.contains(q, case=False, na=False, regex=False)]
    g = m.groupby("player_id").agg(player=("player", "last"), team=("team", "last"), games=("date", "size"),
                                   last=("date", "max")).reset_index()
    g = g.sort_values(["last", "games"], ascending=False).head(limit)
    return S.records(g)


def _rates(x: pd.Series, line: float | None):
    x = x.dropna()
    out = dict(n=int(len(x)), avg=float(x.mean()) if len(x) else None,
               median=float(x.median()) if len(x) else None)
    if line is not None and len(x):
        out["over"] = int((x > line).sum())
        out["rate"] = float((x > line).mean())
    return out


def player(lg: str, pid: str, stat: str, opp: str | None = None, line: float | None = None) -> dict:
    p = players(lg)
    d = p[p.player_id == str(pid)]
    if d.empty:
        return {}
    if stat not in d:
        d = d.assign(**{stat: np.nan})
    d = d.copy()
    d["season_label"] = d.season.map(lambda s: season_label(lg, s))
    name, team = d.player.iloc[-1], d.team.iloc[-1]
    x = d[stat]
    summ = dict(all=_rates(x, line), last10=_rates(x.tail(10), line), last5=_rates(x.tail(5), line),
                this_season=_rates(d[d.season == d.season.max()][stat], line))
    vs = None
    if opp:
        v = d[d.opp == opp]
        vs = _rates(v[stat], line)
    seasons = d.groupby("season_label")[stat].agg(["mean", "size"]).reset_index().rename(columns={"mean": "avg", "size": "games"})
    opp_tab = d.groupby("opp")[stat].agg(["mean", "size"]).reset_index().rename(columns={"mean": "avg", "size": "games"})
    cols = ["date", "season_label", "team", "opp", "home", stat] + [c for c in ("min", "pts", "reb", "ast", "fg3m") if c in d and c != stat]
    log = d[cols].sort_values("date", ascending=False)
    if opp:
        log = log.assign(vs=log.opp == opp)
    return dict(player=name, team=team, pid=str(pid), stat=stat, opp=opp, line=line, summary=summ, vs=vs,
                seasons=S.records(seasons), by_opp=S.records(opp_tab.sort_values("avg", ascending=False)),
                log=S.records(log.head(400)))


def teams(lg: str) -> list[str]:
    g = games(lg)
    if g.empty:
        return []
    recent = g[g.date >= g.date.max() - pd.Timedelta(days=400)]
    return sorted(set(recent.home) | set(recent.away))


def h2h(lg: str, a: str, b: str, line: float | None = None) -> dict:
    g = games(lg)
    if g.empty:
        return {}
    m = g[((g.home == a) & (g.away == b)) | ((g.home == b) & (g.away == a))].copy()
    m["a_score"] = np.where(m.home == a, m.home_score, m.away_score)
    m["b_score"] = np.where(m.home == a, m.away_score, m.home_score)
    m["margin_a"] = m.a_score - m.b_score
    m["a_home"] = m.home == a
    m["season_label"] = m.season.map(lambda s: season_label(lg, s))
    summ = dict(meetings=int(len(m)), a_wins=int((m.margin_a > 0).sum()), b_wins=int((m.margin_a < 0).sum()),
                avg_total=float(m.total.mean()) if len(m) else None,
                avg_margin_a=float(m.margin_a.mean()) if len(m) else None,
                avg_a=float(m.a_score.mean()) if len(m) else None, avg_b=float(m.b_score.mean()) if len(m) else None)
    if line is not None and len(m):
        summ["over"] = int((m.total > line).sum())
        summ["over_rate"] = float((m.total > line).mean())
    # context: each team's season scoring
    ctx = {}
    for t in (a, b):
        tg = g[(g.home == t) | (g.away == t)]
        tg = tg[tg.season == tg.season.max()] if len(tg) else tg
        pf = np.where(tg.home == t, tg.home_score, tg.away_score)
        pa = np.where(tg.home == t, tg.away_score, tg.home_score)
        ctx[t] = dict(games=int(len(tg)), pts_for=float(np.mean(pf)) if len(tg) else None,
                      pts_against=float(np.mean(pa)) if len(tg) else None,
                      avg_total=float(tg.total.mean()) if len(tg) else None)
    rows = m.sort_values("date", ascending=False)[["date", "season_label", "season_type", "home", "away",
                                                   "home_score", "away_score", "a_score", "b_score", "total", "margin_a"]]
    return dict(a=a, b=b, line=line, summary=summ, context=ctx, meetings=S.records(rows))


def team(lg: str, t: str) -> dict:
    g = games(lg)
    tg = g[(g.home == t) | (g.away == t)].copy()
    if tg.empty:
        return {}
    tg["opp"] = np.where(tg.home == t, tg.away, tg.home)
    tg["pf"] = np.where(tg.home == t, tg.home_score, tg.away_score)
    tg["pa"] = np.where(tg.home == t, tg.away_score, tg.home_score)
    tg["season_label"] = tg.season.map(lambda s: season_label(lg, s))
    seasons = tg.groupby("season_label").agg(games=("pf", "size"), pf=("pf", "mean"), pa=("pa", "mean"),
                                             total=("total", "mean"), wins=("pf", lambda s: 0)).reset_index()
    seasons["wins"] = tg.assign(w=tg.pf > tg.pa).groupby("season_label").w.sum().values
    return dict(team=t, seasons=S.records(seasons),
                games=S.records(tg.sort_values("date", ascending=False)[["date", "season_label", "opp", "pf", "pa", "total"]].head(120)))
