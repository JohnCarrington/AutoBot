# Phase 3: traceability from every approved decision to implementation and test evidence

Approved on 28 November 2026: D-1 to D-17 of `05_DECISION_REGISTER.md` at `1964fc2`. The implementation and
review decisions D-18 to D-24 are in [DECISION_REGISTER.md](DECISION_REGISTER.md), all approved on 28 November 2026
(traced at the end). The test files are:

| Short name | File |
|---|---|
| T | `tests/technical/test_structural_coherence.py` |
| TP | `tests/technical/test_structural_coherence_paths.py` |
| TR | `tests/technical/test_structural_coherence_reporting.py` |
| FD | `tests/functional/test_structural_coherence_defects_20261128.py` (failing-first) |
| FS | `tests/functional/test_structural_coherence_days_20261128.py` |

The implementation is `structure/coherence.py` (SCA) and `trading/engine.py` (`Trading._place`, `Trading._structure`).

| Decision | What was approved | Implementation | Tests / evidence |
|---|---|---|---|
| D-1 | One common SCA in `Trading._place` for all ten strategies | `engine.py` `_place`: after `entry_filters.check`, before `day_directions` / `sender.place`; `_structure` | TP `test_every_strategy_on_every_path_is_refused_inside_an_unresolved_opposing_zone` (10 strategies × live and finished-candle paths × gate on/off), TP `test_no_order_admission_path_bypasses_the_check`, FD D1–D7 |
| D-2 | OD-18 A superseded for S4 only | S4 is the only refusing state; S1, S2, S3, S5, S6 and S7 permit | T TS-03…TS-10; TP `test_a_structural_permit_continues…`; FD P1–P4 |
| D-3 | A-1: roles from STP labels and lifecycle only | `assess` reads `current.json` `opportunities[]` (trade, status, entry_zone, `invalidation.zone_break_close`) and Phase 2 `lineages` / `data_gaps`; no price-path inference | T TS-20 (read only; no planner import of the SCA) |
| D-4 (amended R1) | B-2: AT, or PAST an ACTIVE opposing zone without a D-20 break. PAST is at the opportunity's own `zone_break_close`; each opportunity is judged on its own; ended opportunities are never barriers | `position()` (PAST = own break price), the per-opportunity loop in `assess`, `LIVE` statuses only | T TS-02, TS-04, TS-11, TS-33, `test_a_failed_break_puts_the_zone_back…`; FS-22 (hour by hour 27 Nov) |
| D-5 (amended R2) | C-1 contested-zone exemption for the reversal family, per opportunity, direct overlap only; S4 takes precedence; S5 never resolves S4(c) | `REVERSAL_FAMILY`, `overlaps()` (strict), S5 pairing per opposing opportunity, `PRECEDENCE`, verdict = any S4 | T TS-01, TS-06, TS-31; FS-04, FS-13, FS-14, FS-15…FS-21 (synthetic) |
| D-6 | G-1: opposite open positions are recorded only | `opposite_open` in every record; no rule reads it | TP `test_the_opposite_open_positions_are_recorded_and_decide_nothing` |
| D-7 | I-1: no room-to-level rule | Not built (WP-6 excluded) | No `room` module or switch exists (`git ls-files`) |
| D-8 | S3 recorded only | S3 permits and is recorded | T TS-09 |
| D-9 (amended R5) | F-1 fail open, as a separate UNKNOWN state with the gate's own checks; the gate stays fail-closed | `unavailable()` (the same checks, settings and words as `authorise` steps 1–2); `UNKNOWN` journalled as `structure unknown` | T TS-13, TS-30; TP TS-29; FD D6; TR (shown as "structure unknown") |
| D-10 | `STRUCTURAL_COHERENCE` off if left out | `config/switches.py` `OPTIONAL["STRUCTURAL_COHERENCE"] = "off"`; `docs/SETTINGS.md` | TP `test_with_the_switch_off_every_strategy_opens_exactly_as_before`; the full suite runs with it off (the pretend switches leave it out); `test_settings_documented` |
| D-11 | E-1: breakouts into an unresolved zone follow the same rule | No breakout special case | TP (breakout on both paths) |
| D-12 | H-1: build on the reviewed and deployed Phase 2 | Branch `structural-coherence` from `695cfed`; reuses `stp.authorise._catch_up` / `unreconciled` unchanged | `git merge-base --is-ancestor 695cfed HEAD`; `stp/` unchanged (`git diff 695cfed -- stp planner` is empty) |
| D-13 | The rejection candle is always emitted (WP-2) | `strategies/replay.py` passes `True`; level reversal always; range trade carries its pierce candle | T TS-19; the existing strategy tests are unchanged and pass (trigger prices and times unchanged) |
| D-14 (amended R3) | An unreconciled opportunity is still a barrier and is never resolved on unreconciled or incomplete evidence; the adapter is pinned | `catch_up_reasons()` (four patterns, exact wording), `complete_break`, `incomplete`; S4(d) *unverifiable* | T TS-22…TS-27; FD D5; FS-23 |
| D-15 | Implement WP-0…WP-5 and WP-7 (not WP-6) | This branch | This document; `IMPLEMENTATION_REPORT.md` |
| D-16 (new R4) | Refuse-only; after the gate, before the safety rules; not in the bypass list | `_structure` returns a refusal or `None`; `sender.place` (safety, rule 11) still decides | TP TS-28 (48-case matrix), TP TS-18, FD D7, FS-09, FS-12, FS-24 |
| D-17 (new R1) | Ended opportunities are never barriers; no fixed period; a held break only names S7 | Only WAITING / ACTIVE / BROKEN are judged. S7 comes from STP's journal (`HeldBreaks`, read only) and is naming only | T TS-08, TS-32, `test_held_breaks_reads_stps_journal…` |

| D-18 (V-1, Option A) | Incomplete evidence (PD-5 or an unrecognised reason) never gives S5, or S6 from BROKEN | `CatchUp.incomplete`, the S5 `good` filter, the S6 condition in `assess` | T TS-22…TS-27; review technical tests (R2); REVIEW_FINDINGS §R2 |
| D-19 (V-6, Option A) | Range's structural interaction evidence is its pierce candle | `strategies/range_trade/strategy.py` `rejection_candle` | Review functional tests on the real Range watcher (R4); REVIEW_FINDINGS §R4 |
| D-20 (R1) | An unverifiable agreeing break at or past the entry is S4(d) | `assess`, agreeing branch (`unverified_break`) | `test_structural_coherence_review_20261128.py`; `failing_first_R1_R3_62bbe5d.txt` |
| D-21 (R3) | A broken agreeing opportunity never pairs for S5 | `assess`, S5 pairing (`not cu.zone_break`) | same files |
| D-22 (R2, R4, R5) | Findings and evidence accepted | — | REVIEW_FINDINGS.md, R5_comparison.md, R5_runs.txt; opt-in `test_structural_coherence_engine_replay_20261128.py` |
| D-23, D-24 | Deviations V-2 to V-5 and V-7; items accepted earlier with no change | No change | IMPLEMENTATION_REPORT §5, §4.4 |

## Brief §4 requirements

| Requirement | Evidence |
|---|---|
| Failing-first regression tests for each defect | FD D1–D7 fail on `695cfed` (`failing_first_695cfed.txt`) and pass on this build. P1–P4 pass on both. |
| All ten strategies, intrabar and completed-candle paths | TP, parametrised over the 10 strategies × `live` / `candle` |
| STP authorisation on and off; SCA on and off | TP (gate on/off × SCA on/off), TS-28, TS-29 |
| No admission path bypasses the check | TP `test_no_order_admission_path_bypasses_the_check`: one `sender.place` call in the trading code, inside `_place`, after `_structure` |
| The seven states, multiple opportunities, direct overlap, confirmed and failed breaks, incomplete evidence, STP unavailable, ended opportunities, genuine re-arming, duplicate protection | T TS-03…TS-14, TS-22…TS-33; FS-01…FS-24 (re-arming FS-12, duplicate FS-09) |
| A refusal does not consume a rule-11 key; a later fresh confirmation stays eligible | TP TS-18, FD D7, TP TS-17 |
