"""Pregame lines (ESPN pickcenter) for the history games in data/espn/nba_hist_games.parquet.

Output: data/espn/nba_hist_odds.parquet, one row per game:
  espn_id, provider, spread (home perspective: -7 = home favored by 7), over_under,
  home_ml, away_ml (American odds, where ESPN has them).
Resumable; regular season and playoffs only.
"""
import sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sportsmodel.espn import ESPN

OUT = ROOT / "data/espn/nba_hist_odds.parquet"
e = ESPN(per_sec=4.0)


def row(gid, js):
    # numberfire is a projection, not a betting line: never use it
    pc = [x for x in js.get("pickcenter") or [] if (x.get("provider") or {}).get("name") != "numberfire"
          and x.get("spread") is not None]
    if not pc:
        return dict(espn_id=gid, provider=None, spread=None, over_under=None, home_ml=None, away_ml=None)
    p = sorted(pc, key=lambda x: (x.get("provider") or {}).get("priority", 99))[0]
    return dict(espn_id=gid, provider=(p.get("provider") or {}).get("name"), spread=p.get("spread"),
                over_under=p.get("overUnder"), home_ml=(p.get("homeTeamOdds") or {}).get("moneyLine"),
                away_ml=(p.get("awayTeamOdds") or {}).get("moneyLine"))


def main():
    g = pd.read_parquet(ROOT / "data/espn/nba_hist_games.parquet")
    g = g[g.season_type.isin([2, 3])]
    done = pd.read_parquet(OUT) if OUT.exists() else pd.DataFrame(columns=["espn_id"])
    todo = [x for x in g.espn_id if x not in set(done.espn_id)]
    print("to fetch:", len(todo), flush=True)
    rows = []
    for i, gid in enumerate(todo):
        try:
            rows.append(row(gid, e.summary("nba", gid)))
        except Exception as ex:  # noqa: BLE001
            print("fail", gid, ex, flush=True)
        if (i + 1) % 500 == 0 or i + 1 == len(todo):
            done = pd.concat([done, pd.DataFrame(rows)], ignore_index=True)
            done.to_parquet(OUT); rows = []
            print("odds", i + 1, "of", len(todo), "with spread:", int(done.spread.notna().sum()), flush=True)
    print("done", flush=True)


if __name__ == "__main__":
    main()
