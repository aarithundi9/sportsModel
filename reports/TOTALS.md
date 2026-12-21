# Totals study (NBA and NFL)

Code: `scripts/collect_espn_odds.py`, `scripts/run_totals.py`, `scripts/run_totals_ingame.py`.
Outputs: `reports/totals_*.csv`.

## Data

- **Kalshi trades:** `KXNBATOTAL` (29.5k markets, about 13M trades) and `KXNFLTOTAL` (11.4k
  markets, 1.8M trades).
- **Sportsbook lines:** DraftKings closing totals from ESPN pickcenter, for 1,481 NBA and 327
  NFL games.
- **Kalshi pregame line:** for each game, fit P(over k) = 1 − Φ((k − L)/s) across strikes to
  each strike's volume-weighted price in the hour before tip.
- **Check:** Kalshi line − book line has mean +0.08 and sd 0.76 points (NBA), and +0.01 and
  0.43 (NFL). Kalshi pregame totals are priced like a sharp sportsbook.
- **Samples:** discovery is the 2025-26 season; holdout is the current season. Residual e =
  actual total (including OT) − line.

## T1: does the line lag league-wide scoring trends?

Regression: e_g = a + b·(mean residual of all games in the previous 7 days).

| | b, discovery | b, holdout |
|---|---|---|
| NBA, Kalshi line | +0.24 [−0.00, +0.49] | +0.31 [−0.22, +0.87] |
| NBA, book line | +0.19 [−0.07, +0.48] | +0.32 [−0.18, +0.87] |
| NFL, Kalshi line | −0.12 [−0.65, +0.46] | −0.49 [−1.02, +0.02] |

- **NBA** is weakly positive in both seasons: the market may under-adjust to a week-long
  league trend by about a quarter of it. But both CIs touch 0, and the predicted edge is under
  1 point against an 18-point sd per game.
- **The trading check** (bet the Kalshi strike nearest the line, pregame price plus taker fee)
  is noise in every cell.
- **NFL** has too few games to say anything.

## T2: team-level difference-in-differences (two-way fixed effects)

Regression: e_g = date FE + b·(team A's mean residual over its previous 5 games + team B's).
The date fixed effects remove the league-wide drift on each day. b > 0 would mean the line
under-reacts to team-specific scoring changes.

| | b, discovery | b, holdout |
|---|---|---|
| NBA, Kalshi line | −0.02 [−0.14, +0.09] | −0.02 [−0.19, +0.16] |
| NFL, Kalshi line | +0.03 [−0.26, +0.30] | +0.05 [−0.12, +0.22] |

**No under-reaction:** the market fully prices teams' recent over/under results. The NBA
intervals are tight enough to rule out anything tradable.

## T3: in-game pace

Model: remaining points ~ Normal(α·L·τ + β·surprise·τ/(1 − τ), s²), where:

- L is the pregame line and τ is the fraction of regulation left;
- surprise = points scored so far − L·(1 − τ);
- the model is fit on ESPN discovery states only.

**Does pace persist?** β = 0 would mean scoring so far says nothing about the scoring rate for
the rest of the game.

| | β, discovery | β, holdout |
|---|---|---|
| NBA | −0.02 [−0.05, +0.02] | −0.00 [−0.05, +0.04] |
| NFL | +0.01 [−0.04, +0.06] | +0.03 [−0.04, +0.09] |

α ≈ 1.00 (NBA). **A hot or cold start carries no information about the rest of the game.**
The best forecast of the final total is points so far + pregame line × fraction of time left.

**Against Kalshi live totals:**

- **Log loss:** the model alone is worse than the market (NBA +0.02 to +0.03), and the blend
  adds nothing on the holdout.
- **Overreaction slope** (regress y − price on price − model; negative means the market
  overreacts):
  - discovery: NBA −0.09 [−0.17, −0.01], NFL −0.12 [−0.25, −0.00]. The market overreacted to
    pace last season.
  - holdout: NBA +0.05 [−0.08, +0.16], NFL +0.03 [−0.11, +0.17]. Gone.
- **Gap trades:** NBA returned +5% to +16% in discovery and −5% to −11% in the holdout (8¢
  threshold: −8.9% [−15.7, −2.0]). NFL is about 0 in both.

## Verdict

- **Same pattern as spreads.** When Kalshi's totals markets were new, they over-reacted to
  early scoring pace. That edge is gone this season.
- **Pregame totals are efficient:** no team-level lag, and at most a tiny, untradable league
  drift.
- **What carries over:** "pace doesn't persist" (β ≈ 0) is a robust structural fact. The
  in-game totals overreaction trade is a candidate for newer, thinner venues (Polymarket US
  totals). That's the next test once the PM history finishes.
