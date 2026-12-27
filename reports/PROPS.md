# NBA player props on Polymarket US: first look

Code: `scripts/props_study.py`. Tables: `reports/props_calibration.csv` and
`reports/props_ladder_violations.csv`.

This is exploration on the live recorder's data: 28 NBA games with settled props
(Dec 23–26, 2026). It is not a tested result.

## What exists

About 750 markets per game, including:

| Type | Markets |
|---|---|
| player points | 2,201 |
| rebounds | 2,126 |
| points + rebounds + assists | 1,936 |
| threes | 1,866 |
| assists | 1,537 |
| steals | 947 |
| blocks | 631 |
| double-double / triple-double | ~320 |

- **Structure:** each player has a ladder of markets ("15+ points", "20+ points", …).
- **Spreads:** median 2¢ for points and threes, 3–5¢ for rebounds, assists and PRA.
- **Two-sided:** 80–84% of the time for player props, versus 93% for team markets.

## 1. Are prices calibrated?

For each market, I compared the mid price with how often YES actually won:
- **Pregame:** the last quote before the scheduled start.
- **Live:** one quote per 5 minutes of play.

Full table: `props_calibration.csv`.

**YES premium** = mean(mid − outcome), the average amount by which the price overstates the
over. Game-clustered 95% CI:

| | Player props | By type (point estimates) |
|---|---|---|
| Pregame | +0.7¢ [−1.0, +2.4] | −1.2¢ (steals) to +3.4¢ (triple-double) |
| Live | +1.3¢ [−0.4, +3.1] | +0.6¢ (rebounds) to +4.3¢ (blocks) |

- **Same sign almost everywhere.** In every live price bucket, YES wins less often than its
  mid. That is the classic "bettors like overs" pattern.
- **Not significant overall.** Blocks alone are (+4.3¢ [+0.9, +7.8]), but that's 1 of 9
  types, so it doesn't survive multiple testing.
- **Taker trades don't pay.**
  - Buying NO at 1 − bid: ROI about −1% to −4% in most buckets. The spread eats the premium.
  - Buying YES: −2% to −62%. Longshot YES at ≤5¢ is very expensive relative to its price,
    because the 1¢ tick is large compared with the price.
- **A maker could collect the premium.** Selling YES at the ask averaged +1.5¢ pregame and
  +2.8¢ live per share, before adverse selection. That's why S4 is now paper traded (see
  `PREREG_PAPER.md`).

## 2. Are the ladders consistent?

- **The rule:** a higher rung (20+) can never be worth more than a lower one (15+). If
  bid(20+) > ask(15+) + fees, buying 15+ and selling 20+ can't lose.
- **Result:** after applying each poll whole, only **16 of 2,566 ladders** ever crossed.
  - Each was crossed for 1–3 polls.
  - The largest edge was 1.4¢; most were 1¢ vs 2¢ on longshots.
  - There's no ladder arbitrage worth chasing.
- **A bug worth remembering:** the first version checked ladders while a poll's updates were
  half-applied. It reported 555 "violations", with edges up to 87¢. The tracker's ladder
  logger (L1) applies each poll whole, and on a replay it reported none. The fixed study
  agrees.

## Next

1. S4 paper results: does the maker under survive adverse selection?
2. **Player state (needs data).** Props should react to fouls, minutes and blowouts (starters
   sitting).
   - The NBA live feed added to the recorder has those fields, if the server isn't blocked.
   - ESPN play-by-play after the game is the fallback.
3. More games: 28 is small, and the recorder adds about 8 a night.
