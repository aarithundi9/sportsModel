"""Paper-trading results, scored the same way as scripts/paper_report.py.

Settlement comes from Polymarket's own resolved outcomes, cached in $SM_LIVE/outcomes_cache.json.
Games that have finished but are missing from the cache are fetched (at most once per 10 minutes
per game) from the public gateway.
"""
from __future__ import annotations
import json, threading, time
import numpy as np
import pandas as pd
import requests
from . import store as S
from .games import game_list

PM = "https://gateway.polymarket.us/v1"
STRATS = {
    "S1": dict(origin=dict(id="A1-maker", title="Longshot maker fade, in-game", report="REPORT.md"), name="Maker longshot fade", desc="Rest orders 1¢ behind the best price, selling 2–10¢ longshots on in-game moneylines, spreads and totals."),
    "S1b": dict(origin=dict(id="A1-maker", title="Longshot maker fade, in-game", report="REPORT.md"), name="Longshot fade, capped", desc="S1 with at most 2 orders per ladder per game (e.g. 2 of the 'over' totals), to limit correlated losses. From 2026-12-28."),
    "S1s": dict(origin=dict(id="S1-select", title="Picking games for the longshot fade", report="SELECTION.md"), name="Longshot fade, spreads only", desc="S1's orders on spread markets only (no moneylines or totals), counted from 2026-12-30 ET. Kalshi history was positive on spreads in every season, not on moneylines."),
    "S2": dict(origin=dict(id="B1", title="Buy the NBA leader late", report="REPORT.md"), name="NBA late leader", desc="Buy the leader's moneyline with ≤3 min left in Q4 and a 10+ point lead."),
    "S2m": dict(origin=dict(id="S2-history", title="Late leader on 10 pre-Kalshi seasons", report="SELECTION.md"), name="Late leader, model-cheap only", desc="S2's entries where the frozen 10-season blown-lead model says the price is below fair value after fees, counted from 2026-12-31 01:00 UTC."),
    "S3": dict(origin=dict(id="S3", title="NFL cross-venue taker", report="PREREG_PAPER.md"), name="NFL cross-venue", desc="Buy on Polymarket when it is ≥2¢ plus fee below the Kalshi mid, in-game."),
    "S4": dict(origin=dict(id="Props", title="NBA player props: calibration and ladders", report="PROPS.md"), name="Player-points under (maker)", desc="Rest orders selling the over on NBA player points props, from 1 h before tip through the game."),
    "S4p": dict(origin=dict(id="S4-diag", title="Why S4 is losing: a diagnosis", report="S4_DIAGNOSIS.md"), name="Player-points under, pre-tip only", desc="S4's fills before tip-off only, as if every order were cancelled at tip. In-game fills lost to price jumps after baskets. Counted from 2026-12-31 20:00 UTC."),
}
TARGET_GAMES = 150
SHADOW = {"S1b", "S1s", "S2m", "S4p"}   # variants that repeat another strategy's trades: left out of totals
S1S_FROM = pd.Timestamp("2026-12-30 05:00", tz="UTC")   # 2026-12-30 00:00 ET (PREREG_PAPER.md)


S2M_FROM = pd.Timestamp("2026-12-31 01:00", tz="UTC")   # PREREG_PAPER.md, S2m
S4P_FROM = pd.Timestamp("2026-12-31 20:00", tz="UTC")   # PREREG_PAPER.md, S4p


def _s2m_edge(info: str, cost_ps: float, fee_ps: float) -> float:
    """Frozen Study 5 model: fair = 1 - logistic(-5.172 - 0.622 lead + 0.043 secs)."""
    try:
        d = json.loads(info)
        z = -5.172 - 0.622 * float(d["lead"]) + 0.043 * float(d["secs"])
    except (TypeError, ValueError, KeyError):
        return np.nan
    return 1 - 1 / (1 + np.exp(-z)) - cost_ps - fee_ps


def _s1s_ids() -> set:
    """S1 orders that count for S1s: spread markets, placed on or after S1S_FROM."""
    o = S.stream("paper_orders", "id, market, ts", "WHERE action = 'place' AND strat = 'S1'")
    if o.empty:
        return set()
    return set(o[o.market.str.startswith("asc-") & (o.ts >= S1S_FROM)].id)
_fetch_lock, _last_fetch = threading.Lock(), {}


def _fetch_outcome(ev: str):
    """{market slug: 1.0 / 0.0 / None} for one Polymarket event, or None if the request failed."""
    try:
        r = requests.get(f"{PM}/events/slug/{ev}", timeout=10)
        e = r.json().get("event", {}) if r.ok else {}
    except (requests.RequestException, ValueError):
        return None
    res = {}
    for m in e.get("markets") or []:
        y = None
        if m.get("status") == "MARKET_STATUS_RESOLVED":
            try:
                y = float(json.loads(m.get("outcomePrices") or "[]")[0])
            except (ValueError, IndexError, TypeError):
                pass
        res[m["slug"]] = y
    return res


def outcomes(events: list[str]) -> dict:
    path = S.LIVE / "outcomes_cache.json"
    with _fetch_lock:
        c = json.loads(path.read_text()) if path.exists() else {}
        done = set(game_list().query("finished").event) if events else set()
        todo = [ev for ev in events
                if not (ev in c and all(v is not None for v in c[ev].values()))
                and ev in done and time.time() - _last_fetch.get(ev, 0) >= 600]
        if todo:
            from concurrent.futures import ThreadPoolExecutor
            for ev in todo:
                _last_fetch[ev] = time.time()
            with ThreadPoolExecutor(16) as ex:
                got = dict(zip(todo, ex.map(_fetch_outcome, todo)))
            got = {k: v for k, v in got.items() if v is not None}
            if got:
                c.update(got)
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(c))
                tmp.replace(path)
                S.share(path)
    return {m: y for e in c.values() for m, y in e.items()}


@S.cached("paper_fills", "paper_orders", "pm_events")
def fills() -> pd.DataFrame:
    f = S.stream("paper_fills")
    if f.empty:
        return f
    f = f[f.qty > 0]
    y = outcomes(sorted(f.event.unique()))
    f["y"] = f.market.map(y)
    f.loc[~f.y.isin([0.0, 1.0]), "y"] = np.nan
    f["cost"] = f.qty * f.cost_ps
    f["payout"] = np.where(f.side == "buy", f.qty * f.y, f.qty * (1 - f.y))
    f["pnl"] = f.payout - f.cost - f.fee
    g = game_list().set_index("event")
    f["start"] = f.event.map(g["start"])
    f["matchup"] = f.event.map(g["matchup"])
    f["league"] = f.event.str[:3]
    s1s = f[(f.strat == "S1") & f.order.isin(_s1s_ids())].assign(strat="S1s")
    s2 = f[(f.strat == "S2") & (f.ts >= S2M_FROM)]
    if len(s2):
        e = [_s2m_edge(i, c, fe / q) for i, c, fe, q in zip(s2["info"], s2.cost_ps, s2.fee, s2.qty)]
        s2 = s2[np.array(e) > 0]
    st = pd.to_datetime(f["start"], utc=True)
    s4p = f[(f.strat == "S4") & (f.ts >= S4P_FROM) & st.notna() & (f.ts < st)].assign(strat="S4p")
    return pd.concat([f, s1s, s2.assign(strat="S2m"), s4p], ignore_index=True).sort_values("ts")


def _boot(g: pd.DataFrame, B=4000, seed=7):
    if len(g) < 3:
        return None, None
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(g), (B, len(g)))
    r = g.pnl.values[idx].sum(1) / g.cost.values[idx].sum(1)
    return float(np.percentile(r, 2.5)), float(np.percentile(r, 97.5))


@S.cached("paper_fills", "paper_orders", "pm_quotes", ttl=120)
def adverse(strat: str) -> dict:
    f = fills()
    if f.empty:
        return {}
    s = f[f.strat == strat].dropna(subset=["mid"])
    if s.empty:
        return {}
    mk = list(s.market.unique())
    q = S.stream("pm_quotes", "ts, market, bid, ask", "WHERE market IN (SELECT unnest(?)) AND bid IS NOT NULL AND ask IS NOT NULL", [mk])
    if q.empty:
        return {}
    q["mid"] = (q.bid + q.ask) / 2
    q = q.sort_values("ts")
    out = {}
    for h in (1, 5, 15):
        t = s.assign(tq=s.ts + pd.Timedelta(minutes=h)).sort_values("tq")
        m = pd.merge_asof(t, q[["ts", "market", "mid"]].rename(columns={"ts": "tq", "mid": "mid_h"}),
                          on="tq", by="market", direction="backward")
        mv = np.where(m.side == "buy", m.mid_h - m.mid, m.mid - m.mid_h)
        out[f"{h}m"] = None if np.all(np.isnan(mv)) else round(float(np.nanmean(mv)), 4)
    return out


def summary() -> list[dict]:
    f = fills()
    orders = S.stream("paper_orders", "strat, action")
    out = []
    for k, meta in STRATS.items():
        d = f[f.strat == k] if not f.empty else f
        settled = d.dropna(subset=["y"]) if not d.empty else d
        g = settled.groupby("event").agg(pnl=("pnl", "sum"), cost=("cost", "sum")) if not settled.empty else pd.DataFrame()
        roi = float(g.pnl.sum() / g.cost.sum()) if len(g) and g.cost.sum() else None
        lo, hi = _boot(g) if len(g) else (None, None)
        t = None
        if len(g) >= 3:
            r = g.pnl / g.cost
            sd = r.std(ddof=1)
            t = float(r.mean() / (sd / np.sqrt(len(r)))) if sd > 0 else None
        placed = (len(_s1s_ids()) if k == "S1s" else len(d) if k in ("S2m", "S4p") else
                  int(((orders.strat == k) & (orders.action == "place")).sum()) if not orders.empty else 0)
        out.append(dict(strat=k, **meta, placed=placed, fills=int(len(d)), settled_fills=int(len(settled)),
                        games=int(len(g)), target_games=TARGET_GAMES,
                        paid=float(g.cost.sum()) if len(g) else 0.0, pnl=float(g.pnl.sum()) if len(g) else 0.0,
                        roi=roi, ci_lo=lo, ci_hi=hi, t=t,
                        open_pnl_fills=int(d.y.isna().sum()) if not d.empty else 0,
                        win_rate=float((settled.pnl > 0).mean()) if len(settled) else None,
                        adverse=adverse(k) if k in ("S1", "S1b", "S1s", "S4", "S4p") else {}))
    return out


def equity() -> list[dict]:
    """Cumulative P&L per strategy, one point per settled game in order of start time."""
    f = fills()
    if f.empty:
        return []
    s = f.dropna(subset=["y"])
    g = s.groupby(["event", "strat"]).agg(pnl=("pnl", "sum"), start=("start", "first"), matchup=("matchup", "first")).reset_index()
    g = g.sort_values(["start", "event"])
    wide = g.pivot_table(index=["start", "event", "matchup"], columns="strat", values="pnl", aggfunc="sum").fillna(0)
    wide = wide.sort_index().cumsum().reset_index()
    wide["total"] = wide[[c for c in STRATS if c in wide and c not in SHADOW]].sum(1)
    return S.records(wide)


def by_game() -> list[dict]:
    f = fills()
    if f.empty:
        return []
    s = f.copy()
    s["settled"] = s.y.notna()
    g = s.groupby(["event", "strat"]).agg(fills=("pnl", "size"), paid=("cost", "sum"), pnl=("pnl", "sum"),
                                          settled=("settled", "all")).reset_index()
    wide = g.pivot_table(index="event", columns="strat", values=["pnl", "fills"], aggfunc="sum")
    wide.columns = [f"{a}_{b}" for a, b in wide.columns]
    wide = wide.reset_index()
    meta = game_list().set_index("event")
    wide["start"] = wide.event.map(meta["start"])
    wide["matchup"] = wide.event.map(meta["matchup"])
    wide["score"] = wide.event.map(meta["score"])
    wide["league"] = wide.event.str[:3]
    wide["settled"] = wide.event.map(g.groupby("event").settled.all())
    wide["pnl_total"] = wide[[c for c in wide if c.startswith("pnl_") and c[4:] not in SHADOW]].sum(1)
    wide["paid_total"] = wide.event.map(g[~g.strat.isin(SHADOW)].groupby("event").paid.sum())
    return S.records(wide.sort_values("start", ascending=False))


def fill_rows(strat: str | None = None, event: str | None = None, limit: int = 500) -> list[dict]:
    f = fills()
    if f.empty:
        return []
    f = f[f.strat == strat] if strat else f[~f.strat.isin(["S1s", "S2m", "S4p"])]   # these rows repeat S1's / S2's own fills
    if event:
        f = f[f.event == event]
    cols = ["ts", "strat", "event", "matchup", "market", "side", "px", "qty", "cost", "fee", "how", "y", "pnl"]
    return S.records(f.sort_values("ts", ascending=False)[cols].head(limit))
