# Movement recovery study: pre-registration (frozen before the full diagnosis run and before the holdout)

Written Friday 18 December 2026, about 21:10 UTC, by Claude. Committed before any full-window result was produced.
Only an 8–11 December smoke run (used to debug the harness) had been looked at. **The owner has not yet agreed
these criteria.** They are proposed here and frozen by this commit so that they cannot be fitted to the results.

## Windows
- **Diagnosis:** Monday 7 December 2026 00:00 UTC to Friday 18 December 2026 22:00 UTC. Bar-only for the whole
  window. A second pass, 14–18 December, uses real broker ticks for C's observations.
- **Holdout (chosen now, before any evaluation):** Monday 16 November 2026 00:00 UTC to Friday 27 November 2026
  22:00 UTC. Bar-only (no ticks recorded then). It is the latest pair of complete trading weeks before the
  diagnosis window that are not themselves the subject of this programme's diagnosis.
- **Controls:** 25 September 2026 (the foundation's specimen, reproduced exactly) and 18 December 2026 (inside the
  diagnosis window).

## Methods (identical price records; trade engine disconnected)
- **A:** the original NMS demonstrated direction (`nms_original.py`; assumptions A1–A5 stated in its docstring).
  The 9 December leg tracker (`price_legs_20261209.py`, commit 85ccf8e) is shown beside it as a side reference.
- **B:** the current Market Analyser:
  - 5M: the `analyser/states.py` state machine, replayed per week;
  - 1H: the Market Context hourly layer (`HourlyClassifier`);
  - 4H: the planner's 4-hour direction (`assess.direction` on `dominant_structure`).
- **C:** the foundation's `movement.py`, unmodified, fed by:
  - 4H: `dominant_structure`, with the planner's confirmed break as the invalidation event;
  - 1H: `HourlyView` and `HourlyClassifier`, with the developing reversal as the invalidation event, and the range
    and range-broken-from as boundaries;
  - 5M: the foundation's strict 3/3 shape.
- **C5b:** C at 5M plus the original NMS 3-close/2-pip break as the 5M invalidation event. This is an existing
  original rule, labelled separately.

## Reference movements (retrospective, never an input)
- 4H: the 4-hour swing rule (3/40/6).
- 1H: the hourly turning rule (3/20/6), the agreed hourly benchmark.
- 5M: the projection zigzag (1.5 × ATR14).
- Movements at 5M are also reported for legs of at least 20 pips. That uses the existing hourly minimum move, for
  reporting only.

## Measures, per method and reference timeframe
For every reference movement, and for each method, the study records:
- the movement's origin;
- when the method recognised the movement (a change into its direction after the origin);
- the delay, in market minutes and in pips;
- the share of the movement remaining at recognition;
- whether the movement was missed;
- whether the method's reading was carried in from before the origin;
- the time the reading spent with the movement, against it, and neutral.

For every change of reading, it records whether the change was:
- with the movement;
- early (held until the reference turned its way);
- false.

For C, every immediate observation (breach, wick-only probe, reclaim, invalidation, lower high / higher low) is
classified as one of:
- "already turned": the reference was already the other way when it was observed;
- "continued": the reference went on in the leg's direction.

## Acceptance (proposed; frozen)
1. **Architecture** (pass or fail, from `test_movement.py` and `test_adapters.py`):
   - the three readings are independent;
   - no reading flips on quotes (structural readings are identical in tick and bar mode);
   - references are time-correct;
   - nothing is seen ahead of time;
   - a run restarted from the same inputs gives the same result;
   - no market-wide direction is forced;
   - nothing is connected to admission or trading;
   - production is untouched.
2. **Recognition methodology.** C passes against a comparator (B at the same timeframe; and A, at the 5M and 1H
   reference scales) only if all of the following hold, **in the diagnosis window and again in the holdout**, on
   the same reference movements:
   - the median recognition delay is lower, in both minutes and pips;
   - **and** C misses no more movements;
   - **and** C makes no more false changes;
   - **and** C spends no larger share of time against the movement.

   This is Pareto dominance, so no new magnitude threshold is introduced. Anything short of it is reported as
   "not demonstrated", with the trade-off shown.
3. **Earlier observation.** An earlier breach or wick observation is **not** directional recognition. It is reported
   separately: its "already turned" share, and its lag against the same method's directional recognition. It
   cannot by itself pass criterion 2.
4. If no method passes, the report says so and explains why. No filter or threshold is added to rescue a result.
