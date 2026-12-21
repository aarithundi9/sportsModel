"""Execution robustness for B1/B2 primary configs.

The trade-based fill ("first real taker print on our side after the decision")
may be optimistic: that print can be someone sniping a stale quote after new
information. Here each entry is re-priced at the QUOTED price at decision time
t0 from Kalshi 1-minute candles:
  quote      : ask (YES) / 1-bid (NO) at close of the last full minute before t0
  quote_worst: worst ask (high) / worst 1-bid (low) during the minute containing t0
plus +1c / +2c slippage on the trade-based fill. Taker fees throughout.
Usage: reprice_quotes.py nba|nfl"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from sportsmodel.backtest.fees import fee_per_contract, TAKER
from sportsmodel.backtest.bootstrap import cluster_ratio, fair_price_null
OUT = ROOT / "reports"; CAN = ROOT / "data" / "candles"
lg = sys.argv[1]
PRIMARY_LAG = 30 if lg == "nba" else 60
B2_D = 20 if lg == "nba" else 17
B1_CFG = [(180, 10), (360, 10)] if lg == "nba" else [(240, 9), (480, 9)]
_cache = {}


def candles(t):
    if t not in _cache:
        f = CAN / f"{t}.parquet"
        _cache[t] = pd.read_parquet(f).sort_values("end_ts") if f.exists() else None
    return _cache[t]


def quote(t, t0, side):
    c = candles(t)
    if c is None or not len(c):
        return np.nan, np.nan
    ts = t0.timestamp()
    prev = c[c.end_ts <= ts]
    cur = c[c.end_ts > ts].head(1)
    if side == "yes":
        q = prev.ask_close.dropna().iloc[-1] if len(prev.ask_close.dropna()) else np.nan
        qw = cur.ask_high.iloc[0] if len(cur) and pd.notna(cur.ask_high.iloc[0]) else q
    else:
        b = prev.bid_close.dropna()
        q = 1 - b.iloc[-1] if len(b) else np.nan
        qw = 1 - cur.bid_low.iloc[0] if len(cur) and pd.notna(cur.bid_low.iloc[0]) else q
    return q, max(q, qw) if pd.notna(qw) else q


def pnl(q, o):
    q = np.asarray(q, float)
    ok = (q > 0) & (q < 1)
    out = np.full(len(q), np.nan)
    out[ok] = 100 / q[ok] * (o[ok] - q[ok] - fee_per_contract(q[ok], TAKER))
    return out


def evaluate(e, keys, label):
    rows = []
    e = e.copy()
    qs = [quote(t, t0, s) for t, t0, s in zip(e.ticker, e.t0, e.side)]
    e["q_quote"] = [a for a, b in qs]; e["q_worst"] = [b for a, b in qs]
    o = e.o.values
    e["pnl_quote"] = pnl(e.q_quote.values, o); e["pnl_worst"] = pnl(e.q_worst.values, o)
    e["pnl_slip1"] = pnl(np.minimum(e.q.values + .01, .99), o); e["pnl_slip2"] = pnl(np.minimum(e.q.values + .02, .99), o)
    for kv, g in e.groupby(keys):
        r = dict(zip(keys, kv if isinstance(kv, tuple) else (kv,)))
        r["n"] = len(g); r["quote_coverage"] = g.q_quote.notna().mean()
        r["avg_q_trade"] = g.q.mean(); r["avg_q_quote"] = g.q_quote.mean()
        for col in ["pnl", "pnl_slip1", "pnl_slip2", "pnl_quote", "pnl_worst"]:
            gg = g.dropna(subset=[col]).assign(cost=100.0)
            b = cluster_ratio(gg, col, "cost", seed=21)
            r[f"{col}_roi"] = b["point"]; r[f"{col}_lo"] = b["lo"]; r[f"{col}_hi"] = b["hi"]
        rows.append(r)
    return pd.DataFrame(rows), e


b2 = pd.read_parquet(OUT / f"b2_entries_{lg}.parquet")
b2 = b2[(b2.lag == PRIMARY_LAG) & (b2.D == B2_D)]
REL = [-np.inf, -10, -5, 0, 5, 10, np.inf]
b2["rel_bin"] = pd.cut(b2.rel, REL).astype(str)
b2.loc[b2.team_grp == "trailer", "rel_bin"] = "trailer_rungs"
s2, e2 = evaluate(b2, ["sample", "side", "rel_bin"], "B2")
s2.insert(0, "league", lg)
s2.to_csv(OUT / f"b2_execution_robustness_{lg}.csv", index=False)
e2.to_parquet(OUT / f"b2_entries_repriced_{lg}.parquet")

b1 = pd.read_parquet(OUT / f"b1_entries_{lg}.parquet")
b1 = b1[(b1.lag == PRIMARY_LAG) & b1[["T", "D"]].apply(tuple, axis=1).isin(B1_CFG)].copy()
b1["side"] = np.where(b1.via == "leader_yes", "yes", "no")
s1, e1 = evaluate(b1, ["sample", "T", "D"], "B1")
s1.insert(0, "league", lg)
s1.to_csv(OUT / f"b1_execution_robustness_{lg}.csv", index=False)
print(s2.round(4).to_string()); print(s1.round(4).to_string())
