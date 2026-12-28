# NBA late-game possession simulator (S0): results

The plan is in `PREREG_LATE_SIM.md`. Code: `scripts/late_sim.py`.

## What S0 does

For the last 3 minutes of regulation, S0 replaces the Normal margin model with a simulation:
- It plays out the remaining possessions 4,000 times.
- Each possession is drawn from real late-game possessions in the training games, matched on
  the offense's lead and the time left. The draw is the change in lead plus the seconds used.
- This captures intentional fouls, clock-running and free throws without coding them as rules.
- The training data has 12,669 possessions from 970 games.

## Results

Rows: Kalshi minute-grid rows with 0 < seconds left ≤ 180. Numbers are log-loss differences
(negative = S0 better), with 95% game-clustered CIs.

| Test | Games | S0 − N0 | Result | S0 − market | N0 − market |
|---|---|---|---|---|---|
| **H-S0 validation** (discovery games from 2026-03-01) | 420 | **−0.0073** [−0.0175, −0.0006] | **pass** | +0.0085 | +0.0159 |
| **H-S0 holdout** (2026-27 season, one shot) | 418 | **−0.0016** [−0.0055, +0.0015] | **fail** | +0.0068 | +0.0084 |
| Last 60 s, validation (info) | 411 | −0.0147 [−0.0366, −0.0006] | | +0.0117 | |
| Last 60 s, holdout (info) | 413 | −0.0036 [−0.0117, +0.0029] | | +0.0110 | |

## Reading

- **S0 is better than N0 in both samples, but the holdout gain is small and not significant.**
  Under the pre-registration, S0 is **not adopted**, and N0 stays the NBA model.
- **The validation gain shrank by about 80% on the holdout.** Part of the validation result was
  probably luck in that sample, which is exactly what the one-shot holdout is there to catch.
- **The gap to the market is smaller in the holdout for both models:** N0 is +0.008 behind
  there, versus +0.016 in validation. There was less to win this season.
- **In both samples, the market still beats both models in the last minute** (about +0.011).
  The market knows things the score and clock don't show: timeouts left, who is on the floor,
  the bonus, and which players are poor free-throw shooters.

## What it would take

- Adding timeouts and fouls-to-give would need play-by-play fields that are only partly in the
  ESPN feed.
- The NBA CDN feed now being recorded has these fields, but it's blocked from the cloud recorder
  so far.
- Any new variant needs a new pre-registration and forward games, because this holdout has now
  been used.
