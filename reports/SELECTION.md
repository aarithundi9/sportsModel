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

## Study 5: S2 checked against ten NBA seasons before Kalshi

Script: `scripts/selection_s2_history.py`. Output: `reports/selection_s2_history.txt`, with
one row per game in `reports/selection_s2_history_states.csv`. Pre-registered in
`PREREG_SELECTION.md` before any of the data was read.

**Data:** ESPN play-by-play for 2014–15 to 2023–24, 13,481 games downloaded.
- Dropped 831 preseason, play-in and other games.
- Dropped 13 games with non-NBA teams (All-Star games and the like).
- Dropped 69 games whose score sequence does not end at the final score.
- 4,660 games never reached the trigger. That leaves **7,908 states**, one per game.

**A fix made after the first run, reported openly.** The first run counted any row where a
score went down as "broken", which dropped 8,105 games. Looking at those games showed the
cause: ESPN sometimes lists plays that share a clock time out of order (a free throw before
its foul), so the score dips for one row. The data is fine. The script now uses the running
maximum of each score. The first run gave the same verdict on 2,867 games: 6 losses,
W = 0.9979, CI [0.9954, 0.9990].

**Primary result:** the leader won 7,884 of 7,908 games.
- W = **0.9970**, 95% CI [0.9955, 0.9980], against a break-even of 0.9831.
- The CI lower bound is above break-even, so this is **independent support for S2**.
- Every season's W is between 0.992 and 1.000.

**Leads like S2's (descriptive, not pre-registered):** the pooled W is lifted by big leads
(15+ points: 1 loss in 4,059). S2's Kalshi entries average an 11-point lead.

| Subset | Games | Leader losses | W | 95% CI |
|---|---|---|---|---|
| Lead 10–11 | 2,479 | 21 | 0.9915 | [0.9871, 0.9945] |
| Lead 10–14 | 3,849 | 23 | 0.9940 | [0.9910, 0.9960] |
| Lead 10–11, 2021–24 seasons | 975 | 10 | 0.9897 | [0.9812, 0.9944] |

Even at 10–11 points the leader wins more often than the price implies, but the margin is
thin. In recent seasons the lower bound dips just under break-even.

**Secondary: model of a blown lead.**
- Fitted model: P(blow) = logistic(−5.17 − 0.622·lead + 0.043·seconds left).
  - lead = points ahead at the trigger;
  - seconds left = seconds on the 4th-quarter clock;
  - standard errors 0.154 and 0.016.
- Each extra point of lead cuts the odds of a blown lead by about half (e^−0.622 ≈ 0.54).
- On the 233 Kalshi B1 discovery entries (lag 15, T 180, D 10):
  - mean price 0.9818, mean model fair value 0.9918;
  - **mean edge after fee +0.87¢ per contract**;
  - 187 of 233 entries have a positive model edge (realized win rate 0.9947);
  - the price and model fair value correlate only 0.30, so Kalshi prices these states loosely.

**Caveats.**
- The model knows nothing about possession, fouls or timeouts.
- The ESPN clock is the state *at* the trigger. A real order goes in about 15 seconds later
  and can miss the fill.
- Comebacks may be getting a little more common (the 2023 season has the lowest W).

**Verdict:** history agrees with S2's Kalshi result. A 10+ point lead with ≤3 minutes left
is underpriced by roughly 1¢. Nothing changes in the running S2. A later paper variant
could skip entries where the model edge is ≤ 0 (that would have skipped 46 of 233), but it
needs its own pre-registration and fresh count.

## Study 7: M1, late-game moneyline vs a history win-probability model (new strategy idea)

Script: `scripts/selection_m1.py`. Output: `reports/selection_m1.txt`, `reports/selection_m1.csv`,
with entries in `reports/selection_m1_entries.parquet`.

**Model, fitted on the ten pre-Kalshi seasons:**
- 12,568 games, 812,710 plays in the last 6 minutes of the 4th quarter.
- P(home wins) = logistic(0.140 + 5.592·z), with z = margin / sqrt(secs + 30).
  - margin = home score − away score; secs = seconds left.
  - Cluster standard errors 0.033 and 0.090.
- On history it is well calibrated in every decile (for example, model 0.578 vs actual
  0.587 in the middle decile).

**Kalshi discovery result (holdout not computed):**

| Threshold X | Games | Avg price | Avg model | Win rate | ROI | 95% CI | p |
|---|---|---|---|---|---|---|---|
| 3¢ | 720 | 0.527 | 0.615 | 0.528 | −1.1% | [−14.0%, +13.0%] | 0.58 |
| 5¢ | 650 | 0.524 | 0.630 | 0.534 | +0.7% | [−10.7%, +12.6%] | 0.46 |
| 8¢ | 562 | 0.517 | 0.650 | 0.530 | −1.9% | [−11.9%, +8.4%] | 0.65 |

- No threshold passes the bar (p < 0.017).
- The team the model calls cheap wins almost exactly as often as the **market** price says,
  not as often as the model says.
- On these entries the market forecasts better: Brier score 0.169 vs the model's 0.177.
  (Brier score = average of (forecast − outcome)², lower is better.)

**Why, as predicted in the pre-registration:**
- The model knows the score and the clock, but not which team is better. The market does.
- The model's "edges" are mostly that missing information, not mispricing.
- The model is most overconfident in close games: within 5 points it said 0.54, the price
  said 0.43, and the team won 0.45.

**Verdict:** M1 is dropped. A late-game model has to include team strength (for example the
pregame Kalshi price) before it can be compared with the market. Study 5's S2 result is
different: at a 10+ point lead with ≤3 minutes left, team strength matters much less, and
the model's 10-season record agrees with S2's Kalshi result.

## Study 8: M2, M1 plus the pregame line (new strategy idea)

Script: `scripts/selection_m2.py`. Output: `reports/selection_m2.txt`, `reports/selection_m2.csv`.
Pregame lines come from `scripts/collect_espn_hist_odds.py`: 11,326 of 12,650 history games
have one. ESPN's "numberfire" projections were skipped, since they are not betting lines.

**Model, fitted on history:**
- 11,260 games, 1,352,625 plays in the 4th quarter.
- P(home wins) = logistic(0.048 + 5.324·z + 10.13·v).
  - z = margin / sqrt(secs + 30);
  - v = pregame home edge × (secs / 2880) / sqrt(secs + 30);
  - cluster standard errors 0.032, 0.083 and 0.70.
- The pregame line clearly helps: on history, Brier 0.0841 vs M1's 0.0866, and log loss
  0.265 vs 0.272. Calibration is good in every decile.

**Kalshi discovery result (holdout not computed):**

| Threshold X | Games | Avg price | Avg model | Win rate | ROI | 95% CI | p |
|---|---|---|---|---|---|---|---|
| 3¢ | 679 | 0.677 | 0.738 | 0.679 | −3.0% | [−9.4%, +3.7%] | 0.81 |
| 5¢ | 590 | 0.652 | 0.735 | 0.664 | −1.3% | [−8.1%, +5.3%] | 0.65 |
| 8¢ | 473 | 0.595 | 0.711 | 0.605 | −3.9% | [−12.2%, +4.5%] | 0.82 |

- No threshold passes. Again the team wins about as often as the market price says, not as
  often as the model says.
- Market Brier 0.177 vs model 0.181 on the entries.

**What this means:**
- Score, clock and the pregame line are all public. Kalshi's late-game NBA moneyline
  already prices them at least as well as a model fitted on 1.35 million plays.
- The model's remaining "edges" are things it can't see: possession, fouls, timeouts,
  injuries, and the 15 seconds of ESPN delay.
- A public-data fair-value model is not a source of edge on Kalshi NBA moneylines. Edge,
  if any, is in microstructure (who is forced to trade, and when), which is where S1 and
  S2 look.

**Verdict:** M2 is dropped.
