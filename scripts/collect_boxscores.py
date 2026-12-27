"""Player and team box scores from ESPN for every completed game in a date range.

For the dashboard's matchup explorer (how a player did against a team, head-to-head totals).
Output, one file per game (resumable), then combined:
  data/box/{league}/games/{espn_id}.parquet       player rows of that game
  data/box/{league}_players.parquet               all player rows
  data/box/{league}_games.parquet                 one row per game: date, teams, scores
NBA player columns: min, pts, reb, ast, stl, blk, tov, pf, fgm/fga, fg3m/fg3a, ftm/fta, pm.
NFL player columns: one per stat group and label, e.g. passing_yds, rushing_car, receiving_rec.
Usage: collect_boxscores.py {nba|nfl} 2023-10-01 2026-12-27
"""
import sys, re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from sportsmodel.espn import ESPN

E = ESPN(per_sec=5.0)
NBA_COLS = {"MIN": "min", "PTS": "pts", "REB": "reb", "AST": "ast", "STL": "stl", "BLK": "blk",
            "TO": "tov", "PF": "pf", "OREB": "oreb", "DREB": "dreb", "+/-": "pm"}


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def game_ids(lg, d0, d1):
    out = {}
    for d in pd.date_range(d0, d1):
        sb = E.scoreboard(lg, d.strftime("%Y%m%d"))
        for ev in sb.get("events", []):
            c = (ev.get("competitions") or [{}])[0]
            st = (c.get("status") or {}).get("type") or {}
            if not st.get("completed"):
                continue
            tm = {x["homeAway"]: x for x in c.get("competitors", [])}
            if "home" not in tm or "away" not in tm:
                continue
            season = ev.get("season") or {}
            out[ev["id"]] = dict(espn_id=ev["id"], date=ev.get("date"), season=season.get("year"),
                                 season_type=season.get("type"),
                                 home=tm["home"]["team"].get("abbreviation"), away=tm["away"]["team"].get("abbreviation"),
                                 home_score=num(tm["home"].get("score")), away_score=num(tm["away"].get("score")))
    return pd.DataFrame(out.values())


def parse(lg, gid, g):
    d = E.summary(lg, gid)
    rows = []
    for t in (d.get("boxscore") or {}).get("players") or []:
        team = (t.get("team") or {}).get("abbreviation")
        opp = g.away if team == g.home else g.home
        per = {}
        for grp in t.get("statistics") or []:
            labels = grp.get("labels") or []
            gname = (grp.get("name") or "").lower()
            for a in grp.get("athletes") or []:
                ath = a.get("athlete") or {}
                pid = ath.get("id")
                if pid is None:
                    continue
                r = per.setdefault(pid, dict(espn_id=gid, date=g.date, season=g.season, season_type=g.season_type,
                                             team=team, opp=opp, home=int(team == g.home), player_id=pid,
                                             player=ath.get("displayName"), pos=(ath.get("position") or {}).get("abbreviation"),
                                             starter=a.get("starter"), dnp=bool(a.get("didNotPlay"))))
                for lab, v in zip(labels, a.get("stats") or []):
                    if lg == "nba":
                        if lab in NBA_COLS:
                            r[NBA_COLS[lab]] = num(v)
                        elif lab in ("FG", "3PT", "FT") and "-" in str(v):
                            m, att = str(v).split("-")
                            k = {"FG": "fg", "3PT": "fg3", "FT": "ft"}[lab]
                            r[k + "m"], r[k + "a"] = num(m), num(att)
                    else:
                        key = re.sub(r"[^a-z0-9]+", "_", f"{gname}_{lab}".lower()).strip("_")
                        if "/" in str(v) or "-" in str(v)[1:]:
                            parts = re.split(r"[/-]", str(v))
                            r[key + "_a"], r[key + "_b"] = num(parts[0]), num(parts[-1])
                        else:
                            r[key] = num(v)
        rows.extend(per.values())
    return rows


def main(lg, d0, d1):
    out = ROOT / "data/box"; (out / lg / "games").mkdir(parents=True, exist_ok=True)
    G = game_ids(lg, d0, d1)
    old = out / f"{lg}_games.parquet"
    if old.exists():
        G = pd.concat([pd.read_parquet(old), G]).drop_duplicates("espn_id", keep="last")
    G.to_parquet(old, index=False)
    todo = [g for g in G.itertuples(index=False) if not (out / lg / "games" / f"{g.espn_id}.parquet").exists()]
    print(lg, "games", len(G), "to fetch", len(todo), flush=True)

    def one(g):
        try:
            rows = parse(lg, g.espn_id, g)
        except Exception as e:  # keep going; a missing game is retried next run
            print("fail", g.espn_id, e, flush=True); return
        if rows:
            pd.DataFrame(rows).to_parquet(out / lg / "games" / f"{g.espn_id}.parquet", index=False)

    with ThreadPoolExecutor(6) as ex:
        for i, _ in enumerate(ex.map(one, todo)):
            if i % 250 == 0:
                print(lg, i, flush=True)
    P = pd.concat([pd.read_parquet(f) for f in (out / lg / "games").glob("*.parquet")], ignore_index=True)
    P.to_parquet(out / f"{lg}_players.parquet", index=False)
    print(lg, "player rows", len(P), "games", P.espn_id.nunique())


if __name__ == "__main__":
    main(*sys.argv[1:4])
