"""Study 8 (reports/PREREG_SELECTION.md): M2 = M1 plus the pregame line.

Model: P(home wins) = logistic(a + b*z + c*v), z = margin / sqrt(secs + 30),
v = s * (secs / 2880) / sqrt(secs + 30), s = -spread (home expected margin).
Fitted on every 4th-quarter play (secs <= 720) of history games with a pregame spread.
Trade as M1, plays with secs <= 720, games with an ESPN spread in nba_odds.parquet.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from sportsmodel.backtest import data as D  # noqa: E402
from sportsmodel.backtest.common import label_sample  # noqa: E402
from sportsmodel.backtest.fees import fee_per_contract, TAKER  # noqa: E402
from sportsmodel.backtest.bootstrap import cluster_ratio  # noqa: E402
from run_blowout import raw_event, first_fill, entry  # noqa: E402

H = ROOT / "data" / "espn"
XS = [0.03, 0.05, 0.08]
LAG, WIN, SECS = 15, 120, 720
OUT = ROOT / "reports"


def z(margin, secs):
    return np.asarray(margin, float) / np.sqrt(np.asarray(secs, float) + 30)


def v(s, secs):
    secs = np.asarray(secs, float)
    return np.asarray(s, float) * (secs / 2880) / np.sqrt(secs + 30)


def p_home(a, b, c, margin, secs, s):
    return 1 / (1 + np.exp(-(a + b * z(margin, secs) + c * v(s, secs))))


def history_states():
    f = OUT / "selection_m2_history_states.parquet"
    if f.exists():
        return pd.read_parquet(f)
    g = pd.read_parquet(H / "nba_hist_games.parquet")
    g = g[g.season_type.isin([2, 3]) & g.home_id.astype(int).le(30) & g.away_id.astype(int).le(30)]
    od = pd.read_parquet(H / "nba_hist_odds.parquet").dropna(subset=["spread"])
    sp = dict(zip(od.espn_id, -od.spread.astype(float)))
    g = g[g.espn_id.isin(sp)]
    rows = []
    for r in g.itertuples():
        fp = H / "nba_hist_plays" / f"{r.espn_id}.parquet"
        if not fp.exists():
            continue
        p = pd.read_parquet(fp)
        if p.empty:
            continue
        p = p.assign(home=p.home.cummax(), away=p.away.cummax())
        if p.home.iloc[-1] != r.home_score or p.away.iloc[-1] != r.away_score or r.home_score == r.away_score:
            continue
        q = p[(p.period == 4) & (p.clock <= SECS)]
        if q.empty:
            continue
        rows.append(pd.DataFrame(dict(espn_id=r.espn_id, margin=(q.home - q.away).values,
                                      secs=q.clock.values, s=sp[r.espn_id],
                                      y=int(r.home_score > r.away_score))))
    d = pd.concat(rows, ignore_index=True)
    d.to_parquet(f)
    return d


def fit_model(d, log):
    X = sm.add_constant(pd.DataFrame(dict(z=z(d.margin, d.secs), v=v(d.s, d.secs))))
    m = sm.Logit(d.y.astype(float), X).fit(disp=0)
    # game-clustered standard errors (many plays per game)
    mc = sm.Logit(d.y.astype(float), X).fit(disp=0, cov_type="cluster",
                                             cov_kwds=dict(groups=pd.factorize(d.espn_id)[0]))
    a, b, c = m.params["const"], m.params["z"], m.params["v"]
    log.append(f"history: {d.espn_id.nunique()} games, {len(d)} Q4 plays with secs<={SECS}")
    log.append("model: " + ", ".join(f"{k}={m.params[k]:.4f} (cluster se {mc.bse[k]:.4f})" for k in m.params.index))
    ph = m.predict(X)
    m1 = 1 / (1 + np.exp(-(0.1404 + 5.5922 * z(d.margin, d.secs))))   # M1's frozen model
    cal = pd.DataFrame(dict(p=ph, m1=m1, y=d.y)).assign(dec=lambda x: pd.qcut(x.p, 10, duplicates="drop"))
    cal = cal.groupby("dec", observed=True).agg(n=("y", "size"), model=("p", "mean"), actual=("y", "mean"))
    log.append("calibration by decile (history, M2 model):\n" + cal.to_string())
    log.append(f"history Brier: M2 {((ph - d.y) ** 2).mean():.4f}, M1 {((m1 - d.y) ** 2).mean():.4f}; "
               f"log loss: M2 {-np.mean(d.y * np.log(ph) + (1 - d.y) * np.log(1 - ph)):.4f}, "
               f"M1 {-np.mean(d.y * np.log(m1) + (1 - d.y) * np.log(1 - m1)):.4f}")
    return a, b, c


def kalshi_entries(a, b, c):
    g = D.games("nba")
    od = pd.read_parquet(H / "nba_odds.parquet").dropna(subset=["spread"])
    sp = dict(zip(od.espn_id.astype(str), -od.spread.astype(float)))
    mk = D.markets("KXNBAGAME")
    ev = dict(zip(mk.event_ticker.str.split("-").str[1], mk.event_ticker))
    out = []
    for n, (key, gr) in enumerate(g.iterrows()):
        if key not in ev or str(gr["espn_id"]) not in sp:
            continue
        s_home = sp[str(gr["espn_id"])]
        plays = D.load_plays("nba", gr["espn_id"])
        if plays is None:
            continue
        tr = raw_event("KXNBAGAME", "nba", ev[key], gr)
        if tr is None:
            continue
        home, away = gr["home"], gr["away"]
        tk = {t: tr[tr.team_espn == t].ticker.unique() for t in (home, away)}
        if not len(tk[home]) and not len(tk[away]):
            continue
        final = plays.wallclock.iloc[-1]
        cand = plays[(plays.ot == 0) & (plays.secs_left > 0) & (plays.secs_left <= SECS)]
        todo = list(XS)
        for _, s in cand.iterrows():
            if not todo:
                break
            t0 = s.wallclock + pd.Timedelta(seconds=LAG)
            if t0 >= final:
                break
            t1 = min(t0 + pd.Timedelta(seconds=WIN), final)
            ph = p_home(a, b, c, s.home - s.away, s.secs_left, s_home)
            best = None
            for team, pt in ((home, ph), (away, 1 - ph)):
                other = away if team == home else home
                f = via = None
                if len(tk[team]):
                    f = first_fill(tr, tk[team][0], 1, t0, t1); via = "yes"
                if f is None and len(tk[other]):
                    f = first_fill(tr, tk[other][0], 0, t0, t1); via = "no"
                if f is None:
                    continue
                q, o, ts, _ = f
                e = pt - q - float(fee_per_contract(q, TAKER))
                if best is None or e > best[0]:
                    best = (e, team, q, o, pt, via)
            if best is None:
                continue
            for X in [x for x in todo if best[0] >= x]:
                e, team, q, o, pt, via = best
                out.append(dict(event=key, X=X, tip=plays.wallclock.iloc[0], secs_left=s.secs_left,
                                margin=s.home - s.away, spread_home=-s_home, team=team, is_home=team == home, via=via,
                                q=q, model=pt, edge=e, o=o, pnl=entry(q, o), cost=100.0))
                todo.remove(X)
        if n % 200 == 0:
            print("kalshi", n, len(out), flush=True)
    d = label_sample(pd.DataFrame(out), "nba")
    return d[~d.preseason]


def main():
    log = []
    a, b, c = fit_model(history_states(), log)
    e = kalshi_entries(a, b, c)
    e.to_parquet(OUT / "selection_m2_entries.parquet")
    disc = e[e["sample"] == "discovery"]
    rows = []
    for X, gx in disc.groupby("X"):
        r = cluster_ratio(gx, "pnl", "cost", seed=11)
        rows.append(dict(X=X, games=len(gx), avg_price=gx.q.mean(), avg_model=gx.model.mean(),
                         win_rate=gx.o.mean(), home_share=gx.is_home.mean(),
                         avg_margin_for_team=np.where(gx.is_home, gx.margin, -gx.margin).mean(),
                         roi=r["point"], lo=r["lo"], hi=r["hi"], p=r["p_le0"],
                         passes=r["p_le0"] < 0.05 / len(XS)))
    res = pd.DataFrame(rows)
    res.to_csv(OUT / "selection_m2.csv", index=False)
    d3 = disc[disc.X == XS[0]]
    log.append(f"Brier on X={XS[0]} entries: market {((d3.q - d3.o) ** 2).mean():.4f}, "
               f"model {((d3.model - d3.o) ** 2).mean():.4f}")
    log.append("DISCOVERY (holdout not computed unless a threshold passes):\n" + res.to_string())
    txt = "\n".join(log)
    print(txt)
    (OUT / "selection_m2.txt").write_text(txt + "\n")


if __name__ == "__main__":
    main()
