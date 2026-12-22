# NBA player-level features: results

The plan was fixed in advance in `PREREG_NBA_PLAYERS.md`. Code:
`scripts/build_player_features_nba.py`, `scripts/run_nba_players.py`.

## Construction checks

- **Lineups** are reconstructed from substitution plays. On-court size is exactly 5 for 98.8%
  of snapshots, and 6 for 1.2% (missed substitutions).
- **Ratings** ((points + rebounds + assists) per minute, prior games only): median 0.71, sd
  0.17 across 698 players.
- **How often each feature is active:**
  - foul trouble: about 18% of states have a nonzero rating sum;
  - mean depletion: 0.05;
  - star absent (Q3–Q4, more than 12 minutes off, not in foul trouble): 1.3–1.5% of states.

## Validation (selection)

RPS = ranked probability score of the final-regulation-margin distribution; lower is better.

| Variant | Val RPS | Fitted coefficient |
|---|---|---|
| M1 (base) | 5.5911 | |
| P1 + foul trouble | 5.5871 | φ = −0.86 |
| P2 + depletion | 5.5897 | λ = +4.09 |
| P3 + star absence | 5.5901 | ψ = +3.06 |

**P1 vs M1: −0.0041, 95% CI [−0.0091, +0.0012].** That isn't significant, so nothing is
adopted. Under the pre-registration, the chain stops here and **no holdout tests are run**:
neither the reused holdout nor the forward holdout gets looked at.

## Result

No player-feature signal in the margin model with these definitions.

**Post-hoc observations** (not tested, and not to be acted on without a new
pre-registration):

- φ < 0 means that when a team's players are in foul trouble, that team tends to do slightly
  *better* over the rest of the game. A plausible story is reverse causation: fouls pile up
  on the team defending a lead, or on the team that is more aggressive. In other words, foul
  trouble isn't the clean "star must sit" signal it was meant to capture.
- Depletion has the expected sign (a depleted team does worse), but it doesn't improve
  out-of-sample scores. Bench stints are short and routine, so the snapshot value is mostly
  noise about the rest of the game.
- **Better versions would need different data:** actual minutes restrictions, injury reports
  and real-time lineup feeds. Player-props markets are another route, where these features
  act directly on the outcome (a player's own points) rather than on the team margin.
