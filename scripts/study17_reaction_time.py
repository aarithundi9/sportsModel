"""Study 17 (reports/PREREG_SELECTION.md): how fast the Kalshi NBA moneyline reacts to a basket.
Output: reports/study17_reaction_time.txt
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from sportsmodel.backtest import data as D  # noqa: E402
from sportsmodel.backtest.common import label_sample  # noqa: E402
from run_blowout import raw_event  # noqa: E402

H = ROOT / "data/espn"
OUT = ROOT / "reports/study17_reaction_time.txt"
TAUS = [-30, -10, -5, 0, 5, 10, 20, 30, 60, 120]
rng = np.random.default_rng(17)
lines = []


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    lines.append(s)


def build():
    g = D.games("nba")
    mk = D.markets("KXNBAGAME")
    ev = dict(zip(mk.event_ticker.str.split("-").str[1], mk.event_ticker))
    rows = []
    for key, gr in g.iterrows():
        if key not in ev:
            continue
        f = H / "nba_plays_rich" / f"{gr.espn_id}.parquet"
        if not f.exists():
            continue
        p = pd.read_parquet(f)
        if "wallclock" not in p.columns:
            continue
        p = p.dropna(subset=["wallclock"])
        p["wallclock"] = pd.to_datetime(p.wallclock, utc=True)
        p = p.sort_values("wallclock", kind="stable").reset_index(drop=True)
        p["home"] = pd.to_numeric(p.home, errors="coerce").cummax()
        p["away"] = pd.to_numeric(p.away, errors="coerce").cummax()
        p["dh"], p["da"] = p.home.diff().fillna(0), p.away.diff().fillna(0)
        sc = p[(p.dh > 0) | (p.da > 0)]
        tr = raw_event("KXNBAGAME", "nba", ev[key], gr)
        if tr is None or sc.empty:
            continue
        home, away = gr["home"], gr["away"]
        hp = pd.concat([tr[tr.team_espn == home].assign(ph=lambda x: x.yes_price.astype(float)),
                        tr[tr.team_espn == away].assign(ph=lambda x: 1 - x.yes_price.astype(float))])
        if hp.empty:
            continue
        hp = hp.sort_values("ts")[["ts", "ph"]].rename(columns={"ts": "t"})
        w = sc.wallclock
        for i, r in sc.iterrows():
            pts = max(r.dh, r.da)
            if pts not in (2, 3) or not (1 <= int(r.period) <= 4):
                continue
            t0 = r.wallclock
            others = (w > t0 - pd.Timedelta(seconds=30)) & (w < t0 + pd.Timedelta(seconds=120))
            if others.sum() > 1:
                continue
            T = pd.DataFrame({"t": [t0 + pd.Timedelta(seconds=s) for s in TAUS]})
            m = pd.merge_asof(T, hp, on="t", direction="backward", tolerance=pd.Timedelta(seconds=60))
            if m.ph.isna().any():
                continue
            sign = 1 if r.dh > 0 else -1
            v = sign * (m.ph.values - m.ph.values[0])
            rows.append(dict(event=key, tip=p.wallclock.iloc[0], period=int(r.period), pts=int(pts),
                             **{f"m{s}": x for s, x in zip(TAUS, v)}))
    d = label_sample(pd.DataFrame(rows), "nba")
    return d[~d.preseason]


def table(d, lab):
    say("")
    say("%s: %d baskets in %d games" % (lab, len(d), d.event.nunique()))
    ev = d.event.values
    uniq, inv = np.unique(ev, return_inverse=True)
    S = {s: np.bincount(inv, weights=d[f"m{s}"].values) for s in TAUS}
    full = S[120]
    B = rng.integers(0, len(uniq), size=(2000, len(uniq)))
    say("  %-6s %10s %24s" % ("tau s", "mean move", "share of 120 s move [95% CI]"))
    for s in TAUS:
        sh = S[s].sum() / full.sum()
        bs = S[s][B].sum(1) / full[B].sum(1)
        say("  %+5d  %+9.4f  %6.0f%% [%4.0f%%, %4.0f%%]" % (s, d[f"m{s}"].mean(), 100 * sh, 100 * np.quantile(bs, .025),
                                                          100 * np.quantile(bs, .975)))


def main():
    d = build()
    say("Study 17: Kalshi moneyline move after isolated made baskets, in the scoring team's direction.")
    say("tau = seconds from ESPN's wallclock for the play; move measured from tau = -30 s.")
    table(d, "All")
    table(d[d.period <= 3], "Quarters 1-3")
    table(d[d.period == 4], "Quarter 4")
    table(d[d.pts == 3], "3-pointers")
    table(d[d.pts == 2], "2-pointers")
    OUT.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
