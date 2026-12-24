"""Score the live paper trades (reports/PREREG_PAPER.md).

Input: a local copy of the recorder's output, e.g.
  gcloud storage rsync -r gs://BUCKET/live data/live
Usage: python scripts/paper_report.py data/live
Settles every filled market from Polymarket's own resolved outcome (public endpoint),
then reports per strategy: fills, $ paid, P&L, ROI with a game-clustered bootstrap 95% CI,
and for S1 the adverse selection (YES mid move against us 1/5/15 min after each fill).
"""
import glob, json, sys
from pathlib import Path
import numpy as np
import pandas as pd
import requests

PM = "https://gateway.polymarket.us/v1"
B = 5000
rng = np.random.default_rng(7)


def load(root, stream):
    f = glob.glob(str(Path(root) / stream / "*" / "*.parquet"))
    return pd.concat((pd.read_parquet(x) for x in f), ignore_index=True) if f else pd.DataFrame()


def outcomes(events, cache: Path):
    c = json.loads(cache.read_text()) if cache.exists() else {}
    for ev in events:
        if ev in c and all(v is not None for v in c[ev].values()):
            continue
        r = requests.get(f"{PM}/events/slug/{ev}", timeout=30)
        e = r.json().get("event", {}) if r.ok else {}
        res = {}
        for m in e.get("markets") or []:
            y = None
            if m.get("status") == "MARKET_STATUS_RESOLVED":
                try:
                    y = float(json.loads(m.get("outcomePrices") or "[]")[0])
                except (ValueError, IndexError, TypeError):
                    pass
            res[m["slug"]] = y
        c[ev] = res
    cache.write_text(json.dumps(c))
    return {m: y for ev in c.values() for m, y in ev.items()}


def boot_roi(d):
    g = d.groupby("event").agg(pnl=("pnl", "sum"), cost=("cost", "sum"))
    if len(g) < 2:
        return np.nan, np.nan
    idx = rng.integers(0, len(g), (B, len(g)))
    r = g.pnl.values[idx].sum(1) / g.cost.values[idx].sum(1)
    return np.percentile(r, 2.5), np.percentile(r, 97.5)


def main(root):
    f = load(root, "paper_fills")
    if f.empty:
        print("no fills yet"); return
    y = outcomes(sorted(f.event.unique()), Path(root) / "outcomes_cache.json")
    f["y"] = f.market.map(y)
    f = f.dropna(subset=["y"]).copy()
    # side refers to YES: buy YES pays px, wins y; sell YES = buy NO at 1-px, wins 1-y
    f["cost"] = f.qty * f.cost_ps
    f["payout"] = np.where(f.side == "buy", f.qty * f.y, f.qty * (1 - f.y))
    f["pnl"] = f.payout - f.cost - f.fee
    rows = []
    for s, d in f.groupby("strat"):
        lo, hi = boot_roi(d)
        rows.append(dict(strat=s, fills=len(d), games=d.event.nunique(), paid=d.cost.sum(),
                         pnl=d.pnl.sum(), roi=d.pnl.sum() / d.cost.sum(), ci_lo=lo, ci_hi=hi))
    print(pd.DataFrame(rows).round(4).to_string(index=False))
    q = load(root, "pm_quotes")
    s1 = f[f.strat == "S1"]
    if q.empty or s1.empty:
        return
    q = q.dropna(subset=["bid", "ask"]).assign(mid=lambda x: (x.bid + x.ask) / 2).sort_values("ts")
    out = {}
    for h in (1, 5, 15):
        t = s1.assign(tq=s1.ts + pd.Timedelta(minutes=h)).sort_values("tq")
        m = pd.merge_asof(t, q[["ts", "market", "mid"]].rename(columns={"ts": "tq", "mid": "mid_h"}),
                          on="tq", by="market", direction="backward")
        # positive = moved in our favour (we hold YES if buy, NO if sell)
        mv = np.where(m.side == "buy", m.mid_h - m.mid, m.mid - m.mid_h)
        out[f"{h}m"] = np.nanmean(mv)
    print("S1 mean mid move after fill (positive = in our favour):", {k: round(v, 4) for k, v in out.items()})


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/live")
