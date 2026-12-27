# sportsModel dashboard

One place to see everything: paper trading, recorded games, research results, the recorder's health, and a matchup explorer.

![Overview](docs/overview.png)

## Pages

| Page | What it shows |
|---|---|
| **Overview** | Total paper P&L, live games, each strategy's card, cumulative P&L, upcoming and latest games |
| **Paper trading** | Per strategy: P&L, return, 95% range (game-level bootstrap), t-stat, progress to the 150-game decision point, price move after fills. Per-game table and every fill |
| **Games** | Every recorded game. Open one to replay Polymarket vs Kalshi prices against the score margin, with fills marked, plus the biggest player-prop moves |
| **Matchups** | *Player vs team*: game log, averages, how often a line was cleared (last 5/10, season, vs one opponent). *Team head-to-head*: every meeting since 2023, totals, margins, over rate for a line |
| **Research** | Every study with its verdict and key number; click through to the full report rendered from `reports/*.md` |
| **System** | Each data stream's rows, size, last write and freshness; data per day; box-score coverage |

## Run it

```bash
./dashboard/run.sh --sync   # pull the latest recorder data from the bucket, then serve
./dashboard/run.sh          # serve what is already in data/live
./dashboard/run.sh --dev    # hot reload while editing (UI on :5173, API on :8000)
```

Open http://localhost:8000. API docs are at `/api/docs`.

Data it reads (all under `data/`, not in git):
- `data/live/` — the recorder's parquet streams (copied from the bucket)
- `data/box/` — ESPN box scores, built with `python scripts/collect_boxscores.py nba 2023-10-01 <today>` (and `nfl`)

## How it is built

- **Backend** — FastAPI + DuckDB, querying the parquet files directly (no database to keep in sync). Results are cached until the underlying files change. `dashboard/backend/app/`: `store.py` (data access), `paper.py` (scoring, same rules as `scripts/paper_report.py`), `games.py` (game list, replay timeline), `matchups.py`, `research.json` (study registry), `main.py` (routes; also serves the built UI).
- **Frontend** — React + TypeScript + Vite, Tailwind CSS, Recharts, TanStack Query. `dashboard/frontend/src/pages/` has one file per page.
