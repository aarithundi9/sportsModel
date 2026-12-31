# Why S4 (selling player-points overs) is losing: a diagnosis

Written 2026-12-31 from S4's paper fills (settled fills to that day). This is descriptive
analysis only; the running S4 test is not changed. The data comes from the dashboard's
`/api/paper/fills?strat=S4`.

**Overall:** 527 settled fills over 19 games, −$3,321, return −19%.

## Where the loss comes from

S4 rests sell orders on "player scores N+ points" contracts. A fill can happen in two ways
in the fill model (`sportsmodel/live/paper.py`):
- **traded through**: someone trades at our price, after the queue ahead of us is used up;
- **crossed**: the best bid jumps to or above our price, so a buyer would have hit our
  order. This happens when the price moves fast.

| Phase | How filled | Fills | Avg price | Over hit rate | Profit | Return |
|---|---|---|---|---|---|---|
| In-game | crossed | 281 | 0.494 | 0.577 | −$3,263 | −24.0% |
| In-game | traded through | 187 | 0.450 | 0.481 | +$12 | +0.6% |
| Pre-tip | crossed | 21 | 0.600 | 0.667 | −$149 | −14.9% |
| Pre-tip | traded through | 38 | 0.544 | 0.500 | +$79 | +10.7% |

- **98% of the loss is in-game "crossed" fills.** These are classic adverse selection for a
  resting seller:
  - a player scores, and the over price jumps;
  - our stale sell order is hit at the old price before the quote can move;
  - the over then hits 8.3¢ more often than the price we sold at.
- The stale-order cancel (mid more than 10¢ away) is too slow for these jumps.
- Fills where someone actually traded at our price are about break-even.
- Pre-tip fills are about fair (price 0.564 vs hit rate 0.559). The pregame over premium
  that motivated S4 (PROPS.md: +1.3¢, not significant) has not shown up yet.
- Losses are spread across many players: 187 players, and the worst 5 are 38% of the loss.
- Prices of 60–80¢ lose most (−34%). These are players close to their line, where one
  basket decides it.

## What follows

- Selling player props *during* a game is selling to people who see the basket first (TV
  is ahead of the data feed). A maker can't win that race on a slow quote.
- A variant that **cancels all orders at tip-off** would have kept only the pre-tip rows
  above: 59 fills, −$70, −4%. That is too few to judge.
- It is pre-registered as S4p (`PREREG_PAPER.md`), counted fresh, so it is judged on games
  that were not used to come up with it.
