# Review of 62bbe5d, items R1–R5: findings, corrections and evidence

28 November 2026. This review is kept narrow:
- Two defects were reproduced (R1, R3). Each was corrected with the minimal change, failing-first.
- Two items were investigated with no change (R2, R4). Their options are set out for decision.
- One item adds integration evidence (R5).

Nothing was deployed. Production is untouched on `695cfed`, with STP authorisation off.

| Item | Outcome | Code change |
|---|---|---|
| R1 agreeing opportunity, incomplete break evidence | **Defect reproduced**, corrected | `structure/coherence.py`, agreeing branch: +1 state (S4(d)) |
| R2 missing-candle publication delay (V-1) | Investigated. The publication delay never reaches the check, and V-1 adds refusals only within seconds of a genuine gap | none (options below) |
| R3 S5 pairing with a broken agreeing opportunity | **Defect reproduced**, corrected | `structure/coherence.py`, S5 pairing: one exclusion |
| R4 Range rejection evidence (V-6) | Explained, with tests on the real Range watcher | none (an open design question, options below) |
| R5 integration and regression coverage | Real engine, real strategies, real days, the SCA on/off and the gate on/off; switch off is byte-identical to `695cfed` | none (evidence and an opt-in test) |

## R1: agreeing opportunity with incomplete break evidence

**Reproduced on 62bbe5d.**
- **Setup.** BUY 13093–13103 is ACTIVE, with zone break 13090. Its catch-up (Phase 2's real `_catch_up`) reports two things together: the 13:00 hourly close at 13089 (a D-20 break against a BUY) and a finished 5-minute candle not stored (PD-5). An unrecognised reason in place of the PD-5 line gives the same result.
- **Result on 62bbe5d.** A BUY at the zone is assessed **S1 aligned and opened** (the technical cases and the real `_place`). `broken_against` needed `complete_break`, so the unverifiable break fell through to S1. When the entry was PAST the zone, the result was S2.

**Correction (D-14).** For a WAITING or ACTIVE agreeing opportunity, when the catch-up reports zone-break evidence but not on complete data (a PD-5 line or an unrecognised line came with it), and the entry is AT or PAST the zone, the finding is S4(d): *unverifiable*, with Phase 2's reasons in the journal.
- Missing data with no zone-break evidence changes nothing; the zone stays S1. This is not a blanket restriction (`test_R1_missing_data_alone_is_no_restriction…`).
- A zone ahead of the entry is never a conflict.

**Failing-first evidence.** `failing_first_R1_R3_62bbe5d.txt`. On 62bbe5d, 4 technical and 2 functional R1 tests fail. On the corrected tree all pass.

## R3: contested-zone exemption using a broken agreeing opportunity

**Reproduced on 62bbe5d.**
- **Setup.** SELL O 13088–13100 and BUY A 13093–13103 overlap directly. The bounce's rejection candle reached both. The 13:00 hourly close at 13089 is a complete pending D-20 break of A against the BUY.
- **Entry 13091, NEAR_AHEAD of A.** A gives no S4(c), because S4(c) needs AT or PAST. A still paired O as S5, so the trade was **permitted and opened** (gate off).
- **Entry AT or PAST A.** The independent S4(c) refused the trade, but O's own finding was still wrongly S5.
- **Gate on.** The Phase 2 gate's own catch-up already refuses the gated strategies (the R3 functional test passes on 62bbe5d).

**Correction.** An agreeing opportunity whose catch-up reports a zone break is never a pair member. A *complete* zone break means STP's D-20 has broken it; an incomplete one was already excluded. BROKEN status was already excluded. Nothing else changes:
- with several opportunities, S5 still resolves through a healthy, directly overlapping agreeing opportunity (`…only_an_unbroken_directly_overlapping_agreeing_one_resolves`);
- the opposing barrier otherwise stays S4.

**Failing-first evidence.** On 62bbe5d, 4 technical and 2 functional R3 tests fail (the functional one is the gate-off case; the healthy-pair case also fails there because 62bbe5d pairs with A1, the broken zone). All pass after the correction.

## R2: missing-candle publication delay (deviation V-1)

**How the paths actually behave** (code at 695cfed, unchanged):
1. **Live (intrabar) path.** `StrategyRunner.peek` returns nothing while `waiting_for_finished_candle` is true, that is until the candle before the forming one is stored and taken (strategies/replay.py:197–207; first-build-plus, 19 Nov). No live idea can reach `_place` while IG's just-finished candle is unpublished. Test: `test_R2_the_live_check_never_runs_before_the_just_finished_candle_is_stored`.
2. **Finished-candle path.** `Trading.on_candle` runs after the candle is stored, so that candle is present.
3. **So the normal publication delay never produces the PD-5 line at the check.** PD-5 at the check needs a *genuine* gap: a finished candle IG never sends, a restart, or an outage.
4. **For a genuine gap, STP's next run records it.** That run comes about 3 s after the next stored candle (`OpportunityKeeper.run` → `_record_gaps`). It records the gap as an open `data_gap` on every tracked opportunity and advances `m5_checked_until`. From then on the PD-5 line is gone, and `unreconciled()` reports the gap. The approved design (D-14) already makes that S4(d).
5. **V-1's own effect** is therefore confined to roughly the seconds between the first candle stored after a genuine gap and STP's next run. Test: `test_R2_a_genuine_gap_only_the_seconds_before_stps_next_run_differ…`, covering PD-5, then unreconciled, then reconciled (S6), with a fresh confirmation that trades.

**The questions asked:**
- **Can a legitimate confirmation be permanently discarded?** Yes, within that window, like every refusal. The idea is consumed by the engine's one-try record (`fired` / one try per strategy, direction and candle); there is no queue or retry (approved, §3.4). The Phase 2 gate does the same for the gated strategies on the same PD-5 reason (approved Phase 2 behaviour). After STP's run, the same idea would be refused by the approved design anyway.
- **Is existing strategy state consumed or reset?** The check never touches the strategies. A setup that triggered has triggered, independently of admission (as with an entry-filter or safety refusal). Nothing is reset.
- **Does a later fresh confirmation stay eligible?** Yes (the test above; TS-17, TS-18).
- **Does the historical replay represent it?** Not in a measurable way.
  - It uses the recovered candles, so the only gaps left are the four Sunday-open candles of 22 Nov, at 21:05–21:55 UTC, outside every strategy's hours.
  - It found 0 unverifiable refusals.
  - The as-lived case (unrecovered 27 Nov 12:00) is FS-23. It goes through the lineage-uncertainty route, not the PD-5 window.

**Frequency, from the evidence available:**
- **Gaps.** Recorded 5-minute gaps 16–27 Nov (the store's `gaps.csv`):
  - while running: 20 Nov 11:20 (1 candle), and 22 Nov 21:05, 21:25 and 21:45–21:55 (4 candles, Sunday open);
  - at restarts: 16 Nov 22:55, 19 Nov 18:35, 27 Nov 12:00–12:15.
- **Ideas next to a gap.** Two ideas reached `_place` within seconds of a gap:
  - 20 Nov 11:30:04, level reversal, finished-candle path, refused by the safety limit;
  - 27 Nov 12:20:03, bounce 5m, refused by the then-active gate.

  Neither could have been affected by V-1.
- **Not available.** IG's actual publication delay per candle. The candle store records no arrival time, and no other record of it was examined. Phase 2 describes it as normally under a second. It is not measured here.

**Options (no change made, decision for the owner):**
- **A, keep V-1 (recommended).** It is consistent with D-14's wording and with the approval's instruction that unrecognised or incomplete evidence never resolves a barrier, and with the Phase 2 gate, which refuses on the same line. Its practical reach is seconds after a genuine gap. The R1 correction relies on the same treatment.
- **B, revert S5/S6 to the revision-2 text.** S6 from BROKEN and S5 would need only `unreconciled()` to be empty, and the PD-5 line would be ignored for them. This admits an idea in those seconds on a break STP recorded before the missing candle. The choice affects at most ideas within seconds of a genuine gap.

## R4: Range strategy rejection evidence (deviation V-6)

**The Range sequence** (rejection/watch.py, range version, unchanged):
1. A candle pierces the Bollinger band (the *pierce* candle).
2. The next candle is red, for a SELL (the strategy's *rejection* candle).
3. During the candle after that, price goes through the rejection candle's low: the trigger.

A break of the rejection candle's high first cancels it.

**Why the pierce candle.** S5 asks whether the strategy's own rejection happened *at* the contested place, that is whether the setup's test of the zone reached both overlapping zones.
- In both watcher versions, the pierce candle is the setup's excursion into the level: its extreme is what touched the zone.
- The 5-minute bounce and level reversal already carry the pierce candle as `rejection_candle`, and that is what the approved STP gate reads (D-29 A, OD-33). Using the same candle for Range keeps one definition across the reversal family.
- The red candle and the trigger are the strategy's *confirmation*. They decide whether an idea exists at all: an unconfirmed pierce never reaches `_place`.

**Tests** (the real watcher and Range candidates, through the real `_place`):
- **A legitimate contested-zone Range reversal:** S5, opened.
- **A pierce reaching both zones without the strategy's rejection** (no red candle; or cancelled above the rejection high): no candidate, so nothing reaches the check.
- **A valid Range reversal whose pierce did not reach the opposing zone:** S4(b), refused.
- **The two candles disagreeing.** A recorded case shows that the pierce and the red rejection candle can disagree on whether a zone was reached: the pierce reached it within NEAR, the red candle did not. Under the current convention the pierce decides.

**This needs a design decision.** Options (no change made):
- **A, the pierce candle (current, recommended):** one definition across the reversal family; matches the gate.
- **B, the strategy's named rejection candle** (the red candle): closer to the Range strategy's own words, but different from the bounce and level reversal. The gate is unaffected, because Range is not gated.
- **C, either candle reaching both zones:** broader. It would resolve more barriers.
- **D, both candles reaching both zones:** narrower.

No Range idea reached S5 in the historical window. One Range idea is refused (S4) in the R5 engine replay.

## R5: integration and regression coverage

**Method.**
- The real `Trading` engine in replay mode (paper; IG never contacted) runs the real analyser and the **real ten strategies** over 22 Nov 22:00 to 27 Nov 18:25, on the final recovered candles.
- STP's file is replayed as Phase 2 published it after each tracker run.
- The real gate, entry filters, SCA, safety rules and order sender all run. No idea is constructed.
- Six runs: 695cfed (gate off/on), and the Phase 3 tree with the SCA off/on × the gate off/on (`r5_engine_replay.py`, `r5_compare.py`).

**Results** (`R5_comparison.md`, `R5_runs.txt`):

| | Gate off | Gate on |
|---|---|---|
| 695cfed vs Phase 3 with the switch **off** | **identical** decisions, paper orders and trades (1403 / 315 / 109 lines) | **identical** (2325 / 352 / 82) |
| Orders, all with layers in order (gate → filters → SCA → order sender) | 164 / 164 | 483 / 483 |
| SCA line after a gate or filter refusal | none | none |
| Watch & Wait refusals (all S4; none reaches the order sender) | 10 | 10 |
| Ideas STP unavailable for (before 25 Nov 09:15): permitted as `structure unknown` | 61 | 32 |
| Gated admissions authorised by STP first | — | all |
| `sending` rows = opened; rule-11 keys distinct | 50 = 50; yes | 37 = 37; yes |
| Journal with the SCA's own lines removed, versus switch off | equal up to the first structure refusal (25 Nov 12:25 session sweep) | equal up to the same refusal |

**Conclusion.** With the switch off, admission is exactly today's. With it on, the check sits in its place in every admission path and bypasses nothing:
- not the STP gate (fail-closed, first);
- not the entry filters;
- not the safety rules (all after it);
- not duplicate protection (rule 11 and the Phase 2 keys, unchanged);
- not the order sender's broker safeguards (only ideas that pass every layer are sent).

**Regression.** The same comparison is an opt-in test (`tests/functional/test_structural_coherence_engine_replay_20261128.py`, `STP_FULL_REPLAY=1`), against the recorded 695cfed digests.

## Repeated historical replay (after the corrections)

`replay/phase3_replay.py` on the final recovered candles: **no idea changes state** (0 of 495, compared with 62bbe5d).

| Bot trades | Winners preserved | Losers prevented | Winners prevented |
|---|---|---|---|
| 70 | all 25 | the same 11 (−125.9 pips) | 0 |

The owner-closed refusals are unchanged (3). Neither corrected condition (a pending or unverifiable break of an agreeing opportunity, with the entry at or past it or a contested pairing) occurred at any production idea time.

## Test and regression results

Results on the corrected tree (`regression_after_review.txt`):

- **New review tests:** 11 technical (`tests/technical/test_structural_coherence_review_20261128.py`) and 13 functional
  (`tests/functional/test_structural_coherence_review_functional_20261128.py`). All pass. On 62bbe5d, 12 of them fail:
  the R1 and R3 cases (`failing_first_R1_R3_62bbe5d.txt`).
- **Full suite:** 3140 passed, 9 skipped. The skips are the opt-in replays: Phase 2's 3 and the 6 R5 cases.
- **Opt-in `STP_FULL_REPLAY=1`:** 39 passed. These are Phase 2's 33, unchanged, and the 6 R5 real-engine cases (gate
  off and on): switch-off identity with 695cfed, the layer order, and journal equality up to the first refusal.
- **Historical replay:** unchanged (above).

## Owner's decision (28 Nov 2026)

The review is accepted:
- the R1 and R3 corrections are accepted;
- **V-1: Option A**, keep the incomplete-evidence restriction;
- **V-6: Option A**, keep the pierce candle;
- the R2, R4 and R5 findings and evidence are accepted.

Recorded as D-18 to D-22 in [../DECISION_REGISTER.md](../DECISION_REGISTER.md). Neither decision needs a code change.
