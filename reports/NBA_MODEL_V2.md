# NBA model upgrade: results

The plan was fixed in advance in `PREREG_NBA_MODEL.md` (committed before any fitting).
Code: `scripts/build_features_nba.py`, `sportsmodel/fairvalue/nba_v2.py`, `scripts/run_nba_v2.py`,
`scripts/run_nba_v2_holdout.py`.

## Data

- 1,810 games. Splits: train 970 / validation 422 / holdout 418.
- Features come from ESPN play-by-play with team IDs. Possession was reconstructed for 96.7%
  of states.

## Validation (selection)

RPS = ranked probability score of the final-regulation-margin distribution; lower is better.
CIs are game-clustered.

| Variant | Val RPS | vs M0 [95% CI] | Notes |
|---|---|---|---|
| M0 current | 5.5964 | | |
| M1 + possession | 5.5911 | −0.0053 [−0.0087, −0.0018] | h = 0.43 pts for having the ball |
| M2 + state-dependent scale | 5.5901 | vs M1: −0.0011 [−0.0040, +0.0018] | not adopted |
| M3 Student-t | 5.5901 | | ν ≈ 61, i.e. essentially Normal: no heavy tails |
| G gradient boosting (benchmark) | 6.1378 | vs M1: +0.55 [+0.34, +0.74] | much worse, overconfident (U-shaped PIT) |

- **Selected:** M1 for margin. For totals, T1 vs T0 = −0.022 [−0.036, −0.008], so T1 was
  selected.
- **Bug fix in G, documented post hoc:** the first version memorised individual games, because
  each game contributed about 760 near-identical rows and the game-constant inputs identify
  the game. The fix caps rows per game and forces leaves to pool many games. G still loses
  badly, and it was not tuned further, since tuning would itself be data mining. Reading: with
  about 1,000 training games, the structural model is much more data-efficient than a
  flexible learner, and G finds no missing structure.
- **PIT deciles for M0–M3** are within about 0.08–0.115 (flat would be 0.10). Calibration is
  decent; the slight hump in the middle deciles says the tails are a bit too wide.

## Holdout (one shot)

97.5% CIs, from the Bonferroni split over two tests.

| Test | Diff | CI | Result |
|---|---|---|---|
| **H1:** M1 vs M0, RPS | −0.0100 | [−0.0143, −0.0056] | **pass**: possession is a real improvement |
| **H2:** blend(M1, Kalshi) vs Kalshi, log loss | +0.0009 | [−0.0016, +0.0034] | **fail**: no edge over the market |
| Secondary: T1 vs T0, RPS | −0.0052 | [−0.0206, +0.0106] | did not replicate |
| Info: M1 alone vs Kalshi, log loss | +0.0068 | [+0.0018, +0.0121] | market better |

## Conclusion

- **What held up:** possession is worth about 0.4 points and makes the model measurably
  better out of sample.
- **What didn't:** state-dependent variance, heavy tails and the flexible ML model added
  nothing.
- **Against the market:** even the improved model carries no information beyond the Kalshi
  price.
- **What could still help:** an edge from a model needs inputs the market is slow to price,
  such as lineups, injuries or foul trouble of specific players. Public game state alone
  isn't enough.
