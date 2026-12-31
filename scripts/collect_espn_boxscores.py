"""Per-player NBA box scores from ESPN summaries, for the history games
(data/espn/nba_hist_games.parquet, regular season + playoffs) and the Kalshi-era games
(data/espn/nba_games.parquet).

Output: data/espn/nba_box/<espn_id>.parquet, one row per player:
  espn_id, team, athlete_id, name, starter, dnp, min, pts, fgm, fga, tpm, tpa, ftm, fta,
  reb, ast, tov, stl, blk, oreb, dreb, pf, pm
Resumable.

  collect_espn_boxscores.py --recent YYYYMMDD YYYYMMDD
also lists the completed games on those dates from the ESPN scoreboard into
data/espn/nba_recent_games.parquet (espn_id, date, season, season_type, home, away,
home_score, away_score) and fetches their box scores.
"""
import sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sportsmodel.espn import ESPN

OUT = ROOT / "data/espn/nba_box"
e = ESPN(per_sec=4.0)


def num(x):
    try:
        return float(str(x).replace("+", ""))
    except ValueError:
        return None


def parse(gid, js):
    rows = []
    for t in (js.get("boxscore") or {}).get("players") or []:
        team = (t.get("team") or {}).get("abbreviation")
        for s in t.get("statistics") or []:
            names = s.get("names") or s.get("labels") or []
            for a in s.get("athletes") or []:
                v = dict(zip(names, a.get("stats") or []))
                r = dict(espn_id=gid, team=team, athlete_id=(a.get("athlete") or {}).get("id"),
                         name=(a.get("athlete") or {}).get("displayName"), starter=bool(a.get("starter")),
                         dnp=bool(a.get("didNotPlay")), min=num(v.get("MIN")), pts=num(v.get("PTS")))
                for key, lab in (("fg", "FG"), ("tp", "3PT"), ("ft", "FT")):
                    mm = str(v.get(lab, "")).split("-")
                    r[f"{key}m"], r[f"{key}a"] = (num(mm[0]), num(mm[1])) if len(mm) == 2 else (None, None)
                for key, lab in (("reb", "REB"), ("ast", "AST"), ("tov", "TO"), ("stl", "STL"), ("blk", "BLK"),
                                 ("oreb", "OREB"), ("dreb", "DREB"), ("pf", "PF"), ("pm", "+/-")):
                    r[key] = num(v.get(lab))
                rows.append(r)
    return pd.DataFrame(rows)


def recent(d0, d1):
    p = ROOT / "data/espn/nba_recent_games.parquet"
    old = pd.read_parquet(p) if p.exists() else pd.DataFrame()
    rows = []
    for day in pd.date_range(d0, d1):
        for ev in e.scoreboard("nba", day.strftime("%Y%m%d")).get("events") or []:
            if not ev["status"]["type"]["completed"]:
                continue
            c = {x["homeAway"]: x for x in ev["competitions"][0]["competitors"]}
            rows.append(dict(espn_id=str(ev["id"]), date=ev["date"], season=ev["season"]["year"],
                             season_type=ev["season"]["type"], home=c["home"]["team"]["abbreviation"],
                             away=c["away"]["team"]["abbreviation"], home_score=int(c["home"]["score"]),
                             away_score=int(c["away"]["score"])))
    g = pd.concat([old, pd.DataFrame(rows)], ignore_index=True).drop_duplicates("espn_id", keep="last")
    g.to_parquet(p)
    print("recent games:", len(g), flush=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) == 4 and sys.argv[1] == "--recent":
        recent(sys.argv[2], sys.argv[3])
    h = pd.read_parquet(ROOT / "data/espn/nba_hist_games.parquet")
    ids = list(h[h.season_type.isin([2, 3])].espn_id.astype(str))
    k = ROOT / "data/espn/nba_games.parquet"
    if k.exists():
        ids += list(pd.read_parquet(k).espn_id.dropna().astype(str))
    r = ROOT / "data/espn/nba_recent_games.parquet"
    if r.exists():
        ids += list(pd.read_parquet(r).query("season_type in [2, 3]").espn_id.astype(str))
    todo = [i for i in dict.fromkeys(ids) if not (OUT / f"{i}.parquet").exists()]
    print("to fetch:", len(todo), flush=True)
    for n, gid in enumerate(todo):
        try:
            parse(gid, e.summary("nba", gid)).to_parquet(OUT / f"{gid}.parquet")
        except Exception as ex:  # noqa: BLE001
            print("fail", gid, ex, flush=True)
        if n % 500 == 0:
            print("box", n, "of", len(todo), flush=True)
    print("done", flush=True)


if __name__ == "__main__":
    main()
