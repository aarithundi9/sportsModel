"""Match Kalshi game events to ESPN games and download play-by-play.

Output:
  data/espn/<league>_games.parquet   one row per Kalshi event: espn id, teams, final score, match check
  data/espn/<league>_plays/<espn_id>.parquet   plays: wallclock, period, clock_sec, home/away score
"""
import re, sys, json
from datetime import datetime, timedelta
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sportsmodel.espn import ESPN

MON = {m: i for i, m in enumerate(["JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC"], 1)}
# Kalshi code -> ESPN abbreviation where they differ
ALIAS = {
 "nba": {"GSW": "GS", "NYK": "NY", "SAS": "SA", "NOP": "NO", "UTA": "UTAH", "WAS": "WSH", "BKN": "BKN", "PHX": "PHX"},
 "nfl": {"WAS": "WSH", "JAC": "JAX", "LA": "LAR", "LV": "LV"},
}
e = ESPN()


def parse_event(t):
    # e.g. KXNBAGAME-26MAR10MEMPHI ; KXNFLGAME-26DEC20NYJARI
    m = re.match(r"KX(NBA|NFL)GAME-(\d\d)([A-Z]{3})(\d\d)(?:\d{4})?([A-Z]+)$", t)
    if not m:
        return None
    d = datetime(2000 + int(m.group(2)), MON[m.group(3)], int(m.group(4)))
    return d, m.group(5)


def clock_sec(s):
    s = str(s)
    if ":" in s:
        a, b = s.split(":"); return int(a) * 60 + float(b)
    try: return float(s)
    except ValueError: return None


def main(league):
    mk = pd.read_parquet(ROOT / "data/markets" / f"KX{league.upper()}GAME.parquet")
    ev = mk.groupby("event_ticker").agg(exp=("expiration_value", "first"), title=("title", "first"),
                                         tickers=("ticker", lambda x: list(x))).reset_index()
    outdir = ROOT / "data/espn"; (outdir / f"{league}_plays").mkdir(parents=True, exist_ok=True)
    sb_cache = {}
    def games_on(d):
        k = d.strftime("%Y%m%d")
        if k not in sb_cache:
            js = e.scoreboard(league, k)
            g = []
            for x in js.get("events", []):
                comp = x["competitions"][0]; teams = {}
                for c in comp["competitors"]:
                    teams[c["homeAway"]] = (c["team"]["abbreviation"], c.get("score"))
                if "home" in teams and "away" in teams:
                    g.append(dict(espn_id=x["id"], date=x["date"], home=teams["home"][0], away=teams["away"][0],
                                  home_score=teams["home"][1], away_score=teams["away"][1],
                                  completed=comp["status"]["type"].get("completed")))
            sb_cache[k] = g
        return sb_cache[k]

    al = ALIAS[league]
    rows = []
    for r in ev.itertuples():
        p = parse_event(r.event_ticker)
        if not p:
            continue
        d, codes = p
        # team codes in Kalshi event: concatenation of two codes (2-4 letters each); from market tickers suffixes
        sides = sorted({t.split("-")[-1] for t in r.tickers})
        found = None
        for dd in (d, d - timedelta(days=1), d + timedelta(days=1)):
            for g in games_on(dd):
                gs = {g["home"], g["away"]}
                ks = {al.get(s, s) for s in sides}
                if ks == gs:
                    found = g; break
            if found: break
        rows.append(dict(event_ticker=r.event_ticker, kalshi_exp=r.exp, sides=",".join(sides),
                         **(found or {})))
    games = pd.DataFrame(rows)
    games.to_parquet(outdir / f"{league}_games.parquet")
    print(league, "events", len(games), "matched", games["espn_id"].notna().sum(), flush=True)
    print(games[games["espn_id"].isna()][["event_ticker", "sides"]].head(30).to_string())

    for i, g in enumerate(games.dropna(subset=["espn_id"]).itertuples()):
        f = outdir / f"{league}_plays" / f"{g.espn_id}.parquet"
        if f.exists():
            continue
        js = e.summary(league, g.espn_id)
        if league == "nba":
            plays = js.get("plays", []) or []
        else:  # NFL plays are nested in drives
            plays = []
            for dr in (js.get("drives", {}) or {}).get("previous", []) or []:
                plays += dr.get("plays", []) or []
        pr = [dict(wallclock=p.get("wallclock"), period=(p.get("period") or {}).get("number"),
                   clock=clock_sec((p.get("clock") or {}).get("displayValue")),
                   home=p.get("homeScore"), away=p.get("awayScore"),
                   type=(p.get("type") or {}).get("text"), scoring=p.get("scoringPlay"))
              for p in plays]
        df = pd.DataFrame(pr)
        if len(df):
            df["wallclock"] = pd.to_datetime(df["wallclock"], utc=True, errors="coerce", format="ISO8601")
        df.to_parquet(f)
        if i % 100 == 0:
            print(league, "plays", i, flush=True)


if __name__ == "__main__":
    for lg in sys.argv[1:] or ["nba", "nfl"]:
        main(lg)
