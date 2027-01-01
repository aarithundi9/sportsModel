"""Extra ESPN game details the box-score collector didn't keep: referees, attendance,
venue, the pregame injury list and ESPN's own win-probability series.

For every NBA game that has a box score (data/espn/nba_box/<id>.parquet), saves
data/espn/nba_gameinfo/<id>.json with keys gameInfo, injuries, winprobability.
Resumable. Usage: collect_espn_gameinfo.py [nba|nfl] [--reverse]  (newest games first)
"""
import sys, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sportsmodel.espn import ESPN

league = sys.argv[1] if len(sys.argv) > 1 else "nba"
OUT = ROOT / f"data/espn/{league}_gameinfo"
e = ESPN(per_sec=4.0)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ids = sorted(p.stem for p in (ROOT / f"data/espn/{league}_box").glob("*.parquet"))
    if "--reverse" in sys.argv:
        ids = ids[::-1]
    todo = [i for i in ids if not (OUT / f"{i}.json").exists()]
    print("to fetch:", len(todo), flush=True)
    for n, gid in enumerate(todo):
        if (OUT / f"{gid}.json").exists():   # the other direction got it first
            continue
        try:
            js = e.summary(league, gid)
            keep = {k: js.get(k) for k in ("gameInfo", "injuries", "winprobability")}
            (OUT / f"{gid}.json").write_text(json.dumps(keep))
        except Exception as ex:  # noqa: BLE001
            print("fail", gid, ex, flush=True)
        if n % 500 == 0:
            print("info", n, "of", len(todo), flush=True)
    print("done", flush=True)


if __name__ == "__main__":
    main()
