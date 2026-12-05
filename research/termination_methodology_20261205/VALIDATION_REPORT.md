# Historical validation of the recommended trend termination method: results

Owner's brief, 5 December 2026.

- **Method:** `RECOMMENDED_METHOD.md` (95fb52f), frozen as `VALIDATION_SPEC.md` with `validate.py` and
  `analyse_validation.py` (da64867, committed before the run).
- **Run:** one pass. Nothing was changed after seeing the results.
- **Files:** full output in `validation_analysis.txt`; per-event rows in `validation_events.csv`.
- **Scope:** analytical accuracy only, not trading profitability.

## Summary

**The frozen method does not project termination prices better than the established baselines.**

- Its reference price misses the actual end by a median of **27.6 pips** in 2024–2025 and **25.1 pips** in 2026.
- Simply assuming the move ends at the current extreme misses by a median of **12.3 and 12.4 pips**.
- Only 19% of actual ends fall inside the projected zone.
- The commonest failure is that **the move ends before reaching the zone** (47%). It also often goes **past the far
  edge** (34–37%).
- Two parts of the method work in the wrong direction:
  - The **preferred count is less accurate than the alternate**.
  - Events "terminal at two degrees" are **less accurate** than single-degree ones.
- One exhaustion measure helps:
  - **Wave-5 momentum divergence** roughly halves the error compared with no divergence (2024–25 median 25.6 against
    44.3 pips; 2026 22.8 against 32.5).
  - Even with divergence, the method stays worse than baseline 1.
- 4 Dec (the development case, excluded) was a hit, but it is not representative.

## 1. Events and projections (2024-01 to 2026-12-04)

| | Down | Up |
|---|---|---|
| Decision events found (wave 3's extreme broken after a top-two fourth wave) | 1,315 | 1,405 |
| No impulse count (wave 4 entered wave 1's territory) | 867 | 888 |
| Impulse count but no projection still ahead | 65 | 34 |
| Events with a valid projection | 395 | 491 |

**Excluded from the statistics:**

- 13 unresolved when the data ends;
- 12 in January 2024 (before ADR20 exists);
- 2 on 4 Dec 2026 (the development case).

That leaves **613** events in 2024–2025 and **226** in 2026.

About two thirds of the found events fail the hard rule "wave 4 does not enter wave 1's territory". Rank nesting
alone produces many overlapping structures that Elliott would call corrective or diagonal.

## 2. Accuracy of the reference price

| | 2024–2025 (independent) | 2026 (to 3 Dec) |
|---|---|---|
| Events | 613 | 226 |
| Median / mean absolute error (pips) | **27.6 / 71.7** | **25.1 / 47.4** |
| Signed median (+ = went further than the reference) | −10.0 | −7.2 |
| Within 5 / 10 / 15 / 20 pips | 13.9% / 23.2% / 31.6% / 40.3% | 11.5% / 22.6% / 32.3% / 42.9% |
| Actual end inside the zone | 18.8% | 17.7% |
| Ended before reaching the zone | 47.5% | 45.6% |
| Beyond the far edge (projection invalidated) | 33.8% | 36.7% |
| Median zone width | 15.5 pips | 14.3 pips |
| Advance warning, median | 70 min, 12.3 pips | 80 min, 12.4 pips |
| Advance warning, mean | 5,885 min, 63.4 pips | 3,102 min, 43.0 pips |

The negative signed median means the reference is usually **beyond** where the move actually stops.

## 3. Comparison with the baselines

| | 2024–2025 | 2026 |
|---|---|---|
| Method, median error | 27.6 | 25.1 |
| Baseline 1 (ends at the current extreme), median | **12.3** | **12.4** |
| Baseline 1, within 5 / 10 / 15 / 20 pips | 35.9 / 46.5 / 54.5 / 59.9% | 37.2 / 47.3 / 54.4 / 61.5% |
| Baseline 2 (median remaining extension, other years, same degree), median | **12.0** | **9.3** |
| Baseline 2, within 5 / 10 / 15 / 20 pips | 16.6 / 40.1 / 60.7 / 66.6% | 18.1 / 54.9 / 61.9 / 65.0% |
| Method closer than baseline 1 | 48.3% of events | 49.6% |

Both baselines beat the method at every distance from 10 pips upward, in both periods.

## 4. By year, direction and degree (median error, pips; baseline 1 in brackets)

| Group | 2024–2025 | 2026 |
|---|---|---|
| 2024 | 27.0 (13.5), n 291 | |
| 2025 | 28.4 (11.1), n 322 | |
| 2026 | | 25.1 (12.4), n 226 |
| Down | 25.5 (14.1), n 254 | 27.9 (12.9), n 112 |
| Up | 29.5 (11.0), n 359 | 23.1 (11.6), n 114 |
| 5m degree | 19.6 (8.6), n 298 | 22.6 (8.5), n 125 |
| 15m degree | 29.9 (10.9), n 210 | 19.8 (13.4), n 61 |
| 30m degree | 30.8 (15.7), n 50 | 38.4 (23.1), n 20 |
| 1h degree | 65.7 (61.0), n 35 | 56.5 (61.1), n 15 |
| 4h degree | 78.5 (59.8), n 18 | 168.9 (57.0), n 5 |
| Daily degree | 201.6 (481.5), n 2 | — |

**Notes:**

- The method is close to baseline 1 only at the 1h degree, and better at the daily degree, but there are too few cases
  to rely on.
- **Degree** is the chart picked by the 100–150-bar rule. Most events are small, 5m and 15m degree.
- **By branch (2024–25):** "wave 3 extended" is the most frequent branch and has the smallest error, 22.0 pips, but a
  43.7% invalidation rate. "Wave 5 extending" is the worst (54.7 pips; zone hit 4.5%).

## 5. Preferred against alternate count

| | 2024–2025 (434 events) | 2026 (153) |
|---|---|---|
| Preferred reference closer to the actual end | 31.8% | 36.6% |
| Alternate closer | **46.5%** | **52.3%** |
| Ties | 21.7% | 11.1% |
| Median error: preferred / alternate | 30.9 / **27.1** | 25.9 / **21.2** |
| Inside zone: preferred / alternate (by its own confirmation) | 19.8% / 18.2% | 19.6% / 18.3% |

The step-4 scoring (oscillator in wave 3, wave-4 pullback to zero, alternation), with the tie-breaks, picks the less
accurate count more often than the more accurate one.

## 6. Do the exhaustion measurements improve accuracy?

| Exhaustion state at the decision | 2024–25 median error (n) | Within 10 pips | 2026 median error (n) |
|---|---|---|---|
| Wave-5 divergence | **25.6** (492) | 26.2% | **22.8** (186) |
| No divergence | 44.3 (121) | 10.7% | 32.5 (40) |
| Terminal at one degree | **23.7** (495) | 25.9% | **23.0** (208) |
| Terminal at two degrees | 56.5 (118) | 11.9% | 46.1 (18) |
| Divergence, one degree | **21.0** (399) | 29.6% | **20.4** (169) |

- **Momentum divergence:** helps consistently in both periods.
- **"Terminal at two degrees":** makes accuracy worse. Adding higher-degree projections moves the reference to the
  higher degree's target, which is usually far beyond where the lower-degree move ends. It does raise the zone-hit rate
  (34% against 15%), but only because those zones are about four times wider (median 61 against 14 pips).
- **Best subgroup** (divergence, one degree): median 21.0 pips in 2024–25 and 20.4 in 2026. That is still worse than
  baseline 1 for the same events (12.3 and 10.4).

## 7. Interpretation

1. **The projected termination is systematically too far.** The reference is usually beyond the actual end (signed
   median −10 pips). Most moves end soon after the decision: median 70–80 minutes and 12 pips.
   - The method's decision point, the first break of wave 3's extreme, comes late in the move.
   - At that point "it ends about here" is hard to beat, which is why baseline 1 does so well.
2. **The count choice does not add information.** Picking a count by the momentum and alternation guidelines does not
   choose the better count, and adding the higher degree makes the answer worse.
3. **Divergence carries some information about how much further the move goes.** It does not turn the ratio
   projections into accurate prices.
4. **4 Dec was not typical.** The development case landed inside its zone, 6 pips from the reference. Across 839
   comparable events the zone captured fewer than one in five ends.

**What the result does not show:**

- **It tests this operationalisation.** Rank nesting, the frozen tie-breaks, and decisions at the wave-3 break were
  needed to make the method mechanical. A human analyst's count could differ.
- **Some quantities were not measured:**
  - accuracy in ADR units (pips were requested);
  - accuracy at later decision points within wave 5;
  - the external analyst's forecasts as an independent test set (not available).

## 8. Data caveats

- **Data already seen:** parts of these data were already examined in earlier research:
  - Research 5 and 6;
  - the structural projection check;
  - the v1 and v2 history runs of this investigation.

  None of that work tuned the frozen rules. The 2024–2025 period is not untouched data, but it was not used for fitting.
- **Prices:** 2024 to February 2026 are vendor prices, close to the broker's but not identical.
- **Overlap:** events are not independent. The same market move can produce events at several degrees and both
  directions.

## 9. Next steps (for your decision; nothing done)

The method was not changed. Possible directions, each needing your approval:

1. **Accept the result:** at the method's decision point, the rule-based wave projection is not a better termination
   estimate than the current extreme.
2. **Treat divergence as a measure of maturity rather than a price projection.** That would need its own pre-registered
   test.
3. **Test a hand-count protocol:** blind analyst counts on a random sample of these events. This would check whether
   the mechanical operationalisation, rather than wave analysis itself, is the limitation.
4. **Test the external analyst's dated forecasts**, if they can be provided, against the same baselines.
