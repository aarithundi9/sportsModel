"""Richer ESPN play-by-play for model features (team per play, players, NFL down/distance).

-> data/espn/{league}_plays_rich/{espn_id}.parquet  plus  data/espn/{league}_teams.parquet
Columns (both leagues): wallclock, period, clock, home, away, type, text, team_id, scoring,
  score_value, shooting, athletes (comma-separated ids)
NFL extra: down, distance, yardline (yards to opponent end zone), pos_team_id (start.team)
Resumable: existing files are skipped.
"""
import sys
from pathlib import Path
import pandas as pd
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sportsmodel.espn import ESPN
from sportsmodel.backtest import data as D

E = ESPN(per_sec=4.0)


def clock(v):
    if v is None:
        return None
    s = str(v.get("displayValue") if isinstance(v, dict) else v)
    try:
        if ":" in s:
            m, sec = s.split(":")
            return int(m) * 60 + float(sec)
        return float(s)
    except ValueError:
        return None


def one(league, espn_id, out):
    f = out / f"{espn_id}.parquet"
    if f.exists():
        return None
    js = E.summary(league, espn_id)
    teams = []
    for c in ((js.get("header") or {}).get("competitions") or [{}])[0].get("competitors", []):
        t = c.get("team") or {}
        teams.append(dict(espn_id=espn_id, team_id=t.get("id"), abbr=t.get("abbreviation"),
                          home=c.get("homeAway") == "home"))
    if league == "nba":
        plays = js.get("plays") or []
    else:
        plays = []
        for dr in ((js.get("drives") or {}).get("previous") or []):
            plays += dr.get("plays") or []
    rows = []
    for p in plays:
        r = dict(wallclock=p.get("wallclock"), period=(p.get("period") or {}).get("number"),
                 clock=clock(p.get("clock")), home=p.get("homeScore"), away=p.get("awayScore"),
                 type=(p.get("type") or {}).get("text"), text=p.get("text"),
                 team_id=(p.get("team") or {}).get("id"), scoring=p.get("scoringPlay"),
                 score_value=p.get("scoreValue"), shooting=p.get("shootingPlay"),
                 athletes=",".join(str((a.get("athlete") or {}).get("id")) for a in p.get("participants") or []))
        if league == "nfl":
            st = p.get("start") or {}
            r.update(down=st.get("down"), distance=st.get("distance"), yardline=st.get("yardsToEndzone"),
                     pos_team_id=(st.get("team") or {}).get("id"))
        rows.append(r)
    df = pd.DataFrame(rows)
    if len(df):
        df["wallclock"] = pd.to_datetime(df["wallclock"], utc=True, errors="coerce", format="ISO8601")
    df.to_parquet(f, index=False)
    return teams


for lg in sys.argv[1:] or ["nba", "nfl"]:
    out = D.DATA / "espn" / f"{lg}_plays_rich"
    out.mkdir(parents=True, exist_ok=True)
    g = pd.read_parquet(D.DATA / "espn" / f"{lg}_games.parquet").dropna(subset=["espn_id"])
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda e: one(lg, e, out), g.espn_id))
    tm = [t for r in res if r for t in r]
    tf = D.DATA / "espn" / f"{lg}_teams.parquet"
    if tm:
        new = pd.DataFrame(tm)
        if tf.exists():
            new = pd.concat([pd.read_parquet(tf), new]).drop_duplicates(["espn_id", "team_id"])
        new.to_parquet(tf, index=False)
    print(lg, "done", len(g), flush=True)
