# 50¢ crossings, pull-aways and jumps (exploration, discovery seasons only)

Code: `scripts/build_minute_series.py` (data) and `scripts/explore_crossings.py` (analysis).
Tables: `reports/crossings_{nba,nfl}_*.csv`.

This is exploration. Nothing here is a tested result until it passes a pre-registered holdout
test. The current season (NBA from 2026-10-20, NFL from 2026-09-09) is not loaded.

## Data

- Kalshi moneyline trades from both team markets, folded into one price p = P(home wins).
- One value per wall-clock minute: the median trade price in that minute.
- Live play only (regulation and overtime).
- Games: NBA 1,393; NFL 281.
- Settlement outcome y = 1 if home won.

## 1. How often do the two teams' prices cross?

A crossing means the price moves from below 47¢ to above 53¢, or back. The ±3¢ band stops
noise around 50¢ from counting.

| | NBA | NFL |
|---|---|---|
| Crossings per game, mean | 1.52 | 2.09 |
| Games with none | 49% | 44% |
| Games with 3+ | 25% | 33% |
| Final margin ≤5 | 2.89 | 3.90 |
| Final margin 13+ | 0.57 | 0.70 |

**P(another crossing later | a crossing now):**

| Crossing in | NBA | NFL |
|---|---|---|
| Q1 | 75% | 82% |
| Q2 | 73% | 78% |
| Q3 | 72% | 80% |
| Q4 | 59% | 67% |
| OT | 48% | 57% |

Reading: crossings mostly measure how close the game is. On their own they say nothing about
mispricing.

## 2. After a crossing, does the new favourite pull away?

Test: follow the new favourite's price f from the crossing until it falls back to 50¢,
reaches 75¢, or the game ends.

- If prices are fair (a martingale), the expected price where you stop equals the price where
  you started: E[f_stop − f_0] = 0.
- A positive value means the favourite pulls away more than the price implied, i.e. the
  market under-reacted.

Start points:
- 0 min: the crossing minute;
- +1 / +2 min: one or two minutes later, to remove the measurement artifact below.

| Start | NBA mean(f_stop − f_0) | NFL |
|---|---|---|
| crossing minute | +0.021 [+0.014, +0.028] | −0.003 [−0.018, +0.012] |
| +1 minute | +0.010 [+0.003, +0.018] | −0.014 [−0.029, +0.002] |
| +2 minutes | +0.012 [+0.004, +0.020] | −0.013 [−0.027, +0.003] |

## 3. After a big 1-minute jump, what happens next?

Definitions:
- Jump = the minute price changes by at least J.
- sign = the direction of the jump.
- drift_h = sign·(p[t+h] − p[t]), how far the price keeps moving h minutes later.
- edge = sign·(y − p), how much more often the jumping team wins than the price says. Positive
  means under-reaction (momentum); negative means over-reaction (mean reversion).

**Measurement artifact.** The jump minute's median catches only part of a jump that happens
mid-minute. Measured from that median, the price "keeps going" the next minute (drift_1 ≈
+1.5–2.5¢ everywhere). Most of the apparent momentum is this artifact. The honest reference
is the price one minute after the jump.

**Edge measured from p[t+1]:**

| J | NBA | NFL |
|---|---|---|
| ≥5¢ | +0.006 [−0.000, +0.011] | −0.009 [−0.021, +0.003] |
| ≥8¢ | +0.001 [−0.008, +0.011] | −0.013 [−0.033, +0.008] |
| ≥12¢ | **+0.020 [+0.005, +0.037]** | −0.019 [−0.050, +0.015] |

**Trading it as a taker:**
- Entry: the first ask-side trade within 2 minutes after the jump minute.
- Exit: hold to settlement.
- Cost: Kalshi taker fee.
- ROI is shown below with a 95% CI.

| J, all jumps | NBA momentum | NBA fade | NFL momentum | NFL fade |
|---|---|---|---|---|
| ≥5¢ | −2.3% [−3.2, −1.2] | −6.6% [−8.0, −5.3] | −5.1% [−7.1, −3.0] | −3.2% [−6.1, −0.3] |
| ≥8¢ | −2.7% [−4.3, −1.2] | −6.4% [−9.0, −3.8] | −5.5% [−8.7, −2.0] | −2.6% [−7.7, +2.5] |
| ≥12¢ | +0.5% [−1.9, +3.0] | −13.0% [−17.7, −8.5] | −5.8% [−10.7, −0.9] | −1.6% [−10.9, +6.9] |

The same pattern holds for jumps through 50¢ and jumps right after a crossing; see
`crossings_*_jump_table.csv`.

## Reading

1. **No mean reversion.** Fading jumps loses money in every cell. The market doesn't
   over-react to scoring runs.
2. **Small momentum in NBA only.** After a crossing (+1¢) or a very large jump (+2¢), the NBA
   favourite wins slightly more often than the price says.
   - This is under-reaction, but it is smaller than the cost of trading it. Paying half the
     spread plus the fee costs about 2.5–3¢.
   - The best taker cell is ≈ 0% ROI.
   - By quarter, the J ≥ 8¢ edge has been about 0 since late 2025.
3. **NFL: nothing.** If anything, there is slight reversion, and it isn't significant.
4. **Fair-value angle:** at jumps, (y − p) regressed on (p − model) has slope −0.11
   [−0.40, +0.17] for NBA and −0.18 [−0.36, +0.02] for NFL. That's no significant overshoot
   relative to the model.

**Candidates for a holdout test.** These are learning tests, since neither is tradable as a
taker:
- (a) NBA J ≥ 12¢ edge from p[t+1] > 0;
- (b) NBA pull-away from +1 minute > 0.

They need a written pre-registration before the current season is loaded.

## Holdout results (one shot, pre-registered in `PREREG_FV_UPGRADE.md`)

Code: `scripts/test_crossings_holdout.py`. NBA, current season through 2026-12-20, 418 games.
97.5% CIs (Bonferroni over 2 tests).

| Test | Discovery | Holdout | Result |
|---|---|---|---|
| **C1:** jumps ≥12¢, edge from p[t+1] | +0.020 | +0.016 [−0.015, +0.048] | fail |
| **C2:** pull-away from +1 min | +0.010 | +0.007 [−0.006, +0.021] | fail |

**Verdict:**
- Both point estimates keep the same sign, meaning slight under-reaction, but neither is
  distinguishable from 0.
- Even at the point estimates, the effect is below the ≈2.5–3¢ cost of taking liquidity.
- The NBA moneyline market prices scoring runs and lead changes efficiently enough that
  neither momentum nor mean reversion is tradable on Kalshi.
