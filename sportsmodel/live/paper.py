"""Live paper trader: runs inside the recorder process and sees every row it records.

Implements reports/PREREG_PAPER.md exactly. No real orders, no keys. Writes three streams
through the recorder's writer:
  paper_orders  one row per order placed / activated / cancelled
  paper_fills   one row per (partial) fill
  paper_skips   triggers that could not be acted on (no book, no match), for auditing
Settlement and P&L are computed offline (scripts/paper_report.py) from Polymarket's own
resolved outcomes, so nothing here needs to know who won.
"""
from __future__ import annotations
import json, re, time, logging, threading, uuid
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("paper")

FIX = {"pho": "phx", "uta": "utah", "was": "wsh", "jac": "jax"}
S1_TYPES = ("moneyline", "full_game_winner", "team_full_game_spread", "team_full_game_total")
S1_MIN, S1_MAX, S1_CANCEL, S1_USD = 0.02, 0.10, 0.15, 50.0
# S1b: S1 with a cap on correlated orders: at most S1B_CAP orders per ladder per game, where a
# ladder is (game, market type, side we are against, +/- spread direction). Added 2026-12-28.
S1B_CAP = 2
S2_SECS, S2_LEAD, S2_USD = 180, 10, 100.0
S3_EDGE, S3_USD, S3_KAL_AGE = 0.02, 50.0, 30.0
# S4: maker "under" on NBA player points props (sell YES at the best ask), pregame and live
S4_TYPE = "basketball_player_points"
S4_LO, S4_HI, S4_MAX_WIDTH, S4_USD = 0.20, 0.80, 0.03, 50.0
S4_PER_GAME, S4_PRE_MIN, S4_STALE = 5, 60, 0.10


LADDER = re.compile(r"^(.+)-gte(\d+)$")
L1_MIN_EDGE = 0.005   # after fees on both legs, as takers
L1_WATCH_S = 120      # book-poll both legs for 2 minutes after a signal
L1_MAX_WATCH = 30


def now():
    return datetime.now(timezone.utc)


def norm(code):
    c = (code or "").lower()
    return FIX.get(c, c)


def is_live(period, closed):
    """Polymarket's event 'period' runs NS -> Q1 / End Q1 / ... / OT -> FT; liveStartTime stays empty."""
    p = (period or "").strip()
    return bool(p) and not closed and p not in ("NS", "FT") and not p.startswith(("F", "Post", "Canc", "Susp"))


def event_teams(slug):
    """'nba-cha-orl-2026-12-23' -> ('nba', 'cha', 'orl'). The moneyline's YES side is the first team."""
    p = slug.split("-")
    return p[0], norm(p[1]), norm(p[2])


class Paper:
    def __init__(self, writer, watch: set, state_file: Path):
        self.w, self.watch, self.state_file = writer, watch, state_file
        self.lock = threading.Lock()
        self.quotes = {}      # market -> dict(bid, ask, type, event, fee)
        self.live = {}        # event -> bool
        self.orders = {}      # order id -> open maker order
        self.done = set(json.loads(state_file.read_text())) if state_file.exists() else set()
        self.kal = {}         # (pair frozenset, team) -> (mid, ts)
        self.ev_by_pair = {}  # (league, frozenset) -> event slug
        self.ml = {}          # event -> its moneyline market slug (not always aec-{event}: e.g. '-v2')
        self.ladder_watch = {}  # market -> time until which its book is polled (ladder signals)
        self.ladders = {}       # ladder base -> {rung: market}
        self.start = {}         # event -> scheduled start (datetime)
        self.over = set()       # events that have finished

    # ---------- plumbing ----------
    def feed(self, stream, rows):
        if stream.startswith("paper_"):
            return
        with self.lock:
            try:
                getattr(self, f"on_{stream}", lambda r: None)(rows)
            except Exception:
                log.exception("paper %s", stream)

    def once(self, key):
        if key in self.done:
            return False
        self.done.add(key)
        try:
            self.state_file.write_text(json.dumps(sorted(self.done)))
        except OSError:
            log.exception("paper state")
        return True

    def emit(self, stream, **r):
        r.setdefault("ts", now())
        self.w.add(stream, [r])

    # ---------- inputs ----------
    def on_pm_events(self, rows):
        for r in rows:
            lv = is_live(r.get("period"), r.get("closed"))
            self.live[r["event"]] = lv
            lg, a, b = event_teams(r["event"])
            self.ev_by_pair[(lg, frozenset([a, b]))] = r["event"]
            if r.get("start"):
                try:
                    self.start[r["event"]] = datetime.fromisoformat(str(r["start"]).replace("Z", "+00:00"))
                except ValueError:
                    pass
            fin = bool(r.get("closed")) or str(r.get("period") or "").startswith(("F", "Post", "Canc"))
            if fin:
                self.over.add(r["event"])
            if not lv:
                for oid, o in list(self.orders.items()):
                    s1 = o["strat"] in ("S1", "S1b")
                    if o["event"] == r["event"] and (s1 or fin):
                        self.cancel(oid, "game_not_live" if s1 else "game_over")

    def on_pm_quotes(self, rows):
        for r in rows:
            q = dict(bid=r.get("bid"), ask=r.get("ask"), type=r.get("type") or "", event=r["event"],
                     fee=r.get("fee_coef") or 0.0,
                     open=r.get("status") in (None, "MARKET_STATUS_OPEN") and not r.get("closed"))
            self.quotes[r["market"]] = q
            lm = LADDER.match(r["market"]) if "_player_" in q["type"] else None
            if lm:
                self.ladders.setdefault(lm.group(1), {})[int(lm.group(2))] = r["market"]
            if q["type"].endswith(("moneyline", "full_game_winner")):
                self.ml[r["event"]] = r["market"]
            if q["type"] == S4_TYPE:
                self.s4_check(r["market"], q)
            if self.live.get(r["event"]):
                self.s1_check(r["market"], q)
                if q["type"].endswith(("moneyline", "full_game_winner")) and r["event"].startswith("nfl-"):
                    self.s3_check(r["event"], r["market"])
            for oid, o in list(self.orders.items()):
                if o["market"] != r["market"]:
                    continue
                if not q["open"]:
                    self.cancel(oid, "market_closed"); continue
                if o["strat"] in ("S1", "S1b"):
                    a_l = q["ask"] if o["long"] == "yes" else (1 - q["bid"] if q["bid"] is not None else None)
                    if a_l is not None and a_l > S1_CANCEL:
                        self.cancel(oid, "longshot_above_15c")
                elif o["strat"] == "S4" and q["bid"] is not None and q["ask"] is not None:
                    if abs((q["bid"] + q["ask"]) / 2 - o["px"]) > S4_STALE:
                        self.cancel(oid, "price_moved_10c")

        self.ladder_scan(rows)

    # ---------- L1: player-prop ladder coherence (measurement only, no trades) ----------
    def ladder_scan(self, rows):
        t = time.time()
        for m, until in list(self.ladder_watch.items()):
            if until < t:
                self.ladder_watch.pop(m, None)
                self.unwatch(m)
        bases = {LADDER.match(r["market"]).group(1) for r in rows
                 if "_player_" in (r.get("type") or "") and LADDER.match(r["market"])}
        for base in bases:
            rungs = sorted(self.ladders.get(base, {}).items())
            for (klo, mlo), (khi, mhi) in zip(rungs[:-1], rungs[1:]):
                a, b = self.quotes[mlo], self.quotes[mhi]
                if not (a["open"] and b["open"]) or a["ask"] is None or b["bid"] is None:
                    continue
                th = a["fee"] or 0.11
                edge = b["bid"] - a["ask"] - th * (a["ask"] * (1 - a["ask"]) + b["bid"] * (1 - b["bid"]))
                if edge <= L1_MIN_EDGE:
                    continue
                self.emit("paper_signals", strat="L1", event=a["event"], market=mlo, market2=mhi,
                          px=a["ask"], px2=b["bid"], edge=edge, live=bool(self.live.get(a["event"])))
                if len(self.ladder_watch) < L1_MAX_WATCH:
                    for mk in (mlo, mhi):
                        self.ladder_watch[mk] = t + L1_WATCH_S
                        self.watch.add(mk)

    def on_kalshi(self, rows):
        for r in rows:
            ev, tk = r.get("event") or "", r.get("ticker") or ""
            if not ev.startswith("KXNFLGAME-") or r.get("yes_bid") is None or r.get("yes_ask") is None:
                continue
            team = norm(tk.rsplit("-", 1)[-1])
            self.kal[team] = ((r["yes_bid"] + r["yes_ask"]) / 2, r["ts"])
        for (lg, pair), ev in list(self.ev_by_pair.items()):
            if lg == "nfl" and self.live.get(ev):
                self.s3_check(ev, self.ml.get(ev))

    def on_espn(self, rows):
        for r in rows:
            if r.get("league") != "nba" or r.get("state") != "in" or r.get("period") != 4:
                continue
            try:
                secs, hs, as_ = float(r.get("clock")), float(r["home_score"]), float(r["away_score"])
            except (TypeError, ValueError, KeyError):
                continue
            if not (0 < secs <= S2_SECS) or abs(hs - as_) < S2_LEAD:
                continue
            home, away = norm(r.get("home")), norm(r.get("away"))
            ev = self.ev_by_pair.get(("nba", frozenset([home, away])))
            if ev is None:
                self.skip("S2", r.get("espn_id"), "no_pm_event"); continue
            leader = home if hs > as_ else away
            self.s2_buy(ev, leader, dict(secs=secs, lead=abs(hs - as_)))

    def on_pm_book(self, rows):
        for b in rows:
            for oid, o in list(self.orders.items()):
                if o["market"] == b["market"]:
                    self.maker_update(oid, o, b)

    # ---------- S1: maker longshot fade ----------
    def s1_check(self, market, q):
        if not q["type"].endswith(S1_TYPES) or q["bid"] is None or q["ask"] is None:
            return
        if S1_MIN <= q["ask"] <= S1_MAX:
            long, a_l = "yes", q["ask"]
            side, p = "sell", round(a_l + 0.01, 4)       # sell YES above the best ask
        elif S1_MIN <= 1 - q["bid"] <= S1_MAX:
            long, a_l = "no", 1 - q["bid"]
            side, p = "buy", round(q["bid"] - 0.01, 4)   # = sell NO at a_l + 1c
        else:
            return
        if self.once(f"S1|{market}"):
            self.s1_place("S1", market, q, long, side, p, a_l)
        fam = "|".join((q["event"], q["type"], long, "pos" if "-pos-" in market else "neg" if "-neg-" in market else ""))
        if f"S1b|{market}" not in self.done:
            # a ladder slot is a once-key, so the cap survives restarts
            slot = next((i for i in range(S1B_CAP) if f"S1bfam|{fam}|{i}" not in self.done), None)
            if slot is not None:
                self.once(f"S1bfam|{fam}|{slot}")
                self.once(f"S1b|{market}")
                self.s1_place("S1b", market, q, long, side, p, a_l)
            else:
                self.skip("S1b", market, "ladder_cap")

    def s1_place(self, strat, market, q, long, side, p, a_l):
        cost = (1 - p) if side == "sell" else p
        oid = uuid.uuid4().hex[:12]
        o = dict(id=oid, strat=strat, event=q["event"], market=market, mtype=q["type"], long=long,
                 side=side, px=p, shares=round(S1_USD / cost, 2), cost_ps=cost, filled=0.0,
                 queue=None, vol=None, a_long=a_l)
        self.orders[oid] = o
        self.watch.add(market)
        self.emit("paper_orders", action="place", **{k: o[k] for k in
                  ("id", "strat", "event", "market", "mtype", "long", "side", "px", "shares", "cost_ps", "a_long")})

    # ---------- S4: maker under on player points props ----------
    def s4_check(self, market, q):
        ev = q["event"]
        if not ev.startswith("nba-") or ev in self.over or not q["open"]:
            return
        if q["bid"] is None or q["ask"] is None or q["ask"] - q["bid"] > S4_MAX_WIDTH + 1e-9:
            return
        if not (S4_LO <= q["ask"] <= S4_HI):
            return
        live = bool(self.live.get(ev))
        st = self.start.get(ev)
        if not live and (st is None or not (0 <= (st - now()).total_seconds() <= S4_PRE_MIN * 60)):
            return
        if sum(1 for o in self.orders.values() if o["strat"] == "S4" and o["event"] == ev) >= S4_PER_GAME:
            return
        if not self.once(f"S4|{market}"):
            return
        p = round(q["ask"], 4)               # join the best ask: sell YES = buy the under
        cost = 1 - p
        oid = uuid.uuid4().hex[:12]
        o = dict(id=oid, strat="S4", event=ev, market=market, mtype=q["type"], long="no",
                 side="sell", px=p, shares=round(S4_USD / cost, 2), cost_ps=cost, filled=0.0,
                 queue=None, vol=None, a_long=cost, phase="live" if live else "pregame")
        self.orders[oid] = o
        self.watch.add(market)
        self.emit("paper_orders", action="place", **{k: o[k] for k in
                  ("id", "strat", "event", "market", "mtype", "long", "side", "px", "shares", "cost_ps", "a_long", "phase")})

    def maker_update(self, oid, o, b):
        p, side = o["px"], o["side"]
        lv = "ask" if side == "sell" else "bid"
        better = (lambda x: x <= p + 1e-9) if side == "sell" else (lambda x: x >= p - 1e-9)
        vol = b.get("shares_traded")
        if o["queue"] is None:    # order becomes active at its first book snapshot
            o["queue"] = sum(b.get(f"{lv}_qty{i}") or 0 for i in range(1, 11)
                             if b.get(f"{lv}_px{i}") is not None and better(b[f"{lv}_px{i}"]))
            o["vol"] = vol
            self.emit("paper_orders", action="activate", id=oid, strat=o["strat"], market=o["market"],
                      queue_ahead=o["queue"], shares_traded=vol)
            return
        fill = 0.0
        opp = b.get("bid_px1") if side == "sell" else b.get("ask_px1")
        if opp is not None and ((side == "sell" and opp >= p - 1e-9) or (side == "buy" and opp <= p + 1e-9)):
            fill, why = o["shares"] - o["filled"], "crossed"
        elif vol is not None and o["vol"] is not None and vol > o["vol"]:
            ltp = b.get("last_trade_px")
            dv = vol - o["vol"]
            if ltp is not None and ((side == "sell" and ltp >= p - 1e-9) or (side == "buy" and ltp <= p + 1e-9)):
                take = min(o["queue"], dv)
                o["queue"] -= take
                fill, why = min(dv - take, o["shares"] - o["filled"]), "traded_through"
        if vol is not None:
            o["vol"] = vol
        if fill > 1e-9:
            o["filled"] += fill
            mid = (b["bid_px1"] + b["ask_px1"]) / 2 if b.get("bid_px1") and b.get("ask_px1") else None
            self.emit("paper_fills", order=oid, strat=o["strat"], event=o["event"], market=o["market"],
                      side=side, px=p, qty=round(fill, 4), cost_ps=o["cost_ps"], fee=0.0, how=why, mid=mid)
            if o["filled"] >= o["shares"] - 1e-6:
                self.orders.pop(oid, None)
                self.unwatch(o["market"])

    def unwatch(self, m):
        """Stop book-polling m only if no open order or ladder watch still needs it."""
        if m not in self.ladder_watch and not any(o["market"] == m for o in self.orders.values()):
            self.watch.discard(m)

    def cancel(self, oid, why):
        o = self.orders.pop(oid, None)
        if o:
            self.unwatch(o["market"])
            self.emit("paper_orders", action="cancel", id=oid, strat=o["strat"], market=o["market"],
                      reason=why, filled=o["filled"])

    # ---------- taker helpers (S2, S3) ----------
    def taker_buy(self, strat, ev, team_yes: bool, why: dict):
        mk = self.ml.get(ev)
        q = self.quotes.get(mk)
        if not q or q["bid"] is None or q["ask"] is None:
            self.skip(strat, ev, "no_quote"); return
        px = q["ask"] if team_yes else round(1 - q["bid"], 4)
        if not (0 < px < 1):
            self.skip(strat, ev, "bad_price"); return
        usd = S2_USD if strat == "S2" else S3_USD
        shares = usd / px
        fee = q["fee"] * shares * px * (1 - px)
        self.emit("paper_fills", order=uuid.uuid4().hex[:12], strat=strat, event=ev, market=mk,
                  side="buy" if team_yes else "sell", px=q["ask"] if team_yes else q["bid"],
                  qty=round(shares, 4), cost_ps=px, fee=round(fee, 4), how="taker",
                  mid=(q["bid"] + q["ask"]) / 2, info=json.dumps(why))

    def s2_buy(self, ev, leader, info):
        if not self.live.get(ev) or f"S2|{ev}" in self.done:
            return
        _, c1, _ = event_teams(ev)
        if self.once(f"S2|{ev}"):
            self.taker_buy("S2", ev, leader == c1, info)

    def s3_check(self, ev, mk):
        q = self.quotes.get(mk)
        if not q or q["bid"] is None or q["ask"] is None:
            return
        _, c1, c2 = event_teams(ev)
        t = now()
        for team, px in ((c1, q["ask"]), (c2, 1 - q["bid"])):
            k = self.kal.get(team)
            if not k or (t - k[1]).total_seconds() > S3_KAL_AGE:
                continue
            fee_ps = q["fee"] * px * (1 - px)
            if px + fee_ps <= k[0] - S3_EDGE and self.once(f"S3|{ev}|{team}"):
                self.taker_buy("S3", ev, team == c1, dict(kalshi_mid=k[0], pm_px=px, fee_ps=fee_ps))

    def skip(self, strat, key, why):
        if self.once(f"skip|{strat}|{key}|{why}"):
            self.emit("paper_skips", strat=strat, key=str(key), reason=why)
