"""Sports-model dashboard API (FastAPI). Serves the built frontend too, so one process runs it all.

Run:  uvicorn dashboard.backend.app.main:app --port 8000   (from the repository root)
"""
from __future__ import annotations
import base64, json, os, secrets
from pathlib import Path
import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from . import store as S, paper, games, matchups

app = FastAPI(title="sportsModel dashboard", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.add_middleware(GZipMiddleware, minimum_size=2000)

# Optional password (set SM_PASSWORD when the dashboard is reachable from the internet).
# The browser shows its own sign-in box; any username works, the password must match.
_PW = os.environ.get("SM_PASSWORD")
if _PW:
    @app.middleware("http")
    async def require_password(request: Request, call_next):
        h = request.headers.get("authorization", "")
        ok = False
        if h.startswith("Basic "):
            try:
                ok = secrets.compare_digest(base64.b64decode(h[6:]).decode().split(":", 1)[-1], _PW)
            except Exception:
                ok = False
        if not ok:
            return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="sportsModel"'})
        return await call_next(request)


@app.on_event("startup")
def _start_sync():
    S.start_bucket_sync()
HERE = Path(__file__).resolve().parent
STREAMS = ["pm_quotes", "pm_book", "pm_events", "kalshi", "espn", "nba_pbp", "nba_box",
           "paper_orders", "paper_fills", "paper_signals", "paper_skips"]


@app.get("/api/overview")
def overview():
    g = games.game_list()
    summ = paper.summary()
    eq = paper.equity()
    return dict(
        strategies=summ,
        pnl_total=sum(s["pnl"] for s in summ if s["strat"] not in paper.SHADOW),
        paid_total=sum(s["paid"] for s in summ if s["strat"] not in paper.SHADOW),
        games_recorded=int(len(g)), games_finished=int(g.finished.sum()) if len(g) else 0,
        live=S.records(g[g.live]) if len(g) else [],
        upcoming=S.records(g[~g.finished & ~g.live].sort_values("start").head(12)) if len(g) else [],
        recent=paper.by_game()[:8],
        equity=eq,
        system=system()["streams"],
    )


@app.get("/api/paper/summary")
def paper_summary():
    return paper.summary()


@app.get("/api/paper/equity")
def paper_equity():
    return paper.equity()


@app.get("/api/paper/games")
def paper_games():
    return paper.by_game()


@app.get("/api/paper/fills")
def paper_fills(strat: str | None = None, event: str | None = None, limit: int = 500):
    return paper.fill_rows(strat, event, limit)


@app.get("/api/games")
def game_list():
    g = games.game_list()
    pg = {r["event"]: r for r in paper.by_game()}
    out = S.records(g)
    for r in out:
        p = pg.get(r["event"], {})
        r["pnl"] = p.get("pnl_total")
        r["fills"] = sum(v or 0 for k, v in p.items() if k.startswith("fills_")) if p else 0
    return out


@app.get("/api/games/{event}")
def game_detail(event: str):
    t = games.timeline(event)
    if not t:
        raise HTTPException(404, "unknown game")
    return t


@app.get("/api/games/{event}/props")
def game_props(event: str, limit: int = 40):
    return games.props(event, limit)


@app.get("/api/matchups/stats")
def stats(league: str = "nba"):
    return matchups.stat_list(league)


@app.get("/api/matchups/players")
def player_search(q: str, league: str = "nba"):
    return matchups.search(league, q)


@app.get("/api/matchups/player/{pid}")
def player(pid: str, league: str = "nba", stat: str = "pts", opp: str | None = None, line: float | None = None):
    r = matchups.player(league, pid, stat, opp, line)
    if not r:
        raise HTTPException(404, "no games for this player")
    return r


@app.get("/api/matchups/teams")
def team_list(league: str = "nba"):
    return matchups.teams(league)


@app.get("/api/matchups/h2h")
def h2h(a: str, b: str, league: str = "nba", line: float | None = None):
    return matchups.h2h(league, a, b, line)


@app.get("/api/matchups/team/{team}")
def team(team: str, league: str = "nba"):
    return matchups.team(league, team)


@app.get("/api/research")
def research():
    items = json.loads((HERE / "research.json").read_text())
    for it in items:
        f = S.REPORTS / it["report"]
        it["updated"] = pd.Timestamp(f.stat().st_mtime, unit="s", tz="UTC").isoformat() if f.exists() else None
    return items


@app.get("/api/reports")
def reports():
    return sorted(p.name for p in S.REPORTS.glob("*.md"))


@app.get("/api/reports/{name}", response_class=PlainTextResponse)
def report(name: str):
    f = (S.REPORTS / name).resolve()
    if f.parent != S.REPORTS.resolve() or f.suffix != ".md" or not f.exists():
        raise HTTPException(404, "no such report")
    return f.read_text()


@S.cached(*STREAMS, ttl=60)
def system():
    rows = []
    for s in STREAMS:
        d = S.LIVE / s
        fs = sorted(d.glob("*/*.parquet")) if d.exists() else []
        if not fs:
            rows.append(dict(stream=s, files=0, bytes=0, rows=0, last=None, days=[]))
            continue
        p = S.parts(s)
        st = S.sql(f"SELECT count(*) AS n, max(ts) AS last FROM read_parquet('{p}', union_by_name=true)")
        by_day = {}
        for f in fs:
            day = f.parent.name.split("=")[-1]
            by_day[day] = by_day.get(day, 0) + f.stat().st_size
        rows.append(dict(stream=s, files=len(fs), bytes=int(sum(f.stat().st_size for f in fs)), rows=int(st.n[0]),
                         last=st["last"][0].isoformat() if pd.notna(st["last"][0]) else None,
                         days=[dict(day=k, bytes=v) for k, v in sorted(by_day.items())]))
    box = {}
    for lg in ("nba", "nfl"):
        f = S.BOX / f"{lg}_players.parquet"
        if f.exists():
            p = matchups.players(lg)
            box[lg] = dict(rows=int(len(p)), games=int(p.espn_id.nunique()),
                           first=p.date.min().isoformat(), last=p.date.max().isoformat())
    hist = sum(f.stat().st_size for f in (S.DATA / "trades").rglob("*.parquet")) if (S.DATA / "trades").exists() else 0
    return dict(streams=rows, box=box, history_bytes=int(hist), live_dir=str(S.LIVE))


@app.get("/api/system")
def system_status():
    return system()


DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = DIST / path
        return FileResponse(f if path and f.is_file() else DIST / "index.html")
