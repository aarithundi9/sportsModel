"""Recorded games: list, and a per-game timeline (prices on both venues, score, paper trades)."""
from __future__ import annotations
import re
import numpy as np
import pandas as pd
from . import store as S

GAME = re.compile(r"^(nba|nfl)-([a-z]+)-([a-z]+)-(\d{4})-(\d{2})-(\d{2})$")
# Polymarket / Kalshi codes -> ESPN codes (lower case)
CODE = {"pho": "phx", "uta": "utah", "was": "wsh", "jac": "jax", "gsw": "gs", "nyk": "ny", "sas": "sa",
        "nop": "no", "la": "lar"}
MON = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def norm(c: str | None) -> str:
    c = (c or "").lower()
    return CODE.get(c, c)


@S.cached("pm_events", "espn", ttl=60)
def game_list() -> pd.DataFrame:
    e = S.stream("pm_events", "event, ts, period, closed, start")
    if e.empty:
        return pd.DataFrame(columns=["event", "league", "away", "home", "matchup", "start", "period", "finished", "score"])
    e = e[e.event.str.match(GAME.pattern) & ~e.event.str.contains(r"-lead-|-pts-", regex=True)]
    e = e.sort_values("ts")
    g = e.groupby("event").agg(start=("start", "first"), period=("period", "last"), closed=("closed", "last"),
                               last_seen=("ts", "last")).reset_index()
    p = g.event.str.extract(GAME.pattern)
    g["league"], g["away"], g["home"] = p[0], p[1], p[2]
    g["matchup"] = g.away.str.upper() + " @ " + g.home.str.upper()
    g["start"] = pd.to_datetime(g.start, utc=True)
    g["finished"] = (g.period == "FT") | g.closed.fillna(False).astype(bool)
    g["live"] = ~g.finished & g.period.fillna("").str.match(r"^(Q\d|OT|End|Half|H\d)")
    # final / latest score from ESPN
    # one row per score line seen in play, with when it was first and last seen: ~1000x fewer rows
    es = S.stream("espn", "league, home, away, home_score, away_score, min(ts) AS t0, max(ts) AS t1",
                  "WHERE state IN ('in', 'post') GROUP BY league, home, away, home_score, away_score")
    g["score"] = None
    g["home_score"] = np.nan
    g["away_score"] = np.nan
    if not es.empty:
        es["h"], es["a"] = es.home.map(norm), es.away.map(norm)
        for i, r in g.iterrows():
            lo, hi = r.start - pd.Timedelta(hours=2), r.start + pd.Timedelta(hours=7)
            m = es[(es.league == r.league) & (es.h == norm(r.home)) & (es.a == norm(r.away))
                   & (es.t0 <= hi) & (es.t1 >= lo)]
            if len(m):
                last = m.loc[m.t1.clip(upper=hi).idxmax()]   # the line seen last inside the window
                try:
                    hs, as_ = float(last.home_score), float(last.away_score)
                except (TypeError, ValueError):
                    continue
                g.at[i, "home_score"], g.at[i, "away_score"] = hs, as_
                g.at[i, "score"] = f"{int(as_)}–{int(hs)}"
    return g.sort_values("start", ascending=False).reset_index(drop=True)


_MODELS: dict = {}


def model_prob(lg: str, sc: pd.DataFrame, pm: pd.DataFrame, ka: pd.DataFrame, start) -> pd.Series:
    """In-game fair value for the away team: the margin model (sportsmodel/fairvalue/margin.py,
    parameters fit on the discovery seasons), anchored on the market's last pregame price."""
    import json
    from sportsmodel.fairvalue.margin import MarginModel
    if lg not in _MODELS:
        f = S.DATA / "model" / f"{lg}_margin_params.json"
        _MODELS[lg] = MarginModel(**json.loads(f.read_text())) if f.exists() else None
    mdl = _MODELS[lg]
    if mdl is None or sc.empty or not start:
        return pd.Series(np.nan, index=sc.index)
    st = pd.Timestamp(start)
    pre = None
    for df, col in ((pm, "pm"), (ka, "kalshi")):
        if len(df):
            w = df[(df.ts < st) & (df.ts >= st - pd.Timedelta(minutes=30))]
            if len(w):
                pre = float(w[col].median())
                break
    if pre is None:
        return pd.Series(np.nan, index=sc.index)
    q = 720 if lg == "nba" else 900
    per = pd.to_numeric(sc.period, errors="coerce")
    secs = np.where(per <= 4, (4 - per) * q + sc.clock.fillna(0), 0).clip(0)
    return pd.Series(mdl.p_over(sc.margin.values, secs, mdl.d_from_p(pre)), index=sc.index).round(4)


def kalshi_event(lg: str, away: str, home: str, y: str, mo: str, d: str) -> str:
    return f"KX{lg.upper()}GAME-{y[2:]}{MON[int(mo) - 1]}{d}"


def timeline(event: str) -> dict:
    m = GAME.match(event)
    if not m:
        return {}
    lg, away, home, y, mo, d = m.groups()
    g = game_list()
    meta = g[g.event == event]
    meta = S.records(meta)[0] if len(meta) else dict(event=event, league=lg, matchup=f"{away.upper()} @ {home.upper()}")

    # Polymarket moneyline (YES = first team in the slug = away team)
    ml = S.stream("pm_quotes", "ts, market, type, bid, ask",
                  "WHERE event = ? AND (type LIKE '%full_game_winner' OR type LIKE '%moneyline')", [event])
    pm = pd.DataFrame()
    if not ml.empty:
        mk = ml.market.iloc[-1]
        bk = S.stream("pm_book", "ts, bid_px1 AS bid, ask_px1 AS ask", "WHERE market = ?", [mk])
        pm = pd.concat([ml[["ts", "bid", "ask"]], bk]).dropna(subset=["bid", "ask"]).sort_values("ts")
        pm["pm"] = (pm.bid + pm.ask) / 2
        meta["ml_market"] = mk

    # Kalshi: the away team's market
    kp = kalshi_event(lg, away, home, y, mo, d)
    k = S.stream("kalshi", "ts, event, ticker, yes_bid, yes_ask", "WHERE event LIKE ?", [kp + "%"])
    ka = pd.DataFrame()
    if not k.empty:
        k["team"] = k.ticker.str.rsplit("-", n=1).str[-1].map(norm)
        ev_ok = k.groupby("event").team.agg(set)
        evs = [e for e, t in ev_ok.items() if {norm(away), norm(home)} <= t]
        k = k[k.event.isin(evs)]
        a = k[k.team == norm(away)].dropna(subset=["yes_bid", "yes_ask"])
        h = k[k.team == norm(home)].dropna(subset=["yes_bid", "yes_ask"])
        if len(a):
            ka = a.assign(kalshi=(a.yes_bid + a.yes_ask) / 2)[["ts", "kalshi"]]
        elif len(h):
            ka = h.assign(kalshi=1 - (h.yes_bid + h.yes_ask) / 2)[["ts", "kalshi"]]

    # ESPN score
    es = S.stream("espn", "ts, league, home, away, home_score, away_score, state, period, clock",
                  "WHERE league = ?", [lg])
    sc = pd.DataFrame()
    if not es.empty:
        es = es[(es.home.map(norm) == norm(home)) & (es.away.map(norm) == norm(away))]
        if meta.get("start"):
            st = pd.Timestamp(meta["start"])
            es = es[(es.ts >= st - pd.Timedelta(hours=2)) & (es.ts <= st + pd.Timedelta(hours=7))]
        es = es[es.state == "in"].copy()
        for c in ("home_score", "away_score", "clock"):
            es[c] = pd.to_numeric(es[c], errors="coerce")
        es["margin"] = es.away_score - es.home_score
        sc = es.drop_duplicates(["home_score", "away_score", "period"]).sort_values("ts")[
            ["ts", "period", "clock", "away_score", "home_score", "margin"]]
        sc["model"] = model_prob(lg, sc, pm, ka, meta.get("start"))

    # merge prices on a 30 s grid for charting
    series = []
    frames = [x.set_index("ts")[[c]] for x, c in ((pm, "pm"), (ka, "kalshi")) if len(x)]
    if frames:
        allp = pd.concat(frames).sort_index()
        if meta.get("start"):
            allp = allp[allp.index >= pd.Timestamp(meta["start"]) - pd.Timedelta(minutes=60)]
        if len(sc):
            allp = allp[allp.index <= sc.ts.max() + pd.Timedelta(minutes=3)]
        grid = allp.resample("30s").last().ffill()
        if len(sc):
            s2 = sc.set_index("ts")[["margin", "away_score", "home_score", "period", "model"]].resample("30s").last().ffill()
            grid = grid.join(s2, how="left").ffill()
        series = S.records(grid.reset_index())

    from .paper import fills
    f = fills()
    fr = f[(f.event == event) & (f.strat != "S1s")] if not f.empty else f
    orders = S.stream("paper_orders", "ts, strat, action, market, side, px, reason", "WHERE market LIKE ?", [f"%{event}%"])
    return dict(meta=meta, series=series, scores=S.records(sc),
                fills=S.records(fr[["ts", "strat", "market", "side", "px", "qty", "cost", "how", "y", "pnl"]]) if len(fr) else [],
                orders=S.records(orders.sort_values("ts")) if len(orders) else [])


def props(event: str, limit: int = 40) -> list[dict]:
    """Biggest movers among the game's player props: first vs last two-sided mid."""
    q = S.stream("pm_quotes", "ts, market, title, type, bid, ask",
                 "WHERE event = ? AND type LIKE '%player%' AND bid IS NOT NULL AND ask IS NOT NULL", [event])
    if q.empty:
        return []
    q = q.sort_values("ts")
    q["mid"] = (q.bid + q.ask) / 2
    a = q.groupby("market").agg(title=("title", "last"), type=("type", "last"), first=("mid", "first"),
                                last=("mid", "last"), n=("mid", "size")).reset_index()
    a["move"] = a["last"] - a["first"]
    from .paper import outcomes
    y = outcomes([event])
    a["result"] = a.market.map(y)
    a = a.reindex(a.move.abs().sort_values(ascending=False).index).head(limit)
    return S.records(a)
