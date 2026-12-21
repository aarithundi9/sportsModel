"""Sanity-check the Kalshi<->ESPN join: settlement must agree with ESPN final score.
game market: y==1  <=> team won ; spread market: y==1 <=> team margin > k."""
import sys
from pathlib import Path
import duckdb, pandas as pd, numpy as np
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from sportsmodel.backtest import data as D
for series in sys.argv[1:]:
    lg = "nba" if "NBA" in series else "nfl"
    g = D.games(lg)
    e = duckdb.sql(f"select event, ticker, team_espn, any_value(k) k, any_value(y) y from read_parquet('{D.DATA}/enriched/{series}/*.parquet') group by 1,2,3").df()
    e = e.join(g[["home", "away", "home_score", "away_score"]], on="event")
    hs = pd.to_numeric(e.home_score); as_ = pd.to_numeric(e.away_score)
    margin = np.where(e.team_espn == e.home, hs - as_, as_ - hs)
    pred = (margin > 0) if "GAME" in series else (margin > e.k)
    bad = e[pred.astype(int) != e.y]
    print(series, "markets", len(e), "mismatch", len(bad), f"({len(bad)/len(e):.2%})")
    if len(bad): print(bad.head(10).to_string())
