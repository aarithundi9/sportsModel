"""Exploration (discovery sample only): 50c crossings, pull-aways and jumps in Kalshi moneyline.

All prices are P(home wins) from scripts/build_minute_series.py, one value per wall-clock
minute (median print). Questions:

1. Crossings: how often does the price cross 50c per game (hysteresis band +-3c), and how
   often does a crossing get followed by another?
2. Pull-away: after a crossing, does the new favourite pull away (reach 75c) more often than
   a fair price implies? Fair-price check: with a martingale price, the expected price at the
   stopping time equals the start price. So mean(p_stop - p0) should be 0.
3. Jumps: after a 1-minute move of size >= J, is the next move predictable?
     drift_h  = sign * (p[t+h] - p[t])   : short-horizon continuation (+) or reversal (-)
     edge     = sign * (y - p[t])        : momentum / under-reaction (+) vs over-reaction (-)
   Tradable version: take the jump side (momentum) or the other side (fade) at the first ask
   print within 2 minutes after the jump minute, hold to settlement, pay the taker fee.
   Conditioning sets: all jumps; jumps through 50c; jumps within 5 minutes after a crossing.
4. Relative to fair value: at jump minutes, regress (y - p) on (p - p_model). A negative
   slope means the market overshoots the model and comes back.

Nothing here touches the holdout files. Output: printed tables + reports/crossings_*.csv
"""
import sys
from pathlib import Path
import json
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from sportsmodel.backtest.fees import fee_per_contract, TAKER
from sportsmodel.fairvalue.margin import MarginModel

BAND = 0.03
PULL = 0.75
JUMPS = [0.05, 0.08, 0.12]
H = [1, 3, 5, 10]
NB = 4000
rng = np.random.default_rng(0)


def boot_mean(v, g):
    """game-clustered bootstrap of a mean: returns point, lo, hi"""
    d = pd.DataFrame({"v": v, "g": g}).dropna()
    if d.g.nunique() < 10:
        return np.nan, np.nan, np.nan, d.g.nunique()
    s = d.groupby("g").v.agg(["sum", "size"])
    a, b, n = s["sum"].values, s["size"].values, len(s)
    st = np.empty(NB)
    for i in range(0, NB, 500):
        idx = rng.integers(0, n, size=(500, n))
        st[i:i + 500] = a[idx].sum(1) / b[idx].sum(1)
    return a.sum() / b.sum(), np.quantile(st, .025), np.quantile(st, .975), n


def boot_ratio(num, den, g):
    d = pd.DataFrame({"a": num, "b": den, "g": g}).dropna()
    if d.g.nunique() < 10:
        return np.nan, np.nan, np.nan, d.g.nunique()
    s = d.groupby("g")[["a", "b"]].sum()
    a, b, n = s.a.values, s.b.values, len(s)
    st = np.empty(NB)
    for i in range(0, NB, 500):
        idx = rng.integers(0, n, size=(500, n))
        st[i:i + 500] = a[idx].sum(1) / b[idx].sum(1)
    return a.sum() / b.sum(), np.quantile(st, .025), np.quantile(st, .975), n


def boot_slope(x, yv, g):
    d = pd.DataFrame({"x": x, "y": yv, "g": g}).dropna()
    games = d.g.unique()
    grp = {k: v for k, v in d.groupby("g")}

    def slope(df):
        xc = df.x - df.x.mean()
        return (xc * (df.y - df.y.mean())).sum() / (xc ** 2).sum()
    pt = slope(d)
    st = []
    for _ in range(1000):
        pick = rng.choice(games, len(games))
        st.append(slope(pd.concat([grp[k] for k in pick])))
    return pt, np.quantile(st, .025), np.quantile(st, .975), len(games)


def crossings(p):
    """indices where the hysteresis state flips; state +1 above 0.5+BAND, -1 below 0.5-BAND"""
    st = np.where(p > 0.5 + BAND, 1, np.where(p < 0.5 - BAND, -1, 0))
    out, cur = [], 0
    for i, s in enumerate(st):
        if s != 0:
            if cur != 0 and s != cur:
                out.append((i, s))
            cur = s
    return out


def run(lg):
    m = pd.read_parquet(ROOT / f"data/model/{lg}_minutes_discovery.parquet")
    m = m[m.secs_left.notna()].reset_index(drop=True)
    par = json.load(open(ROOT / f"data/model/{lg}_margin_params.json"))
    mm = MarginModel(lg, **{k: par[k] for k in ["sigma0", "beta", "kappa", "sigma", "gamma"]})
    reg = m.ot == 0
    m["p_model"] = np.where(reg, mm.p_over(m.M, m.secs_left, mm.d_from_p(m.p_pre.fillna(0.5))), np.nan)
    tr = pd.read_parquet(ROOT / f"data/model/{lg}_mltrades_discovery.parquet",
                         columns=["game", "ts", "p", "home_buy"])
    tr = {k: (v.ts.values, v.p.values, v.home_buy.values) for k, v in tr.groupby("game")}

    cross_rows, pull_rows, jump_rows = [], [], []
    for game, d in m.groupby("game", sort=False):
        p = d.p.values; y = d.y.iloc[0]; ts = d.minute.values; sl = d.secs_left.values
        pmod = d.p_model.values
        cx = crossings(p)
        cross_rows.append(dict(game=game, n_cross=len(cx), p_pre=d.p_pre.iloc[0],
                               final_abs_M=abs(d.M.iloc[-1])))
        cross_idx = [i for i, _ in cx]
        for j, (i, s) in enumerate(cx):
            p0 = p[i]
            # pull-away: from favourite's view f = s*(p-0.5)+0.5
            f = s * (p[i:] - 0.5) + 0.5
            hit = np.where((f <= 0.5) | (f >= PULL))[0]
            if len(hit):
                fstop, how = f[hit[0]], ("back" if f[hit[0]] <= 0.5 else "pull")
            else:
                fstop, how = (y if s == 1 else 1 - y), "end"
            pull_rows.append(dict(game=game, secs_left=sl[i], f0=s * (p0 - 0.5) + 0.5, fstop=fstop,
                                  how=how, again=int(j + 1 < len(cx))))
        dp = np.diff(p, prepend=np.nan)
        for i in np.where(np.abs(dp) >= min(JUMPS))[0]:
            if not (0.05 <= p[i] <= 0.95) or sl[i] <= 0 and d.ot.values[i] == 0:
                continue
            sgn = np.sign(dp[i])
            row = dict(game=game, minute=ts[i], secs_left=sl[i], p=p[i], dp=dp[i], sgn=sgn,
                       through50=int((p[i - 1] - 0.5) * (p[i] - 0.5) < 0),
                       after_cross=int(any(0 <= i - c <= 5 for c in cross_idx)),
                       edge=sgn * (y - p[i]), gap=p[i] - pmod[i], y=y)
            for h in H:
                row[f"drift_{h}"] = sgn * (p[i + h] - p[i]) if i + h < len(p) else np.nan
            # execution: first ask print for each side within (minute end, +2min]
            T, P, B = tr[game]
            t0 = ts[i] + np.timedelta64(60, "s"); t1 = t0 + np.timedelta64(120, "s")
            a, b = np.searchsorted(T, t0), np.searchsorted(T, t1)
            want_home = sgn > 0
            for name, side_home in (("mom", want_home), ("fade", not want_home)):
                sel = np.where(B[a:b] == (1 if side_home else 0))[0]
                if len(sel):
                    px = P[a + sel[0]] if side_home else 1 - P[a + sel[0]]
                    win = y if side_home else 1 - y
                    row[f"{name}_px"] = px
                    row[f"{name}_pnl"] = win - px - fee_per_contract(px, TAKER)
            jump_rows.append(row)

    C = pd.DataFrame(cross_rows); Pw = pd.DataFrame(pull_rows); J = pd.DataFrame(jump_rows)
    for nm, df in (("cross", C), ("pull", Pw), ("jumps", J)):
        df.to_csv(ROOT / f"reports/crossings_{lg}_{nm}.csv", index=False)

    print(f"\n===== {lg.upper()}  discovery games {len(C)} =====")
    print("crossings per game: mean %.2f  median %d  zero %.0f%%  3+ %.0f%%" % (
        C.n_cross.mean(), C.n_cross.median(), 100 * (C.n_cross == 0).mean(), 100 * (C.n_cross >= 3).mean()))
    C["close"] = pd.cut(C.final_abs_M, [-1, 5, 12, 99], labels=["final margin <=5", "6-12", "13+"])
    print(C.groupby("close", observed=True).n_cross.agg(["mean", "size"]).round(2).to_string())
    Pw["q"] = pd.cut(Pw.secs_left, [-1, 0, 720 if lg == "nba" else 900, 1440 if lg == "nba" else 1800,
                                    2160 if lg == "nba" else 2700, 1e9], labels=["OT", "Q4", "Q3", "Q2", "Q1"])
    print("P(another crossing later | crossing in ...):")
    print(Pw.groupby("q", observed=True).again.agg(["mean", "size"]).round(3).to_string())
    print("pull-away (favourite after crossing reaches %.0fc before 50c):" % (100 * PULL))
    print("  actual P(pull) %.3f  | fair-price implied P(pull)~ %.3f (ignores overshoot)" % (
        (Pw.how == "pull").mean(), ((Pw.f0 - 0.5) / (PULL - 0.5)).clip(0, 1).mean()))
    print("  share ended by game end before either level: %.3f" % (Pw.how == "end").mean())
    r = boot_mean((Pw.fstop - Pw.f0).values, Pw.game.values)
    print("  martingale test mean(f_stop - f0) = %+.4f [%+.4f, %+.4f]  (games %d)" % r)

    out = []
    sets = {"all": J.index == J.index, "through50": J.through50 == 1, "after_cross": J.after_cross == 1}
    for Jmin in JUMPS:
        for sname, mask in sets.items():
            x = J[mask & (J.dp.abs() >= Jmin)]
            if len(x) < 30:
                continue
            row = dict(J=Jmin, set=sname, events=len(x), games=x.game.nunique())
            for h in H:
                pt, lo, hi, _ = boot_mean(x[f"drift_{h}"].values, x.game.values)
                row[f"drift_{h}"] = f"{pt:+.4f} [{lo:+.4f},{hi:+.4f}]"
            pt, lo, hi, _ = boot_mean(x.edge.values, x.game.values)
            row["edge(y-p)"] = f"{pt:+.4f} [{lo:+.4f},{hi:+.4f}]"
            for nm in ("mom", "fade"):
                z = x.dropna(subset=[f"{nm}_pnl"])
                pt, lo, hi, _ = boot_ratio(z[f"{nm}_pnl"].values, z[f"{nm}_px"].values, z.game.values)
                row[f"{nm}_roi"] = f"{pt:+.3f} [{lo:+.3f},{hi:+.3f}] n={len(z)}"
            out.append(row)
    O = pd.DataFrame(out)
    O.to_csv(ROOT / f"reports/crossings_{lg}_jump_table.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_colwidth", 40):
        print(O[["J", "set", "events", "games", "drift_1", "drift_5", "drift_10"]].to_string(index=False))
        print(O[["J", "set", "edge(y-p)", "mom_roi", "fade_roi"]].to_string(index=False))
    z = J[(J.dp.abs() >= 0.05) & J.gap.notna()]
    pt, lo, hi, n = boot_slope(z.sgn * z.gap, z.edge, z.game)
    print("fair-value overshoot at jumps (J>=5c): slope of edge on signed gap %+.3f [%+.3f, %+.3f] games %d"
          % (pt, lo, hi, n))


if __name__ == "__main__":
    for lg in sys.argv[1:] or ["nba", "nfl"]:
        run(lg)
