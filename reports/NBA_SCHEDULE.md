# NBA schedule and travel vs the spread (Study 14)

- Pre-registration: `PREREG_SELECTION.md`, Study 14.
- Code: `scripts/study14_nba_schedule.py`. Output: `study14_nba_schedule.txt`.

**Data:** 14,537 games (2015 through today).
- For each team entering a game: rest days, back-to-back, 3rd game in 4 nights, miles
  flown since its last game (arena to arena), time zones crossed eastward, and whether an
  away team is playing at altitude (Denver, Utah).
- Back-to-backs are 17% of team-games; the median trip is 426 miles.
- **Simplification:** neutral-site games (Mexico City, Paris, the in-season tournament in
  Las Vegas) are treated as being at the home team's arena.

## Part A: what the schedule does to the margin

Effect on the home team's margin (points), fit on 2015–2020.

| Feature | Schedule only | Once the closing spread is in |
|---|---|---|
| Back-to-back (home minus away) | **−1.5** (se 0.5) | −0.4 (se 0.6) |
| 3rd game in 4 nights | **−0.7** (se 0.3) | −0.3 (se 0.4) |
| Away team at altitude (DEN/UTAH) | **+2.1** (se 0.6) | +1.1 (se 0.8) |
| Per 1,000 miles flown | +0.1 | +0.5 (se 0.4) |
| Time zones crossed east | +0.1 | −0.5 (se 0.3) |
| Home-court edge (constant) | +2.4 | ~0 (already in the line) |

- **Fatigue is real:** a back-to-back costs about 1.5 points, and a third game in four
  nights another 0.7.
- **Altitude is the biggest schedule effect:** visiting Denver or Utah costs about 2 points
  on top of normal home court.
- **The market has it all.** Once the closing spread is in, nothing is significant.
  Altitude is the only one still leaning positive (+1.1), and it's within noise.
- **How much explains the outcome** (holdout R²):
  - schedule alone: 0.6%;
  - closing spread: 20.7%;
  - spread + schedule: 20.6% (no better).

**Raw check** (margin minus the line, all seasons with a line):
- Tired home team: −0.1 [−1.0, +0.9].
- Tired away team: −0.1 [−0.8, +0.7].
- Away at altitude: +0.5 [−0.6, +1.6].
- Away after 2+ zones east: −0.4 [−1.5, +0.8].

## Part B: betting the rested team

- **Rule:** bet the rested team when its opponent is on a back-to-back after a 500+ mile
  trip.
- **Result:** 401 bets on 2015–2020, covered 48.4%, ROI −4.6% [−13.9%, +4.4%],
  p = 0.84. Fail; holdout not computed.

## Takeaways

- Schedule spots are textbook stuff and fully priced into NBA spreads.
- Back-to-back, 3-in-4 and altitude are useful **features** for our own models.
  They explain margin on their own, so any model without the market line should include
  them.
- Expectations: fatigue matters (yes, 1.5 points); market prices it (yes); altitude still
  slightly underpriced (leaning yes, not significant).
