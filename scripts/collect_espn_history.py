"""Download ESPN NBA play-by-play for past seasons (no Kalshi matching), for models that need
more games than the Kalshi era has (e.g. how often late leads are blown).

Output:
  data/espn/nba_hist_games.parquet          one row per game: espn id, date, teams, final score, season type
  data/espn/nba_hist_plays/<espn_id>.parquet  plays: period, clock (s), home/away score, type, team_id

Resumable: games already saved are skipped. Usage: collect_espn_history.py 2015 2024
(season end years, e.g. 2015 = the 2014-15 season).
"""
import sys
from datetime import date, timedelta
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sportsmodel.espn import ESPN
from scripts.collect_espn import clock_sec

OUT = ROOT / "data/espn"
PLAYS = OUT / "nba_hist_plays"
e = ESPN(per_sec=4.0)


def season_games(end_year: int) -> list[dict]:
    rows = []
    d, stop = date(end_year - 1, 10, 1), date(end_year, 6, 30)
    while d <= stop:
        js = e.scoreboard("nba", d.strftime("%Y%m%d"))
        for x in js.get("events", []):
            comp = x["competitions"][0]
            st = (x.get("season") or {}).get("type")
            t = {c["homeAway"]: c for c in comp["competitors"]}
            if "home" not in t or "away" not in t or not comp["status"]["type"].get("completed"):
                continue
            rows.append(dict(espn_id=x["id"], date=x["date"], season=end_year, season_type=st,
                             home=t["home"]["team"]["abbreviation"], away=t["away"]["team"]["abbreviation"],
                             home_id=t["home"]["team"]["id"], away_id=t["away"]["team"]["id"],
                             home_score=int(t["home"].get("score") or 0), away_score=int(t["away"].get("score") or 0)))
        d += timedelta(days=1)
    return rows


def main(a: int, b: int):
    PLAYS.mkdir(parents=True, exist_ok=True)
    gfile = OUT / "nba_hist_games.parquet"
    games = pd.read_parquet(gfile) if gfile.exists() else pd.DataFrame()
    for yr in range(a, b + 1):
        if len(games) and (games.season == yr).any():
            continue
        g = pd.DataFrame(season_games(yr))
        games = pd.concat([games, g], ignore_index=True).drop_duplicates("espn_id")
        games.to_parquet(gfile)
        print("season", yr, "games", len(g), flush=True)
    todo = [g for g in games.itertuples() if not (PLAYS / f"{g.espn_id}.parquet").exists()]
    print("play-by-play to fetch:", len(todo), flush=True)
    for i, g in enumerate(todo):
        js = e.summary("nba", g.espn_id)
        pr = [dict(period=(p.get("period") or {}).get("number"),
                   clock=clock_sec((p.get("clock") or {}).get("displayValue")),
                   home=p.get("homeScore"), away=p.get("awayScore"),
                   type=(p.get("type") or {}).get("text"), team_id=(p.get("team") or {}).get("id"),
                   scoring=p.get("scoringPlay"), score_value=p.get("scoreValue"))
              for p in js.get("plays", []) or []]
        pd.DataFrame(pr).to_parquet(PLAYS / f"{g.espn_id}.parquet")
        if i % 500 == 0:
            print("plays", i, "of", len(todo), flush=True)
    print("done", flush=True)


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]))
