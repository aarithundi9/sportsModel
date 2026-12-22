# Pre-registration: NBA in-game model upgrade

This was written and committed **before** any of the models below were fit. The git
timestamp of this file is the record. Anything added later is labelled **post hoc**.

## Why

Every variant we try is another draw from the noise. If we try enough of them and keep the
best, something will look good by luck. Guards:

1. A fixed, short list of variants, chosen in advance for structural reasons.
2. Selection on a validation set, never on the holdout.
3. A proper scoring rule for selection, not trading PnL (PnL is far noisier).
4. The holdout is used **once**, for at most two pre-named comparisons.
5. Every variant's result is reported, not just the winner's.

## Data splits (by game date, Eastern time)

| Split | Dates | Games | Used for |
|---|---|---|---|
| train | 2025-04-01 to 2026-02-28 | about 980 | fitting parameters |
| validation | 2026-03-01 to 2026-06-30 | about 425 | choosing among variants |
| holdout | from 2026-10-20 | 418 | one final test |

Preseason is excluded. After selection, the chosen model is refit on train + validation
before the holdout test.

## Targets

- Final regulation home margin, given the state at each 30-second grid point (τ > 0).
- Final total points, including OT.

## Variants (fixed list)

**Margin:**

| Name | What changes |
|---|---|
| M0 | Current model: Normal, μ = β·d·τ − κ·M·τ, s = σ·τ^γ |
| M1 | M0 + possession (home has the ball: +h, scaled down as τ → 0) |
| M2 | M1 + state-dependent scale: log s = log σ + γ·log τ + c₁·log(L/L̄) + c₂·\|M\|/√(τ+0.01) + c₃·late-and-close |
| M3 | M2 with Student-t errors (ν fitted) |
| G | Gradient-boosted benchmark: classifier for P(final margin > k) with k as a feature; same inputs as M2 plus team fouls, bonus and timeouts left |

**Total:**

| Name | What changes |
|---|---|
| T0 | Current pace model |
| T1 | T0 + possession + state-dependent scale (same terms as M2) |

## Metrics

- **Primary:** mean CRPS of the margin distribution (and of the total distribution) on
  validation. CRPS scores the whole predicted distribution against what actually happened.
  Lower is better.
- **Secondary, reported but not used to select:**
  - log loss of P(win);
  - log loss of P(margin > k) at k ∈ {−10.5, −5.5, −2.5, 2.5, 5.5, 10.5};
  - PIT histogram (calibration).
- **CIs:** game-clustered bootstrap, 2,000 resamples, on the difference from M0 (or T0).

## Selection rule (validation)

- **Choosing:** pick the variant with the lowest validation CRPS. A more complex variant
  replaces a simpler one only if its CRPS improvement over the simpler one has a 95% CI that
  excludes 0. Otherwise keep the simpler one.
- **Margin chain:** M1 vs M0, M2 vs M1, M3 vs M2. G is a benchmark only: if G clearly beats
  the selected structural model, we learn that features or shape are missing. We do not
  switch to G without a new pre-registration.
- **Total:** T1 vs T0.

## Holdout tests (one shot)

Exactly two, each at α = 0.05 / 2 (Bonferroni):

- **H1:** the selected margin model beats M0 on holdout CRPS.
- **H2:** a blend of the selected margin model and the Kalshi price beats the price alone on
  holdout log loss, for KXNBAGAME + KXNBASPREAD live trades. Blend weights are fit on
  train + validation trades.

H2 is the only test that speaks to trading. If H2 fails, the model upgrade is still a better
description of the game, but it has no edge against the market.

## Not allowed

- Adding features or variants after seeing holdout numbers, then re-testing on the holdout.
- Tuning thresholds or trading rules on the holdout.
- Reporting only the variants that worked.
