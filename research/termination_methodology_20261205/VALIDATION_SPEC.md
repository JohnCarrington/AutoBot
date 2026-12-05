# Historical validation: frozen specification

Owner's approval, 5 December 2026: Q1–Q4 and the validation design in `RECOMMENDED_METHOD.md` (95fb52f) are approved.
This file, `validate.py` and `analyse_validation.py` are committed **before** the full run. Nothing in them changes in
response to results.

- If a defect is found after the run, it will be reported as a defect with both results shown, never silently fixed.
- This measures analytical accuracy only, not trading profitability.

## 1. What was decided before the run, and on what evidence

The recommended method left some details to the implementation. These were fixed using only the 4 Dec development case
(excluded from the results) and code-level crash checks. No accuracy figures were looked at.

| # | Detail | Frozen choice | Basis |
|---|---|---|---|
| 1 | Smallest degree | A move must span at least 100 five-minute candles from origin to decision | Step 3: momentum is read on the chart where the wave spans 100–150 bars, and 5m is the finest chart |
| 2 | Charts | 5m, 15m, 30m, 1h, 4h, daily. The chart where the move spans 100–150 bars, otherwise the closest to that band (log distance to 122.5) | Step 3 |
| 3 | Valid origin | The rise into the origin (from the lowest low since the previous higher high) must be larger than the five's waves 2 and 4 | Q1 and step 2 (top-down): a five is bounded by moves of a higher degree than its sub-waves. On 4 Dec, without this rule, a "five" started at a minor high inside wave 3 |
| 4 | Same structure from several origins | Keep the oldest origin | Q1: the five is as large as its nesting allows |
| 5 | Competing counts | Every valid origin whose top two counter-moves include this fourth wave, plus a flat variant of each where one exists | Step 4: counts that share price points |
| 6 | Flat fourth wave | After the counter-move's high Hc: a fall with B ≥ 61.8% of A (not below wave 3's end), then a C high H′ below Hc, not exceeded before the break. Wave 5 starts at H′; the largest C is taken | NEoWave proportions: a flat's B is about 90–110% of A, a zigzag's B rarely more than 61.8% |
| 7 | Correction form for alternation | Flat (sideways) if the correction's largest pullback is ≥ 61.8% of the rise before it; otherwise sharp | NEoWave (as in 6) |
| 8 | Score (step 4), one point each | (a) the oscillator's own extreme in wave 3 beyond wave 1's; (b) the oscillator reaches zero or beyond during wave 4; (c) wave 2's form differs from wave 4's | Step 4; the oscillator guideline ("back to or through zero") |
| 9 | Tie-breaks | 1. Oldest origin. 2. The flat variant before the simple one | 1: Q1. 2: Q1's running-extreme definition: the fourth wave is open until wave 3's extreme breaks, so a sideways fourth ends where the final decline begins. Without it, 4 Dec's intermediate count would have preferred the simple variant, which contradicts `RECOMMENDED_METHOD.md` |
| 10 | Wave 1 extended (not covered by Q2) | Wave 5 = 1.0 or 0.618 × wave 3; the primary is 1.0 × wave 3 | Equality guideline: the two non-extended waves tend to equality |
| 11 | "Wave 5 at a new momentum extreme" (Q2 branch) | The oscillator's extreme in wave 5 so far is beyond wave 3's extreme on the count's chart | Q2 |
| 12 | Primary ratio of a branch | 1.0 × the equality wave (non-extended: wave 1; extended wave 5: the net travel of waves 1–3). If that lies beyond the hard limit, the hard limit is used | Equality guideline; hard rule first |
| 13 | Far edge without a hard limit | The farthest own-degree projection of the chosen branch | Q3 gave "the strongest cluster", but no published cluster width exists (stated in Q3) |
| 14 | Cross-degree projections | Preferred counts of earlier events that are still in their fifth wave (not confirmed, not past their far edge), whose origin is older and whose wave 5 started before the current origin | Step 2: all degrees are projected together |
| 15 | Decision time | The end of the five-minute candle that first breaks wave 3's extreme after wave 4 | Q4 |

## 2. Rules applied (summary of `validate.py`)

1. **Data:** five-minute sell (chart) prices, 2024-01 to 2026-12-04, through the Research 5 loader plus the 4 Dec file.
   Up moves use the mirror image.
2. **Counter-moves:** for each candidate origin (a high not exceeded since), measured from the running low. Each closes
   when the low breaks. Waves 2 and 4 are the two largest closed counter-moves (Q1).
3. **Hard rules:** wave 4 must not reach wave 1's end; otherwise there is no impulse count.
   - If wave 3 is shorter than wave 1, wave 5 is limited to less than wave 3 (the hard limit).
4. **Branches (Q2):**
   - wave 3 extended (≥ 1.618 × wave 1): 1.0 and 0.618 × wave 1;
   - wave 1 extended: 1.0 and 0.618 × wave 3;
   - neither, with wave 5 at a new momentum extreme: 1.0 and 1.618 × the net travel of waves 1–3;
   - otherwise: 0.618 × wave 1, 0.382 × net, 1.0 × wave 1 and 0.618 × net, filtered by the hard limit, with the limit
     added.
5. **Zone (Q3):**
   - near edge: the nearest projection beyond the current extreme, own degree and higher degrees;
   - far edge: the hard limit, otherwise the farthest own-degree projection;
   - reference price: the primary of the highest-degree active count that is still ahead, otherwise the count's own
     primary, otherwise the nearest projection;
   - the zone is the hull of near edge, far edge and reference price.
6. **Outcome (after the fact):** the extreme of wave 5 until the wave-4 extreme is broken (the method's
   confirmation). It is unresolved if the data ends first.

## 3. Measures (`analyse_validation.py`)

| Measure | Definition |
|---|---|
| Error | Reference price − actual end, in pips, positive when the move went further. Median and mean of the absolute error, and the share within 5, 10, 15 and 20 pips |
| Zone | Share of actual ends inside the zone; median zone width; invalidation = the actual end beyond the zone's far edge |
| Advance warning | Minutes from the decision to the actual end, and pips still to travel |
| Preferred against alternate | Which count's reference was closer to the actual end; zone hits for each |
| Exhaustion | Accuracy split by wave-5 momentum divergence at the decision, and by "terminal at two degrees" |
| Baseline 1 | The move ends at the current extreme |
| Baseline 2 | Current extreme plus the median remaining extension (in ADR) of events at the same degree in the other years (leave-one-year-out). These are the baselines established in `METHOD.md` |
| Groups | By year, direction, degree (chart), branch |

**Reporting:**

- **Independent validation:** 2024–2025.
- **2026:** reported separately, to 3 Dec.
- **Excluded:** every event whose decision or actual end falls on 4 Dec 2026 (the development case), events unresolved
  when the data ends, and January 2024 events before ADR20 exists.

## 4. Data already seen

Earlier research has already examined parts of these data, so the 2024–2025 period is not untouched:

- Research 5 and Research 6 (2024 to Dec 2026);
- the structural projection check;
- the v1 and v2 history runs of this investigation.

None of that work tuned the rules frozen here. The rules come from established practice and the 4 Dec case. Prices from
2024 to February 2026 are from a vendor feed, close to the broker's but not identical.

## 5. Development check (4 Dec, excluded from the results)

`TV_FROM=2026-08-01` run, decision at the 05:30 candle (the break of 12951.5):

- **Preferred count:** E, the five from 13092.4 on the 30m chart.
- **Zone:** 12906.4–12938.0.
- **Reference price:** 12923.3, from the intermediate degree.
- **Actual end:** 12917.3, inside the zone.
- **Alternate count:** B, zone 12869.7–12920.5.

This reproduces `RECOMMENDED_METHOD.md`, except for the near edge. That document's near edge of 12936.7 should have
been 12938.0, which is nearer.
