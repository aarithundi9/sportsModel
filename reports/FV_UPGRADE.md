# Fair-value model upgrade: results

The plan is in `PREREG_FV_UPGRADE.md`. Code: `scripts/fv_upgrade.py`.

## Validation (selection)

Log loss of P(home wins) on the Kalshi minute grid, regulation only. 95% game-clustered CIs.

| League | Step | Diff | CI | Decision |
|---|---|---|---|---|
| NFL | F1 (field position) − F0 | −0.0042 | [−0.0111, +0.0031] | not adopted |
| NFL | F0 + tip anchor − F0 | +0.0005 | [−0.0006, +0.0017] | not adopted |
| NBA | N0 + tip anchor − N0 | −0.0001 | [−0.0008, +0.0006] | not adopted |

**The fitted NFL field-position term is sensible.**
- Fitted formula: g = −0.23 + 2.51·z + 2.20·z² − 1.00·late_down, where:
  - g is the expected points of the current possession;
  - z = 1 − yardline/100, from 0 at the team's own goal line to 1 at the opponent's;
  - late_down = 1 on 3rd or 4th down, else 0.
- What that implies: about +0.5 points at the team's own 25-yard line and about +4.5 at the
  opponent's goal line. That's close to standard NFL expected-points tables.
- In the last 5% of regulation it cut the model-minus-market gap from +0.035 to +0.004.
- But with only 88 validation games the overall improvement isn't significant. Under the
  pre-registration it is **not adopted, and the holdout isn't looked at**.

**The tip anchor changes almost nothing.** The 15-minute pre-tip median differs from the
60-minute average by only 0.4–0.6¢ on average.

## Model vs market (validation, information only)

| | All minutes | Last 5% of regulation |
|---|---|---|
| NBA N0 (M1) − market | +0.0092 [+0.0019, +0.0171] | +0.0170 [+0.0026, +0.0359] |
| NFL F0 − market | +0.0198 [+0.0002, +0.0420] | +0.035 [−0.032, +0.116] |
| NFL F1 − market | +0.0156 [−0.0078, +0.0427] | +0.004 [−0.055, +0.076] |

## Reading

- The market is still more accurate than both public-state models.
- The NFL gap is mostly about who has the ball and where. F1 is the right direction, but it
  needs more games to confirm.
- Next step under a new pre-registration: re-test F1 using the 2026 regular season. Holdout
  plus forward games give about 250 NFL games by the end of the season.
- For NBA, the remaining gap is small, about 0.01 log loss. It is concentrated in the last
  2–3 minutes, where intentional fouling, timeouts and free throws make the Normal margin
  model a poor fit. A late-game possession simulator is the natural next model.
