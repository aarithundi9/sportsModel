# Pre-registration: NBA player-level features

Written and committed **before** any of the features below were computed or fit.

## Holdout status, stated honestly

The 2026-10-20 → 2026-12-21 holdout was used once already, for the possession model
(`NBA_MODEL_V2.md`). Re-testing new features on it is weaker evidence, because it is no longer
untouched. We still run a one-shot test on it, labelled "reused holdout". **The deciding test
is a forward holdout:** NBA games from 2026-12-22 on, which do not exist yet. It is evaluated
once at least 150 new games have been played.

## Splits

These are unchanged: train (to 2026-02-28), validation (2026-03-01 → 2026-06-30), reused
holdout (2026-10-20 → 2026-12-21), forward holdout (from 2026-12-22).

## Player rating (fixed definition, causal)

- **Production per minute** = (points + rebounds + assists) per on-court minute.
- It is computed from ESPN play-by-play over the player's previous games only (both seasons,
  rolling, no future data).
- Players with fewer than 5 prior games or 60 prior minutes get the league median.
- **On-court lineups** come from substitution plays ("X enters the game for Y"). At each period
  start, the lineup is the players whose first event in that period is not entering the game.

## Features (fixed list)

Each is computed for home (h) and away (a) at each 30-second state.

- **F1 foul trouble:** trouble = sum of ratings of players with fouls ≥ the period's threshold
  (2 in Q1, 3 in Q2, 4 in Q3, 5 in Q4).
- **F2 depletion:** depl = (starters' rating sum − current on-court rating sum) / starters' sum.
  Starters are the five on court at tip. This captures bench stints, and benching in
  blowouts.
- **F3 star absence:** a team's top-rated player has been off the court for more than 12 game
  minutes, in periods 3–4, while not in foul trouble. This is a mid-game injury or exit proxy.

## Variants

The base is M1 (the selected model: Normal, possession, s = σ·τ^γ).

| Name | Adds |
|---|---|
| P1 | M1 + φ·(trouble_a − trouble_h)·τ |
| P2 | P1 + λ·(depl_a − depl_h)·τ |
| P3 | P2 + ψ·(absent_a − absent_h)·τ |

All terms enter the mean only, and are fit by maximum likelihood on train.

## Selection (validation)

Same rule as before. The ranked probability score of the final-regulation-margin
distribution is the metric. The chain is P1 vs M1, P2 vs P1, P3 vs P2. Each step is adopted
only if its 95% game-clustered CI excludes 0, and the chain stops at the first failure.

## Tests

| Test | On | Bar |
|---|---|---|
| **H3:** selected vs M1, RPS | reused holdout | 97.5% CI |
| **H4:** blend(selected, Kalshi) vs Kalshi, log loss (KXNBAGAME + KXNBASPREAD) | reused holdout | 97.5% CI |
| **H3-F, H4-F:** the same two tests | forward holdout, once ≥ 150 games | the deciding results |

If nothing is selected on validation (P1 fails), there are no holdout tests at all, and
"no player-feature signal" is the result.

## Not allowed

Changing the rating definition, thresholds or features after seeing validation or holdout
numbers. Any such change is a new pre-registration, tested only on the forward holdout.
