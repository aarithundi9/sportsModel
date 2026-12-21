# Kalshi NBA/NFL backtest: longshot bias (A) and in-game blowout / comeback pricing (B)

All numbers are **ROI per $ staked, after Kalshi fees**, with **95% confidence intervals from a
10,000-resample game-clustered bootstrap**. Every trade in a game shares one outcome, so the
independent unit is the game, not the trade.

## Bottom line

| Idea | Verdict |
|---|---|
| A. Taker fade of longshots (buy the favorite side when the other side is cheap), pregame | **No edge.** About 0 to −3% on spreads in both seasons. NBA/NFL moneylines at ≥90% favorites won 100% of the time, but n = 3–49 games, so a fair-price test can't rule out luck. |
| A. Maker fade of longshots (rest orders and sell to people buying ≤5–10¢ contracts in-game) | **Small, repeatable edge, +0.5% to +2%**, positive in both seasons for NBA moneylines and NFL spreads. Realizing it depends on getting maker fills, which this backtest can't model (see caveats). |
| B1. Late-game comeback fade (buy the leader late) | **NBA, ≤3 min left and up 10+:** +1.2% / +2.0% (discovery / holdout). Survives quote-based execution. Combined fair-price p = 0.014, but it's 1 of 16 settings tested, so it is not significant after correction. Suggestive at best. Every other setting, and the NFL: no edge. |
| B2. Your spread idea: when a team goes up 20+, low lines are underpriced and high lines overpriced | **NBA: rejected.** +4% to +7% in the discovery season, but the effect decays with reaction delay, vanishes at the quoted ask, and **reverses in the holdout (−4% to −9%)**. **NFL: high lines are clearly overpriced on the YES side in the holdout** (−29% to −75%). Selling them (buying NO) shows +4% to +12% point estimates, but no interval excludes 0, and last season had almost no such markets to test. Unproven lead. |

None of these is a robust, scalable taker edge. The two things worth pursuing are:
1. **Market-making the favorite side** against in-game longshot buyers.
2. **NFL "sell big spreads in blowouts"** and the **NBA final-3-minutes leader**, both needing more data (they accumulate every week).

## Data

- **Kalshi:** every non-block trade on every settled market in `KXNBAGAME`, `KXNBASPREAD`, `KXNFLGAME` and `KXNFLSPREAD`, from the first listing (NBA Apr 2025, NFL Sep 2025) through Dec 20 2026, via the public API's live + historical endpoints.
  - About 134M trades in total.
  - 1-minute bid/ask candles for every market traded by the main B1/B2 settings.
- **ESPN play-by-play** with wall-clock timestamps for every game.
  - NBA: 1,933 of 1,934 Kalshi games matched. NFL: 604 of 604.
  - **Validation:** Kalshi settlement agrees with ESPN's final score on 100% of regular-season and playoff markets (36k spread markets, 5k moneyline markets). The only mismatches are 4 in a preseason doubleheader, which is excluded anyway.

| Series | Sample | Games | Trades |
|---|---|---|---|
| NBA moneyline | discovery / holdout | 1,402 / 418 | 41.1M / 21.0M |
| NBA spread | discovery / holdout | 1,315 / 418 | 9.0M / 7.0M |
| NFL moneyline | discovery / holdout | 281 / 220 | 15.2M / 29.9M |
| NFL spread | discovery / holdout | 282 / 222 | 2.2M / 8.7M |

**Discovery** = 2025-26 seasons (including NBA 2025 playoffs). **Holdout** = 2026-27 season to date (NBA from Oct 20 2026, NFL from Sep 9 2026). Preseason is excluded. Settings and thresholds were fixed before the holdout was examined, and the holdout was used only to confirm.

## Method (anti-inflation measures)

1. **Real fills, real fees.**
   - Default fill: the first actual taker trade on our side after the decision time, inside a short window (pregame 15 min, B1 120 s, B2 180 s).
   - Kalshi quadratic taker fee, `ceil(0.07·C·P·(1−P))`, rounded per 100-lot order.
   - Maker fees (0.0175 rate) are applied to every maker trade, even in periods before Kalshi charged them. This is conservative.
2. **Look-ahead check on ESPN timing** (`reports/alignment_*.txt`). Kalshi moneyline prices move **after** ESPN's wall-clock for a score:
   - NBA: about 85% of the move happens 0–10 s after ESPN's timestamp.
   - NFL: 5–25 s after, because ESPN stamps the snap.
   - So every in-game decision uses game state lagged **30 s (NBA) / 60 s (NFL)**, with sensitivity runs at 15/30/60/120 s. Lag 0 would have produced fake edge.
3. **Quote-based execution** (`*_execution_robustness_*.csv`). B1/B2 fills are re-priced at the Kalshi **ask** at decision time, from 1-minute candles. "Worst-quote" uses the worst ask during the decision minute. Also tested +1¢ and +2¢ slippage. This guards against the "first print" being someone sniping a stale quote.
4. **Two error checks.**
   - Game-clustered bootstrap.
   - For favorite strategies that won (nearly) every bet, a **fair-price null**: simulate outcomes as if every price paid were exact, and ask how often profit this large appears by luck. A resampling bootstrap can't invent the rare loss it never saw, so its interval is falsely tight there.
5. **Out-of-sample holdout** and a count of how many settings were tried (multiple testing).

## Results

### A. Longshot bias

**A1, calibration by who took the trade** (`a1_calibration.csv`):
- Pregame, contracts ≤10¢ almost never win: NBA moneylines 2 of about 135 games, NFL moneylines 0 of 27. They are overpriced, but sample sizes are tiny.
- In-game, the 5–30¢ range is roughly fair. In the NBA discovery season, takers buying 5–20¢ live contracts actually made money (+8% to +34% point estimates, intervals include 0). That's a *reverse* longshot bias, consistent with the "trailing teams are under-priced early" finding in the literature.

**Maker fade, resting order against longshot buyers** (`a1_maker_fade.csv`, in-game):

| Market | Longshot price | Discovery ROI [95% CI] | Holdout ROI [95% CI] |
|---|---|---|---|
| NBA moneyline | ≤5¢ | +0.5% [−1.0, +1.6] | +0.9% [−0.6, +2.0] |
| NBA moneyline, Q1–Q2 | ≤5¢ | +2.3% [+0.9, +3.2] | +2.3% [+1.0, +3.2] |
| NBA moneyline, Q3 | ≤5¢ | +2.2% [+1.6, +2.6] | +0.9% [−1.4, +2.6] |
| NBA moneyline, Q4 6–2 min | ≤5¢ | +1.5% [+1.0, +1.9] | +1.8% [+1.2, +2.2] |
| NBA spread | ≤5¢ | +0.4% [−0.8, +1.2] | +0.5% [−0.1, +1.0] |
| NFL spread | ≤10¢ | +1.2% [−0.3, +2.5] | +1.4% [+0.4, +2.3] |
| NFL moneyline | ≤10¢ | −1.7% [−7.1, +2.3] | −3.3% [−10.4, +1.9] |

**A2, pregame taker fade** (`a2_pregame_taker_fade.csv`, 10 min before tip):
- **Spreads:** mostly negative, −0.1% to −4.4%. The one positive cell is NFL ≤5¢ in the holdout (+2.8%, 29 games, all won).
- **NBA moneyline, cheap side ≤10¢:** +6.1% in discovery (49/49 favorites won; fair-price p = 0.045). Only 3 games in the holdout.
- **NFL moneyline, ≤20¢:** +11.3% discovery (p_fair = 0.027), +5.1% holdout [−10, +16]. Small samples.

### B1. Late-game comeback fade (`b1_comeback_fade_*.csv`)

16 settings per league (time-left × lead), each at four lags. Main lag shown.

| Setting | Discovery | Holdout | Quote-priced (worst ask) D / H | Fair-price p (D / H) |
|---|---|---|---|---|
| NBA ≤3 min, lead ≥10 | +1.2% [+0.1, +1.8], n=204 | +2.0%, n=68 (68/68 won) | +1.4% / +2.4% | 0.03 / 0.23 (combined 0.014) |
| NBA ≤6 min, lead ≥10 | −0.1% [−1.8, +1.5] | +1.2% [−1.9, +3.7] | −1.6% / −0.2% | 0.45 / 0.23 |
| NFL ≤4 min, lead ≥9 | +0.6% [−6.5, +5.8] | +1.6% [−6.1, +6.3] | −1.6% / +0.1% | 0.36 / 0.24 |
| NFL ≤8 min, lead ≥9 | −3.4% [−9.3, +1.8] | −3.3% [−10.0, +2.2] | −5.2% / −4.0% | 0.89 / 0.85 |

The NBA ≤3 min / +10 result is consistent across both seasons and both execution models. But it's +1–2% on contracts priced at about 98¢. One extra comeback in roughly 70 games erases a season of profit, and it's 1 of 16 settings tested. Treat it as a hypothesis to keep tracking, not a proven edge.

**Broader late-game pricing test** (`late_game_calibration.csv`): NBA longshots priced 5–20¢ with 2–6 min left were fair in the discovery season but overpriced in the holdout (maker +5% to +9%, p < 0.01). The two seasons disagree, so no claim.

### B2. Blowout spread ladder (`b2_blowout_ladder_*.csv`, `b2_execution_robustness_*.csv`)

Trigger: first time the lead reaches ≥20 (NBA) or ≥17 (NFL). For each spread line "leader wins by more than k", we buy YES and, separately, NO, grouped by k − L, where L is the lead at the trigger.

**NBA, buy YES on low lines (k below the lead):**

| k − L | Discovery, trade fill | Discovery, worst ask | Holdout, trade fill | Holdout, worst ask |
|---|---|---|---|---|
| ≤ −10 | +3.8% [+0.3, +7.0] | +1.3% [−2.0, +4.4] | −4.0% [−10.3, +1.9] | −5.8% [−12.0, +0.2] |
| −10 to −5 | +6.2% [+0.3, +11.9] | −0.4% [−5.8, +4.8] | −5.4% [−14.9, +4.4] | −9.2% [−18.6, 0.0] |
| −5 to 0 | +7.1% [−2.0, +16.2] | −3.4% [−11.7, +5.0] | −9.0% [−23.6, +5.6] | −14.9% [−28.3, −1.3] |

Why the NBA version is rejected:
- The discovery edge shrinks as the reaction delay grows (+7.5% → +4.7% from 15 s to 120 s lag), which points to slow digestion of the run that built the lead, not a structural mispricing.
- It's concentrated in Q2–Q3 blowouts and is about 0 in the 4th quarter.
- It disappears at the quoted ask.
- It flips sign in the holdout.

High lines (k > L) on the YES side lose 4–26%, but the NO side doesn't profit either (−1% to −10%). That's the bid-ask spread and fees, not an exploitable edge.

**NFL, sell high lines (buy NO on k > L+5), holdout only** (discovery had 2–4 such in-game markets):

| | Trade fill | Quote | Worst ask |
|---|---|---|---|
| k − L in (5, 10], n=68 fills / 52 games | +11.6% [−3.7, +25.6] | +7.5% [−7.7, +21.5] | +4.4% [−10.5, +18.0] |
| k − L > 10, n=32 / 26 games | +9.3% [−9.4, +23.7] | +4.9% [−15.0, +19.1] | +1.9% [−17.3, +15.5] |

The matching YES side is significantly overpriced (−45% [−75, −11] and −75% [−106, −38]). That matches your hypothesis that the market extrapolates the lead in the NFL. But the tradeable NO side isn't significant yet.

## Caveats

- **Maker results assume you get the fill.** The backtest gives you the maker side of real historical trades, so it includes adverse selection, but not queue position or the competition (Susquehanna, Jump, Kalshi's own desk). The real capture rate is unknown and the returns are thin (0.5–2%).
- **Capacity.** At $100 per trade, NBA B1 would have made about $390 over 272 games. Volume at 97–99¢ late in games is deep, but the payoff is "small gain, rare total loss."
- **Fee schedule changes.** Maker fees were applied throughout. Kalshi's fee schedule changed during the sample, so older periods may be slightly understated.
- **ESPN timestamps** are the play's real time, not when the feed publishes it. In live trading you'd see the score later than the 30/60 s lag assumes for some plays.
- **Holdout size.** 418 NBA and about 220 NFL games. Small effects (1–2%) need roughly a season more to confirm.
- **Multiple testing.** About 16 B1 settings × 2 leagues, about 40 B2 groups, and many A1 price bins. Treat any single p < 0.05 accordingly. The only results reported as "repeatable" hold in both seasons.

## Files

- **Code:** `scripts/` and `sportsmodel/`. `scripts/run_all.sh` reproduces everything after the download scripts (`collect_markets.py`, `collect_trades.py`, `collect_espn.py`).
- **Raw outputs:** `reports/*.csv`. Per-entry parquet files are written locally (git-ignored).
