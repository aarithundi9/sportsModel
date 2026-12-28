"""Live market recorder: Polymarket US + Kalshi order books and ESPN game state (NBA, NFL).

Public endpoints only; no API keys. Runs forever; each source loop is independent and
survives errors. Writes zstd parquet parts every few minutes:
  {out}/{stream}/date=YYYY-MM-DD/part-HHMMSS.parquet
Streams:
  pm_quotes  every market of every game being tracked (moneyline, spreads, totals, halves,
             quarters, player props, ...): best bid/ask. One event call returns all ~750
             markets. Rows are written only when a market's bid/ask changed (plus a full
             snapshot every 10 min), which keeps files small.
  pm_book    full depth (top 10 levels) for the core markets of live games: moneyline plus
             the 3 spread and 3 total markets nearest 50c, every ~10 s
  pm_events  event-level status (period, elapsed, live/ended) at each poll
  kalshi     best bid/ask/last/volume for KX{NBA,NFL}{GAME,SPREAD,TOTAL} markets of today's games
  espn       scoreboard state: status, period, clock, scores, NFL possession/down/distance
             (every 3 s while a game is live)
  nba_pbp    NBA's own live play-by-play (cdn.nba.com): each new action once, with our
             receive time, NBA's own wall-clock time, score, possession and players
  nba_box    NBA live box score every 30 s: players on court, minutes, points, fouls,
             team timeouts left and bonus
  The NBA feed blocks many cloud IPs; if it answers 403 the source logs it and retries
  every 30 minutes, without affecting the other sources.
Polling: games are tracked from 3 h before tip until they end; faster once live.
Usage: python -m sportsmodel.live.recorder --out /var/sm/live
"""
from __future__ import annotations
import argparse, json, logging, os, re, threading, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pandas as pd
import requests

PM = "https://gateway.polymarket.us/v1"
KAL = "https://api.elections.kalshi.com/trade-api/v2"
ESPN = "https://site.api.espn.com/apis/site/v2/sports/{}/scoreboard"
NBA_CDN = "https://cdn.nba.com/static/json/liveData"
KAL_SERIES = ["KXNBAGAME", "KXNBASPREAD", "KXNBATOTAL", "KXNFLGAME", "KXNFLSPREAD", "KXNFLTOTAL"]
GAME_SLUG = re.compile(r"^(nba|nfl)-[a-z]+-[a-z]+-\d{4}-\d{2}-\d{2}$")
log = logging.getLogger("recorder")
TRACK_BEFORE_H = float(os.environ.get("TRACK_BEFORE_H", "3"))


def now():
    return datetime.now(timezone.utc)


class Limiter:
    def __init__(self, per_sec):
        self.gap, self.lock, self.t = 1.0 / per_sec, threading.Lock(), 0.0

    def wait(self):
        with self.lock:
            t = max(time.monotonic(), self.t)
            self.t = t + self.gap
        time.sleep(max(0.0, t - time.monotonic()))


class Http:
    def __init__(self, per_sec):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = "market-recorder/1.0"
        self.lim = Limiter(per_sec)

    def get(self, url, **params):
        for i in range(4):
            self.lim.wait()
            try:
                r = self.s.get(url, params=params, timeout=20)
                if r.status_code == 200:
                    return r.json()
                if r.status_code in (429, 500, 502, 503, 504):
                    time.sleep(2 ** i)
                    continue
                return None
            except (requests.RequestException, ValueError):
                time.sleep(2 ** i)
        return None


class Writer:
    def __init__(self, out: Path, flush_s=300):
        self.out, self.flush_s = out, flush_s
        self.buf, self.lock, self.last = {}, threading.Lock(), time.monotonic()
        self.listeners = []   # e.g. the paper trader; each sees every row as it is recorded

    def add(self, stream, rows):
        if rows:
            with self.lock:
                self.buf.setdefault(stream, []).extend(rows)
            for f in self.listeners:
                try:
                    f(stream, rows)
                except Exception:
                    log.exception("listener %s", stream)

    def maybe_flush(self, force=False):
        if not force and time.monotonic() - self.last < self.flush_s:
            return
        with self.lock:
            buf, self.buf, self.last = self.buf, {}, time.monotonic()
        t = now()
        for stream, rows in buf.items():
            d = self.out / stream / f"date={t:%Y-%m-%d}"
            d.mkdir(parents=True, exist_ok=True)
            try:
                # write to a temp name, then rename: a restart mid-write never leaves a cut-off .parquet
                dst = d / f"part-{t:%H%M%S}.parquet"
                tmp = dst.with_name(dst.name + ".tmp")
                pd.DataFrame(rows).to_parquet(tmp, compression="zstd", index=False)
                tmp.replace(dst)
            except Exception as e:  # never lose the process over one bad batch
                log.exception("flush %s failed: %s", stream, e)
        if buf:
            log.info("flushed %s", {k: len(v) for k, v in buf.items()})


def px(q):
    try:
        return float(q["value"]) if isinstance(q, dict) else (float(q) if q is not None else None)
    except (TypeError, ValueError):
        return None


class Polymarket:
    def __init__(self, w: Writer, watch: set | None = None):
        self.w, self.http = w, Http(per_sec=12)   # public limit 20 req/s per IP
        self.watch = watch if watch is not None else set()   # extra markets to book-poll (paper orders)
        self.events = {}        # slug -> start time
        self.last_q = {}        # market slug -> (bid, ask)
        self.core = {}          # event slug -> [market slugs]
        self.next_poll = {}
        self.last_full = 0.0

    def discover(self):
        t = now()
        for tag in ("nba", "nfl"):
            d = self.http.get(f"{PM}/events", limit=100, closed="false", tagSlug=tag,
                              startTimeMin=(t - timedelta(hours=8)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                              startTimeMax=(t + timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ"))
            for e in (d or {}).get("events", []):
                if GAME_SLUG.match(e.get("slug", "")) and e.get("startTime"):
                    self.events[e["slug"]] = pd.Timestamp(e["startTime"])
        log.info("pm tracking %d games", len(self.events))

    def poll_event(self, slug, full):
        d = self.http.get(f"{PM}/events/slug/{slug}")
        e = (d or {}).get("event")
        if not e:
            return None
        ts = now()
        self.w.add("pm_events", [dict(ts=ts, event=slug, period=e.get("period"), elapsed=e.get("elapsed"),
                                      closed=e.get("closed"), live_start=e.get("liveStartTime"),
                                      live_end=e.get("liveEndTime"), start=e.get("startTime"))])
        rows, spreads, totals, core = [], [], [], []
        for m in e.get("markets") or []:
            ms, typ = m.get("slug"), m.get("sportsMarketType") or ""
            bid, ask = px(m.get("bestBidQuote")), px(m.get("bestAskQuote"))
            key = (bid, ask, m.get("closed"))
            if full or self.last_q.get(ms) != key:
                self.last_q[ms] = key
                rows.append(dict(ts=ts, event=slug, market=ms, type=typ, line=m.get("line"),
                                 title=m.get("title"), bid=bid, ask=ask, closed=m.get("closed"),
                                 status=m.get("status"), fee_coef=m.get("feeCoefficient")))
            mid = (bid + ask) / 2 if bid is not None and ask is not None else None
            if typ.endswith(("moneyline", "full_game_winner")):
                core.append(ms)
            elif mid is not None and typ.endswith("team_full_game_spread"):
                spreads.append((abs(mid - 0.5), ms))
            elif mid is not None and typ.endswith("team_full_game_total"):
                totals.append((abs(mid - 0.5), ms))
        self.core[slug] = core + [s for _, s in sorted(spreads)[:3]] + [s for _, s in sorted(totals)[:3]]
        self.w.add("pm_quotes", rows)
        return e

    def poll_books(self, slugs):
        rows = []
        for ms in slugs:
            d = self.http.get(f"{PM}/markets/{ms}/book")
            md = (d or {}).get("marketData")
            if not md:
                continue
            st = md.get("stats") or {}
            # cumulative volume + last trade let us infer trades between polls (maker fill research)
            r = dict(ts=now(), market=ms, exch_time=md.get("transactTime"),
                     last_trade_px=px(st.get("lastTradePx")), last_trade_qty=px(st.get("lastTradeQty")),
                     last_trade_time=st.get("lastTradeSetTime"), shares_traded=px(st.get("sharesTraded")),
                     open_interest=px(st.get("openInterest")))
            for side in ("bids", "offers", "asks"):
                lv = md.get(side) or []
                if not lv:
                    continue
                nm = "ask" if side in ("offers", "asks") else "bid"
                for i, l in enumerate(lv[:10]):
                    r[f"{nm}_px{i + 1}"] = px(l.get("px"))
                    r[f"{nm}_qty{i + 1}"] = float(l.get("qty") or 0)
            rows.append(r)
        self.w.add("pm_book", rows)

    def run(self, stop):
        last_disc = 0
        while not stop.is_set():
            try:
                if time.time() - last_disc > 600:
                    self.discover(); last_disc = time.time()
                full = time.time() - self.last_full > 600
                if full:
                    self.last_full = time.time()
                t = now()
                live = []
                for slug, start in list(self.events.items()):
                    if t < start - timedelta(hours=TRACK_BEFORE_H):
                        continue
                    if t > start + timedelta(hours=7):
                        self.events.pop(slug, None); continue
                    is_live = t >= start - timedelta(minutes=10)
                    if time.time() >= self.next_poll.get(slug, 0) or full:
                        e = self.poll_event(slug, full)
                        self.next_poll[slug] = time.time() + (15 if is_live else 120)
                        if e is not None and e.get("closed"):
                            self.events.pop(slug, None); continue
                    if is_live:
                        live.append(slug)
                books = [m for s in live for m in self.core.get(s, [])]
                books += [m for m in list(self.watch) if m not in books]
                self.poll_books(books)
            except Exception:
                log.exception("pm loop")
            stop.wait(5)


class Kalshi:
    def __init__(self, w: Writer):
        self.w, self.http = w, Http(per_sec=4)
        self.events = {}   # event_ticker -> expected expiration
        self.next_poll = {}

    def discover(self):
        t = now()
        for s in KAL_SERIES:
            d = self.http.get(f"{KAL}/markets", series_ticker=s, status="open", limit=1000)
            for m in (d or {}).get("markets", []):
                exp = m.get("expected_expiration_time") or m.get("close_time")
                if not exp:
                    continue
                exp = pd.Timestamp(exp)
                if t - timedelta(hours=1) <= exp <= t + timedelta(hours=10):
                    self.events[m["event_ticker"]] = exp
        log.info("kalshi tracking %d events", len(self.events))

    def poll(self, ev):
        d = self.http.get(f"{KAL}/markets", event_ticker=ev, limit=1000)
        ts = now()
        rows = []
        for m in (d or {}).get("markets", []):
            rows.append(dict(ts=ts, event=ev, ticker=m.get("ticker"), strike=m.get("floor_strike"),
                             yes_bid=px(m.get("yes_bid_dollars")), yes_ask=px(m.get("yes_ask_dollars")),
                             yes_bid_size=px(m.get("yes_bid_size_fp")), yes_ask_size=px(m.get("yes_ask_size_fp")),
                             last=px(m.get("last_price_dollars")), volume=px(m.get("volume_fp")),
                             status=m.get("status")))
        self.w.add("kalshi", rows)
        return d

    def run(self, stop):
        last_disc = 0
        while not stop.is_set():
            try:
                if time.time() - last_disc > 600:
                    self.discover(); last_disc = time.time()
                t = now()
                for ev, exp in list(self.events.items()):
                    if t > exp + timedelta(hours=1):
                        self.events.pop(ev, None); continue
                    # game markets expire ~3h after tip: live window starts ~exp - 3.5h
                    live = t >= exp - timedelta(hours=3, minutes=30)
                    if time.time() >= self.next_poll.get(ev, 0):
                        self.poll(ev)
                        self.next_poll[ev] = time.time() + (10 if live else 120)
            except Exception:
                log.exception("kalshi loop")
            stop.wait(2)


class Espn:
    def __init__(self, w: Writer):
        self.w, self.http = w, Http(per_sec=2)

    def poll(self, league, path):
        d = self.http.get(ESPN.format(path))
        ts, rows, live = now(), [], False
        for ev in (d or {}).get("events", []):
            c = (ev.get("competitions") or [{}])[0]
            st = c.get("status") or {}
            state = (st.get("type") or {}).get("state")
            live |= state == "in"
            teams = {x.get("homeAway"): x for x in c.get("competitors", [])}
            sit = c.get("situation") or {}
            rows.append(dict(ts=ts, league=league, espn_id=ev.get("id"), state=state,
                             period=st.get("period"), clock=st.get("clock"),
                             home=(teams.get("home", {}).get("team") or {}).get("abbreviation"),
                             away=(teams.get("away", {}).get("team") or {}).get("abbreviation"),
                             home_score=teams.get("home", {}).get("score"),
                             away_score=teams.get("away", {}).get("score"),
                             possession=sit.get("possession"), down=sit.get("down"),
                             distance=sit.get("distance"), yardline=sit.get("yardLine"),
                             last_play=(sit.get("lastPlay") or {}).get("text")))
        self.w.add("espn", rows)
        return live

    def run(self, stop):
        while not stop.is_set():
            live = False
            try:
                live |= bool(self.poll("nba", "basketball/nba"))
                live |= bool(self.poll("nfl", "football/nfl"))
            except Exception:
                log.exception("espn loop")
            stop.wait(3 if live else 120)


class NbaCdn:
    def __init__(self, w: Writer):
        self.w, self.lim = w, Limiter(per_sec=4)
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": "Mozilla/5.0", "Referer": "https://www.nba.com/",
                               "Accept": "application/json"})
        self.last_action, self.next_box, self.blocked = {}, {}, 0

    def get(self, path):
        self.lim.wait()
        try:
            r = self.s.get(f"{NBA_CDN}/{path}", timeout=10)
        except requests.RequestException:
            return None, 0
        if r.status_code != 200:
            return None, r.status_code
        try:
            return r.json(), 200
        except ValueError:
            return None, -1

    def pbp(self, gid):
        d, _ = self.get(f"playbyplay/playbyplay_{gid}.json")
        acts = ((d or {}).get("game") or {}).get("actions") or []
        ts, last, rows = now(), self.last_action.get(gid, -1), []
        for a in acts:
            n = a.get("actionNumber", -1)
            if n <= last:
                continue
            rows.append(dict(ts=ts, game_id=gid, action_number=n, order=a.get("orderNumber"),
                             period=a.get("period"), clock=a.get("clock"),
                             time_actual=a.get("timeActual"), team=a.get("teamTricode"),
                             person_id=a.get("personId"), player=a.get("playerNameI"),
                             action_type=a.get("actionType"), sub_type=a.get("subType"),
                             description=a.get("description"), score_home=a.get("scoreHome"),
                             score_away=a.get("scoreAway"), possession=a.get("possession"),
                             shot_result=a.get("shotResult")))
        if rows:
            self.last_action[gid] = max(r["action_number"] for r in rows)
            self.w.add("nba_pbp", rows)

    def box(self, gid):
        d, _ = self.get(f"boxscore/boxscore_{gid}.json")
        g = (d or {}).get("game") or {}
        ts, rows = now(), []
        for side in ("homeTeam", "awayTeam"):
            t = g.get(side) or {}
            for pl in t.get("players") or []:
                st = pl.get("statistics") or {}
                rows.append(dict(ts=ts, game_id=gid, side=side[:4], team=t.get("teamTricode"),
                                 timeouts_left=t.get("timeoutsRemaining"), in_bonus=t.get("inBonus"),
                                 period=g.get("period"), game_clock=g.get("gameClock"),
                                 person_id=pl.get("personId"), name=pl.get("nameI"),
                                 oncourt=pl.get("oncourt"), starter=pl.get("starter"),
                                 minutes=st.get("minutes"), points=st.get("points"),
                                 rebounds=st.get("reboundsTotal"), assists=st.get("assists"),
                                 fouls=st.get("foulsPersonal"), plus_minus=st.get("plusMinusPoints")))
        self.w.add("nba_box", rows)

    def run(self, stop):
        games, next_sb = [], 0.0
        while not stop.is_set():
            try:
                if time.time() >= next_sb:
                    d, code = self.get("scoreboard/todaysScoreboard_00.json")
                    if d is None:
                        self.blocked += 1
                        if self.blocked in (1, 3) or self.blocked % 20 == 0:
                            log.warning("nba cdn scoreboard failed (HTTP %s), attempt %d", code, self.blocked)
                        next_sb = time.time() + (1800 if self.blocked >= 3 else 60)
                        games = []
                    else:
                        if self.blocked or not games:
                            log.info("nba cdn ok")
                        self.blocked = 0
                        games = [(g["gameId"], g.get("gameStatus")) for g in d["scoreboard"]["games"]]
                        next_sb = time.time() + 60
                live = [gid for gid, st in games if st == 2]
                for gid in live:
                    self.pbp(gid)
                    if time.time() >= self.next_box.get(gid, 0):
                        self.box(gid)
                        self.next_box[gid] = time.time() + 30
            except Exception:
                log.exception("nba cdn loop")
                live = []
            stop.wait(2 if live else 30)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.environ.get("SM_LIVE", "data_live"))
    ap.add_argument("--flush", type=int, default=300)
    ap.add_argument("--no-paper", action="store_true", help="record only, no paper trading")
    ap.add_argument("--run-for", type=int, default=0, help="seconds; 0 = forever")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    w = Writer(Path(a.out), a.flush)
    watch = set()
    if not a.no_paper:
        from sportsmodel.live.paper import Paper
        w.listeners.append(Paper(w, watch, Path(a.out) / "paper_state.json").feed)
    stop = threading.Event()
    srcs = [Polymarket(w, watch), Kalshi(w), Espn(w), NbaCdn(w)]
    threads = [threading.Thread(target=c.run, args=(stop,), daemon=True, name=type(c).__name__)
               for c in srcs]
    for t in threads:
        t.start()
    t0 = time.time()
    try:
        while not a.run_for or time.time() - t0 < a.run_for:
            time.sleep(5)
            w.maybe_flush()
    except KeyboardInterrupt:
        pass
    stop.set()
    w.maybe_flush(force=True)


if __name__ == "__main__":
    main()
