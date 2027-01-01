"""Study 13 (reports/PREREG_SELECTION.md): NBA end-game fouling and live totals.

Part A: from the first Q4 play at <= 2:00, points to the end of the game (OT included) vs
the game's own Q4 pace, by margin bucket; 2015-2019 vs 2020-2024.
Part B: exploration on recorded Polymarket US full-game totals at that state.
Output: reports/study13_endgame_fouling.txt
"""
import sys, json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
H = ROOT / "data/espn"
OUT = ROOT / "reports/study13_endgame_fouling.txt"
rng = np.random.default_rng(13)
BUCKETS = [(0, 0), (1, 3), (4, 6), (7, 10), (11, 15), (16, 99)]
lines = []


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    lines.append(s)


def bucket(m):
    for lo, hi in BUCKETS:
        if lo <= m <= hi:
            return "%d-%d" % (lo, hi) if hi < 99 else "16+"
    return None


def state_from_plays(p):
    """p: period, clock, home, away, type (cummax-cleaned). Returns dict or None."""
    q4 = p[p.period == 4]
    s = q4[q4.clock <= 120]
    if s.empty:
        return None
    i = s.index[0]
    st = p.loc[i]
    tot0 = st.home + st.away
    # Q4 points from 12:00 to the state
    before = p[(p.period <= 3)]
    start_q4 = (before.home.iloc[-1] + before.away.iloc[-1]) if len(before) else np.nan
    q4_elapsed_min = (720 - st.clock) / 60
    pace = (tot0 - start_q4) / q4_elapsed_min * (st.clock / 60) if q4_elapsed_min > 5 else np.nan
    after = p.loc[i:]
    ft = after.type.str.startswith("Free Throw").sum()
    return dict(margin=abs(st.home - st.away), secs=st.clock, tot0=tot0, pace=pace, ft=ft, idx=i)


def part_a():
    g = pd.read_parquet(H / "nba_hist_games.parquet")
    g = g[g.season_type.isin([2, 3]) & g.home_id.astype(int).le(30) & g.away_id.astype(int).le(30)]
    rows, bad = [], 0
    for r in g.itertuples():
        f = H / "nba_hist_plays" / f"{r.espn_id}.parquet"
        if not f.exists():
            bad += 1; continue
        p = pd.read_parquet(f)
        if p.empty or p.period.max() < 4:
            bad += 1; continue
        p = p.assign(home=p.home.cummax(), away=p.away.cummax()).reset_index(drop=True)
        if p.home.iloc[-1] != r.home_score or p.away.iloc[-1] != r.away_score:
            bad += 1; continue
        s = state_from_plays(p)
        if s is None:
            bad += 1; continue
        s.update(espn_id=r.espn_id, season=int(r.season), end=r.home_score + r.away_score - s["tot0"],
                 ot=p.period.max() > 4)
        rows.append(s)
    d = pd.DataFrame(rows)
    d["bucket"] = d.margin.map(bucket)
    d["extra"] = d.end - d.pace
    say("Part A. games with a clean state: %d (dropped %d)" % (len(d), bad))
    say("state clock: median %.0f s left" % d.secs.median())
    for lab, m in [("2015-2019", d.season.between(2015, 2019)), ("2020-2024", d.season.between(2020, 2024)),
                   ("all", d.season > 0)]:
        say("")
        say("%s  (end = points from ~2:00 to the final buzzer incl. OT; pace = same game's Q4 rate x time left)" % lab)
        say("%-6s %6s %7s %7s %18s %6s %5s" % ("margin", "games", "end", "pace", "extra [95% CI]", "OT", "FTs"))
        for b in [bucket(lo) for lo, _ in BUCKETS]:
            x = d[m & (d.bucket == b)].dropna(subset=["extra"])
            if len(x) < 20:
                continue
            ex = x.extra.values
            bs = ex[rng.integers(0, len(ex), size=(4000, len(ex)))].mean(1)
            say("%-6s %6d %7.2f %7.2f %+7.2f [%+.2f,%+.2f] %5.1f%% %5.1f" % (
                b, len(x), x.end.mean(), x.pace.mean(), ex.mean(), np.quantile(bs, .025), np.quantile(bs, .975),
                100 * x.ot.mean(), x.ft.mean()))
    d.to_csv(ROOT / "reports/study13_states.csv", index=False)
    return d


FIX = {"pho": "phx", "uta": "utah", "was": "wsh"}


def part_b(hist):
    from paper_report import load
    from sportsmodel.espn import ESPN
    root = ROOT / "data/live"
    q = load(root, "pm_quotes")
    q = q[q.event.str.startswith("nba-") & (q.type == "basketball_team_full_game_total")
          & q.market.str.match(r"^tsc-nba-[a-z]+-[a-z]+-\d{4}-\d\d-\d\d-\d+pt5$")].copy()
    q = q[q.bid.notna() & q.ask.notna() & (q.ask > q.bid)]
    y = {m: v for e in json.loads((root / "outcomes_cache.json").read_text()).values() for m, v in e.items()}
    rec = pd.read_parquet(H / "nba_recent_games.parquet")
    rec["day"] = (pd.to_datetime(rec.date, utc=True) - pd.Timedelta(hours=5)).dt.strftime("%Y-%m-%d")
    e = ESPN(per_sec=4.0)
    say("")
    say("Part B. recorded games with full-game total quotes: %d" % q.event.nunique())
    out = []
    for ev, d in q.groupby("event"):
        a, h, day = ev.split("-")[1], ev.split("-")[2], ev[-10:]
        a, h = FIX.get(a, a).upper(), FIX.get(h, h).upper()
        gm = rec[(rec.day == day) & (rec.home == h) & (rec.away == a)]
        if gm.empty:
            continue
        js = e.summary("nba", gm.espn_id.iloc[0])
        pl = []
        for x in js.get("plays") or []:
            c = x.get("clock", {}).get("displayValue", "0:0")
            mm, ss = (c.split(":") + ["0"])[:2] if ":" in c else ("0", c)
            pl.append(dict(period=x.get("period", {}).get("number"), clock=int(mm) * 60 + float(ss),
                           home=x.get("homeScore"), away=x.get("awayScore"), type=(x.get("type") or {}).get("text", ""),
                           wall=x.get("wallclock")))
        p = pd.DataFrame(pl).dropna(subset=["wall"])
        if p.empty:
            continue
        p = p.assign(home=p.home.cummax(), away=p.away.cummax()).reset_index(drop=True)
        s = state_from_plays(p)
        if s is None:
            continue
        wall = pd.to_datetime(p.loc[s["idx"], "wall"], utc=True)
        w = d[(d.ts <= wall) & (d.ts > wall - pd.Timedelta(seconds=60))].sort_values("ts").groupby("market").tail(1)
        w = w[(w.ask - w.bid) <= 0.10]
        ref = hist[hist.bucket == bucket(s["margin"])].end.values
        for r in w.itertuples():
            yy = y.get(r.market)
            if yy not in (0.0, 1.0):
                continue
            need = r.line + 0.5 - s["tot0"]
            out.append(dict(event=ev, margin=s["margin"], tot0=s["tot0"], line=r.line, need=need,
                            mid=(r.bid + r.ask) / 2, p_model=(ref >= need).mean(), y=yy))
    m = pd.DataFrame(out)
    if m.empty:
        say("  no quotes at the state"); return
    say("  markets %d in %d games (margin at state: %s)" % (len(m), m.event.nunique(),
                                                             ", ".join(map(str, sorted(m.drop_duplicates('event').margin)))))
    m = m[(m.mid > 0.03) & (m.mid < 0.97)] if len(m) > 20 else m
    say("  kept (mid between 3c and 97c): %d in %d games" % (len(m), m.event.nunique()))
    say("  mean mid %.3f, mean p_model %.3f, mean outcome %.3f" % (m.mid.mean(), m.p_model.mean(), m.y.mean()))
    bm, bp = ((m.mid - m.y) ** 2), ((m.p_model - m.y) ** 2)
    g = pd.DataFrame({"a": bm - bp, "g": m.event}).groupby("g").a.agg(["sum", "size"])
    bs = []
    for _ in range(4000):
        k = rng.integers(0, len(g), len(g))
        bs.append(g["sum"].values[k].sum() / g["size"].values[k].sum())
    say("  Brier market %.4f, model %.4f; market - model %+.4f [%+.4f, %+.4f]" % (
        bm.mean(), bp.mean(), (bm - bp).mean(), np.quantile(bs, .025), np.quantile(bs, .975)))
    m.to_csv(ROOT / "reports/study13_partB.csv", index=False)


def main():
    hist = part_a()
    part_b(hist)
    OUT.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
