# Polymarket US vs Kalshi vs the fair-value model (moneylines)

Code: `scripts/collect_polymarket_us.py`, `scripts/compare_polymarket.py`.
Outputs: `reports/pm_compare_{nba,nfl}_{width,logloss,leadlag,signal}.csv`.

## Data

- **Polymarket US public gateway, no key.** The data are minute-by-minute book prices:
  - `longPrice` ≈ the ask to buy the team;
  - `1 − shortPrice` ≈ the bid to sell it.
- **Matched games:** 1,593 NBA and 373 NFL moneylines matched to ESPN and to Kalshi
  `KXNBAGAME`/`KXNFLGAME`.
- **Samples:** discovery is the 2025-26 season; holdout starts 2026-10-20 (NBA) and
  2026-09-09 (NFL). Preseason is excluded.
- **Timestamp fix:** from about 2026-05-20, the gateway stamps each 1-min bar with its start
  time but reports the price at its end. Before the fix, Polymarket appeared to "predict"
  Kalshi's next minute with correlation 0.98. After re-stamping, the cross-correlation peaks at
  lag 0 in both periods. All results below use the corrected stamps, and Kalshi information is
  taken at or before each Polymarket snapshot.

## Findings

1. **The two venues are tightly arbitraged now.** In the holdout, minute-to-minute price
   changes correlate 0.97–0.98 at lag 0, and neither venue leads the other (lead-lag betas are
   about 0). The median |PM mid − Kalshi| is 0.4–0.5¢. PM quoted width is 1¢ in NBA and 0.25¢
   in NFL; in discovery it was 1.9¢ and 2.4¢ during live play.
2. **The venues are equally informative.** In log loss, PM mid − Kalshi is +0.0003
   [−0.0003, +0.0010] (NBA holdout) and +0.0005 [−0.0005, +0.0017] (NFL holdout). The
   fair-value model is worse than both.
3. **Cross-venue taker signal:** buy on PM when it's cheaper than Kalshi by more than thr
   after PM's taker fee (θ = 0.0695), then hold to settlement.
   - Discovery looked profitable at the snapshot price. NBA live at 6¢ returned +16.6%
     [+8.4, +25.1].
   - **Filling at the next minute's price** cut that to +6.2% [−1.0, +13.3]. Most of the
     apparent edge was stale quotes that wouldn't have been there to hit.
   - In the holdout, gaps of 4¢ or more almost never happen: 2 NBA games and 14 NFL games.
   - NFL live at 2¢ in the holdout: +18% (+10.6% at the next minute's price), but only 36 bets
     and the CI includes 0. Untested; it goes into the paper tracker only as a hypothesis.
4. **Trading on model vs PM price** loses in every cell (about −2% to −4%), as expected from
   finding 2.

## Implications

- Cross-venue taker arbitrage of moneylines is closed. Any profit now is in latency (seconds,
  not minutes), which minute data can't measure.
- **Structural difference:** Polymarket US pays makers a rebate (θ 0.0035–0.0104), while
  Kalshi charges makers (θ 0.0175). The Kalshi maker longshot fades (+0.5% to +2%) would be
  worth more on Polymarket US. Measuring maker fills on PM needs trade data, which requires the
  authenticated API (or recording our own book snapshots from the websocket going forward).
- **Next:** spreads and totals on PM (still downloading), where the books may be thinner. The
  same comparison will run against `KXNBASPREAD`/`KXNFLSPREAD`, and totals against
  `KXNBATOTAL`/`KXNFLTOTAL` once those are downloaded.
