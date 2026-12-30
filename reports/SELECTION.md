# Strategy selection studies: results

The rules for each study are in `reports/PREREG_SELECTION.md` and were committed before
the study ran (commit 8078a53 for Study 1).

## Study 1: S1 (maker fade of in-game longshots), Kalshi history

Script: `scripts/selection_s1.py`. Output: `reports/selection_s1.csv` and
`selection_s1_reference.csv`.

**Measure:** maker ROI on live trades where the taker paid 3–11¢ for the cheap side. ROI is
Σ maker P&L / Σ maker cost, with Kalshi maker fees, on moneyline plus spread markets.

### Unfiltered reference (S1 as it trades now)

| League | Discovery | Holdout |
|---|---|---|
| NBA | −1.5% (1,393 games) | +1.5% (418) |
| NFL | −2.0% (284) | −4.1% (222) |

### Discovery results

D = ROI(in) − ROI(out). The p-value is one-sided, for D > 0.

| League | Filter | ROI in [95% CI] | ROI out | D [95% CI] | p |
|---|---|---|---|---|---|
| NBA | F1 high pregame volume | +0.9% [−1.6, +2.9] | −6.2% | +7.1 [−2.7, +20.9] | 0.19 |
| NBA | F2 Fri–Sun | +1.0% [−1.4, +3.1] | −3.3% | +4.3 [−2.4, +13.6] | 0.17 |
| NBA | F3 4th quarter / OT | −1.2% [−4.4, +1.6] | −1.9% | +0.7 [−4.9, +8.3] | 0.47 |
| NBA | F4 3–6¢ | −0.5% [−5.4, +2.6] | −2.6% | +2.0 [−0.4, +4.7] | 0.055 |
| NFL | F1 high pregame volume | −2.9% [−11.9, +3.9] | +0.8% | −3.7 [−14.0, +5.4] | 0.76 |
| NFL | F2 primetime | −5.6% [−19.2, +4.5] | +1.1% | −6.7 [−21.0, +4.6] | 0.83 |
| NFL | F3 4th quarter / OT | −0.2% [−4.9, +3.8] | −3.6% | +3.4 [−3.9, +12.7] | 0.22 |
| NFL | F4 3–6¢ | −0.7% [−4.2, +2.1] | −3.1% | +2.4 [−4.2, +12.7] | 0.38 |

### Verdict

- **No filter passed discovery.** Under the pre-registered rules, none goes to the holdout,
  and the holdout splits were never computed.
- Most NBA filters point the predicted way. The attention filter (F1) has the largest gap,
  but the confidence intervals are far too wide to separate it from luck. "Cheaper is
  better" (F4) came closest, at p = 0.055.
- Two NFL filters point the *opposite* way from the prediction. The NFL sample is small
  (284 games).

### Why the intervals are so wide: market type

The noise comes mostly from moneylines. They carry about 20 times the contracts of spreads,
and a single blowout swings them a lot.

The original A1 table (`reports/a1_maker_fade.csv`, longshots ≤ 10¢, live) already shows
this. Both samples were seen when REPORT.md was written, so nothing here is new:

| Series | Discovery | Holdout |
|---|---|---|
| NBA moneyline | −1.0% | +1.2% |
| NBA spread | +0.6% | +0.6% |
| NFL moneyline | −1.7% | −3.3% |
| NFL spread | +1.2% | +1.4% (CI above 0) |

Spreads are positive in all four league-season cells; moneylines are not.

- **Reason it could be real:** moneyline longshots are the most visible "upset" bets, so
  they draw informed money as well as casual money, and the bias gets arbitraged.
  Deep-ladder spread rungs are less watched.
- **Why it can't be claimed from history:** it was not a pre-registered filter, and both
  samples have already been seen.
- **How to test it:** it becomes a hypothesis for the live paper test, which has not looked
  at it (see "S1s" in `PREREG_PAPER.md`).

## Studies 2–4: S2, S3, S4 (not run, too little data to test filters)

These were checked for whether a filter study could tell anything apart before any
splitting was done. None of them can, so no splits were computed.

| Strategy | History available | Why a filter study has no power |
|---|---|---|
| S2, NBA late leader (≤3 min, lead ≥10, buy at ~98¢) | Kalshi B1 entries: 233 discovery games | Profit depends on rare comebacks, and there is **1 loss in 233 games**. Any split puts that one game on one side, so its "result" is just where one comeback landed. It would take roughly 20 or more losses per group to compare groups, which is thousands of games. |
| S3, NFL cross-venue | 36 holdout bets in total (PM_COMPARE.md) | Even before splitting, the CI includes 0. |
| S4, maker under on NBA player points | No Kalshi props history; only our own Polymarket recording | That recording is S4's confirmation data. Using it to choose filters would break the paper test. |

**What would help instead:**
- **S2:** a better model of how often a 10-point lead with under 3 minutes left is blown,
  for example using possession and timeouts. That model would be built from ESPN
  play-by-play for every season, which has many more games than the Kalshi history. This
  is fair-value work, not game selection.
- **S4:** keep recording. Once it reaches its 150-game decision read, the games after that
  can become the exploration set for a later study.

## Study 6: P1, settlement sweep after the final play (new strategy idea)

Script: `scripts/selection_p1.py`. Output: `reports/selection_p1.csv`.

**Result: there is no opening for a taker.** At 2 minutes or more after the final play,
takers almost never buy the winning side at 99¢ or less:

| League / series | Discovery: games with any such trade | Holdout |
|---|---|---|
| NBA moneyline | 0 of 1,402 | 2 of 418 |
| NBA spread | 3 of 1,402 | 5 of 418 |
| NFL moneyline | 1 of 284 | 0 of 222 |
| NFL spread | 6 of 284 | 1 of 222 |

**The few hits are almost certainly data errors, not opportunities.** They carry huge
volume at average prices of 56–87¢, which only makes sense while a game is still being
played. ESPN's "final play" timestamp is probably early for those games. The 5 markets
flagged as reversals are spreads within one point of the strike: the ESPN score used comes
from a play slightly before the true end, not a changed result.

**What does happen after the final:** losing contracts keep being bought at 1¢, about
2,300 contracts per NBA game in discovery. Someone resting a bid on the winner at 99¢ earns
roughly 1¢ per contract on that flow, or about $20 per game in total, shared by every maker
in the queue. That is too small, and too dependent on queue position, to be worth a paper
strategy.

**Verdict:** Kalshi settles efficiently; winners are bid at 99¢ the moment a game ends.
P1 is dropped, and no holdout decision was needed: it failed the discovery bar of ≥1¢ on
≥25% of games.
