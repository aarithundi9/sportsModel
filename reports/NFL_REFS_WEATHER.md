# NFL referees and weather vs the closing total (Study 11)

- Pre-registration: `PREREG_SELECTION.md`, Study 11.
- Code: `scripts/study11_nfl_refs_weather.py`. Output: `study11_nfl_refs_weather.txt`.

**Data:** 3,028 games from 2015–2025, from nflverse: referee, wind, temperature, roof,
closing total and over/under prices, plus penalty flags from play-by-play.

- **Deviation:** "flags" counts every play nflverse marks as having a penalty, including
  declined and offsetting ones, not only accepted penalties.

## Referees: real habits, but not about points

"Stable" = a referee's average in even seasons predicts his average in odd seasons
(27 referees with 40+ games).

| Stat | Even vs odd season correlation |
|---|---|
| Flags per game | **+0.71** [+0.45, +0.85] |
| Penalty yards | **+0.73** [+0.52, +0.86] |
| Total points | −0.33 [−0.72, +0.17] |
| Total − closing total | −0.22 [−0.67, +0.29] |

- **Flag counts are a real referee trait.** Walt Anderson's crews threw 14.8 flags a game,
  Alan Eck's 10.7. That gap holds up season after season.
- **It doesn't carry over to scoring.** A crew's points tendency in one season tells you
  nothing about the next. Flags go both ways (offense and defense), so they mostly cancel.
- **Market rule R1** (bet the referee's historical over/under lean) lost: −1.8%,
  p = 0.68. Fail.
- **Possible later use:** referee flag rates are a clean new stat for penalty-related
  markets or player props. Nothing to trade directly.

## Weather: wind matters, and the line only half adjusts

Outdoor games; "diff" = actual total − closing total.

| Wind | Games | Avg diff | Went over |
|---|---|---|---|
| 0–9 mph | 1,313 | +1.0 | 51.9% |
| 10–14 mph | 454 | **−1.6** | **40.3%** |
| 15+ mph | 228 | **−1.9** | 43.0% |

- **The closing total drops only about 1 point for wind** (45.0 calm vs 44.0 at 15+ mph),
  but actual scoring drops about 3.
- **Market rule R2** (under at 15+ mph wind) won 55.4% for +7.7% on 139 discovery bets, but
  p = 0.17 is not significant. Fail, per the rules.
- **Honest caveat:** the 10–14 mph bucket looks even better, but I only saw that after
  running the numbers. Betting it now would be data mining. The clean way to test it is a
  fresh pre-registration on games not yet played.
- **Temperature barely matters** once wind is known; domes go slightly over (+1.3).

## Takeaways

- Referee **flag rate** = stable, usable stat; referee **points lean** = noise.
- **Wind** is the one weather variable with a sign of underpricing. Idea for next
  season (pre-register first): paper-track "under when wind ≥ 10 mph" on NFL totals.
