# Architecture coherence: implementation plan and functional acceptance tests (rev 2)

**Approved by the owner, 4 December 2026. Implemented on `impl/architecture-coherence`; see IMPLEMENTATION_REPORT.md.**

**Status, 5 December 2026: implementation preserved, not activated.** The owner recorded the decisions in `IMPLEMENTATION_REPORT.md` section 7. All four switches stay off, further architectural implementation and testing are suspended, and production remains on 6e50e66. No deployment is authorised.

| | |
|---|---|
| Design | `DESIGN.md` rev 2 |
| Decisions | `DECISION_REGISTER.md`: D-1 to D-7 approved, with CL-1 and CL-2 |
| Scope | changes C-1 to C-7 only |
| Baseline | production 6e50e66 |
| Not authorised | production deployment, restarts, `.env` changes |

## Ground rules

1. **Isolated work.**
   - Branch `impl/architecture-coherence` from 6e50e66, in its own worktree (`~/worktrees/autobot-arch-coherence-impl`, with `.venv` linked).
   - No writes to `/opt/autobot`, which other sessions share and the price service runs from.
2. **Every behaviour change sits behind its own switch, off if left out:**
   - `STP_TREND_PHASE`: phase, held destination, chain, forecaster targets (C-1, C-2, C-4);
   - `STP_TURNING_AREAS` (C-3);
   - `STP_PHASE_ADMISSION` (C-5);
   - `TREND_DAY_FOLLOWS_PHASE` (C-6).

   C-7 is reporting only, so it has no switch. With every switch off, behaviour equals 6e50e66.
3. **No new numerical setting.** Every comparison uses an existing setting:
   - the touch rule;
   - zone classes;
   - `planner.min_entry_class`;
   - `planner.macd_weakening_candles`;
   - `planner.no_new_extreme_hourly_candles`;
   - the indicator periods;
   - the hourly swing rules;
   - each strategy's own stop.
4. **Failing-first tests** are written before each change and shown to fail on 6e50e66.
5. **Engine replays** (verification only, no profitability figures) run in the capped cgroup, and only while the market is closed (Friday 22:00 to Sunday 21:00 UTC). This follows the 1 Dec production stall.
6. **Finish:**
   1. full suite;
   2. independent review;
   3. a report of files changed and test results;
   4. then a separate deployment decision by the owner.

## Work packages (in order)

| WP | Change | Files | What is done | Depends on |
|---|---|---|---|---|
| WP-0 | setup | branch, worktree | baseline suite run; fixtures for 3–4 Dec copied read-only from the production stores into `tests/fixtures/` | |
| WP-1 | C-1 (part) | `planner/assess.py` | `condition()` generalised to take a timeframe frame (candles, MACD, RSI, Bollinger, swings). The 4h call is byte-identical; a 1h call is added using the existing hourly swings | WP-0 |
| WP-2 | C-2 | new `planner/destination.py`; `planner/assess.py`; `planner/keeper.py` | Destination chain from the existing zones: intermediate (any class, "so far" levels excluded), next, termination candidate (D-1 D). Held per impulse in the keeper state (D-2 B), with status pending / reached / replaced / invalidated. Reached by the existing touch rule (`planner/zones.py interacts`), caught up on 5m closes in the tracker's existing catch-up | WP-1 |
| WP-3 | C-1 (phase) | new `planner/phase.py`; `planner/keeper.py` | Global phase by the precedence table (DESIGN section 5); the continuation assessment after a destination is reached (CL-1); reads the analyser's `current.json` read-only for "trend ended" (missing file: that input is not used, recorded). Takes no per-trade input (CL-2). Published once per run as the market assessment, with its time and evidence | WP-1, WP-2 |
| WP-4 | C-3 | `planner/assess.py choose_zone` | For a plan against the 4h direction, the reachability horizon becomes the destination chain (down to and including the termination candidate) instead of the last 4h swing. Min class unchanged (D-4). Turning areas published | WP-2 |
| WP-5 | C-4 | `planner/technical.py` | The forecaster's targets come from the planner's destination chain. "So far" levels are never a target. Still observe-only | WP-2 |
| WP-6 | C-5 | `stp/alignment.py` | After the existing exemptions and freshness test: (1) the global phase suspends with-trend ideas in APPROACHING_EXHAUSTION, DESTINATION_REACHED, EXHAUSTED and REVERSED (old direction); (2) the per-trade room check (room to the destination, or next if reached, against the strategy's own stop from `strategies.common.stop_loss_pips`). Reasons recorded. Existing C2 rule unchanged; fail-open unchanged | WP-3 |
| WP-7 | C-6 | `strategies/entry_filters.py`, `trading/engine.py` | Trend-day 2b exemption only while the global phase is HEALTHY in its direction. "Exemption lapsed" and "exemption returned" decisions recorded. Start rule unchanged | WP-3 |
| WP-8 | C-7 | `trading/engine.py`, `records`, `dashboard` | Every idea's decision record carries the assessment time, phase, destination, its status and the room. Dashboard: phase, destination chain, turning areas, destination record | WP-3, WP-6 |
| WP-9 | docs | `docs/SETTINGS.md`, `docs/DESIGN.md`, STP docs, this folder | switches, phase definitions, the decision register | all |
| WP-10 | verification | | full suite; the FA tests below; switches-off replay identity; the replay of 4 Dec decision records (market closed) | all |

## Functional acceptance tests

Each test has an independently stated expected result. "Recorded data" means the 3–4 Dec production candles, planner journal and level snapshots, used as fixtures.

### A. 4 December 2026, recorded data (decision records, no profitability)

The expected values come from the recorded planner and forecaster output.
- The values for FA-02 and FA-03 depend on which zone the D-1 chain holds for the 3 Dec impulse; the recorded planner gives 12960.3 and the next zone 12938.7–12950.
- In WP-0, before any code is written, these values are fixed by hand from the fixture zones and written into the tests.
- If they differ from the figures below, the owner is told before implementation continues.

| ID | Expected result |
|---|---|
| FA-01 | At 06:00: direction BEARISH; phase HEALTHY; destination 12912.6 (daily S2, Minor), pending; next destination 12900; termination candidate 12869.9–12873.6 (Moderate) |
| FA-02 | At 3 Dec 22:00 and 23:00: phase CORRECTING (precedence over DESTINATION_REACHED). The evidence lists the held destination **12964.5 (daily S3, Minor) reached at 04:20** and no 1h exhaustion. *Resolved from the recorded data before implementation; the plan's earlier "12960.3 reached 22:55" and "1h EXHAUSTION" were wrong (FA_RESOLUTION.md)* |
| FA-03 | 01:08 slow grind SELL 12955.8 refused **per trade**: "room to STP destination 12950 is 5.8 pips, less than its own 15-pip stop". Phase in the same record is CORRECTING, unchanged by the refusal |
| FA-04 | 07:10, 07:40, 07:45 and 08:50 SELLs admitted, with room recorded as 32.3, 24.2, 23.7 and 28.3 |
| FA-05 | **09:29 slow grind SELL 12925.4 refused per trade:** "room to STP destination 12912.6 is 12.8 pips, less than its own 15-pip stop". Phase in the same record: HEALTHY |
| FA-06 | **CL-2:** at the 09:29 assessment, an EMA pullback SELL idea at 12925.4 (own stop 12) is admitted. Both records cite the same assessment time and the same phase |
| FA-07 | 10:00: turning area 12912.6–12922.5 (Moderate); a counter-trend BUY opportunity WAITING, with destination 12989.9–13000. The chain's termination candidate is still 12869.9–12873.6 (*wording resolved, FA_RESOLUTION.md*) |
| FA-08 | The 10:30 Bollinger bounce BUY (rejection candle 10:20) and the bounce 5m BUY (10:05) are authorised by Stage B. The 09:15 Bollinger bounce BUY is still refused (zone not reached) |
| FA-09 | Trend day, with `TREND_DAY_FOLLOWS_PHASE` on: the 2b exemption applies while HEALTHY; at 11:35 (CORRECTING) an "exemption lapsed" record is written |
| FA-10 | The forecaster's 08:00 and 09:00 targets are the held destination 12912.6, not "today low (so far)" (12931.8, 12925.1) |
| FA-11 | The 14:17 STP-authorised Bollinger bounce 5m SELL is unchanged |

### B. CL-1: destination reached, not exhaustion (synthetic candles)

| ID | Expected result |
|---|---|
| FA-12 | A held destination touched (touch rule) with no break and no exhaustion recipe gives phase DESTINATION_REACHED, **not** EXHAUSTED. With-trend ideas are suspended with the reason "pending the continuation assessment" |
| FA-13 | From DESTINATION_REACHED: a confirmed close beyond the zone (existing D-20 rule) **and** the 1h CONTINUATION recipe give HEALTHY. The destination becomes the former next destination (status of the old one: replaced) |
| FA-14 | From DESTINATION_REACHED: a zone break **without** 1h CONTINUATION stays DESTINATION_REACHED |
| FA-15 | From DESTINATION_REACHED: the 1h EXHAUSTION or CORRECTION_LIKELY recipe gives EXHAUSTED |
| FA-16 | From DESTINATION_REACHED: CORRECTION_ACTIVE, or the analyser ending the trend, gives CORRECTING |

### C. CL-2: one global assessment

| ID | Expected result |
|---|---|
| FA-17 | The phase function takes no idea, strategy or stop input (checked by test), and its output is identical whatever ideas are present |
| FA-18 | At one assessment, two with-trend ideas with different stops and the same entry get different admission results and the same phase |
| FA-19 | Every decision record written between two planner runs cites the same assessment time |

### D. Phase rules and general behaviour

| ID | Expected result |
|---|---|
| FA-20 | Precedence: one synthetic case per row of the DESIGN section 5 table gives that phase, including APPROACHING_EXHAUSTION (hourly tiring while new extremes print) and REVERSED (D-20 structure break) |
| FA-21 | APPROACHING_EXHAUSTION returns to HEALTHY when tiring is no longer true and 4h CONTINUATION holds with the destination pending |
| FA-22 | Mirror: BULLISH cases of FA-03, FA-05, FA-07, FA-12 and FA-13 behave symmetrically |
| FA-23 | Held destination: new "so far" lows never move it (4 Dec 08:00 and 09:00); it is invalidated when the impulse ends |
| FA-24 | STP stale or missing: nothing refused by C-5, recorded "not checked" (fail-open). INDETERMINATE with no destination: nothing refused by the room check |
| FA-25 | No look-ahead: unfinished hourly or 4h candles are never used; the destination is fixed at its projection time |
| FA-26 | Switches: with all four off, the engine replay 23 Nov–4 Dec gives decision and trade records byte-identical to 6e50e66; each switch alone changes only its own part |
| FA-27 | The full suite passes. The failing-first tests (FA-03, FA-05, FA-06, FA-07, FA-08, FA-10, FA-12, FA-13) fail on 6e50e66 and pass on the branch |

## Deliverables at the end of implementation

- The branch, pushed, with all switches off.
- An implementation report:
  - files changed;
  - the traceability of each FA test to code and test names;
  - the suite results;
  - the switches-off identity evidence;
  - the 4 Dec decision-record replay.
- A deployment and rollback note for a later owner decision. Rollback: switches off, or the tag.
- The independent review findings and their resolution.
