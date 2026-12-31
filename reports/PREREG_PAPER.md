# Pre-registration: live paper trading (Polymarket US, NBA + NFL)

Written before the tracker ran. It is paper only: no real orders, no keys. Decisions are made
live, from data available at decision time, and logged before the outcome is known.

## Fill model (fixed)

- **Data:** the recorder polls the full book (top 10 levels, cumulative shares traded, last
  trade) about every 10 seconds for core markets, plus best bid/ask for every market about
  every 15 seconds.
- **Maker orders:** our resting order joins the back of the queue: all size displayed at our
  price or better, at the first book snapshot after placement, is ahead of us. The order is
  active from that snapshot on.
  - It fills only when a later book snapshot shows the cumulative shares traded went up and
    the last trade printed at our price or through it. The new volume first works off the
    queue ahead of us; whatever is left fills us.
  - It also fills fully if the opposite best quote crosses our price.
  - Fill size: min(our size, volume beyond the queue). Partial fills accumulate.
- **Taker orders** fill at the displayed ask at the decision snapshot, capped at the
  displayed size.
- **Fees:**
  - taker: θ·C·p·(1 − p), with θ = the market's listed `feeCoefficient` (0.11 observed);
  - maker: rebate 0 by default (conservative). A sensitivity line uses the lowest published
    maker rebate tier, θ = 0.0035.
- **Settlement:** from Polymarket's settled outcome, or the final score from ESPN when that is
  unambiguous.

## Strategies (fixed list, sizes in paper dollars)

**S1, maker longshot fade (primary):**
- Markets: in-game NBA and NFL moneylines plus full-game spreads and totals.
- Trigger: one side (the longshot, L) has a best ask a_L between 2¢ and 10¢.
- Order: rest an offer to sell L at a_L + 1¢. That is the same as buying the other side at
  1 − a_L − 1¢, quoting 1¢ behind the current best price to sell the longshot.
- One order per market per game, no re-quoting. Cancel if a_L rises above 15¢ or the game
  ends.
- Size: $50 paid per order.
- Basis: Kalshi maker fades of in-game longshots returned +0.5% to +2.3% in both seasons.

**S2, NBA late leader (secondary):**
- When ≤ 180 s are left in regulation and the lead is ≥ 10, buy the leader's moneyline as
  taker at the ask, once per game.
- Size: $100.
- Basis: Kalshi B1 returned +1.2% / +2.0% (one of 16 configs, so treat as weak).

**S3, NFL cross-venue (hypothesis only):**
- In-game NFL moneyline: when Polymarket's ask is ≥ 2¢ plus the taker fee below the last
  Kalshi mid, buy on Polymarket.
- Size: $50, once per game-side.
- Basis: 36 bets in the holdout, CI includes 0.

## Evaluation (fixed)

- **Reported weekly:** bets, fill rate, ROI on cost, and a game-clustered bootstrap 95% CI.
- **Adverse selection for S1:** the mid price move against us over the 1, 5 and 15 minutes
  after each fill.
- **First read:** after about 50 NBA games, checking only that the fill model is sane.
- **Decision read:** after at least 150 games per league.
- **S1 counts as working if:** ROI CI lower bound > 0 *and* adverse selection doesn't
  explain it.
- No parameter changes mid-run. Any change is a new pre-registration with a fresh count.

## Amendments before the first live run (2026-12-24)

- Queue rule: "at our price" became "at our price or better". Trades must eat the better
  levels before reaching ours, so this is the more conservative reading.
- Live detection uses Polymarket's event `period` (Q1 … OT; NS before tip, FT after) because
  its `liveStartTime` field stays empty. Found by checking the first night of recorded data.
- Both changes were made after replaying that one night through the tracker, which checked
  that the code runs. Strategy rules, thresholds and sizes are unchanged.
- 2026-12-25, code bug fix (no rule change): the tracker looked up each game's moneyline as
  `aec-{event}`, but some games use `aec-{event}-v2`. S2 (MIA @ BOS, lead 50) and S3 (GB @ CHI,
  BUF @ DEN) skipped those games with "no_quote". It now uses whichever market Polymarket tags
  as the game's moneyline. Missed trades are not filled in after the fact.

## Addition 2026-12-27: S4 and L1 (written before either has any live data)

**S4, maker "under" on NBA player points props (hypothesis):**
- **Basis:** `reports/PROPS.md`. In 28 recorded NBA games, the YES ("over") side of player
  props settled true less often than its mid price.
  - YES premium = mean(mid − outcome). Pregame +0.7¢ [−1.0, +2.4]; live +1.3¢ [−0.4, +3.1].
  - Selling YES at the ask averaged +1.5¢ pregame and +2.8¢ live per share, before adverse
    selection.
  - Not significant. This paper test is the confirmation.
- **Markets:** `basketball_player_points` only. The best ask must be in [0.20, 0.80] and the
  spread at most 3¢.
- **When:** in the hour before the scheduled start, or while the game is live.
- **Order:** sell YES at the best ask, i.e. join the queue there. That is the same as buying
  the under at 1 − ask. Same maker fill model as S1. Risk $50 per order. One order per market;
  at most 5 open S4 orders per game.
- **Cancel when:** the mid moves more than 10¢ from our price; the market closes; or the game
  ends. Pregame orders stay working into the game.
- **Evaluation:** as for S1, with ROI and adverse selection over 1, 5 and 15 minutes. Pregame
  and live are reported separately. Decision read after 150 NBA games.

**L1, ladder coherence (measurement only, no trades):**
- When a player-prop ladder's higher rung bids above the lower rung's ask by more than 0.5¢
  after taker fees on both legs, log the signal. Then book-poll both legs for 2 minutes, to
  see whether real size stood behind it.
- `PROPS.md` found only 16 brief cases in 2,566 ladders, all ≤ 1.4¢. This checks that with
  order books.

**Change to S1 cancels (code, no rule change):** orders on a market that closes are cancelled
with reason `market_closed`. Previously such an order would simply never fill.

## Addition 2026-12-28: S1b, S1 with a cap on correlated orders (written before any S1b data)

**Why:** S1's worst nights came from many orders on one ladder that all lose together. On
CHA @ MIA (2026-12-27), 8 "over" totals from 234.5 to 250.5 all lost on one 252-point game
(−$798 of that night's S1 loss). The orders look like separate bets but are one bet on the
total. This was noticed from S1's live results, so S1b is a new hypothesis, not a fix to S1.

**Rule:** identical to S1 (same markets, trigger, price, size, cancels, one order per market),
plus:
- A *ladder* is (game, market type, the side we sell, and for spreads the +/− direction).
- S1b places at most **2 orders per ladder per game**, the first two that trigger. Later
  triggers on that ladder are logged as skips with reason `ladder_cap`.
- S1 keeps running unchanged next to it, so both see the same games. Their P&L overlaps and
  is not added together when comparing them.

**Evaluation:** as for S1: ROI with game-clustered bootstrap CI, and adverse selection. Fresh
count from 2026-12-28; decision read after 150 games. The comparison of interest is the
spread of per-game P&L (SD and worst game) and ROI, S1b vs S1, on the same games.

**Code change shipped with it (no rule change):** when two orders rest on the same market,
one filling or cancelling no longer stops the book polling the other one needs.

## Addition 2026-12-30: S1s, S1's spread-market orders only (written before S1's live results were split by market type)

**Why:** in Kalshi history (`reports/a1_maker_fade.csv`), the live longshot maker fade was
positive on spreads in all four league-season cells, and not on moneylines. Details are in
`reports/SELECTION.md`, Study 1. That was not a pre-registered filter, and both Kalshi
samples were seen, so this paper test is its confirmation.

**Rule:** S1s is no new order. It is the subset of S1's orders placed on full-game spread
markets (Polymarket slugs starting `asc-`). Moneyline (`aec-`) and totals (`tsc-`) orders
are left out.

**Count:** fresh, from S1 orders placed on or after 2026-12-30 00:00 ET. Earlier S1 orders
stay out of S1s, even though they exist. Decision read after 150 games with at least one
S1s fill. Same evaluation as S1: ROI with a game-clustered bootstrap CI, plus adverse
selection.

**What would count:** S1s's CI lower bound above 0. A larger ROI than S1's own moneyline
orders over the same period is supporting evidence only.

## Addition 2026-12-31: S2m, S2's entries the history model calls cheap (written before S2's live entries were split by model edge)

**Why:** Study 5 in `reports/SELECTION.md` fitted a model of a blown lead on ten NBA
seasons before Kalshi (7,908 games). On the Kalshi B1 discovery entries, the model's fair
value and the market price correlate only 0.30, and 46 of 233 entries had no model edge.
S2m tests whether skipping those entries helps.

**Model (frozen, fitted 2026-12-30, never refitted for this test):**
- P(blow) = logistic(−5.172 − 0.622·lead + 0.043·secs).
  - lead = points ahead at the trigger;
  - secs = seconds left on the 4th-quarter clock, both as S2 logged them.
- Fair value of the leader = 1 − P(blow).

**Rule:** S2m is no new order. It is the subset of S2's fills where
fair value − cost per share − fee per share > 0.

**Count:** fresh, from S2 fills on or after 2026-12-31 01:00 UTC. Decision read after 150
games with an S2m fill (that will take most of a season). Same evaluation as S2.

**What would count:** S2m's CI lower bound above 0. A higher ROI than the S2 fills that
S2m skips, over the same period, is supporting evidence only. Because S2 rarely loses, the
two groups' win rates are expected to be indistinguishable for a long time; this is
recorded so the result is not over-read.

## Addition 2026-12-31: S4p, S4's fills before tip-off only (written after the diagnosis in S4_DIAGNOSIS.md)

**Why:** `reports/S4_DIAGNOSIS.md` found that 98% of S4's loss comes from in-game fills
where the price jumped through the resting order (adverse selection after baskets). A
strategy that cancels every S4 order at the scheduled tip would have kept only pre-tip
fills.

**Rule:** S4p is no new order. It is the subset of S4's fills whose timestamp is before
the game's scheduled start. This is exactly what an S4 that cancels at tip would have
received, assuming the cancel lands at tip.

**Count:** fresh, from S4 fills on or after 2026-12-31 20:00 UTC. The diagnosis used
earlier fills, so they stay out. Decision read after 150 games with an S4p fill. Same
evaluation as S4.

**What would count:**
- S4p's CI lower bound above 0.
- If S4p's CI is entirely below 0, the pregame over premium is not tradable this way
  either, and S4 is dropped at its 150-game read.
