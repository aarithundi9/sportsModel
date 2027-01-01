# NBA end-game fouling: how many extra points the last 2 minutes add (Study 13)

- Pre-registration: `PREREG_SELECTION.md`, Study 13.
- Code: `scripts/study13_endgame_fouling.py`. Output: `study13_endgame_fouling.txt`.

**Setup:** 12,568 games (2015–2024). State = the first 4th-quarter play at ≤ 2:00; the
median is 1:54 left.
- **End points:** every point from that state to the final buzzer, overtime included.
- **Pace:** what that game's own 4th-quarter scoring rate would produce in the time left.
- **Extra** = end points − pace.

## Part A: the mechanic is real and large

| Margin at 2:00 | Games | End points | Pace | **Extra** [95% CI] | Went to OT | Free throws |
|---|---|---|---|---|---|---|
| tied | 393 | 16.0 | 7.6 | **+8.4** [+7.2, +9.6] | 25% | 6.1 |
| 1–3 | 2,126 | 14.8 | 7.7 | **+7.1** [+6.7, +7.6] | 17% | 6.2 |
| 4–6 | 1,958 | 14.0 | 7.7 | **+6.3** [+5.9, +6.7] | 10% | 6.3 |
| 7–10 | 2,269 | 12.0 | 7.9 | **+4.2** [+3.9, +4.4] | 2% | 5.5 |
| 11–15 | 2,159 | 9.2 | 8.1 | +1.2 [+1.0, +1.4] | 0% | 3.2 |
| 16+ | 3,663 | 8.4 | 8.3 | +0.1 [−0.0, +0.2] | 0% | 2.2 |

- **A close game's last 2 minutes score about double the normal pace.** The causes:
  - intentional fouls, giving about 6 free throws vs about 2 in blowouts;
  - quick 2-for-1 shots;
  - overtime, in 17–25% of games within 3 points.
- **Stable across eras:** 2015–19 and 2020–24 give nearly the same numbers (+7.4 vs +6.9 at
  margin 1–3).
- **Blowouts (16+) score exactly at pace.** Garbage time doesn't slow scoring; it just stops
  the fouling.
- **Expectations:** all three came true (+4 or more in close games, tied games highest,
  16+ about 0).

## Part B: does the live total market know this?

I looked at 343 full-game "Over X" quotes from 35 recorded Polymarket US games, taken at
the 2:00 state.

| | Value |
|---|---|
| Brier, market | 0.1104 |
| Brier, fouling-aware history model | 0.1103 |
| Difference | +0.0001 [−0.017, +0.016] |

- **The market already prices the fouling bump.** It does as well as a model built from
  12,568 games. Nobody is projecting plain pace at the end.
- Both were slightly high in this small sample (average price 0.37 vs 33% hit), which
  could easily be luck.

## What it's good for

- **A new stat for our own models.** Any live fair-value or totals model has to add this
  bump, or it will look like it finds "edges" that are really just a fouling effect. I'll
  use this table in M-series or totals models from now on.
- **Something to watch in games:** count how fast the trailing team starts fouling, and
  whether the leading team's free-throw shooter gets the ball. A poor free-throw shooter
  in that spot changes how many points the end adds.
