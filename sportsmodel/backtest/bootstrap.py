"""Game-clustered bootstrap.

All Kalshi trades in a game share one outcome (and the two team markets and the
spread ladder are mechanically linked), so the independent unit is the GAME.
We resample games with replacement and recompute the statistic.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

N_BOOT = 10_000


def cluster_ratio(df: pd.DataFrame, num: str, den: str, cluster: str = "event",
                  n_boot: int = N_BOOT, seed: int = 0) -> dict:
    """Bootstrap Σnum/Σden with resampling of clusters. Returns point, 95% CI, P(stat<=0)."""
    g = df.groupby(cluster)[[num, den]].sum()
    if len(g) < 5 or g[den].sum() == 0:
        return dict(n_clusters=len(g), point=np.nan, lo=np.nan, hi=np.nan, p_le0=np.nan)
    a = g[num].values; b = g[den].values
    rng = np.random.default_rng(seed)
    n = len(g)
    stats = np.empty(n_boot)
    for i in range(0, n_boot, 500):
        m = min(500, n_boot - i)
        idx = rng.integers(0, n, size=(m, n))
        stats[i:i + m] = a[idx].sum(1) / b[idx].sum(1)
    point = a.sum() / b.sum()
    return dict(n_clusters=n, point=point, lo=np.quantile(stats, 0.025), hi=np.quantile(stats, 0.975),
                p_le0=float((stats <= 0).mean()), se=float(stats.std()))


def cluster_sum(df: pd.DataFrame, col: str, cluster: str = "event", n_boot: int = N_BOOT, seed: int = 0) -> dict:
    g = df.groupby(cluster)[col].sum().values
    if len(g) < 5:
        return dict(n_clusters=len(g), point=np.nan, lo=np.nan, hi=np.nan, p_le0=np.nan)
    rng = np.random.default_rng(seed)
    n = len(g)
    stats = np.empty(n_boot)
    for i in range(0, n_boot, 500):
        m = min(500, n_boot - i)
        stats[i:i + m] = g[rng.integers(0, n, size=(m, n))].sum(1)
    return dict(n_clusters=n, point=g.sum(), lo=np.quantile(stats, 0.025), hi=np.quantile(stats, 0.975),
                p_le0=float((stats <= 0).mean()))
