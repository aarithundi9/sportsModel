# ESPN's win probability vs the Kalshi price (Study 15)

- Pre-registration: `PREREG_SELECTION.md`, Study 15.
- Code: `scripts/study15_espn_wp.py`. Output: `study15_espn_wp.txt`.

**Data:** 1,924 Kalshi-era NBA games with ESPN's play-by-play win probability and Kalshi
moneyline trades.
- Compared once a minute from tip to the final buzzer.
- Discovery = 1,392 games, 193,508 comparisons.

**Bug found and fixed before the write-up:** the Kalshi-era game table stores scores as
text, so comparing them as text picked the wrong winner in 386 of 1,933 games. The first
run's Part A was wrong because of it. Parts B and C were unaffected: they don't use the
winner, or use Kalshi's own settlement. Earlier studies don't have this bug: they use the
history table (stored as numbers) or convert first.

## Part A: who's more accurate?

Brier score = average (probability − result)²; lower is better.

| | Market | ESPN | 50/50 blend | Market − ESPN [95% CI] |
|---|---|---|---|---|
| Whole game | **0.1465** | 0.1517 | 0.1473 | −0.0052 [−0.0080, −0.0022] |
| Quarters 1–3 | **0.1639** | 0.1699 | 0.1649 | −0.0061 [−0.0095, −0.0027] |
| Q4 and OT | **0.0929** | 0.0955 | 0.0929 | −0.0026 [−0.0047, −0.0005] |

- **Kalshi beats ESPN's model in every phase.** Blending ESPN in doesn't help.
- The gap is biggest early in the game, where the pregame information (injuries, rest,
  sharp money) matters most. ESPN's model can't see all of it.

## Part B: does the price move toward ESPN?

- Slope = +0.066 [+0.060, +0.072]: over the next 2 minutes, the price closes about 7% of
  the ESPN–market gap.
- **Caveat:** "market price" here is the last trade, which bounces between bid and ask. A
  smoother forecast will always look like it "leads" a noisy one a little. So this small
  slope doesn't mean ESPN knows something first.

## Part C: trading the gap

- **Rule:** buy ESPN's side when the gap is ≥ 8¢, first time per game.
- **Result:** 1,261 entries, mostly in Q1. Won 42.4% at an average price of 41.4¢;
  ROI −4.5% [−12.0%, +3.4%], p = 0.87. Fail; holdout not computed.

## Takeaways

- ESPN's public model is a **worse** forecaster than the Kalshi price, so it's not an edge
  source.
- It's useful as a **benchmark**: any model we build should at least beat ESPN (0.152)
  before we compare it with the market (0.147). Our M1/M2 models (Studies 7–8) were
  compared only with the market; a future check is where they fall relative to ESPN.
