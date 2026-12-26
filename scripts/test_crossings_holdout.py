"""One-shot holdout tests C1 and C2 from reports/PREREG_FV_UPGRADE.md (NBA, Bonferroni over 2,
so 97.5% CIs). Definitions are identical to scripts/explore_crossings.py."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "scripts"))
from explore_crossings import crossings, PULL

NB = 10_000
rng = np.random.default_rng(1)


def boot(v, g, alpha=0.025):
    d = pd.DataFrame({"v": v, "g": g}).dropna().groupby("g").v.agg(["sum", "size"])
    a, b, n = d["sum"].values, d["size"].values, len(d)
    st = np.empty(NB)
    for i in range(0, NB, 500):
        idx = rng.integers(0, n, size=(500, n))
        st[i:i + 500] = a[idx].sum(1) / b[idx].sum(1)
    return a.sum() / b.sum(), np.quantile(st, alpha / 2), np.quantile(st, 1 - alpha / 2), n


m = pd.read_parquet(ROOT / "data/model/nba_minutes_holdout.parquet")
m = m[m.secs_left.notna()]
c1, c2 = [], []
for g, d in m.groupby("game", sort=False):
    p = d.p.values; y = d.y.iloc[0]; sl = d.secs_left.values; ot = d.ot.values
    dp = np.diff(p, prepend=np.nan)
    for i in np.where(np.abs(dp) >= 0.12)[0]:
        if not (0.05 <= p[i] <= 0.95) or (sl[i] <= 0 and ot[i] == 0) or i + 1 >= len(p):
            continue
        c1.append((g, np.sign(dp[i]) * (y - p[i + 1])))
    for i, s in crossings(p):
        k = i + 1
        if k >= len(p):
            continue
        f = s * (p[k:] - 0.5) + 0.5
        if f[0] <= 0.5 or f[0] >= PULL:
            continue
        hit = np.where((f <= 0.5) | (f >= PULL))[0]
        fs = f[hit[0]] if len(hit) else (y if s == 1 else 1 - y)
        c2.append((g, fs - f[0]))
C1 = pd.DataFrame(c1, columns=["g", "v"]); C2 = pd.DataFrame(c2, columns=["g", "v"])
print("holdout NBA games", m.game.nunique())
for nm, df in (("C1 jumps>=12c edge from p[t+1]", C1), ("C2 pull-away from +1 min", C2)):
    pt, lo, hi, n = boot(df.v.values, df.g.values)
    print("%s: %+.4f  97.5%% CI [%+.4f, %+.4f]  events %d games %d -> %s" % (
        nm, pt, lo, hi, len(df), n, "PASS" if lo > 0 else "FAIL"))
