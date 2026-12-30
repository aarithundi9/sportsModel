# Pre-registration: which games and moments to trade (strategy selection studies)

Written 2026-12-30, before any of the splits below were computed. Each section is added
before its study runs. Results go in `reports/SELECTION.md`.

## Why

The live strategies trade every game that triggers. The question here is whether a few
reasons, fixed in advance, pick out the games (or moments) where a strategy's edge is
larger. The danger is data mining: with many possible splits, one will look good by luck.
The guards:

1. **Few filters, each with a reason and a predicted direction**, written down here first.
2. **Explore on history, confirm elsewhere.** Kalshi history is split as in
   `sportsmodel/backtest/common.py`: *discovery* = seasons before the current one,
   *holdout* = the current season (NBA from 2026-10-20, NFL from 2026-09-09).
3. **One look at the holdout**, only for filters that pass discovery, with a Bonferroni
   correction for how many go to it.
4. **The live paper test stays untouched.** A filter that passes becomes a new paper variant
   with a fresh count (as S1b did). The running strategies do not change.
5. **All results are reported**, including the ones that fail.

Honest caveat: the holdout season was already looked at once for the *unconditional* S1
result (REPORT.md, A1). None of the splits below have been computed on it.

## Study 1: S1, maker fade of in-game longshots

**Data:** every Kalshi trade in NBA and NFL moneyline and spread markets
(`data/enriched`, series KXNBAGAME, KXNBASPREAD, KXNFLGAME, KXNFLSPREAD), preseason excluded.

**Trades used:** phase `live` (between tip and the final play), where the taker bought the
cheap side at a price q from 3¢ to 11¢. That matches S1, which sells the longshot at its
ask + 1¢ when the ask is 2–10¢.

**Measure:** maker ROI = Σ maker P&L / Σ maker cost over those trades.
- Maker P&L per contract = q − outcome − Kalshi maker fee.
- Maker cost per contract = 1 − q (what the seller of the longshot risks).
- This is the same measure that S1's basis (A1) used.

**Filters.** Each one splits the trades into an *in* group and an *out* group, and predicts
in > out.

| # | Filter | In group | Reason |
|---|---|---|---|
| F1 | Attention | Games with pregame volume above the median for that league and calendar month | More casual money is in heavily traded games, and casual bettors are the ones overpaying for longshots. The month median removes Kalshi's growth over time. |
| F2 | Slot | NBA: games tipping on Friday, Saturday or Sunday (US Eastern date). NFL: games starting 19:00 ET or later (primetime). | Casual bettors are more active on weekends and in primetime. |
| F3 | Late game | Trades in the 4th quarter or overtime | Near the end, fans of the trailing team buy "hope" contracts. |
| F4 | Cheaper | q from 3¢ to 6¢ (out: 7¢ to 11¢) | The longshot bias grows as the price falls. |

- Pregame volume (F1) = contracts traded in the game's two moneyline markets before tip.
  It is known at tip, so a live strategy can use it.
- Each filter is tested separately for the NBA and the NFL: 8 tests in all.

**Test:** D = ROI(in) − ROI(out). Its distribution comes from a game-clustered bootstrap
with 10,000 resamples. Games are resampled jointly, so for F3 and F4, where one game has
trades in both groups, the two ROIs stay paired.

**Pass rules:**
- **Discovery:** D > 0 with one-sided bootstrap p < 0.05 → the filter is a candidate.
- **Holdout (one look, candidates only):** D > 0 with one-sided p < 0.05 / (number of
  candidates).
- **Tradeable:** the in-group's holdout ROI also needs a 95% CI lower bound above 0.
  Otherwise the filter is reported as "separates games, but not proven profitable on its
  own".
- **Next step for a filter that passes both:** a new paper variant ("S1 + filter"),
  pre-registered with a fresh count. It must also pass on Polymarket, because these results
  come from Kalshi trades.

**Not tested here, on purpose:** filter thresholds other than the ones above, combinations
of filters, and team-by-team splits. Any of those would be a new pre-registration.
