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
  at it (see "S1s" in `PREREG_SELECTION.md`).
