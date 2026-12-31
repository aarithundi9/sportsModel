"""Study 7 (reports/PREREG_SELECTION.md): M1, late-game Kalshi NBA moneyline vs a
history win-probability model.

Model: P(home wins) = logistic(a + b*z), z = margin / sqrt(secs + 30), fitted on every
4th-quarter play with secs <= 360 in the ten pre-Kalshi ESPN seasons (Study 5 filters).
Trade: first play (secs <= 360, Q4, wallclock + 15 s) where model P(team) - price - fee >= X;
price = first taker buy of that side within 120 s. One entry per game, $100.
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
LAG, WIN, SECS = 15, 120, 360
OUT = ROOT / "reports"


def z(margin, secs):
    return np.asarray(margin, float) / np.sqrt(np.asarray(secs, float) + 30)


def history_states():
    f = OUT / "selection_m1_history_states.parquet"
    if f.exists():
        return pd.read_parquet(f)
    g = pd.read_parquet(H / "nba_hist_games.parquet")
    g = g[g.season_type.isin([2, 3]) & g.home_id.astype(int).le(30) & g.away_id.astype(int).le(30)]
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
                                      secs=q.clock.values, y=int(r.home_score > r.away_score))))
    d = pd.concat(rows, ignore_index=True)
    d.to_parquet(f)
    return d


def fit_model(d, log):
    X = sm.add_constant(pd.DataFrame(dict(z=z(d.margin, d.secs))))
    m = sm.Logit(d.y.astype(float), X).fit(disp=0)
    # game-clustered standard errors (many plays per game)
    mc = sm.Logit(d.y.astype(float), X).fit(disp=0, cov_type="cluster",
                                             cov_kwds=dict(groups=pd.factorize(d.espn_id)[0]))
    a, b = m.params["const"], m.params["z"]
    log.append(f"history: {d.espn_id.nunique()} games, {len(d)} Q4 plays with secs<={SECS}")
    log.append(f"model: a={a:.4f} (cluster se {mc.bse['const']:.4f}), b={b:.4f} (cluster se {mc.bse['z']:.4f})")
    ph = m.predict(X)
    cal = pd.DataFrame(dict(p=ph, y=d.y)).assign(dec=lambda x: pd.qcut(x.p, 10, duplicates="drop"))
    cal = cal.groupby("dec", observed=True).agg(n=("y", "size"), model=("p", "mean"), actual=("y", "mean"))
    log.append("calibration by decile (history):\n" + cal.to_string())
    return a, b


def kalshi_entries(a, b):
    g = D.games("nba")
    mk = D.markets("KXNBAGAME")
    ev = dict(zip(mk.event_ticker.str.split("-").str[1], mk.event_ticker))
    out = []
    for n, (key, gr) in enumerate(g.iterrows()):
        if key not in ev:
            continue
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
            ph = 1 / (1 + np.exp(-(a + b * z(s.home - s.away, s.secs_left))))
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
                                margin=s.home - s.away, team=team, is_home=team == home, via=via,
                                q=q, model=pt, edge=e, o=o, pnl=entry(q, o), cost=100.0))
                todo.remove(X)
        if n % 200 == 0:
            print("kalshi", n, len(out), flush=True)
    d = label_sample(pd.DataFrame(out), "nba")
    return d[~d.preseason]


def main():
    log = []
    a, b = fit_model(history_states(), log)
    e = kalshi_entries(a, b)
    e.to_parquet(OUT / "selection_m1_entries.parquet")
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
    res.to_csv(OUT / "selection_m1.csv", index=False)
    log.append("DISCOVERY (holdout not computed unless a threshold passes):\n" + res.to_string())
    txt = "\n".join(log)
    print(txt)
    (OUT / "selection_m1.txt").write_text(txt + "\n")


if __name__ == "__main__":
    main()
