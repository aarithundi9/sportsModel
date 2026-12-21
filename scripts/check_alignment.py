"""Event study: Kalshi moneyline price around ESPN scoring-play wallclock.
If prices move AFTER the ESPN timestamp, ESPN state at time t contains news the
market hasn't priced -> a backtest using contemporaneous state would look ahead."""
import sys, glob
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from sportsmodel.backtest import data as D

league = sys.argv[1] if len(sys.argv) > 1 else "nba"
series = f"KX{league.upper()}GAME"
offs = np.arange(-60, 61, 5)
acc = []
evs = list(D.markets(series)["event_ticker"].unique())
rng = np.random.default_rng(0); rng.shuffle(evs)
n_ev = 0
for ev in evs:
    if n_ev >= 250: break
    r = D.enriched_event(series, league, ev)
    if r is None: continue
    tr, pl, gr = r
    tr = tr[tr.phase == "live"]
    if tr.ticker.nunique() < 1 or len(tr) < 500: continue
    tk = tr.ticker.iloc[0]; t = tr[tr.ticker == tk].sort_values("ts")
    home = bool((t.team_espn == gr["home"]).iloc[0])
    ts = t.ts.values.astype("datetime64[ns]"); px = t.yes_price.values.astype(float)
    pl = pl.copy(); pl["dh"] = pl.home.diff(); pl["da"] = pl.away.diff()
    sc = pl[(pl.dh.fillna(0) != 0) | (pl.da.fillna(0) != 0)]
    sc = sc[(sc.secs_left > 300) & (sc.secs_left < 2600)]  # avoid start/end noise
    for p in sc.itertuples():
        sign = (1 if p.dh > 0 else -1) * (1 if home else -1)
        w = np.datetime64(p.wallclock.tz_convert(None))
        tt = w + (offs * 1e9).astype("timedelta64[ns]")
        i = np.searchsorted(ts, tt, side="right") - 1
        if (i < 0).any(): continue
        pr = px[i]
        acc.append(sign * (pr - pr[0]))
    n_ev += 1
a = np.array(acc)
print(league, "games", n_ev, "scoring plays", len(a))
m = a.mean(0)
for o, v in zip(offs, m):
    print(f"{o:+4d}s {v*100:+.3f}c")
