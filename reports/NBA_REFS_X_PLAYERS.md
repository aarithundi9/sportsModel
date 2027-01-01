# Do free-throw-heavy crews lift foul-drawing players' points? (Study 16)

- Pre-registration: `PREREG_SELECTION.md`, Study 16.
- Code: `scripts/study16_refs_x_players.py`. Output: `study16_refs_x_players.txt`.

**Setup:**
- 136,083 player-games from 2016–2021 (discovery) and 105,188 from 2022–2026.
- The target is what Study 10's model misses: points minus the prediction from season
  average, minutes, rates, form, home, rest, opponent and starting.
- Inputs: the crew's past free-throw tendency (Study 12) and the player's free-throw
  attempts per game so far this season.

**Result** (discovery, game-clustered 95% CI):

| Term | Coefficient |
|---|---|
| Crew FTA value | +0.02 [−0.05, +0.11] |
| Player FTA per game | +0.05 [+0.02, +0.07] |
| **Crew × player** | **−0.006 [−0.046, +0.037]** |

- **No effect.** With a crew 1 sd above average, a player who draws 8 free throws a game
  scores −0.01 points more [−0.17, +0.16]. That's zero.
- **Side note:** foul-drawing players beat the model by a hair in general (+0.05 points per
  FTA per game). It's small and wasn't the question.
- The interaction CI includes 0, so the holdout was not computed.

**Why it probably washes out:**
- More fouls called also means the foul-drawer picks up his own fouls and sits more.
- Free throws replace shots he would have taken anyway, rather than adding points.

**Expectation:** "positive but tiny". It came out zero, not positive. Either way, nothing
for props.
