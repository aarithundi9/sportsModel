"""Study 15 (reports/PREREG_SELECTION.md): ESPN's win probability vs the Kalshi moneyline.

A: Brier of market, ESPN, 50/50 blend (discovery), by phase.
B: market change over the next 120 s regressed on the gap (ESPN - market).
C: first |gap| >= 0.08 per game, buy ESPN's side at the first taker fill in (t+15, t+135].
Output: reports/study15_espn_wp.txt
"""
import sys, json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from sportsmodel.backtest import data as D  # noqa: E402
from sportsmodel.backtest.common import label_sample  # noqa: E402
from sportsmodel.backtest.fees import fee_per_contract, TAKER  # noqa: E402
from sportsmodel.backtest.bootstrap import cluster_ratio  # noqa: E402
from run_blowout import raw_event, first_fill, entry  # noqa: E402

H = ROOT / "data/espn"
OUT = ROOT / "reports/study15_espn_wp.txt"
rng = np.random.default_rng(15)
lines = []


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    lines.append(s)


def espn_series(gid):
    fi, fp = H / "nba_gameinfo" / f"{gid}.json", H / "nba_plays_rich" / f"{gid}.parquet"
    if not fi.exists() or not fp.exists():
        return None
    wp = json.loads(fi.read_text()).get("winprobability") or []
    p = pd.read_parquet(fp)
    if not wp or len(wp) != len(p):
        return None
    p = p.assign(wp=[w.get("homeWinPercentage") for w in wp]).dropna(subset=["wallclock", "wp"])
    p["wallclock"] = pd.to_datetime(p.wallclock, utc=True)
    return p.sort_values("wallclock", kind="stable")[["wallclock", "period", "wp"]]


def build():
    g = D.games("nba")
    mk = D.markets("KXNBAGAME")
    ev = dict(zip(mk.event_ticker.str.split("-").str[1], mk.event_ticker))
    grid_rows, trig = [], []
    n_wp = n_tr = 0
    for key, gr in g.iterrows():
        if key not in ev or not gr.get("completed"):
            continue
        s = espn_series(str(gr.espn_id))
        if s is None or len(s) < 50:
            continue
        n_wp += 1
        tr = raw_event("KXNBAGAME", "nba", ev[key], gr)
        if tr is None:
            continue
        home, away = gr["home"], gr["away"]
        hp = pd.concat([tr[tr.team_espn == home].assign(ph=lambda x: x.yes_price.astype(float)),
                        tr[tr.team_espn == away].assign(ph=lambda x: 1 - x.yes_price.astype(float))])
        if hp.empty:
            continue
        n_tr += 1
        hp = hp.sort_values("ts")[["ts", "ph"]]
        y = int(float(gr.home_score) > float(gr.away_score))   # scores are stored as text
        t = pd.date_range(s.wallclock.iloc[0].ceil("min"), s.wallclock.iloc[-1], freq="60s")
        if len(t) < 10:
            continue
        G = pd.DataFrame({"t": t})
        G = pd.merge_asof(G, s.rename(columns={"wallclock": "t"}), on="t", direction="backward")
        G = pd.merge_asof(G, hp.rename(columns={"ts": "t"}), on="t", direction="backward",
                          tolerance=pd.Timedelta(seconds=60))
        fut = pd.merge_asof(pd.DataFrame({"t": t + pd.Timedelta(seconds=120)}), hp.rename(columns={"ts": "t"}),
                            on="t", direction="backward", tolerance=pd.Timedelta(seconds=60))
        G["ph_next"] = fut.ph.values
        G = G.assign(event=key, y=y, tip=s.wallclock.iloc[0]).dropna(subset=["ph", "wp"])
        grid_rows.append(G)
        # Part C trigger
        gap = G.wp - G.ph
        hit = G[gap.abs() >= 0.08]
        final = s.wallclock.iloc[-1]
        tk = {tm: tr[tr.team_espn == tm].ticker.unique() for tm in (home, away)}
        for _, r in hit.iterrows():
            side_home = r.wp > r.ph
            team, other = (home, away) if side_home else (away, home)
            t0, t1 = r.t + pd.Timedelta(seconds=15), min(r.t + pd.Timedelta(seconds=135), final)
            if t0 >= final:
                break
            f = None
            if len(tk[team]):
                f = first_fill(tr, tk[team][0], 1, t0, t1)
            if f is None and len(tk[other]):
                f = first_fill(tr, tk[other][0], 0, t0, t1)
            if f is None:
                continue
            q, o, ts, _ = f
            trig.append(dict(event=key, tip=s.wallclock.iloc[0], t=r.t, period=r.period, wp=r.wp, ph=r.ph,
                             side_home=side_home, q=q, o=o, pnl=entry(q, o), cost=100.0))
            break
    say("games with an aligned ESPN series: %d; with Kalshi trades too: %d" % (n_wp, n_tr))
    G = label_sample(pd.concat(grid_rows, ignore_index=True), "nba")
    G = G[~G.preseason]
    T = label_sample(pd.DataFrame(trig), "nba") if trig else pd.DataFrame()
    if len(T):
        T = T[~T.preseason]
    return G, T


def clustered(diff, grp):
    d = pd.DataFrame({"a": diff, "g": grp}).groupby("g").a.agg(["sum", "size"])
    s, c = d["sum"].values, d["size"].values
    bs = []
    for _ in range(4000):
        k = rng.integers(0, len(d), len(d))
        bs.append(s[k].sum() / c[k].sum())
    return s.sum() / c.sum(), np.quantile(bs, .025), np.quantile(bs, .975)


def main():
    G, T = build()
    for smp in ["discovery"]:
        d = G[G["sample"] == smp].copy()
        d["blend"] = (d.wp + d.ph) / 2
        say("")
        say("Part A (%s): %d grid points in %d games" % (smp, len(d), d.event.nunique()))
        for lab, m in [("all", d.period > 0), ("Q1-Q3", d.period <= 3), ("Q4/OT", d.period >= 4)]:
            x = d[m]
            bm, be, bb = ((x.ph - x.y) ** 2), ((x.wp - x.y) ** 2), ((x.blend - x.y) ** 2)
            dm = clustered((bm - be).values, x.event.values)
            db = clustered((bm - bb).values, x.event.values)
            say("  %-6s n %6d  Brier market %.4f  ESPN %.4f  blend %.4f | market-ESPN %+.4f [%+.4f,%+.4f] | "
                "market-blend %+.4f [%+.4f,%+.4f]" % (lab, len(x), bm.mean(), be.mean(), bb.mean(), *dm, *db))
        say("  (positive difference = the second forecast is better than the market)")
        # Part B
        x = d.dropna(subset=["ph_next"]).copy()
        x["gap"], x["move"] = x.wp - x.ph, x.ph_next - x.ph
        slope = (x.gap * x.move).sum() / (x.gap ** 2).sum()
        ev = x.event.unique()
        idx = {e: x.index[x.event == e] for e in ev}
        bs = []
        for _ in range(2000):
            k = x.loc[np.concatenate([idx[e] for e in rng.choice(ev, len(ev))])]
            bs.append((k.gap * k.move).sum() / (k.gap ** 2).sum())
        say("")
        say("Part B: market move over next 120 s on gap (no intercept): slope %+.3f [%+.3f, %+.3f], n %d" % (
            slope, np.quantile(bs, .025), np.quantile(bs, .975), len(x)))
        say("  mean |gap| %.3f; share of points with |gap| >= 0.08: %.3f" % (x.gap.abs().mean(),
                                                                         (x.gap.abs() >= 0.08).mean()))
    say("")
    if T.empty:
        say("Part C: no triggers"); OUT.write_text("\n".join(lines) + "\n"); return
    disc = T[T["sample"] == "discovery"]
    r = cluster_ratio(disc, "pnl", "cost", seed=15)
    say("Part C (discovery): entries %d, avg price %.3f, won %.3f, avg ESPN-market gap %+.3f, ROI %+.3f [%+.3f, %+.3f], p %.3f" % (
        len(disc), disc.q.mean(), disc.o.mean(), np.where(disc.side_home, disc.wp - disc.ph, disc.ph - disc.wp).mean(),
        r["point"], r["lo"], r["hi"], r["p_le0"]))
    say("  trigger period: " + ", ".join("Q%d:%d" % kv for kv in disc.period.value_counts().sort_index().items()))
    if r["p_le0"] < 0.05:
        h = T[T["sample"] == "holdout"]
        rh = cluster_ratio(h, "pnl", "cost", seed=16)
        say("  HOLDOUT: entries %d, ROI %+.3f [%+.3f, %+.3f] -> %s" % (len(h), rh["point"], rh["lo"], rh["hi"],
                                                                    "PASS" if rh["lo"] > 0 else "FAIL"))
    else:
        say("  fails discovery: holdout not computed")
    OUT.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
