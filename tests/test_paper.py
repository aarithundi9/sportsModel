"""Synthetic checks of the paper trader's rules (run: python -m pytest tests/test_paper.py or python tests/test_paper.py)."""
from datetime import datetime, timezone
from pathlib import Path
import tempfile
from sportsmodel.live.paper import Paper


class W:
    def __init__(self):
        self.rows = []

    def add(self, s, r):
        self.rows += [(s, x) for x in r]

    def get(self, s):
        return [x for t, x in self.rows if t == s]


def s1(rows):
    return [x for x in rows if x.get("strat") == "S1"]


def mk():
    w = W()
    p = Paper(w, set(), Path(tempfile.mkdtemp()) / "st.json")
    return w, p


def ts():
    return datetime.now(timezone.utc)


EV = "nba-cha-orl-2026-12-23"
LIVE = dict(event=EV, period="Q2", closed=False)


def book(m, bid, ask, vol, ltp, bq=100, aq=100):
    return dict(market=m, bid_px1=bid, bid_qty1=bq, ask_px1=ask, ask_qty1=aq, shares_traded=vol, last_trade_px=ltp)


def test_s1_fill_after_queue():
    w, p = mk()
    p.feed("pm_events", [LIVE])
    m = "aec-" + EV
    p.feed("pm_quotes", [dict(event=EV, market=m, type="basketball_team_full_game_winner", bid=0.04, ask=0.05, fee_coef=0.11)])
    o = s1(w.get("paper_orders"))[0]
    assert o["side"] == "sell" and abs(o["px"] - 0.06) < 1e-9 and o["long"] == "yes"
    assert m in p.watch
    # activation: ask levels at <= 0.06 are ahead of us: 0.05 x100 and 0.06 x50
    p.feed("pm_book", [dict(market=m, bid_px1=0.04, bid_qty1=10, ask_px1=0.05, ask_qty1=100, ask_px2=0.06, ask_qty2=50,
                            shares_traded=1000, last_trade_px=0.05)])
    assert s1(w.get("paper_orders"))[1]["queue_ahead"] == 150
    # 100 traded at 0.05: not at our price -> no fill, queue unchanged
    p.feed("pm_book", [book(m, 0.04, 0.06, 1100, 0.05)])
    assert not s1(w.get("paper_fills"))
    # 200 more traded, last at 0.06 -> 150 works off queue, 50 fill us
    p.feed("pm_book", [book(m, 0.05, 0.06, 1300, 0.06)])
    f = s1(w.get("paper_fills"))
    assert len(f) == 1 and abs(f[0]["qty"] - 50) < 1e-6 and abs(f[0]["cost_ps"] - 0.94) < 1e-9


def test_s1_no_side_and_cancel():
    w, p = mk()
    p.feed("pm_events", [LIVE])
    m = "asc-" + EV + "-pos-10pt5"
    p.feed("pm_quotes", [dict(event=EV, market=m, type="basketball_team_full_game_spread", bid=0.93, ask=0.95, fee_coef=0.11)])
    o = s1(w.get("paper_orders"))[0]
    assert o["long"] == "no" and o["side"] == "buy" and abs(o["px"] - 0.92) < 1e-9
    p.feed("pm_quotes", [dict(event=EV, market=m, type="basketball_team_full_game_spread", bid=0.80, ask=0.82, fee_coef=0.11)])
    assert w.get("paper_orders")[-1]["action"] == "cancel" and m not in p.watch
    # one order per market per game
    p.feed("pm_quotes", [dict(event=EV, market=m, type="basketball_team_full_game_spread", bid=0.93, ask=0.95, fee_coef=0.11)])
    assert len([o for o in s1(w.get("paper_orders")) if o["action"] == "place"]) == 1


def test_s1_ignores_pregame_and_props():
    w, p = mk()
    p.feed("pm_events", [dict(LIVE, period="NS")])
    p.feed("pm_quotes", [dict(event=EV, market="aec-" + EV, type="basketball_team_full_game_winner", bid=0.04, ask=0.05)])
    p.feed("pm_events", [LIVE])
    p.feed("pm_quotes", [dict(event=EV, market="x", type="basketball_player_points", bid=0.04, ask=0.05)])
    assert not w.get("paper_orders")


def test_s2_leader():
    w, p = mk()
    p.feed("pm_events", [LIVE])
    p.feed("pm_quotes", [dict(event=EV, market="aec-" + EV, type="basketball_team_full_game_winner", bid=0.10, ask=0.11, fee_coef=0.11)])
    # ORL (home, 2nd team = NO side) leads by 12 with 150 s left
    row = dict(league="nba", state="in", period=4, clock=150.0, home="ORL", away="CHA", home_score=100, away_score=88)
    p.feed("espn", [row, row])
    f = [x for x in w.get("paper_fills") if x["strat"] == "S2"]
    assert len(f) == 1 and f[0]["side"] == "sell" and abs(f[0]["cost_ps"] - 0.90) < 1e-9
    assert abs(f[0]["fee"] - 0.11 * f[0]["qty"] * 0.9 * 0.1) < 1e-3


def test_s3_cross_venue():
    w, p = mk()
    ev = "nfl-jax-dal-2026-12-24"
    p.feed("pm_events", [dict(event=ev, period="Q3", closed=False)])
    p.feed("kalshi", [dict(event="KXNFLGAME-26DEC24JACDAL", ticker="KXNFLGAME-26DEC24JACDAL-JAC", yes_bid=0.60, yes_ask=0.62, ts=ts())])
    p.feed("pm_quotes", [dict(event=ev, market="aec-" + ev, type="football_team_full_game_winner", bid=0.55, ask=0.56, fee_coef=0.11)])
    f = [x for x in w.get("paper_fills") if x["strat"] == "S3"]
    assert len(f) == 1 and f[0]["side"] == "buy"   # 0.56 + fee 0.027 <= 0.61 - 0.02




def test_moneyline_v2_slug():
    w, p = mk()
    ev = "nba-mia-bos-2026-12-25"
    p.feed("pm_events", [dict(event=ev, period="Q4", closed=False)])
    p.feed("pm_quotes", [dict(event=ev, market="aec-" + ev + "-v2", type="basketball_team_full_game_winner", bid=0.01, ask=0.02, fee_coef=0.11)])
    row = dict(league="nba", state="in", period=4, clock=100.0, home="BOS", away="MIA", home_score=130, away_score=80)
    p.feed("espn", [row])
    f = [x for x in w.get("paper_fills") if x["strat"] == "S2"]
    assert len(f) == 1 and f[0]["market"].endswith("-v2") and f[0]["side"] == "sell"


def test_l1_ladder_signal():
    w, p = mk()
    p.feed("pm_events", [LIVE])
    b = "astatc-" + EV + "-pts-lamel"
    T = "basketball_player_points"
    # coherent ladder: no signal
    p.feed("pm_quotes", [dict(event=EV, market=b + "-gte15", type=T, bid=0.60, ask=0.62, fee_coef=0.11),
                         dict(event=EV, market=b + "-gte20", type=T, bid=0.30, ask=0.32, fee_coef=0.11)])
    assert not w.get("paper_signals")
    # 20+ bid above 15+ ask by more than fees -> signal, both legs book-polled
    p.feed("pm_quotes", [dict(event=EV, market=b + "-gte20", type=T, bid=0.70, ask=0.72, fee_coef=0.11)])
    s = w.get("paper_signals")
    assert len(s) == 1 and s[0]["market"] == b + "-gte15" and s[0]["edge"] > 0.03
    assert {b + "-gte15", b + "-gte20"} <= p.watch
    assert not [o for o in w.get("paper_orders") if o["strat"] not in ("S4",)]  # L1 never trades
    # a closed rung never signals
    p.feed("pm_quotes", [dict(event=EV, market=b + "-gte15", type=T, bid=0.60, ask=0.62, fee_coef=0.11, closed=True)])
    assert len(w.get("paper_signals")) == 1


def test_s4_under_pregame_and_cap():
    from datetime import timedelta
    w, p = mk()
    st = (ts() + timedelta(minutes=30)).isoformat()
    p.feed("pm_events", [dict(event=EV, period="NS", closed=False, start=st)])
    T = "basketball_player_points"
    base = "astatc-" + EV + "-pts-p"
    rows = [dict(event=EV, market=f"{base}{i}-gte20", type=T, bid=0.43, ask=0.45, fee_coef=0.11,
                 status="MARKET_STATUS_OPEN") for i in range(12)]
    p.feed("pm_quotes", rows)
    o = [x for x in w.get("paper_orders") if x["strat"] == "S4"]
    assert len(o) == 5 and o[0]["side"] == "sell" and abs(o[0]["px"] - 0.45) < 1e-9 and o[0]["phase"] == "pregame"
    m = o[0]["market"]
    # pregame "not live" event updates must not cancel S4 orders
    p.feed("pm_events", [dict(event=EV, period="NS", closed=False, start=st)])
    assert not [x for x in w.get("paper_orders") if x["action"] == "cancel"]
    p.feed("pm_book", [book(m, 0.43, 0.45, 500, 0.45, aq=40)])          # activate: 40 ahead
    p.feed("pm_book", [book(m, 0.43, 0.45, 600, 0.45)])                  # 100 traded at 0.45
    f = w.get("paper_fills")
    assert len(f) == 1 and f[0]["strat"] == "S4" and abs(f[0]["qty"] - 60) < 1e-6
    # wide or out-of-band quotes never place
    p.feed("pm_quotes", [dict(event=EV, market=base + "x-gte30", type=T, bid=0.05, ask=0.10, fee_coef=0.11)])
    assert len([x for x in w.get("paper_orders") if x["action"] == "place"]) == 5
    # game over cancels what is left
    p.feed("pm_events", [dict(event=EV, period="FT", closed=False, start=st)])
    assert len([x for x in w.get("paper_orders") if x["action"] == "cancel"]) == 5


def test_s4_not_too_early():
    from datetime import timedelta
    w, p = mk()
    p.feed("pm_events", [dict(event=EV, period="NS", closed=False, start=(ts() + timedelta(hours=3)).isoformat())])
    p.feed("pm_quotes", [dict(event=EV, market="astatc-" + EV + "-pts-q-gte20", type="basketball_player_points",
                              bid=0.43, ask=0.45, fee_coef=0.11)])
    assert not w.get("paper_orders")



def test_s1b_ladder_cap():
    """S1b places at most 2 orders per (game, type, side, direction) ladder; S1 places all."""
    w, p = mk()
    p.feed("pm_events", [LIVE])
    T = "basketball_team_full_game_total"
    for k, bid in ((2345, 0.04), (2365, 0.03), (2385, 0.02), (2405, 0.02)):
        p.feed("pm_quotes", [dict(event=EV, market=f"tsc-{EV}-{k}", type=T, bid=bid, ask=bid + 0.01, fee_coef=0.11)])
    places = [o for o in w.get("paper_orders") if o["action"] == "place"]
    assert sum(o["strat"] == "S1" for o in places) == 4
    assert sum(o["strat"] == "S1b" for o in places) == 2
    assert any(s["reason"] == "ladder_cap" for s in w.get("paper_skips"))
    # spreads: '+' and '-' directions are separate ladders
    S = "basketball_team_full_game_spread"
    for m in (f"asc-{EV}-pos-15pt5", f"asc-{EV}-pos-17pt5", f"asc-{EV}-pos-19pt5", f"asc-{EV}-neg-15pt5"):
        p.feed("pm_quotes", [dict(event=EV, market=m, type=S, bid=0.03, ask=0.04, fee_coef=0.11)])
    s1b = [o for o in w.get("paper_orders") if o["action"] == "place" and o["strat"] == "S1b" and o["mtype"] == S]
    assert len(s1b) == 3
    # restart with the same state file: the cap still holds
    p2 = Paper(W(), set(), p.state_file)
    p2.feed("pm_events", [LIVE])
    p2.feed("pm_quotes", [dict(event=EV, market=f"tsc-{EV}-2425", type=T, bid=0.02, ask=0.03, fee_coef=0.11)])
    assert not any(o["strat"] == "S1b" for o in p2.w.get("paper_orders") if o["action"] == "place")


def test_watch_kept_while_other_order_open():
    """S1 and S1b rest on the same market: one filling must not stop book polling for the other."""
    w, p = mk()
    p.feed("pm_events", [LIVE])
    m = "aec-" + EV
    p.feed("pm_quotes", [dict(event=EV, market=m, type="basketball_team_full_game_winner", bid=0.04, ask=0.05, fee_coef=0.11)])
    a, b = [oid for oid in p.orders]
    p.cancel(a, "test")
    assert m in p.watch
    p.cancel(b, "test")
    assert m not in p.watch

if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
