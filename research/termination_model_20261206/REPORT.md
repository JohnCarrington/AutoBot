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

The observation model was fitted on data to 3 Dec only. The actual day low was 12917.3, and the 4h move low was the
same price.

| Time (UTC) | Day-scale projected low (q10 band) | P(low already in) | Swing scale |
|---|---|---|---|
| 3 Dec 23:00 | 12929.0 (to 12892.7) | 0.38 | — |
| 06:00 | 12915.9 (to 12873.6) | 0.28 | — |
| 08:00 | 12905.0 (to 12862.2) | 0.33 | 4h extension projects **12917.5** (band to 12890.6) |
| 10:00 | 12893.2 (to 12854.0) | 0.18 | 1h reversal (down) projects 12911.8 |

The 06:00 day projection and the 08:00 4h projection were within half a pip and 1.4 pips. The 23:00 projection was
12 pips out, where Range Projection was 7 pips out. A single day, which was also the development case, says nothing
about reliability.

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

## 4. Prospective observation (prepared, not started)

**observe.py** records, before the outcome is known, at each hourly close:

- for the current FX day and both sides: the projected termination price, the q10–q90 band and P(extreme in);
- for 1h/4h: the extension and reversal projections whenever a bar sets a fresh extreme or confirms a turn;
- the readings of every analytical family (TD counts, Range Projection, pivots, measured moves, divergence, REI),
  so that their contribution keeps being measured on new data.

How it runs:

- The models are fitted to 3 Dec 2026 (model_*.pkl).
- It reads the candle store read-only and writes only to `~/research/termination_observation/`.
- One run takes about 9 seconds and 190 MB.
- **score.py** grades completed days: error against B1 and against each logged level, band coverage, and
  probability calibration.

To start it (owner's decision; it touches nothing in the bot):

```
crontab -e   →   4 * * * 0-5 /home/autobot/worktrees/autobot-termination-model/research/termination_model_20261206/run_observe.sh
```

Records written so far are illustrations only (`illustrations*.jsonl`, 4 Dec). The prospective record
(`records.jsonl`) is empty.

## 5. Decisions for the owner

1. Start the hourly prospective record (above), or not.
2. Whether the day-scale model counts as credible. It narrowly missed two frozen criteria: the edge over the clock
   table, and band coverage 90% against an 88% limit. Alternatively, observe only the swing-scale reversal model,
   which met its criterion.
3. Whether any further family should be added to the logged readings, for example the external analyst's forecast
   levels if they become available as data. The record would then measure them prospectively by the same rules.
