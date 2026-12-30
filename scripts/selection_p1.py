"""Study 6 of reports/PREREG_SELECTION.md: P1, buying the settled-true side after the final play."""
import sys
from pathlib import Path
import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sportsmodel.backtest import data as D
from sportsmodel.backtest.common import tips, label_sample
from sportsmodel.backtest.fees import fee_per_contract, TAKER

SERIES = {"nba": ["KXNBAGAME", "KXNBASPREAD"], "nfl": ["KXNFLGAME", "KXNFLSPREAD"]}


def post_trades(series: str) -> pd.DataFrame:
    glob = str(D.DATA / "enriched" / series / "*.parquet")
    return duckdb.sql(f"""
        select event, ticker, k, y, ts, yes_price::double yes_price, count::double c, taker_yes, lead
        from read_parquet('{glob}') where phase = 'post' and yes_price > 0 and yes_price < 1""").df()


rows, rev_all = [], []
for lg, ss in SERIES.items():
    tp = tips(lg)
    for s in ss:
        t = post_trades(s).join(tp, on="event", how="inner")
        t = label_sample(t, lg)
        t = t[~t.preseason]
        t["after"] = (t.ts - t.final).dt.total_seconds()
        t = t[t.after >= 120]
        # what ESPN's final score says the YES side should settle to
        espn_yes = (t.lead > 0) if "GAME" in s else (t.lead > t.k)
        t["reversal"] = espn_yes.astype(int) != t.y
        rev = t[t.reversal].drop_duplicates("ticker")
        if len(rev):
            rev_all.append(rev.assign(series=s)[["series", "event", "ticker", "k", "y", "lead"]])
        t["q"] = np.where(t.taker_yes == 1, t.yes_price, 1 - t.yes_price)     # price the taker paid
        t["o"] = np.where(t.taker_yes == 1, t.y, 1 - t.y)                     # did that side settle true
        win = t[(t.o == 1) & (t.q <= 0.99) & ~t.reversal]
        win = win.assign(pc=1 - win.q - fee_per_contract(win.q.values, TAKER))
        lose = t[t.o == 0]
        for smp in ("discovery", "holdout"):
            n_games = tp.join(pd.Series(1, index=tp.index, name="x")).pipe(
                lambda d: label_sample(d.reset_index(), lg)).query("sample == @smp and not preseason").event.nunique()
            w = win[win["sample"] == smp]
            per_game = w.groupby("event").apply(lambda g: (g.c * g.pc).sum(), include_groups=False)
            rows.append(dict(league=lg, series=s, sample=smp, games=n_games,
                             games_with_trade=int(w.event.nunique()),
                             share_games=w.event.nunique() / max(n_games, 1),
                             contracts_le99=float(w.c.sum()), contracts_le97=float(w[w.q <= 0.97].c.sum()),
                             avg_price=float((w.c * w.q).sum() / w.c.sum()) if len(w) else np.nan,
                             profit_per_contract=float((w.c * w.pc).sum() / w.c.sum()) if len(w) else np.nan,
                             profit_per_game_with_trade=float(per_game.mean()) if len(per_game) else 0.0,
                             median_profit_per_game=float(per_game.median()) if len(per_game) else 0.0,
                             loser_contracts_bought=float(lose[lose["sample"] == smp].c.sum()),
                             reversal_markets=int(t[(t["sample"] == smp) & t.reversal].ticker.nunique())))

res = pd.DataFrame(rows)
res.to_csv(ROOT / "reports/selection_p1.csv", index=False)
pd.set_option("display.width", 250)
print(res.round(4).to_string(index=False))
if rev_all:
    r = pd.concat(rev_all)
    r.to_csv(ROOT / "reports/selection_p1_reversals.csv", index=False)
    print("\nreversal markets:", len(r)); print(r.head(30).to_string(index=False))
