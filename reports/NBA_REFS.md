# NBA referee crews (Study 12)

- Pre-registration: `PREREG_SELECTION.md`, Study 12, written before any referee data was
  looked at.
- Code: `scripts/study12_nba_refs.py`. Output: `study12_nba_refs.txt`.

**Data:** 13,943 games (2015–2026) with 3 named officials (from ESPN's game pages) and a
box score; 132 officials in all.
- **Averages per game:** 38 fouls, 43 free-throw attempts, 218 points.

## Part A: referees have real, lasting styles

How similar each official's average is in even seasons vs odd seasons (89 officials with
100+ games):

| Stat | Correlation |
|---|---|
| Fouls per game | **+0.74** [+0.56, +0.86] |
| Free-throw attempts | **+0.74** [+0.58, +0.85] |
| Total points | +0.91 [+0.88, +0.95]* |
| Points minus the betting total | +0.17 [−0.09, +0.40] |

\* This is inflated: scoring rose league-wide over these years, and officials' careers span
different years. It mostly measures *when* someone refereed, not how.

**Tightest vs loosest whistles** (300+ games):

| Official | Games | Fouls | FTA | Points | vs total |
|---|---|---|---|---|---|
| Ron Garretson | 318 | 35.0 | 38.5 | 208 | −1.3 |
| Bennie Adams | 317 | 36.8 | 40.7 | 209 | −1.9 |
| … | | | | | |
| Jacyn Goble | 503 | 39.9 | 46.4 | 225 | +2.5 |
| Mitchell Ervin | 578 | 40.2 | 46.4 | 223 | +2.9 |

**Does a crew's past predict tonight?** The crew value uses only earlier seasons, shrunk;
the test is the holdout, 2021–2026.
- **Free throws: yes.** The slope is 1.17: a crew's past free-throw tendency carries over
  fully, and it explains 2.1% of game-to-game free-throw variation. Fouls: 2.9%.
- **Points vs the total: no.** The slope is 0.11, and it explains 0.03%. Whatever a crew
  does to fouls, the betting total already accounts for it, or it washes out.

## Part B: betting the crew's over/under lean

- **Rule:** bet the crew's past over/under lean when it's ±1.5 points or more. That's rare:
  only 2.5% of games have a lean that big.
- **Result:** 75 bets in discovery, won 45%, ROI −13.5%, p = 0.90. Fail; holdout not
  computed.

## Takeaways

- **Same answer as the NFL (Study 11):** referees have real foul and free-throw habits,
  but they don't create an edge on the total.
- **Useful new stat:** crew free-throw rate. Free throws feed player points props
  (especially for players who draw lots of fouls) and end-game fouling (Study 13). Possible
  follow-up (pre-register first): does a high-FTA crew raise the points of high-FTA players
  beyond their prop line?
