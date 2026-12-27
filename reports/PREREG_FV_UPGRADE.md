# Pre-registration: fair-value model upgrade (NFL field position, pregame anchor at tip)

Written and committed before any of the variants below are fitted.

## Why

A diagnostic on the discovery seasons compared the model and the Kalshi moneyline price,
one value per minute (`reports/EXPLORE_CROSSINGS.md` data). It showed:

- **Log loss, model minus market** (positive = market better):
  - NBA: +0.005 [+0.001, +0.009];
  - NFL: +0.018 [+0.009, +0.028].
- **The gap is concentrated late.** In the last 5% of regulation it is NBA +0.019 and NFL
  +0.111.
- **When the two disagree by more than 10¢, the outcome sides with the market.**
- **Likely cause.** The NFL model ignores who has the ball and where. Late in a game that
  decides most of the win probability. Both models also take the pregame strength from the
  hour before tip, which can miss late news such as inactives and lineups.

## Variants

Base models, refit on the train split:
- NBA: N0 = M1, the pre-registered v2 model with possession.
- NFL: F0 = M0 (`sportsmodel/fairvalue/margin.py`).

**F1 (NFL field position).**
- Formula: μ += poss·g·min(1, secs_left/120), where g = c0 + c1·z + c2·z² + c3·late_down.
- What each term means:
  - poss = +1 if the home team has the ball, −1 if the away team does;
  - z = 1 − yardline/100, from 0 at the team's own goal line to 1 at the opponent's;
  - late_down = 1 on 3rd or 4th down, else 0;
  - g is the expected points of the current possession;
  - min(1, secs_left/120) shrinks it when too little time is left to finish a drive.
- The state comes from the next scrimmage snap after the grid time, from ESPN start-of-play
  fields.
- Kickoffs, timeouts and other non-scrimmage rows get g = 0.
- c0–c3 are fit by maximum likelihood together with the other parameters.

**A (pregame anchor at tip), for both leagues.**
- What changes: d is built from p_tip instead of the 60-minute volume-weighted average.
- p_tip = the median home-perspective price of prints in the 15 minutes before tip. It needs
  at least 10 prints; otherwise the old value is used.
- Variants: N1 = N0 + A; F2 = (selected of F0/F1) + A.

## Splits (by tip date)

| Split | NBA | NFL |
|---|---|---|
| Train | before 2026-03-01 | before 2025-12-01 |
| Validation | 2026-03-01 to the end of the discovery seasons | 2025-12-01 to the end of the discovery seasons |
| Holdout (reused) | from 2026-10-20 (through the data collected so far) | from 2026-09-09 |
| Forward holdout | NBA and NFL games after 2026-12-21, once enough are collected | |

The holdout season was already used for other questions (`REPORT.md`, `FAIRVALUE.md`, NBA v2
H1 and H2), but never for these variants.

## Metric

Log loss of P(home wins) against the result, scored on the Kalshi minute grid:
- regulation only, secs_left > 0;
- probabilities clipped to [0.01, 0.99];
- game-clustered bootstrap with 10,000 resamples.

## Selection (validation)

These steps are applied in order:

1. **NFL:** adopt F1 if F1 − F0 has a 95% CI entirely below 0.
2. **Both leagues:** adopt A if (current selection + A) − current selection has a 95% CI
   entirely below 0.
3. The variant list is closed. No other variant is fitted on these data under this
   pre-registration.

## Confirmation (holdout, one shot)

These run only for adopted changes, with Bonferroni-corrected CIs over the number of tests
run.

- **H1:** each adopted change improves log loss over its base (CI below 0).
- **Reported, not a pass/fail test:** selected model − market log loss, overall and in the
  last 5% of regulation. "At market accuracy" will be claimed only if that CI's upper bound is
  below +0.002.
- If nothing is adopted on validation, the holdout is not looked at.

## Also pre-registered: crossing/jump learning tests (from `EXPLORE_CROSSINGS.md`)

These run on the holdout once, with a Bonferroni split over 2.

- **C1:** NBA, jumps of 12¢ or more. The edge sign·(y − p[t+1]) is greater than 0.
- **C2:** NBA, pull-away measured from 1 minute after a crossing. mean(f_stop − f_0) is
  greater than 0.

Neither is tradable as a taker in discovery. These tests ask whether the under-reaction is
real, not whether it pays.

## Addition 2026-12-27: one-shot test of F1 on the 2026 NFL season

Written after the validation result (F1 − F0 = −0.0042 [−0.0111, +0.0031] on 88 games, not
adopted) and before any 2026-season data is scored.

- **Data:** NFL games from 2026-09-09 through 2026-12-20 that have Kalshi minute prices and
  ESPN play-by-play (220 games). No model has been scored on them before.
- **Fit:** F0 and F1 refit on all discovery games (train + validation), with the same code
  and the same definitions as above (`scripts/fv_upgrade.py holdout nfl`).
- **Single test (H-F1):** log loss of F1 − F0 on the minute grid, regulation only.
  - Pass if the 95% game-clustered CI is entirely below 0.
  - Only one test, so no Bonferroni split.
- **Reported, not tested:**
  - the same difference in the last 5% of regulation;
  - F0 − market and F1 − market.
- **If it passes,** F1 replaces F0 as the NFL fair-value model. If not, F0 stays, and F1 is
  reported as directionally right but unconfirmed.
- **No other variant** is tried on these games.
