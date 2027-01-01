"""Sports-model dashboard API (FastAPI). Serves the built frontend too, so one process runs it all.

Run:  uvicorn dashboard.backend.app.main:app --port 8000   (from the repository root)
"""
from __future__ import annotations
import asyncio, base64, hashlib, hmac, json, mimetypes, os, secrets, time
mimetypes.add_type("application/manifest+json", ".webmanifest")
from urllib.parse import parse_qs
from pathlib import Path
import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from . import store as S, paper, games, matchups, notes

app = FastAPI(title="sportsModel dashboard", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.add_middleware(GZipMiddleware, minimum_size=2000)


@app.middleware("http")
async def wait_for_first_sync(request: Request, call_next):
    """On a fresh server, hold data requests until the first bucket sync is done, so nobody
    sees half-copied numbers (the app shows its saved copy meanwhile)."""
    if request.url.path.startswith("/api/") and not S.READY.is_set():
        await asyncio.to_thread(S.READY.wait, 120)
    return await call_next(request)

# Optional password (set SM_PASSWORD when the dashboard is reachable from the internet).
# A small sign-in page sets a cookie that lasts a year, so a home-screen web app stays signed in.
# HTTP Basic (any username, this password) still works for scripts.
_PW = os.environ.get("SM_PASSWORD")
_COOKIE = "sm_auth"
_OPEN = ("/login", "/manifest.webmanifest", "/favicon.svg", "/icon-192.png", "/icon-512.png", "/apple-touch-icon.png")


def _token() -> str:
    return hmac.new(_PW.encode(), b"sportsModel-dashboard", hashlib.sha256).hexdigest()


LOGIN_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="sportsModel"><meta name="theme-color" content="#f4f6fb">
<link rel="manifest" href="/manifest.webmanifest"><link rel="apple-touch-icon" href="/apple-touch-icon.png">
<title>sportsModel · sign in</title>
<style>
body{margin:0;min-height:100vh;display:grid;place-items:center;font-family:-apple-system,Inter,system-ui,sans-serif;
background:radial-gradient(circle at 20% 10%,#d1fae5,transparent 40%),radial-gradient(circle at 90% 20%,#e0e7ff,transparent 40%),#f4f6fb;color:#0f172a}
form{background:#fff;padding:28px;border-radius:20px;box-shadow:0 10px 30px rgba(15,23,42,.08);width:min(320px,86vw)}
h1{margin:0 0 4px;font-size:22px}p{margin:0 0 18px;color:#64748b;font-size:14px}
input{width:100%;box-sizing:border-box;padding:12px 14px;font-size:16px;border:1px solid #cbd5e1;border-radius:12px;margin-bottom:12px}
button{width:100%;padding:12px;font-size:16px;font-weight:600;color:#fff;background:#10b981;border:0;border-radius:12px}
.err{color:#e11d48;font-size:14px;margin:0 0 12px}
</style></head><body><form method="post" action="/login">
<h1>sportsModel</h1><p>Enter the dashboard password.</p>ERR
<input type="password" name="password" autocomplete="current-password" autofocus required>
<button type="submit">Sign in</button></form></body></html>"""

if _PW:
    @app.middleware("http")
    async def require_password(request: Request, call_next):
        path = request.url.path
        if path in _OPEN:
            return await call_next(request)
        ok = secrets.compare_digest(request.cookies.get(_COOKIE, ""), _token())
        h = request.headers.get("authorization", "")
        if not ok and h.startswith("Basic "):
            try:
                ok = secrets.compare_digest(base64.b64decode(h[6:]).decode().split(":", 1)[-1], _PW)
            except Exception:
                ok = False
        if ok:
            return await call_next(request)
        if path.startswith("/api/"):
            return Response(status_code=401)
        return RedirectResponse("/login", status_code=303)

    @app.get("/login", include_in_schema=False)
    def login_page():
        return HTMLResponse(LOGIN_HTML.replace("ERR", ""))

    @app.post("/login", include_in_schema=False)
    async def login(request: Request):
        form = parse_qs((await request.body()).decode())
        if not secrets.compare_digest(form.get("password", [""])[0], _PW):
            await asyncio.sleep(1)  # slow down guessing
            return HTMLResponse(LOGIN_HTML.replace("ERR", '<p class="err">Wrong password.</p>'), status_code=401)
        r = RedirectResponse("/", status_code=303)
        r.set_cookie(_COOKIE, _token(), max_age=365 * 86400, httponly=True, secure=True, samesite="lax")
        return r


def _warm():
    """Compute the main pages once so the next visitor gets them from the cache."""
    took = []
    for fn in (games.game_list, paper.summary, paper.equity, paper.by_game, system, overview):
        try:
            t0 = time.time()
            fn()
            took.append(f"{fn.__name__} {time.time() - t0:.1f}s")
        except Exception as e:  # a page that fails here fails visibly on request too
            print("pre-compute failed:", getattr(fn, "__name__", fn), e, flush=True)
    print("pre-compute:", ", ".join(took), flush=True)


@app.on_event("startup")
def _start_sync():
    S.AFTER_SYNC.append(_warm)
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


@app.get("/api/notes")
def notes_list():
    return notes.all_notes()


@app.post("/api/notes")
async def notes_add(request: Request):
    body = await request.json()
    text = str(body.get("text", "")).strip()
    if not text:
        raise HTTPException(400, "empty note")
    tags = [str(t) for t in body.get("tags") or []]
    return await asyncio.to_thread(notes.add, str(body.get("game", "")), text, tags)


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
        st = S.stream(s, "count(*) AS n, max(ts) AS last")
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
