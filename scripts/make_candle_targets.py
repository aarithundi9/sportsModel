"""Tickers traded by the primary B1/B2 configs (for quote-based repricing)."""
import sys
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]
P = {"nba": dict(lag=30, D2=20, B1=[(180, 10), (360, 10)]), "nfl": dict(lag=60, D2=17, B1=[(240, 9), (480, 9)])}
out = []
for lg in sys.argv[1:]:
    c = P[lg]
    b2 = pd.read_parquet(ROOT / "reports" / f"b2_entries_{lg}.parquet")
    b1 = pd.read_parquet(ROOT / "reports" / f"b1_entries_{lg}.parquet")
    out.append(b2[(b2.lag == c["lag"]) & (b2.D == c["D2"])][["ticker"]])
    out.append(b1[(b1.lag == c["lag"]) & b1[["T", "D"]].apply(tuple, axis=1).isin(c["B1"])][["ticker"]])
d = pd.concat(out).drop_duplicates()
d.to_parquet(ROOT / "data" / "candle_targets.parquet"); print(len(d))
