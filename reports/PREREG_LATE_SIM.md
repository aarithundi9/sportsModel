# Pre-registration: NBA late-game possession simulator (S0)

Written 2026-12-28, before any simulator code was run. Author: Aarit Hundi (with Claude).

## Why

The NBA fair-value model N0 (Normal margin model + possession term, `FV_UPGRADE.md`) trails the
market by about 0.017 log loss in the last 5% of regulation. In the last 2–3 minutes the margin
is not Normal. Trailing teams foul, leading teams run the clock, and points come from free
throws. A simulator that plays out the remaining possessions should fit that endgame better.

## Model S0

S0 is used only when 0 < secs_left ≤ 180 in regulation. Everywhere else it equals N0.

**State.** Each state has three parts:
- M is the home margin.
- t is the seconds left.
- poss is who has the ball: +1 home, −1 away, 0 unknown. Unknown starts are 50/50.

**Possessions.** From the current state, possessions are played until t ≤ 0. Each possession is
resampled from real late-game possessions in the training games, matched on a bin of the
current state:
- Offense lead L = M · poss, binned as ≤ −10, −9..−4, −3..−1, 0, 1..3, 4..6, 7..9, ≥ 10.
- Time, binned as 0–24, 24–60, 60–120 and 120–180 seconds.

A resampled possession carries the points scored and the seconds used. Points can be scored by
either side (a defensive foul ends with the offense at the line, an and-one, and so on), so the
draw is the change in offense lead, not only offensive points. After each possession the ball
goes to the other team. If fewer than 30 training possessions fall in a bin, the next coarser
lead bin is pooled, moving toward 0, with the time bin fixed.

**Training possessions** come from ESPN rich play-by-play with `possession()` from
`build_features_nba.py`:
- A possession is a run of plays with the same team in possession.
- Its change in lead and its duration are taken from the first and last play of the run.
- Only regulation possessions that start with ≤ 180 s left are used, and only possessions
  with a known team.

**Team strength.** The pregame edge adds the N0 drift term β·d·τ to the simulated final margin.
Here:
- β is N0's fitted parameter, fit on train;
- d = σ₀·Φ⁻¹(p_pre) is the pregame expected margin;
- τ is the fraction of regulation left.

**Result.** P(home wins) = P(final margin > 0) + ½·P(final margin = 0). A regulation tie goes to
overtime, treated as 50/50.

**Monte Carlo.** 4,000 paths per state, random seed 0.

## Samples (same as FV_UPGRADE)

| Split | Games | Use |
|---|---|---|
| Train | Discovery games before 2026-03-01 | Possession tables and N0 parameters |
| Validation | Discovery games from 2026-03-01 | Selection test below |
| Holdout | 2026-27 season (from 2026-10-20) | One shot, only if validation passes |

## Hypotheses and decision rules

**H-S0 (validation).**
- Rows: Kalshi minute-grid rows with 0 < secs_left ≤ 180 in regulation.
- Measure: log loss of S0 minus N0, with a 95% game-clustered bootstrap CI (10,000 draws).
- Adopt S0 only if the CI's upper end is below 0.

**H-S0-holdout (one shot, only if H-S0 passes).**
- Same rows and the same rule, on holdout games.
- Possession tables and parameters are refit on all discovery games and then frozen.
- A flag file, `data/model/nba_late_sim_holdout_RUN`, stops a second run.

**Information only (no decision).**
- S0 minus market and N0 minus market on the same rows.
- Results within the last 60 seconds.

## Things fixed in advance

- The bins, the pooling rule, 4,000 paths, the seed, the 180-second window and the log-loss
  clip [0.01, 0.99].
- No bin, window or feature changes after looking at validation. If S0 fails, it is reported
  as a failure, and any new variant needs a new pre-registration.

## Implementation notes (added 2026-12-28, before any validation scoring)

These were added while writing the code, before validation was scored:
- **Tie rule.** The pregame drift makes the final margin non-integer, so "½ for a tie" is done
  with the same smoothing N0 uses: P(home wins) = mean over paths of Φ((final margin + drift)/0.5).
  - With no pregame edge, a regulation tie gives exactly ½.
  - With an edge, the drift tilts overtime slightly toward the favourite.
- **Buzzer.** A resampled possession longer than the time left (plus 1 s) scores nothing.
- **Duration floor.** Every possession uses at least 1 second.
- **Training-only checks first.** Before scoring validation, the code is checked on training
  states only: possession counts per bin, and the simulator's calibration on train states.
