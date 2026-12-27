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

## One-shot 2026-season test of F1 (pre-registered 2026-12-27)

The fit used all 280 discovery games. Scoring used 220 NFL games of the 2026 season, through
2026-12-20.

| | Diff | 95% CI | Result |
|---|---|---|---|
| **H-F1:** F1 − F0, log loss | −0.0047 | [−0.0097, +0.0010] | **fail** (CI crosses 0) |
| Last 5% of regulation | −0.0180 | [−0.0568, +0.0253] | info |
| F0 − market | +0.0180 | [+0.0071, +0.0294] | info |
| F1 − market | +0.0132 | [+0.0015, +0.0267] | info |

**The refit expected-points curve is almost unchanged:**
- g = −0.14 + 2.03·z + 2.62·z² − 0.93·late_down;
- that is about +0.5 points at the team's own 25-yard line and +4.5 at the opponent's goal
  line.

**Reading:**
- The improvement is the same size in both samples: −0.0042 on validation and −0.0047 on the
  2026 season.
- But neither sample alone clears the bar, so under the pre-registration F0 stays the NFL
  model.
- **Post hoc, for information only:** pooling both samples by inverse variance gives about
  −0.0045 ± 0.0022, z ≈ −2.0. That says field position is probably worth about 0.005 log
  loss. The pre-registered rule is still a fail.
- Even with F1, the model is 0.013 log loss behind the market. The market knows more than
  ball position, e.g. timeouts, the quarterback and the matchup.

**What would settle it:** forward games. A fixed-design rerun on games after 2026-12-20 needs
about 200 more games, which is roughly the rest of this season plus the playoffs.
