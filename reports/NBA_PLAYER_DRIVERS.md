# What drives an NBA player's points (Study 10)

- Pre-registration: `PREREG_SELECTION.md`, Study 10, written before any fitting.
- Code: `scripts/study10_nba_player_points.py`.
- Full output: `study10_nba_player_points.txt`. Part B rows: `study10_partB_markets.csv`.

**Data.** ESPN box scores, 275,134 player-games: every game a player played, once he had
at least 3 earlier games that season. All inputs use only earlier games.

## Part A: what predicts tonight's points

Fit on 2016–2021 and scored once on 2022–2026 (106,160 player-games, 5,153 games).
R² is the share of the game-to-game variation in points that the model explains.

| Step | Adds | R² | Typical miss (MAE) | Gain vs previous step [95% CI] |
|---|---|---|---|---|
| M0 | season scoring average | 51.6% | 4.76 pts | |
| M1 | minutes (season and last 5) | 53.4% | 4.64 | yes [+1.39, +1.57] |
| M2 | per-minute rates (scoring, usage, efficiency) | 53.6% | 4.63 | yes, small |
| M3 | last-5-games scoring | 53.8% | 4.61 | yes, small |
| M4 | home, back-to-back, opponent defense, started last game | 54.2% | 4.59 | yes, small |
| M5 | game total, spread size, favored | +0.1 pt | 4.61* | yes, tiny |

\* M5 is compared on games that have a pregame line (not 2023–24).

**What this says:**
- **A player's season average is most of it.** It explains 52% on its own; ten more
  features add under 3 percentage points together.
- **About 46% is noise you can't get from box scores.** The typical miss is about 4.6
  points, whatever you add: hot or cold shooting nights, foul trouble, blowouts.
- **Minutes are the biggest extra (H1: yes).** But season minutes predict slightly better
  than the last 5 games (38.7% vs 37.7% alone), so the "recent minutes win" half of H1 was
  wrong.
- **Recent form barely matters (H2: yes).** Last-5 scoring adds 0.25 points of R², less
  than the 0.5 I set in advance. A hot streak is mostly already in the season average.
- **Opponent defense:** a 1-sd worse defense (3.7 more points allowed per game) adds about
  0.36 points.
- **Home:** +0.26 points.
- **Back-to-back went the wrong way (H3 wrong).** Given that a player plays, a back-to-back
  adds +0.29 points. Most likely because teammates sit out on back-to-backs, so the ones who
  play get more shots. This is an association, not a cause.
- **Game total and spread add almost nothing once player stats are in (H4 wrong).** The
  spread coefficient is even slightly positive.

## Part B: does the prop market already know this?

I compared the model with the recorded Polymarket US "Player N+ points" markets:
- 2,367 markets, 36 games, 237 players, all settled.
- Market price = the last pregame mid.
- p_model = the chance of N+ points from a negative binomial (a count distribution with
  extra spread) around the model's prediction.
- Matching check: box-score points agree with settlement on 100% of markets.

Brier score = average of (probability − outcome)²; lower is better.

| Forecast | Brier |
|---|---|
| Market mid | **0.1330** |
| Model | 0.1421 |
| 50/50 blend | 0.1352 |

- Market minus model: −0.0091 [−0.0130, −0.0054].
- Market minus blend: −0.0022 [−0.0041, −0.0004].
- **The market is clearly better, and blending in the model makes it worse.** Per the
  pre-registration this is recorded as "market already prices it"; no paper strategy.

**Where they disagree, the market is right:**

| Model − market | Markets | Market | Model | Actually hit |
|---|---|---|---|---|
| model 10¢+ lower | 510 | 0.73 | 0.57 | **0.71** |
| model 3–10¢ lower | 419 | 0.54 | 0.47 | **0.55** |
| about equal | 579 | 0.28 | 0.28 | 0.27 |
| model 3–10¢ higher | 692 | 0.13 | 0.19 | **0.12** |
| model 10¢+ higher | 167 | 0.13 | 0.26 | **0.13** |

- **Why:** the model's misses are mostly about spread, not the average. It's too
  pessimistic on low lines and too optimistic on high lines, so its distribution is too
  wide. One dispersion number for every player is too crude: a 30-minute starter's points
  vary less, relative to his average, than a bench player's.
- **What the market also knows:** injuries and who's resting tonight, which a box-score
  model can't see.
- **Not done:** changing the distribution now (for example a dispersion per player) would
  be fitting after seeing the answer. It would need its own pre-registration and fresh
  games.

## Takeaways for trading

- Box-score stats explain about half of a player's points, and the market already prices
  that half well.
- An edge in player props would have to come from:
  - information the market is slow to absorb (late scratches, minutes changes);
  - market mechanics (like S4's over premium);
  not from a better average.
- This fits S4's diagnosis: the money is lost when news moves faster than our quotes.
