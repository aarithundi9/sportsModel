# What drives NFL results? (Study 9)

Script: `scripts/study9_nfl_drivers.py`. Raw output: `reports/study9_nfl_drivers.txt`.
Rules: `PREREG_SELECTION.md`, Study 9, written before any stat was computed.

**Data:** nflverse play-by-play, 2015–2025, plus every game's closing spread and price
(`scripts/collect_nflverse.sh`).
- Discovery = 2016–2021 (1,622 games). Holdout = 2022–2025 (1,139 games).
- 2015 only seeds each team's previous-season values.

**How each team stat is measured:**
- Offense minus defense, per game.
- Entering a game: the season-to-date average, shrunk toward last season's average with a
  weight of 4 games: (n·this season + 4·last season) / (n + 4), where n = games played so
  far.
- **EPA** (expected points added) = how much a play changed the expected points of the
  drive. For example, a 3rd-and-1 conversion near midfield is worth about +1.5.
- **Success rate** = share of plays with EPA > 0.

## Part A: which stats predict the next game's margin?

The table shows the share of the margin's variance each stat explains on seasons the fit
never saw (R², out of sample). For each stat alone the fit is:
margin = home field + coefficient × (home − away difference in the stat).

| Stat | Fitted on 2016–21 | Holdout 2022–25 |
|---|---|---|
| Points per game | 14.8% | **13.2%** |
| EPA per play | 13.9% | 12.9% |
| Pass EPA per dropback | 13.0% | 11.4% |
| Success rate | 10.8% | 9.5% |
| Rush EPA per rush | 4.4% | 6.1% |
| Pass + rush EPA together | 13.8% | 12.9% |
| Points + EPA together | 14.8% | 13.2% |
| **Closing spread (the market)** | — | **19.8%** |

**What this says:**
- **Passing drives outcomes.**
  - Pass efficiency predicts margins almost as well as everything combined.
  - Rushing efficiency barely predicts anything.
  - When both are in the model, a unit of pass EPA counts about twice as much as a unit
    of rush EPA (coefficients 24.1 vs 12.6).
- **Points per game held up as well as EPA.** I expected EPA to win, and wrote that down
  beforehand, so this is a real surprise.
  - Over a full season, points per game is already a decent signal.
  - Adding EPA on top of points adds almost nothing (13.2% → 13.2%).
- **Home field** is worth about 1.5–1.6 points (the constant in every model).
- **The market knows much more:** the closing spread explains 19.8%, against 13.2% for the
  best stat model. Injuries, quarterback changes, weather and matchups are in the line and
  not in season averages.
- Most of an NFL game's margin can't be predicted by anyone: even the market explains
  only about a fifth of it.

## Part B: does the EPA rating beat the closing spread?

**Rule:** rating = 1.54 + 42.48 × EPA-per-play difference. Bet the side the rating favors
when it differs from the closing spread by at least T points, at the recorded closing
price.

| T | Bets | Win rate | ROI | 95% CI | p |
|---|---|---|---|---|---|
| 1.5 | 1,028 | 49.1% | −4.7% | [−10.6%, +1.2%] | 0.94 |
| 3.0 | 552 | 48.0% | −7.1% | [−15.0%, +1.2%] | 0.96 |

- Neither threshold passes. The rating wins fewer than half its bets, so it is worse than a
  coin flip after the bookmaker's cut.
- When the rating disagrees with the line, the line is usually right. Bigger disagreements
  do slightly worse.
- The holdout was not computed for Part B, as the rules say.

**Verdict:** season-average efficiency stats are public, and NFL closing lines already
contain them, plus more. Part A is the lasting result: passing efficiency is what
separates NFL teams.

**Possible next questions (each would need its own pre-registration):**
- Do *recent* games (last 3–4) carry information that season averages miss?
- Do Next Gen Stats (quarterback time to throw, receiver separation) predict future pass
  EPA?
