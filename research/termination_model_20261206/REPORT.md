# Trend termination: a conditional projection model (findings for review)

Owner's brief, 6 December 2026. This is analytical accuracy research only: no profitability backtest, no change to
the deployed bot, and 4 December excluded from validation.

- **Protocol:** PROTOCOL.md, frozen at cf4cbe3 before the single 2026 test.
- **Outputs:** output_dev_*.txt, output_grid_day.txt, output_test_1h.txt, output_test_4h.txt, output_day_test.txt.

## 1. What changed in the approach

Every earlier study chose **one formula's price** and asked whether moves end there:

- Elliott/Fibonacci, frozen da64867;
- pivots, Camarilla and measured moves, 20dac6d;
- TD Range Projection, Propulsion and TD Lines, 1dc1fb0.

None did better than plain baselines, and no exhaustion reading tested alone changed the remaining travel.

This study instead treats the termination price as **an uncertain quantity to be forecast**:

- **Projected termination price:** the conditional median of where the move ends.
- **Band:** q10–q90, judged by whether it covers what it claims.
- **Exhaustion probability:** P(little or nothing left).
- **How the components enter:** every analytical family is an input to one combined model, and its value is measured
  by what it adds inside that model, alongside the others.

The question is answered at three scales:

| Scale | Move definition | Decisions (2024-03 .. 2026-12-03) |
|---|---|---|
| Day | the FX day's low / high (17:00 New York, daylight saving handled) | 686 days, hourly, both sides |
| 4h swing | zigzag with a 1.5 × ATR(4h) reversal, about 40–50 pips | 1,165 extension, 1,381 reversal |
| 1h swing | zigzag with a 1.5 × ATR(1h) reversal, about 20 pips | 4,440 extension, 5,835 reversal |

## 2. Results of the single 2026 test (rules frozen beforehand)

### 2.1 Day scale: where today's move terminates

Active side (the extreme the price is pushing), 4,538 decisions over 199 days:

| Projection | Median error | Mean error | 80% band covers |
|---|---|---|---|
| **Combined model, frozen** | **10.4 pips** | **0.212 ADR** | **90.0%** |
| Clock baseline (quantiles for each hour of the day) | 10.0 pips | 0.218 ADR | 86.6% |
| Clock + volatility + path, no analytical tool | 10.5 pips | 0.209 ADR | 89.6% |
| Extreme already in (B1) | 10.2 pips | 0.267 ADR | 31.2% |
| TD Range Projection as the projection | 15.3 pips | 0.282 ADR | 13.6% |
| Classic pivot S1/R1 | 14.0 pips | 0.266 ADR | 14.3% |
| One ADR from the opposite extreme | 22.8 pips | 0.329 ADR | 8.3% |

- **Against single formulas:** the model's median errors are **26–54% smaller** than those of every single formula
  level, and it states an honest band (formula levels have none).
- **The evening before** (first hour of the FX day): 17.2 pips, against 21.4 for Range Projection and 24.2 for B1.
- **Exhaustion**, P(the day's extreme is already in), active side: AUC 0.79, and well calibrated by quintile.
  - Predicted 0.10 / 0.17 / 0.28 / 0.52 / 0.89, against actual 0.15 / 0.21 / 0.28 / 0.44 / 0.87.
  - In the top quintile the median further extension was 0.000 ADR. In the bottom quintile it was 0.305 ADR (about
    24 pips).
- **Against the frozen criteria:** not met.
  - Its advantage over the clock baseline is small (−0.006 ADR, CI −0.012 to +0.001).
  - The 80% band covers 90%, just above the frozen 88% limit.
  - The exhaustion AUC (0.792) is below the version without analytical families (0.802).

### 2.2 Swing scale: reversal targets and extensions

| Model | Combined model mean error | Best simple baseline | Result |
|---|---|---|---|
| **1h reversal extent** (projected target of the new move) | **0.614 ATR** | 0.700 (ends where it is now); 0.708 (fixed 0.382 retracement); 0.726 (0.5); 0.768 (0.618) | **meets the criterion**; 80% band 79% |
| **4h reversal extent** | **0.617 ATR** | 0.689 (ends where it is now / 0.382) | **meets the criterion**; 80% band 74% |
| 1h extension beyond a fresh extreme | 0.920 ATR | 0.953 (unconditional) | meets it marginally (−0.03 ATR, about 0.4 pips); exhaustion AUC 0.625 |
| 4h extension | 0.847 ATR | 0.830 (unconditional) | does not meet it |

The reversal-target model, used at the moment a turn is confirmed, does better than the fixed Fibonacci
retracements that the earlier reversal work relied on.

### 2.3 What each analytical family contributes (measured inside the combined model, 2026)

| Family | Contribution |
|---|---|
| Session clock | the largest single source of information at the day scale (removing it costs about 4% of pinball loss) |
| Move geometry / wave position | the largest at the swing scale (removing it costs 3–20% of pinball loss in development): move size, how far the reversal has already gone, how far the close has pulled back from the fresh extreme (rejection) |
| Volatility / range used | small; mostly already captured by the scaling to ADR/ATR |
| Momentum, divergence, REI | ≤ 0.6% at the day scale. Divergence strata are the most accurate (1h reversal error 0.05 ATR with divergence), but the model already gets this from geometry |
| Fibonacci / measured move (ratio to the previous leg, next unmet extension, equal leg, ADR target) | none measurable out of sample |
| Projected levels (pivots, TD Range Projection, previous day/week extreme, round numbers) | none measurable; "snapping" the projection to the nearest level inside the band made it slightly worse at every scale |
| DeMark counts (setup, Sequential, Combo, on TF and the higher timeframe, including both timeframes ≥ 9) | none measurable. The strata with counts at or above 9 are no more accurate than the rest once the clock and geometry are known |
| Higher-timeframe direction | none measurable |

Reading this table:

- These are **marginal** contributions. The classical families contain information, but on this data it is
  already carried by simpler path quantities: the clock, the range used, the size of the move, and how far the
  reversal has gone.
- The early-session exhaustion gain seen in development (AUC 0.61 against 0.50) **did not replicate in 2026**
  (0.59 against 0.62).

### 2.4 The 4 December case (development case: illustration only, not evidence)

- **Model:** fitted on data to 3 Dec only.
- **Hours shown:** only these hours were illustrated; the other hours of 4 Dec were not run.
- **Actual FX day (3 Dec 22:00 to 4 Dec 22:00 UTC):** low 12917.3 at 10:15, high 13012.7 at 13:35.
- **Errors:** measured against the actual termination under each model's own definition.

**Day scale (final low/high of the FX day):**

| As of (UTC) | Side | So far | Projected | 50% band | 80% band | P(extreme in) | Actual | Error |
|---|---|---|---|---|---|---|---|---|
| 3 Dec 23:00 | low (other side) | 12958.6 | 12929.0 | 12958.6–12916.2 | 12958.6–12892.7 | 0.38 | 12917.3 | 11.7 |
| 3 Dec 23:00 | high (active) | 12969.7 | 12995.5 | 12969.7–13020.2 | 12969.7–13046.1 | 0.08 | 13012.7 | 17.2 |
| 06:00 | low (active) | 12943.1 | 12915.9 | 12943.1–12897.3 | 12943.1–12873.6 | 0.29 | 12917.3 | 1.4 |
| 08:00 | low (active) | 12931.8 | 12905.0 | 12931.8–12885.8 | 12931.8–12862.2 | 0.33 | 12917.3 | 12.3 |
| 10:00 | low (active) | 12922.5 | 12893.2 | 12922.5–12874.1 | 12922.5–12854.0 | **0.18** | 12917.3 at 10:15 | 24.1 |
| 12:00 | low (other side) | 12917.3 | 12913.8 | 12917.3–12908.8 | 12917.3–12880.3 | 0.80 | 12917.3 | 3.5 |
| 12:00 | high (active) | 12972.2 | 12972.2 | 12972.2–12992.1 | 12972.2–13013.9 | 0.49 | 13012.7 | 40.5 |

**Swing scale (termination of the active 1h/4h move):**

| As of (UTC) | Model | Projected | 50% band | 80% band | P(exhausted) | Actual | Error |
|---|---|---|---|---|---|---|---|
| 3 Dec 23:00 | 1h extension, down from 12958.6 | 12955.9 | 12958.6–12955.5 | 12958.6–12941.6 | 0.73 | 12917.3 (10:15) | 38.6, outside the band |
| 06:00 | 1h reversal, up from 12943.1 | 12960.2 | 12959.7–12970.8 | 12959.4–12982.6 | — | about 12959.5 (06:00) | about 0.7 |
| 08:00 | 1h extension, down from 12931.8 | 12930.6 | 12931.8–12924.4 | 12931.8–12922.6 | 0.61 | 12931.8 (08:00) | 1.2 |
| 08:00 | 4h extension, down from 12931.8 | 12917.5 | 12931.8–12909.8 | 12931.8–12890.6 | 0.43 | 12917.3 (10:15) | 0.2 |
| 10:00 | 1h reversal, down from 12952.9 | 12911.8 | 12919.4–12905.1 | 12921.9–12886.1 | — | 12917.3 (10:15) | 5.5 |
| 12:00 | 1h reversal, up from 12917.3 | 12960.2 | 12951.0–12966.5 | 12949.2–12986.9 | — | 13012.7 (13:35) | **52.5, outside the band** |
| 12:00 | 4h extension, down (low 12917.3) | 12917.3 | 12917.3 | 12917.3–12885.6 | 0.92 | 12917.3 | 0, but recorded 1 h 45 min after the low |

**What the day shows:**

- **Close calls:** the 08:00 4h extension and the 10:00 1h reversal both bracketed the low.
- **Misses at the turn:**
  - At 10:00, 15 minutes before the low, the day-scale model rated the low as **unlikely** to be in (0.18).
  - At 23:00 the 1h extension called the move exhausted (0.73), 41 pips above the low.
  - The 12:00 reversal model, the one that passed the frozen test, projected a rally to 12960 against an actual
    13012.7.

One day, which was also the development case, says nothing about reliability in either direction.

## 3. What the methodology is now

The methodology answers the owner's four objectives as follows.

1. **Project the termination price before it is reached:**
   - The day-scale model gives, every hour, the projected low and high of the FX day with a q10–q90 band.
   - The swing-scale extension model gives the same for the active 1h/4h move.
   - The projection is a calibrated distribution. On 2026 data it is more accurate than every formula level tested
     in this research.
2. **Recognise approaching exhaustion:** P(the day's extreme is already in), with AUC 0.79 and good calibration,
   and P(less than 0.5 ATR left) at the swing scale (AUC 0.63).
3. **Stop opening trades in the exhausted direction:** this is not proposed or built. The probabilities above
   would be its inputs, and any use is for the owner to decide after prospective observation.
4. **Recognise a developing reversal and its opportunity:** the reversal-extent model projects how far the new move
   will run once a turn is confirmed. This is the component that passed its frozen test at both swing scales.

The honest limits:

- The precision achievable is about **10 pips median at the day scale** (about 0.13 ADR) once the move is under
  way, and **17 pips the evening before**.
- No tested analytical family narrows this further on 2026 data.
- The model's value over a simple clock-and-range table is small. Its value over single formula levels is large.

## 4. Prospective observation (ACTIVE since 6 December 2026, owner's instruction)

The owner asked for every methodology to be kept for observation, including those that failed their historical
criteria (the 4h extension model, the day model and the level families). The recorder runs hourly from the
autobot user's crontab (`4 * * * *`) and skips itself while the market is closed. Its first prospective record is
expected at the 23:00 UTC close on Sunday 6 December. It reads the candle store read-only, writes only to
`~/research/termination_observation/`, and touches nothing in the bot.

At each hourly close it records the following, before any outcome is known:

- **Day scale:** the FX day's low and high, both sides.
- **Swing scale:** the active 1h move at every 1h close, and the active 4h move at every 4h close:
  - *extension* when the bar made a new extreme;
  - *reversal* when it confirmed a turn;
  - otherwise *state*, carrying the latest model projection of that move with its own timestamp.
- **Active move:** direction, origin (price and time), extreme so far, close, ATR/ADR.
- **Every methodology's projection:** projected termination price, range and remaining projected travel from the
  current price. The methodologies are:
  - the day model;
  - the 1h/4h extension and reversal models;
  - Fibonacci extension, Fibonacci retracement and measured move (equal leg);
  - classic pivots and TD Range Projection;
  - prior day/week extremes, ADR target and round numbers.
- **Exhaustion assessment:** model probability; TD setup / Sequential / Combo on the move's own and higher
  timeframes (day scale: 1h, 4h and the FX day); RSI divergence; TD REI; the wave-position proxy.

Records are append-only and timestamped (`recorded_at`). Each carries a digest, and completed days' files become
read-only.

**score.py** writes outcomes separately (`resolutions.jsonl`, keyed by record id):

- the actual termination price and time, using the same 1.5 × ATR rule, or the FX day's final extreme;
- the reversal confirmation time and the recognition lag;
- further travel and the actual exhaustion outcome;
- per methodology: error, range hit, warning time, and **advance** or **after the event**. Only advance projections
  enter the accuracy tables.

The **daily review** is `~/research/termination_observation/review/YYYY-MM-DD.md` (also `latest.md`), refreshed
every hour. It contains:

- each termination of the day with every methodology's projections in time order;
- cumulative accuracy by methodology;
- exhaustion readings against outcomes, singly and combined;
- model error by how many other methodologies agreed.

The 4 Dec replays are kept separately as illustrations (`illustrations/`, `review_illustrations/`). They are
labelled "after the event" and never mixed with the prospective record.

## 5. Decisions for the owner

1. After a few weeks of records: which methodologies, alone or combined, carry useful advance information about
   exhaustion and reversal. The daily review accumulates the evidence.
2. Whether to add the external analyst's forecast levels as a further logged methodology, if they become available
   as data.
