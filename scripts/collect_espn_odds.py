"""Sportsbook lines from ESPN summaries (pickcenter): closing total and spread, plus the
opening values when ESPN provides them. -> data/espn/{league}_odds.parquet"""
import sys
from pathlib import Path
import pandas as pd
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sportsmodel.espn import ESPN
from sportsmodel.backtest import data as D

E = ESPN(per_sec=4.0)


def num(x):
    try:
        return float(str(x).replace("o", "").replace("u", ""))
    except (TypeError, ValueError):
        return None


def one(league, espn_id):
    d = E.summary(league, espn_id)
    out = {"espn_id": espn_id}
    for p in d.get("pickcenter") or []:
        out.update(provider=(p.get("provider") or {}).get("name"), total=p.get("overUnder"),
                   spread=p.get("spread"))
        tot = p.get("total") or {}
        out["total_open"] = num((tot.get("over") or {}).get("open", {}).get("line"))
        out["total_close"] = num((tot.get("over") or {}).get("close", {}).get("line"))
        break
    return out


for lg in sys.argv[1:] or ["nba", "nfl"]:
    g = pd.read_parquet(D.DATA / "espn" / f"{lg}_games.parquet").dropna(subset=["espn_id"])
    with ThreadPoolExecutor(4) as ex:
        rows = list(ex.map(lambda e: one(lg, e), g.espn_id))
    o = pd.DataFrame(rows)
    o.to_parquet(D.DATA / "espn" / f"{lg}_odds.parquet", index=False)
    print(lg, len(o), "with total", o["total"].notna().sum() if "total" in o else 0,
          "with open", o["total_open"].notna().sum() if "total_open" in o else 0, flush=True)
