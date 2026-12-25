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
