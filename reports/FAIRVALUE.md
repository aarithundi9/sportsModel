# In-game fair-value model: first results

Code: `sportsmodel/fairvalue/margin.py`, `scripts/build_states.py`, `scripts/run_fairvalue.py`.
Outputs: `reports/fairvalue_{nba,nfl}_info.csv` and `reports/fairvalue_{nba,nfl}_gap_trades.csv`.

## Model

Let M be the current home margin and τ the fraction of regulation left. The remaining
regulation margin change is R ~ Normal(μ, s²), where:

- μ = β·d·τ − κ·M·τ
- s = σ·τ^γ
- d = σ₀·Φ⁻¹(p_pre) is the expected full-game margin implied by the pregame Kalshi price
  (volume-weighted over the hour before tip).

The model's prices:

- P(win) = Φ((M + μ)/s_eff)
- P(margin > k) = Φ((M + μ − k)/s_eff), where s_eff = √(s² + 0.25)

The model is fit by maximum likelihood on ESPN play-by-play states (every 30s for NBA, 60s
for NFL) from the **discovery** seasons only. No in-game market prices are used to fit it.

| | σ₀ | β | κ | σ | γ |
|---|---|---|---|---|---|
| NBA | 13.9 | 0.95 | 0.41 | 14.3 | 0.44 |
| NFL | 12.4 | 1.12 | 0.39 | 12.3 | 0.40 |

What the parameters mean:

- κ ≈ 0.4: leads mean-revert. Over the rest of a game, about 40%·τ of the current lead is
  expected to come back.
- γ < 0.5: the uncertainty left shrinks more slowly than √τ.
- NBA holdout check: standardized residuals have mean ≈ 0 and sd 0.97–1.00 in every quarter,
  and the win-probability bins are calibrated to within about 3 points. NFL is worse, as
  expected: scoring comes in 3- and 7-point chunks, so the Normal is a rough approximation.

## Test 1: does the model know anything the market doesn't?

Log loss is measured on Kalshi live trades, thinned to the last trade per ticker-minute, in
regulation only. The blend is logit(p) = a·logit(price) + b·logit(model) + c, with weights fit
on discovery and scored on holdout. 95% CIs come from a game-clustered bootstrap (10k
resamples).

| | Model − market (holdout) | Blend − market (holdout) |
|---|---|---|
| NBA moneyline | +0.0048 [−0.003, +0.012] | +0.0002 [−0.003, +0.003] |
| NBA spreads | +0.0083 [+0.004, +0.013] | +0.0012 [−0.001, +0.003] |
| NFL moneyline | +0.023 [+0.010, +0.036] | +0.0002 [−0.002, +0.002] |
| NFL spreads | +0.030 [+0.023, +0.038] | +0.0008 [−0.001, +0.003] |

Positive means worse than the market. **The market price beats the model alone, and blending
the model in adds nothing on the holdout.**

## Test 2: trading the gap

Rule: the first time |model − price| exceeds a threshold on a ticker, take the cheap side at
that trade print as a taker, pay the fee, and hold to settlement.

- **Discovery** looks spectacular. NBA spreads return +6% to +25% ROI, and NFL spreads +7% to
  +18%.
- **The edge decays month by month.** At the 8¢ threshold, NBA spreads returned:
  - Oct–Dec 2025: about +30%;
  - Jan–Mar 2026: about +11%;
  - Apr–May 2026: about +5%;
  - holdout: about 0.
- **Holdout result:** every cell's CI includes 0 (e.g. NBA spreads at 8¢: +0.2% [−4.5%, +4.9%]).

**Verdict:** the spread markets were mispriced when they were new and thin, and competition
arbitraged that away. Fills at trade prints are also optimistic in thin early markets. A
simple public-information model has **no tradable edge against current Kalshi in-game
prices**.

## What this means

- The live market already prices score, time and pregame strength well.
- A model-based edge would need information or speed the market lacks: possession, fouls and
  bonus state, lineups and injuries, or faster score feeds.
- Another path is newer or thinner venues, which is what Polymarket US looks like now. The
  month-by-month decay above is exactly the pattern to look for there.
- Next step: compare this model and Kalshi against Polymarket US prices for the same games.
