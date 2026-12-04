# FA-02 and FA-03: expected values resolved from the recorded data

The owner's instruction (4 December 2026): resolve these values before writing the implementation, and report any discrepancies.

## Method

The approved rules (DESIGN rev 2 sections 2 and 5; D-1 D, D-2 B, CL-1) were applied **by hand**, using only the production code at 6e50e66. Nothing was changed for this step. The inputs:
- the 4-hour direction and `condition()`;
- the same recipe on hourly candles, by substitution;
- `level_map()` and `zones()` with the "so far" levels left out;
- the 5-minute touch rule `interacts()`;
- the hourly zone-break rule (D-20);
- the analyser's live journal.

**Data:** the recorded store, Thu 3 December 00:00 to Fri 4 December 11:00 UTC.

**Scripts** (read only, outside the repository): `~/research/arch_impl_20261204/resolve.py` and `simulate.py`. Outputs: `resolve.out`, `simulate.out`.

The implementation was then built, and its tracker reproduces the hand result exactly. Before the fix, the smoke run in `smoke_tracker.out` showed the touch defect; after it, the run matches. `tests/functional/test_architecture_coherence_real_data.py` asserts the values.

## What the approved rules give

| Time (UTC) | Event | Source |
|---|---|---|
| 3 Dec 04:00 | 4h CONTINUATION, new low, a new impulse (from the 4h swing high 13035.6). **Held destination projected: 12964.5 (daily S3, Minor)**. Next 12948.8–12950 (Moderate); termination candidate 12948.8–12950 | D-1 chain |
| 3 Dec 04:15 candle | low 12966.8, within 3 pips of 12964.5: **reached** (recorded at 04:20) | touch rule |
| 3 Dec 05:00–17:55 | DESTINATION_REACHED, apart from 05:55–07:45 and 10:20–10:50, when the analyser had ended the trend (CORRECTING). No hourly close 3 pips below 12964.5 coincided with the 1h CONTINUATION recipe | CL-1 |
| 3 Dec 18:00–4 Dec 05:55 | CORRECTING (4h CORRECTION_ACTIVE) | precedence 2 |
| 3 Dec 22:00, 23:00 | **FA-02:** CORRECTING. The 1h exhaustion recipe is **false**; the hourly tiring test is true | |
| 4 Dec 00:00 | pivot rollover: the room reference (next zone beyond 12964.5) becomes 12938.7–12950 (daily S1 + weekly S2 + 12950) | chain |
| 4 Dec 01:05 run, 01:08 sell | **FA-03:** phase CORRECTING; room reference 12950; room 12955.8 − 12950 = **5.8 < 15**: refused per trade | CL-2 |
| 4 Dec 06:00 | a confirmed break (hourly closes below 12961.5) and the 1h CONTINUATION recipe: **continuation confirmed**. 12964.5 replaced by the next zone in the chain at that run, **12912.6 (daily S2, Minor)**. Phase HEALTHY | CL-1 |

## Discrepancies with the plan's stated expected values

1. **FA-02 evidence, the destination.**
   - The plan said "destination 12960.3 reached 22:55". 12960.3 was the planner's **Major-only primary** destination, not the D-1 chain.
   - Under the approved D-1 rule (nearest zone of any class, "so far" excluded) the held destination was **12964.5 (daily S3, Minor)**, projected 3 Dec 04:00 and reached by the 04:15 candle.
   - The phase at 22:00 and 23:00 is unchanged: CORRECTING.
2. **FA-02 evidence, 1h exhaustion.**
   - The plan said the evidence lists "1h EXHAUSTION". The planner's own recipe run on hourly candles gives **no** 1h exhaustion at 22:00 or 23:00; it fires at 3 Dec 00:00–02:00.
   - My earlier research script (`hourly_phase.py`, design branch) was an approximation with its own swing and look-back choices. It said 22:00–04:00. The approved definition is the planner's recipe, so the test follows that.
   - The phase is not affected.
3. **FA-03: none.** Phase CORRECTING; room 5.8 to 12950; refused per trade, as stated. The reason is now known exactly: 12950 is the next destination after the reached 12964.5, not after 12960.3.
4. **FA-07 wording.**
   - The plan called 12912.6–12922.5 "turning area and termination candidate". By the approved D-1 rule, the chain's termination candidate at 10:00 is still **12869.9–12873.6**: the 12912.6–12922.5 zone includes the running London low 12922.5 and lies above the impulse's low, so it is not in the chain.
   - 12912.6–12922.5 is the **turning area**: the counter-trend plan's zone, reachable within the termination candidate's horizon. STP publishes a BUY opportunity there, WAITING, with primary destination 12989.9–13000, as stated.
   - The test asserts both.
5. **3 December consequence** (not an acceptance test, reported for the owner). On 3 December, with-trend entries would have been suspended by DESTINATION_REACHED from 05:00 to 17:55, apart from the CORRECTING spells. That is the CL-1 behaviour: the Minor daily S3 was reached within 15 minutes of projection, and the confirmed continuation came only on 4 December 06:00.

No approved rule was changed to resolve these. FA-01, FA-04 and FA-05 values were confirmed unchanged:
- 06:00: HEALTHY, destination 12912.6, next 12900, termination candidate 12869.9–12873.6;
- rooms 32.3, 24.2, 23.7 and 28.3;
- 09:29 room 12.8.
