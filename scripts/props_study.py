"""NBA player props on Polymarket US: first look (exploration on the recorded live data).

1. Calibration. For every market, take the pregame quote (last two-sided quote before the
   scheduled start) and, separately, live quotes sampled every 5 minutes of play. Compare the
   mid price with how often YES actually settled true, by price bucket. Report the taker ROI
   of buying YES at the ask and of buying NO at 1 - bid, with fee theta*p*(1-p) per share.
2. Ladder coherence. Markets "Player X N+ points" form ladders (10+, 15+, 20+ ...). A higher
   rung can never be worth more than a lower one. If bid(higher) > ask(lower) + fees, buying
   the lower rung and selling the higher one cannot lose. Count how often that happens.

Settlement comes from data/live/outcomes_cache.json (scripts/paper_report.py). Markets that
are not settled exactly 0 or 1 (voided, e.g. player did not play) are dropped.
Game-clustered bootstrap for CIs (props in one game share the game).
Usage: props_study.py data/live
"""
import sys, json, re
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "scripts"))
from paper_report import load

root = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "data/live")
rng = np.random.default_rng(0)
NB = 4000
BINS = [0, .05, .1, .2, .35, .5, .65, .8, .9, .95, 1.0001]


def boot_ratio(num, den, g):
    d = pd.DataFrame({"a": num, "b": den, "g": g}).groupby("g")[["a", "b"]].sum()
    a, b, n = d.a.values, d.b.values, len(d)
    if n < 5:
        return np.nan, np.nan, np.nan
    st = np.empty(NB)
    for i in range(0, NB, 500):
        idx = rng.integers(0, n, size=(500, n))
        st[i:i + 500] = a[idx].sum(1) / b[idx].sum(1)
    return a.sum() / b.sum(), np.quantile(st, .025), np.quantile(st, .975)


def main():
    q = load(root, "pm_quotes")
    q = q[q.event.str.startswith("nba-") & q.type.str.startswith("basketball_")].copy()
    ev = load(root, "pm_events").sort_values("ts")
    start = pd.to_datetime(ev.groupby("event").start.first(), utc=True)
    live_rows = ev[ev.period.str.match(r"^(Q\d|OT\d?|End|Half)", na=False)]
    live_span = live_rows.groupby("event").ts.agg(["min", "max"])
    y = {m: v for e in json.loads((root / "outcomes_cache.json").read_text()).values() for m, v in e.items()}
    q["y"] = q.market.map(y)
    q = q[q.y.isin([0.0, 1.0]) & q.bid.notna() & q.ask.notna() & (q.ask > q.bid)]
    q["mid"] = (q.bid + q.ask) / 2
    q["kind"] = np.where(q.type.str.contains("_player_"), "player prop", "team/game")
    q = q.sort_values("ts")

    # --- 1. calibration ---
    q["start"] = q.event.map(start)
    pre = q[q.ts < q.start].groupby("market").tail(1).assign(phase="pregame")
    lv = q.merge(live_span, left_on="event", right_index=True)
    lv = lv[(lv.ts >= lv["min"]) & (lv.ts <= lv["max"])]
    lv["slot"] = lv.ts.dt.floor("5min")
    lv = lv.groupby(["market", "slot"]).tail(1).assign(phase="live")
    cal = pd.concat([pre, lv], ignore_index=True)
    cal = cal[(cal.ask - cal.bid) <= 0.10]
    th = cal.fee_coef.fillna(0.11)
    cal["buy_pnl"] = cal.y - cal.ask - th * cal.ask * (1 - cal.ask)
    nb = 1 - cal.bid
    cal["sell_pnl"] = (1 - cal.y) - nb - th * nb * (1 - nb)
    cal["bin"] = pd.cut(cal.mid, BINS)
    rows = []
    for (kind, ph, b), d in cal.groupby(["kind", "phase", "bin"], observed=True):
        if len(d) < 30:
            continue
        r_b = boot_ratio(d.buy_pnl.values, d.ask.values, d.event.values)
        r_s = boot_ratio(d.sell_pnl.values, (1 - d.bid).values, d.event.values)
        rows.append(dict(kind=kind, phase=ph, bin=str(b), n=len(d), games=d.event.nunique(),
                         mid=d.mid.mean(), won=d.y.mean(), width=(d.ask - d.bid).median(),
                         buy_yes_roi="%+.3f [%+.3f,%+.3f]" % r_b, buy_no_roi="%+.3f [%+.3f,%+.3f]" % r_s))
    C = pd.DataFrame(rows)
    C.to_csv(ROOT / "reports/props_calibration.csv", index=False)
    with pd.option_context("display.width", 250):
        print(C.round(3).to_string(index=False))

    # --- 2. ladders ---
    # Use the raw stream (one-sided and empty books included): a rung that has already
    # settled, or lost its quotes, must not keep its old price. A quote counts only while its
    # market is open and its last update is under 11 minutes old (full snapshots every 10).
    raw = load(root, "pm_quotes")
    raw = raw[raw.event.str.startswith("nba-") & raw.type.str.contains("_player_")].copy()
    m = raw.market.str.extract(r"^(?P<base>.+)-gte(?P<k>\d+)$")
    raw = raw.join(m).dropna(subset=["base"]).sort_values("ts")
    raw["k"] = raw.k.astype(int)
    raw["open"] = (raw.status == "MARKET_STATUS_OPEN") & ~raw.closed.fillna(False).astype(bool)
    hits, n_lad = [], 0
    for base, d in raw.groupby("base"):
        ks = sorted(d.k.unique())
        if len(ks) < 2:
            continue
        n_lad += 1
        st = {}
        best = {}
        # apply every update of one poll before checking (rows of a poll share its timestamp)
        for ts, grp in d.groupby("ts", sort=True):
            for r in grp.itertuples(index=False):
                st[r.k] = (r.ts, r.bid if r.open else np.nan, r.ask if r.open else np.nan)
            for lo, hi in zip(ks[:-1], ks[1:]):
                if lo not in st or hi not in st:
                    continue
                (t1, _, a), (t2, b, _) = st[lo], st[hi]
                if ts - min(t1, t2) > pd.Timedelta(minutes=11) or not (a == a and b == b):
                    continue
                edge = b - a - 0.11 * (a * (1 - a) + b * (1 - b))
                if edge > 0:
                    h = best.setdefault((lo, hi), dict(base=base, lo=lo, hi=hi, n=0, first=ts, max_edge=0))
                    h["n"] += 1; h["max_edge"] = max(h["max_edge"], edge)
                    h["ask_lo"], h["bid_hi"] = a, b
        hits += list(best.values())
    H = pd.DataFrame(hits)
    print("\nLadder violations (bid of higher rung > ask of lower rung + fees), both quotes live:")
    if H.empty:
        print("  none in %d ladders" % n_lad)
    else:
        H.to_csv(ROOT / "reports/props_ladder_violations.csv", index=False)
        print("  ladders with a violation: %d of %d; median max edge %.3f; max %.3f" % (
            H.base.nunique(), n_lad, H.max_edge.median(), H.max_edge.max()))
        print(H.sort_values("max_edge", ascending=False).head(12).to_string(index=False))

if __name__ == "__main__":
    main()
