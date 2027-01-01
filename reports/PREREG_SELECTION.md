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

## Study 5: S2 (NBA late leader) checked against seasons before Kalshi

Written 2026-12-30, while the data was still downloading and before any of it was read.

**Question:** S2 buys the leader at about 98.2¢ (the average Kalshi B1 entry price, ≤3 min
left, lead ≥10). Does the leader really win more often than that? Kalshi history has only
1 loss in 233 discovery games, so its own estimate of the win rate is very loose. Ten
earlier seasons give an independent estimate that shares no games with any Kalshi sample.

**Data:** ESPN NBA play-by-play for the 2014–15 to 2023–24 seasons (regular season and
playoffs), from `scripts/collect_espn_history.py`. These games all come before the Kalshi
data, which starts in April 2025.

**State (same trigger as S2):** the first play in the 4th quarter with 180 seconds or less
left on the clock where one team leads by 10 or more. At most one state per game.
- Games with a missing or broken score sequence are dropped. The count is reported.
- **Outcome:** did the leader win the game (overtime included)?

**Primary test:** W = leader win rate, with a 95% CI (one state per game, so games are
independent). The break-even for S2 is the average Kalshi entry price plus taker fee:
0.9818 + 0.07·0.9818·0.0182 ≈ 0.9831.
- **Independent support:** the CI lower bound of W is above 0.9831.
- **Against S2:** W is below 0.9831. Then S2's Kalshi result is luck, or Kalshi prices in
  something these seasons don't have.

**Secondary (exploratory, used to set up a later paper variant only):** a logistic model
of a blown lead, P(blow) = logistic(a + b·lead + c·seconds left), fitted on these seasons.
- It is used to price each Kalshi B1 entry (lag 15, T 180, D 10) in the *discovery*
  sample, and to report how much of the price gap the model explains.
- It is not used to choose or change anything in the running S2.
- Possession is left out on purpose: the ESPN feed does not give it directly, and
  inferring it would add many choices.

## Study 6 (new strategy): P1, settlement sweep after the final play

Written 2026-12-30, before any post-game trade was summarized. (One game was opened only
to see that post-game trades exist: 16 trades.)

**Idea:** once the game has ended, the winner's contract is worth 100¢, but it can still
trade below that until Kalshi settles it. Two reasons it might:
- holders who sell to free up capital;
- resting orders left by people who stopped watching.

Buying the winner then is close to riskless. The risks are a result reversal, or our
"final" being wrong (for example, a missed overtime).

**Data:** Kalshi moneyline and spread trades with phase `post`, meaning after ESPN's final
play by wall clock. Preseason excluded. Discovery and holdout as in Study 1.

**Rule tested:** at least 120 seconds after the final play, take any trade where a taker
bought the side that settled true at a price ≤ 99¢. Each such trade is a contract we could
have bought instead.

**Reported, per league and sample:**
1. The share of games with at least one such trade.
2. Contracts available per game at ≤ 99¢ and at ≤ 97¢, and the average price.
3. Profit per contract (1 − price − taker fee), and total profit per game if we had taken
   all of them.
4. **Reversals:** trades on a market where ESPN's final score disagrees with Kalshi's
   settlement. Each is listed.
5. **Losers:** the volume of takers buying the side that settled false after the final
   play. This shows how much of the post-game flow is noise.

**Counts as worth a paper test if:** discovery shows at least 1¢ of profit per contract on
at least 25% of games, the holdout agrees, and there are no reversals. The paper test then
checks Polymarket, which settles differently.

## Study 7 (new strategy): M1, late-game moneyline vs a history win-probability model

Written 2026-12-31, after Study 5 and before any Kalshi price was compared with this model.

**Idea:** Study 5 found Kalshi prices 10+ point leads loosely (price vs model correlation
0.30). M1 asks whether that holds for every late-game score, not only big leads.

**Model (fitted on the ten pre-Kalshi ESPN seasons only, same game filters as Study 5):**
- P(home wins) = logistic(a + b·z), with z = margin / sqrt(secs + 30).
  - margin = home score − away score;
  - secs = seconds left in the 4th quarter;
  - a = home-court term; b = how much a lead counts per unit of z.
- Fitted on every play in the 4th quarter with secs ≤ 360, regulation outcome. Overtime
  counts as a win for whoever wins the game.
- No team strength, possession or fouls.
- Frozen once fitted. Its calibration on the history data is reported by decile.

**Trade (Kalshi NBA discovery sample, KXNBAGAME, preseason excluded):**
- Walk the plays with secs ≤ 360 in the 4th quarter. Act on each at play wallclock + 15 s
  (same lag rule as B1).
- Entry = the first play where the model says one side is cheap by ≥ X after the taker fee:
  model P(team) − price − fee ≥ X.
  - price = the first taker trade buying that side in the next 120 s (same fill rule as B1).
- One entry per game; $100 per entry.
- X ∈ {3¢, 5¢, 8¢}: three tests.

**Decision:**
- Discovery ROI with a game-clustered bootstrap (10,000).
- A threshold passes if its one-sided p < 0.05/3.
- Only the passing threshold with the lowest p goes to the holdout, once, and it must have
  CI lower bound > 0 there.
- If none passes, the holdout is not computed.

**Expected failure mode, written down now:** without team strength the model will call the
stronger team's opponent "cheap" whenever the scores are close. If M1 loses, that is the
first explanation to check, and any fix would need a new pre-registration.

## Study 8 (new strategy): M2, M1 plus the pregame line

Written 2026-12-31 while the pregame lines (`scripts/collect_espn_hist_odds.py`) were still
downloading and before any of them were read. Follows M1's failure: M1's model had no
team strength.

**Model (fitted on history games that have a pregame spread, 2014–15 to 2022–23; ESPN has
none for 2023–24; same game filters as Study 5):**
- P(home wins) = logistic(a + b·z + c·v).
  - margin = home score − away score;
  - secs = seconds left in the 4th quarter;
  - s = −spread = the home team's expected margin before the game (spread < 0 = home favored);
  - z = margin / sqrt(secs + 30);
  - v = s·(secs / 2880) / sqrt(secs + 30), the part of the pregame edge still to be played.
- Fitted on every play in the 4th quarter (secs ≤ 720).
- Frozen once fitted. Calibration on history is reported by decile, and so is M1's model on
  the same plays, for comparison.

**Trade:**
- Same as M1 (KXNBAGAME discovery, preseason excluded, act at wallclock + 15 s, first
  taker fill within 120 s, one entry per game, $100), with two differences:
  - plays from the whole 4th quarter (secs ≤ 720);
  - only games with an ESPN pregame spread in `data/espn/nba_odds.parquet`.
- X ∈ {3¢, 5¢, 8¢}. A threshold passes if its one-sided p < 0.05/3. Only the passing
  threshold with the lowest p goes to the holdout, once, and it needs CI lower bound > 0
  there.

**Also reported (descriptive):** Brier score of the market price vs the model on the
entries, as in M1.

**Expected failure modes, written down now:**
- the market reacts faster than the 15-second ESPN lag;
- the model ignores possession, fouls, timeouts and injuries during the game;
- pregame lines from 2015–2023 may not describe 2025–26 scoring.

## Study 9: what drives NFL results, and does it beat the closing line? (nflverse)

Written 2026-12-31, after downloading nflverse (play-by-play 2015–2025, schedules with
closing spreads and prices) and before computing any team stat or comparing anything with
a line.

**Split, fixed now:**
- Discovery = seasons 2016–2021. 2015 only seeds the previous-season values.
- Holdout = seasons 2022–2025, read once.
- The 2026 season is the project's paper holdout and is not used.
- Regular season and playoffs.

**Team stats, from play-by-play:**
- Plays = pass or rush, excluding kneels and spikes.
- For each team and game: offense minus defense of
  - points per game;
  - EPA per play (EPA = expected points added, nflverse's `epa`);
  - success rate (share of plays with EPA > 0);
  - pass EPA per dropback;
  - rush EPA per rush.
- Entering each game, a team's value is its season-to-date average, shrunk toward its
  previous-season average with a weight of 4 games: (n·current + 4·previous) / (n + 4),
  where n = games played so far this season.

**Part A (descriptive, the "what drives outcomes" question):**
- For each stat, regress game margin (home − away) on the home-minus-away difference of
  the entering values, plus a constant (home field).
- Report the out-of-sample R² on the holdout for each stat alone, and for EPA split into
  pass and rush.
- No pass/fail; this is the learning part.

**Part B (market test, one rule):**
- Rating = the discovery-fitted regression of margin on the EPA-per-play difference
  (Part A's EPA model).
- Bet the side the rating favors when |predicted margin − closing spread| ≥ T,
  with T ∈ {1.5, 3} points.
- Measured by result against the spread at the recorded closing price (nflverse spread
  odds; −110 where missing). Pushes are refunded.
- A threshold passes if its ROI's one-sided p < 0.05/2 on discovery (game bootstrap).
- Only the passing threshold with the lowest p goes to the holdout, once, and needs
  CI lower bound > 0 there.
- If none passes, the holdout result for Part B is not computed.

**Expectation, written now:** published work finds closing NFL spreads already absorb EPA
ratings, so Part B is expected to fail. Part A is expected to rank EPA above points.

## Study 10: what drives an NBA player's points, and is the prop market already pricing it? (ESPN box scores)

Written 2026-12-31, after downloading ESPN box scores for 14,660 games (2014–15 through
today) and before fitting anything or comparing anything with a prop price.

**Data:**
- One row per player per game, from ESPN box scores.
- Regular season and playoffs. Preseason dropped: 2025–26 games before Oct 21, 2025, and
  anything ESPN marks as season type 1.
- Seasons are named by the year they end (2024 = 2023–24). The 2024–25 regular season is
  missing; there was no collector for it.

**Sample:** player-games with minutes > 0, where the player has at least 3 earlier games
this season. A prop is voided if the player doesn't play, so the model predicts points
given that the player plays.

**Split, fixed now:**
- Discovery = seasons 2016–2021 (2015 only seeds the previous-season values).
- Holdout = seasons 2022–2026, read once.
- The current season (2027) is used only in Part B.

**Features. Each uses only games before this one:**
- `pts_s`, `min_s`, `ppm_s` (points per minute), `usg_s` ((FGA + 0.44·FTA + TOV) per
  minute) and `ts_s` (points per (FGA + 0.44·FTA)) are season-to-date values, shrunk toward
  last season: (n·current + 5·previous) / (n + 5), where n = earlier games this season. A
  player with no previous season is shrunk toward the league average for players.
- `min_l5`, `pts_l5`: average over the last 5 games.
- `exp_pts` = `min_l5` × `ppm_s`.
- `starter_last` = started the previous game.
- `home`.
- `b2b` = his team also played the day before.
- `opp_def` = the opponent's points allowed per game to date minus the league average,
  shrunk the same way.
- `total`, `abs_spread`, `fav`: the pregame total, |spread| and whether his team is
  favored. ESPN lines; the 2023–24 season has none, so those rows are dropped for M5 only.

**Part A (descriptive, the "what drives points" question).** Nested OLS models, fit on
discovery and scored on the holdout:
- M0: `pts_s`.
- M1: M0 + `min_s` + `min_l5`.
- M2: M1 + `ppm_s` + `usg_s` + `ts_s` + `exp_pts`.
- M3: M2 + `pts_l5` (recent form).
- M4: M3 + `home` + `b2b` + `opp_def` + `starter_last`.
- M5: M4 + `total` + `abs_spread` + `fav`.

Reported for each step: holdout R², MAE, and the drop in mean squared error from the
previous step, with a game-clustered 95% bootstrap CI. A step "adds information" if that CI
excludes 0. M5 is compared with M4 on the same rows (seasons with lines only).

**Expectations, written now:**
- H1: minutes are the main driver. M1 adds the most after M0, and `min_l5` beats `min_s`.
- H2: recent scoring form (`pts_l5`) adds less than 0.5 points of R² once minutes and
  per-minute rates are in.
- H3: home, rest and opponent each matter a little. `b2b` costs about 0.5 points.
- H4: a higher game total raises points, and a bigger |spread| lowers them (blowouts cut
  starters' minutes).

**Part B (exploration on the recorded Polymarket US props, not a trading test):**
- Distribution: points ~ negative binomial with mean = the M5 prediction (M4 where there's
  no line), floored at 0.5. Its dispersion is fitted by maximum likelihood on discovery.
- p_model = P(points ≥ N) for each recorded "Player N+ points" market.
- Market price = mid of the last two-sided quote before the scheduled start, kept only if
  the bid–ask spread is ≤ 10¢. Voided markets dropped.
- Players matched by name to the ESPN box score of the same game. Unmatched markets are
  dropped and counted.
- Reported: Brier score of the market mid, of p_model and of their 50/50 average, with a
  game-clustered CI for the difference model − market.
- There's no pass/fail, because there are only about 40 games so far. If the 50/50 blend
  beats the market with a CI excluding 0, a paper strategy gets its own pre-registration;
  otherwise this is recorded as "market already prices it".

## Study 11: NFL referees and weather vs the closing total (nflverse)

Written 2027-01-01, after checking only which columns exist and how often they're filled
(referee ~100%, wind/temp 66%, closing total and over/under prices ~100%). No effect has
been computed yet.

**Split:** discovery = seasons 2016–2021; holdout = 2022–2025, read once. 2015 only seeds
the referee history. Regular season and playoffs.

**Part A (descriptive):**
- Penalties per game (accepted penalties and penalty yards, from play-by-play) by referee.
- Is a referee's tendency stable? Correlation between each referee's average in even
  seasons and in odd seasons (referees with ≥ 40 games), for penalties per game, total
  points, and total points minus the closing total.
- Weather: total points minus the closing total, by wind bucket (0–9, 10–14, 15+ mph,
  outdoor or open-roof games) and by temperature bucket (< 32°F, 32–59, 60+), and domes.
- No pass/fail.

**Part B (market test, two rules, fixed now):**
- R1, referee lean. Lean = Σ(total − closing total) over the referee's games in earlier
  seasons only, divided by (n + 32), where n = that count of earlier games. Bet the over if
  lean ≥ +1 point, the under if lean ≤ −1.
- R2, wind. Outdoor or open-roof games with wind ≥ 15 mph: bet the under.
- Priced at the recorded over/under odds (−110 where missing); pushes refunded.
- A rule passes discovery if its ROI's one-sided p < 0.05/2 (game bootstrap).
- Only the passing rule with the lowest p goes to the holdout, once, and needs a 95% CI
  lower bound > 0 there. If none passes, the holdout is not computed.

**Expectation, written now:** totals markets are thought to have priced in wind since the
2010s, and referee effects on totals are small. Both rules are expected to fail. Part A is
expected to show referee penalty tendencies are stable (split-half correlation > 0.3),
while their effect on points is mostly noise.

## Study 13: NBA end-game fouling, and do live totals price it? (ESPN play-by-play)

Written 2027-01-01, before computing any end-game statistic. (Study 12, on NBA referee
crews, will be written once its data finishes downloading.)

**Idea:** in a close game, the trailing team fouls on purpose to stop the clock. That means
free throws and extra possessions, so the last 2 minutes produce more points than the
game's normal pace. A live total market that projects normal pace would be too low.

**State:** the first 4th-quarter play with the clock at ≤ 2:00. Margin m = |home − away|
there, from the cummax-cleaned score (as in Study 5). Regular season and playoffs,
2015–2024.
- End points = all points from that state to the end of the game, overtime included (Kalshi
  and Polymarket totals include overtime).
- Pace = the same game's 4th-quarter points from 12:00 to 2:00, divided by 10 minutes,
  times 2 minutes.
- Extra = end points − pace.

**Part A (descriptive):**
- For margin buckets 0, 1–3, 4–6, 7–10, 11–15 and 16+: mean end points, mean pace, mean
  extra with a game-bootstrap CI, the share of games going to overtime, and free throws
  per game in the window.
- Reported separately for 2015–2019 and 2020–2024, to see whether it's stable.
- **Expectation:** extra > +4 points in the 1–6 buckets; tied games (0) highest because of
  overtime; 16+ near 0 or negative (garbage time).

**Part B (exploration on the 40 Polymarket US games recorded so far, not a trading test):**
- Model: the empirical distribution of end points, by margin bucket, from 2015–2024.
- Market: for each full-game "Over X total points" market, the last two-sided quote in the
  60 seconds before the state's wallclock (from ESPN play wallclocks), spread ≤ 10¢.
- p_model = share of history games in the same bucket with end points ≥ X + 0.5 − current
  total.
- Compare the market mid with p_model: mean gap, and Brier scores with a game-clustered CI.
  This is a small sample, so it's a look only; a positive finding would need its own
  pre-registered paper test.

## Study 14: NBA schedule and travel (rest, back-to-backs, miles, altitude) vs the spread

Written 2027-01-01, before computing any schedule feature.

**Data:** the game tables used in Study 10 (regular season and playoffs, 2015 through
today). ESPN pregame spreads: 2015–2023 and 2025–2027 (2023–24 has none).

**Features, for each team entering a game:**
- `rest` = days since its last game, capped at 4.
- `b2b` = played yesterday.
- `3in4` = this is its 3rd game in 4 days.
- `miles` = great-circle distance from the arena of its last game to tonight's arena.
- `tz_east` = time zones crossed eastward since the last game.
- `altitude` = away team playing at Denver or Utah.
- Arenas are the home team's, with coordinates fixed per team. International and neutral
  sites are treated as the home arena; they're few and disclosed.
- Each feature enters as home minus away (altitude is away-only).

**Part A (descriptive):**
- OLS of the home margin on the differences, with and without the closing spread, fit on
  discovery (2015–2020) and reported with holdout (2021–2027) R².
- The key number is each feature's coefficient once the spread is in the model, which
  shows how much it adds beyond the market.

**Part B (one rule):**
- Bet the rested team against the spread when its opponent is on the second night of a
  back-to-back, the rested team had ≥ 1 day off, and the tired team traveled ≥ 500 miles.
- Priced at −110 (ESPN history has no spread prices); pushes refunded.
- Discovery = 2015–2020 (one-sided p < 0.05 by game bootstrap); if it passes, holdout =
  2021–2027 once, needing a CI lower bound > 0.

**Expectation, written now:** rest and travel matter for the margin (about 1–2 points for a
back-to-back), but the market has priced it for years, so the Part B rule is expected to
fail. Altitude is expected to be the one feature still slightly underpriced.

## Study 15: ESPN's own win probability vs the Kalshi moneyline

Written 2027-01-01, before computing anything with ESPN's win probability. The only check
so far: the ESPN series has one entry per play, in the same order as our play files (29 of
30 recent games matched in length), so each entry takes its play's wallclock.

**Idea:** ESPN publishes a win-probability model (built on score, time, possession and the
pregame line). It's public but rarely used for trading. Is it better than the Kalshi price,
does blending help, and does the gap between them predict where the price goes next?

**Sample:**
- Kalshi-era NBA games with an ESPN win-probability series, play wallclocks and KXNBAGAME
  trades. Preseason excluded (`label_sample`).
- Discovery/holdout split from `label_sample`.
- Grid: every 60 seconds of wallclock from tip to the final play.
- ESPN p = the home win probability of the last play at or before t.
- Market p = the last trade in (t − 60 s, t], as the home team's YES price (or 1 − away
  YES).
- Grid points with no trade are dropped.

**Part A (accuracy; discovery only, no pass/fail):**
- Brier of the market, of ESPN and of their 50/50 average against the result.
- The difference market − ESPN, with a game-clustered CI.
- Split by quarters 1–3 and quarter 4/overtime.

**Part B (lead–lag; discovery only):**
- Regress the market's change from t to t + 120 s on the gap (ESPN − market) at t.
- Game-clustered CI on the slope. A positive slope means the market moves toward ESPN.

**Part C (one trading rule):**
- At the first grid point where |ESPN − market| ≥ 0.08, buy the side ESPN favors.
- Price = the first taker fill of that side in (t + 15 s, t + 135 s], with the Kalshi taker
  fee; $100 per entry; one entry per game.
- Passes discovery if the game-bootstrap p < 0.05. Only then is the holdout read, once,
  needing a CI lower bound > 0.

**Expectation, written now:**
- The market's Brier is at least as good as ESPN's, because Kalshi sees the same score and
  clock plus injuries and sharp money.
- Part B slope: small but positive, because ESPN updates per play and sometimes before
  thin Kalshi books.
- Part C: fails after fees.

## Study 12: NBA referee crews vs fouls, free throws and the total (ESPN officials)

Written 2027-01-01, while the referee lists are still downloading and before looking at
any of them.

**Data:**
- The 3 officials per game from ESPN `gameInfo.officials`.
- From box scores: team fouls, free-throw attempts and points.
- Pregame totals from ESPN lines.
- Regular season and playoffs, 2015 through 2026 (the 2027 season is reserved as a
  holdout, below).

**Part A (descriptive):**
- For each official with ≥ 100 games: mean total fouls, free-throw attempts and points
  per game, and the mean of (points − closing total).
- Stability: correlation of each official's average in even vs odd seasons, with a
  bootstrap CI over officials.
- Crew value for a game = the average of its 3 officials' values from earlier seasons
  only, shrunk: Σ/(n + 50). How much of the game-to-game spread in free-throw attempts and
  in (points − total) does it explain? Holdout R², fit on 2015–2020, scored on 2021–2026.

**Part B (one rule):**
- Crew lean = the shrunk average of (points − closing total) over the 3 officials' earlier
  games. Bet the over if lean ≥ +1.5, the under if ≤ −1.5.
- Priced at −110 (ESPN history has no total prices); pushes refunded.
- Discovery = 2015–2020 (game bootstrap p < 0.05); holdout = 2021–2026 once, needing a
  CI lower bound > 0.

**Note:** NBA referee assignments are published about 9 a.m. ET on game day, so a crew
rule is usable before tip.

**Expectation, written now:**
- Foul and free-throw tendencies are stable (split-half r > 0.4), like the NFL's.
- The effect on points is small and mostly priced, so Part B is expected to fail. The
  NFL version (Study 11) showed no points effect at all.

## Study 16: do free-throw-heavy referee crews lift the points of free-throw-heavy players?

Written 2027-01-01, after Study 12 (crews' free-throw habits carry over) and before
computing anything for this question.

**Idea:** a crew that calls more fouls should help most the players who draw fouls. If so,
player points props could be mispriced on nights with high-free-throw crews.

**Data:**
- Study 10's player-game panel and its M4 model: points predicted from season average,
  minutes, per-minute rates, recent form, home, back-to-back, opponent and starting.
  M4 is fit on 2016–2021.
- Crew FTA value `cv_fta` from Study 12: earlier seasons only, shrunk by 50 games. Games
  without 3 named officials are dropped.
- `fta_pg` = the player's season-to-date free-throw attempts per game, over earlier games
  only (at least 3).

**Test:**
- resid = points − M4 prediction.
- OLS: resid ~ cv_fta + fta_pg + cv_fta × fta_pg, fit on 2016–2021.
- Question: is the interaction positive, with a game-clustered bootstrap CI excluding 0 on
  discovery?
- If so, score the same fitted model once on 2022–2026 and report the drop in MSE with a
  game-clustered CI.
- Effect size: the extra points for a player at 8 FTA per game when the crew is 1 sd above
  average, vs an average crew.

**Expectation, written now:** the interaction is positive but tiny, under 0.3 points for
an 8-FTA player per crew sd. Too small to beat a 2¢-wide prop market.

## Study 17: how fast does the Kalshi moneyline react to a basket? (descriptive)

Written 2027-01-01, before measuring anything.

**Idea:** S4 lost money because resting orders got hit right after baskets. Game notes
assume a TV watcher is ahead of the market. Both depend on how quickly prices move after a
score, and on whether they move before ESPN's feed even logs it.

**Sample:**
- Kalshi-era NBA games (preseason excluded) with play wallclocks (`nba_plays_rich`) and
  KXNBAGAME trades.
- Made 2- and 3-point field goals in quarters 1–4, with no other scoring play from 30 s
  before to 120 s after ("isolated" baskets).
- Price = the last trade at or before a time, as the scoring team's win probability: the
  home YES price, or 1 − away YES, flipped for away baskets.
- A point counts only if that trade is ≤ 60 s old.

**Measures:**
- For τ ∈ {−30, −10, −5, 0, +5, +10, +20, +30, +60, +120} seconds from ESPN's wallclock:
  the mean move P(τ) − P(−30).
- The share of the full move P(+120) − P(−30) done by each τ, with a game-clustered
  bootstrap CI.
- The same split by quarters 1–3 vs 4, and by 3-pointers vs 2s.

**Reading:**
- Share at τ = 0 = how much the market moved before ESPN logged the play.
- Time to 50% = the reaction half-life.
- No pass/fail.

**Expectation:** most of the move (> 50%) happens by τ = 0, because ESPN's feed lags TV by
several seconds. A TV watcher's head start is a few seconds at most, not minutes.
