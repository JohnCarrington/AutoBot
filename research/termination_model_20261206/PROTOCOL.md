# Termination model: protocol (written before any result was seen)

Owner's brief, 6 December 2026: resume the trend exhaustion and reversal research, aiming for a methodology that
**projects a specific termination price before it is reached**, recognises exhaustion, and recognises a developing
reversal. This is analytical accuracy research. It does not backtest profitability, is isolated from production, and
changes nothing in the deployed bot.

## 1. Why this design (what the earlier work settled, and what it left open)

Earlier studies each chose **one formula's level** as the termination price. They then asked whether price turned
there more often than chance:

- the Elliott/Fibonacci method (frozen da64867);
- pivot and Camarilla levels, and the equal-leg / measured-move families (20dac6d);
- TD Range Projection, Propulsion and TD Line objectives (1dc1fb0).

Each was about as accurate as a plain baseline. The same studies also found that no single exhaustion reading (TD
stages 9–13, multi-timeframe counts, divergence, REI, risk levels) changed the remaining travel **when examined
alone**.

Two things stayed open (listed as owner questions on 5 Dec):

1. **A distribution, not a point.** A termination price is a forecast of an uncertain quantity. The best single
   price under absolute error is the **conditional median** of where the move ends. Its honesty is judged by the
   coverage of its bands.
2. **Joint use of the components.** No earlier test let the readings act together, so an earlier null does not
   rule out a joint effect. Interactions (for example, a TD count that matters only late in the London session with
   most of the day's range used) were never examined.

This study therefore builds **one conditional model**. Every analytical family enters it as information, and its
contribution is measured **inside** the combined model.

## 2. Decision moments and outcomes (dataset.py)

- **Data:** GBPUSD 5-minute chart prices from the same stores as the DeMark validation. The data is cut at the
  3 Dec 2026 FX close, so **4 December is excluded**.
- **Active move:** a causal zigzag on timeframe TF with a reversal of 1.5 × ATR14(TF).
  - TF = 1h is primary; TF = 4h is secondary.
  - The origin is the last confirmed swing; the extreme is the running extreme.
- **X rows (extension):** every TF bar that sets a fresh extreme of the active move and closes with the move still
  live.
  - Outcome y = further travel beyond that extreme before a 1.5 × ATR pullback on the 5-minute path, in ATR units.
  - The **projected termination price** = extreme ± q50 × ATR.
- **R rows (reversal):** the TF bar that confirms the move has terminated (the zigzag reverses).
  - Outcome y = full extent of the new move from the terminated extreme until the new move terminates by the same
    rule, in ATR units.
  - The **projected reversal target** = terminated extreme ∓ q50 × ATR.
- **Exclusions:** no data gap may fall within the previous 20 bars. The horizon is 100 bars; unterminated rows are
  censored, counted and excluded.

## 3. Information (all known at the bar's close)

| Family | Readings |
|---|---|
| GEO, move geometry / wave position | move size and duration, pullback from the extreme, leg position in a higher-low/lower-high sequence (a mechanical proxy for impulse wave position), counter-move retracement, beyond the previous same-direction extreme; for R rows, terminated move size and reversal so far |
| FIB, Fibonacci / measured move | ratio of the current leg to the previous same-direction leg; distance to the next unmet extension (0.618, 1, 1.272, 1.618, 2, 2.618) |
| LVL, projected levels | classic pivots S1–S3/R1–R3, TD Range Projection (FX day), previous day and week extreme, next 50-pip number: signed distance in ATR |
| SES, session clock | UK hour, weekday, fraction of the FX day elapsed |
| VOL, volatility and range used | ATR relative to its 100-bar mean, ADR20/ATR, the day's range used, whether the extreme is the day's extreme, distance from the day's open |
| MOM, momentum | 6-bar speed, RSI14, RSI divergence against the previous same-direction extreme, TD REI |
| TD, DeMark counts | setup, Sequential and Combo countdowns (Perl 2008 recycle, Combo V1) on TF and the higher timeframe (4h for 1h, FX day for 4h) |
| HTF, higher timeframe | higher-timeframe zigzag direction, daily close vs EMA20 |

## 4. Model and evaluation (model.py)

- **Model:** gradient-boosted quantile regression for q = 0.1, 0.25, 0.5, 0.75, 0.9, sorted so that quantiles never
  cross.
  - A separate classifier estimates the **exhaustion probability**, P(remaining < 0.5 ATR).
- **Point projection:** q50. The **snap variant** uses the structural level (any family) that lies inside the
  q25–q75 band and is nearest q50; this tests whether a formula level adds precision once the band is known.
- **Baselines:**
  - B1: the move ends at the current extreme (X), or where it is now (R).
  - M0: unconditional quantiles from the training period.
  - For R rows, also fixed 0.382 / 0.5 / 0.618 retracements of the terminated move.
- **Metrics:**
  - median and mean absolute error (ATR and pips), share within 0.25 ATR;
  - pinball loss (the proper score for the whole band);
  - coverage of the 50% and 80% bands;
  - for exhaustion: AUC, Brier skill and calibration by quintile.
  - Differences use a week-clustered bootstrap.
- **Contribution of each family:** pinball loss without that family (leave-one-out), and base (SES+VOL) plus that
  family alone.

## 5. Periods and freezing

| Stage | Fit | Evaluate | Freedom |
|---|---|---|---|
| Development | 2024-03 .. 2025-06 | 2025-07 .. 2025-12 | choose min_samples_leaf ∈ {50, 100, 200}, iterations ∈ {150, 300, 600}, and drop a family only if dropping it improves development pinball loss |
| Test (one run) | 2024-03 .. 2025-12 | 2026-01 .. 2026-12-03 | none: configuration frozen in frozen_config.json and committed first |
| Observation model | 2024-03 .. 2026-12-03 | prospective only | none |

A credible methodology must meet all of the following in the 2026 test:

- The FULL model beats B1 and M0 on pinball loss and on mean absolute error. The week-clustered 95% CI must exclude
  zero.
- The 80% band covers 72–88%.
- The exhaustion AUC is at least 0.60.

Whatever the result, every variant is reported.

## 6. Development outcome at the swing scale (recorded before the freeze)

At the 1h and 4h swing scales (a 1.5 × ATR reversal), the combined model's band was no sharper than unconditional
quantiles in development (1h X pinball 0.353 vs M0 0.347; 4h X 0.363 vs 0.358). This is the earlier null again. It
also has a known mathematical cause: for a price path close to a random walk, the travel beyond a fresh extreme
before a fixed-size pullback is nearly memoryless.

Both scales stay in the test, frozen by the mechanical drop rule (frozen_config.json). Exhaustion AUC in
development was 0.61 (1h) and 0.67 (4h), carried mostly by the move geometry: how far the close has already pulled
back from the fresh extreme, which is the rejection-wick information.

## 7. Day scale (added during development, before any 2026 data was evaluated)

The owner's motivating case is a day-scale question: where will today's down move terminate? On 4 Dec, the
projected daily low was available the previous evening. The day-scale model (daily.py, model_day.py) answers that
question directly.

- **Rows:** one per FX day (17:00 New York, daylight saving handled), per hourly close inside the day, per side.
  - 686 complete days. A day is dropped if it is incomplete, or if a data gap falls within the 3 days before it.
- **Outcome:** y = further extension of the day's low (or high) beyond the extreme so far, in ADR20 units; 0 means
  the extreme is already in.
  - **Projected termination price** = extreme so far ∓ q50 × ADR, with the q10–q90 band.
  - **Exhaustion probability** = P(y < 0.05 ADR): the day's extreme is already in, to within about 4 pips.
- **Families:**
  - SES: hours into the FX day, UK hour, weekday.
  - VOL: range used, ADR5/ADR20, ATR1h/ADR, previous range.
  - GEO: pullback from the extreme, extreme vs open, active side, previous close location and direction.
  - LVL: pivots P1–P3, previous day/week extreme, TD Range Projection, next 50-pip number.
  - MM (measured move): one ADR from the opposite extreme; the equal leg (yesterday's range).
  - TD: setup / Sequential / Combo on 1h, 4h and the FX day.
  - MOM: RSI and REI on 1h, 4h and the FX day; 1h divergence at a new day extreme.
  - HTF: EMA20 alignment, 4h zigzag direction.
- **Baselines:**
  - B1: the extreme is already in.
  - The clock baseline: unconditional quantiles for each hour of the FX day.
  - BASE: clock + volatility + path, i.e. no analytical tool.
  - Fixed levels used as the projection: Range Projection, P1, P2, the ADR target, the equal leg.
- **Development grid:** leaf ∈ {200, 500, 1000} × iterations ∈ {150, 300} × six family sets (output_grid_day.txt).
  - **Projection:** the best development pinball came from SES+GEO (leaf 1000, 150 iterations): 0.0604 against 0.0619
    for BASE and 0.0624 for all families. It is frozen as the projection model. SES+GEO+MOM (0.0606) and all
    families are reported as variants.
  - **Exhaustion:** the best development active-side AUC came from SES+VOL+GEO+MOM+HTF (leaf 1000, 150 iterations):
    0.835, and 0.614 before London versus 0.595 for BASE. It is frozen as the exhaustion model. BASE and all
    families are reported as comparisons.
- **Credibility criteria, 2026 test:**
  - The frozen projection beats B1 and the clock baseline on mean absolute error (95% CI below zero) for active-side
    decisions, with the 80% band covering 72–88%.
  - The frozen exhaustion model's active-side AUC is at least 0.75, and above BASE.
- **Analytical families:** they are judged by their measured contribution. A family that adds nothing is reported
  as such, and it is kept in the prospective record so that its readings are still logged.

## 8. Freeze

frozen_config.json and this file are committed before the single 2026 test run (model.py test 1h/4h,
model_day.py test). No change after the run.
