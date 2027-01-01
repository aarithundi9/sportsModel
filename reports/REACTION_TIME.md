# How fast Kalshi prices react to a basket (Study 17)

- Pre-registration: `PREREG_SELECTION.md`, Study 17 (descriptive).
- Code: `scripts/study17_reaction_time.py`. Output: `study17_reaction_time.txt`.

**Data:** 13,508 "isolated" made baskets (no other score from 30 s before to 2 min after)
in 1,808 Kalshi-era games.
- Price = the last Kalshi moneyline trade, as the scoring team's win chance.
- Time 0 = when ESPN's feed logged the basket.

## How much of the price move is done by each moment

| Seconds from ESPN's log | −10 | −5 | **0** | **+5** | +10 | +20 | +30 | +60 |
|---|---|---|---|---|---|---|---|---|
| Share of the 2-minute move | 10% | 16% | **29%** | **66%** | 77% | 86% | 93% | 98% |

- **The average basket moves the price 4.6¢** (6.6¢ in the 4th quarter, 5.7¢ for a
  3-pointer).
- **About 30% happens before ESPN logs it.** Traders watching live see the basket first.
- **Most of the move comes in the first 5 seconds after ESPN's log.** The half-life is
  about 2–3 seconds after the feed.
- **The last 10–15% trickles in over 20–60 seconds.**
- **The same shape in every split:** quarters 1–3 vs the 4th, and 2s vs 3s.
- **Expectation wrong:** I predicted more than half the move would come before ESPN's log.
  It's about 30%, so ESPN's feed is quicker relative to the market than I assumed.

**Caveat:** prices here are *trades*, which only happen when someone trades. The bid/ask
quotes may move a second or two faster than this shows. So the true reaction is, if
anything, even quicker.

## What it means

**For S4 and any resting order:** the danger window is the first ~5 seconds after a
score. Our recorder checks ESPN every 3 seconds, and the paper fill model cancels after
that. So S4's in-game losses (see `S4_DIAGNOSIS.md`) are exactly this: an order can't get
out of the way in under 5 seconds. Resting in-game orders need either no exposure around
scoring plays or a much faster feed. This backs the S4p decision (cancel at tip).

**For watching games (Game notes):**
- **Baskets are not an edge.** The market absorbs them in seconds, and a TV picture is
  usually *behind* real time: roughly 5–10 s on cable and 20–40 s on streaming apps.
- **The edge from watching has to be slow information** that doesn't show up as a play
  at all: a limp, a trip to the locker room, a coach's rotation change, foul trouble before
  the substitution.
- Game notes should focus on those, not on scoring.
