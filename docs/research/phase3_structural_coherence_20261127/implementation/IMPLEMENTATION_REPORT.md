# Phase 3 implementation report: common structural coherence

**Status: implementation complete, independent review accepted, all implementation decisions approved (owner, 28 Nov
2026). Phase 3 development is closed. Not deployed. Deployment is not authorised.**

**Update, 3 Dec 2026:** production is `7f18c14` (`fc127e1` + C1 + C2). Phase 3 is superseded where C2 covers it. The
remaining functionality, D-12, D-14, D-18 and D-20 included, is approved but not deployed, and the code here is not deployable as built. See
[DECISION_REGISTER.md](DECISION_REGISTER.md), "Status after C2".

Deployment candidate: runtime code of `f04bf22c87955cbfaa4ce70b32257c2c3371dc7e`. Later commits on the branch are
documentation only. See §11.

| | |
|---|---|
| Branch | `structural-coherence`, from the deployed Phase 2 commit `695cfed5bca6414df8dd92adfe8cb4153514cd27` |
| Worktree | `/home/autobot/worktrees/autobot-structural-coherence` |
| Design | Research pack revision 2: branch `research/phase3-structural-coherence-20261127` at `1964fc2` |
| Approval | Owner, 28 Nov 2026: D-1 to D-17; WP-0 to WP-5 and WP-7; WP-6 (room to level) excluded, as D-7 decides. Review of `f04bf22` accepted and D-18 to D-24 approved, same day ([DECISION_REGISTER.md](DECISION_REGISTER.md)) |
| Production | Untouched: `/opt/autobot` stays on `695cfed`, STP authorisation OFF, no restart, no `.env` change |

Related documents in this folder:
- [DECISION_REGISTER.md](DECISION_REGISTER.md): the implementation and review decisions and their approval (closed).
- [TRACEABILITY.md](TRACEABILITY.md): every decision traced to its implementation and test evidence.
- [DEPLOYMENT_AND_ROLLBACK.md](DEPLOYMENT_AND_ROLLBACK.md): the deployment and rollback procedure.
- `replay/`: the historical replay scripts and outputs.
- `failing_first_695cfed.txt`: the failing-first run on the baseline.

## 1. Baseline revalidation (design references against 695cfed)

| Design reference (at fadf228) | At 695cfed | Result |
|---|---|---|
| `Trading._place`, after the entry filters (engine.py ~359) | Entry filters end at engine.py:361; `day_directions` / `sender.place` at :362–367 | Same insertion point. Only change since fadf228: the STP context dict carries the lineage, test and keys (+2 lines) |
| `stp.authorise._catch_up`, `unreconciled`, `authorise` steps 1–2 | :114, :86, :179 (Phase 2 versions: PD-5 missing-candle reason, lineage uncertainty) | Reused unchanged. The adapter is pinned to the four 695cfed reason forms (TS-27) |
| `stp.source.FileSource` / `ReplaySource` | Unchanged | Used read-only. While the gate is off a separate `FileSource`, so the strategies' levels are never changed |
| `current.json` schema | `opportunities[]` (live only: WAITING / ACTIVE / BROKEN), `lineages{}`, `data_gaps`, `invalidation.zone_break_close`; ended opportunities only in `last_ended` / `ended_by_identity`, without zone or reason | Ended opportunities have no zone in `current.json`. S7 naming therefore reads STP's own journal, `recommendations.jsonl` (read-only, incrementally) |
| Rejection candle: bounce 5m `rejection_context`, level reversal `if self.stp` | Unchanged since fadf228 | WP-2 applied: always emitted |
| One `sender.place` call | Only `trading/engine.py:371` in the trading code (`orders/test_order.py` is the owner's separate manual test-order tool; it is not a strategy path and was not run) | TP `test_no_order_admission_path_bypasses_the_check` |
| 9e0ffd5 inventory | No non-docs difference from 695cfed | Still valid |

## 2. What was built

| WP | Content | Files |
|---|---|---|
| WP-0 | Fixtures. Phase 2's 18:29 fixture overlaid with the six candle files the Saturday recovery changed (byte-identical to Phase 2's `recovered_fixture_candles`), plus STP's plans computed on the post-fill store, so Phase 2's replay reproduces Saturday's recovered run (events sha256 `bec0ca46fe6c73ae…`). The single tracker's journal to 25 Nov 09:15. Every production idea that reached `_place`, 18–27 Nov | `tests/structure/fixtures/`, `tests/structure/recovered_replay.py`, `single_tracker.py`, `sca_helpers.py`, `replay/make_test_fixtures.py` |
| WP-1 | `structure/coherence.py`: `assess()` judges each live opportunity on its own (positions AHEAD / NEAR_AHEAD / AT / PAST, with PAST at the opportunity's own `zone_break_close`). States S1–S7 and UNKNOWN; precedence S4 > S3 > S5 > S6 > S7 > S1 > S2. S5 needs direct overlap, the reversal family, the strategy's own rejection candle, and no unreconciled or incomplete evidence on either member. S6 comes from STP's BROKEN status or a complete-data pending D-20 break. `unavailable()` uses the gate's own checks and words. `catch_up_reasons()` is the pinned adapter. `HeldBreaks` reads S7's source. Pure apart from reading the store and STP's journal | `structure/coherence.py` |
| WP-2 | `rejection_candle` is always emitted by bounce 5m, level reversal and range trade. The hourly bounce, sweep and NYOR already emitted it (`signal_context`). Context field only | `strategies/replay.py`, `strategies/level_reversal/strategy.py`, `strategies/range_trade/strategy.py` |
| WP-3 | `Trading._structure`, called in `_place` after the entry filters while `STRUCTURAL_COHERENCE` is on. Journal kinds: `structure refused` (with an `order` line whose result is `structure: watch and wait`), `structure assessed`, `structure unknown`. One `structure:` steps line on every permitted idea. The trade record gets a `structure` field. The switch is off if left out | `trading/engine.py`, `config/switches.py`, `.env.example`, `docs/SETTINGS.md` |
| WP-4 | Daily summary file and Telegram text: Watch & Wait refusals by strategy, with unverifiable and unknown counted apart. Status / dashboard: whether the check is on and today's counts; each open and closed trade's structural state, kept apart from admission; "structure unknown" never shown as neutral | `records/book.py`, `trading/engine.py` (status), `dashboard/server.py`, `dashboard/static/index.html` |
| WP-5 | Functional replays as tests: FS-01…FS-14 and FS-22…FS-24 on real days; FS-15…FS-21 synthetic | `tests/functional/test_structural_coherence_days_20261128.py`, `…_overlaps_20261128.py` |
| WP-7 | This report, traceability, the replay, deployment and rollback | `docs/research/phase3_structural_coherence_20261127/implementation/` |

**Not changed:**
- STP's planner, methodology, credibility or zones (`git diff 695cfed -- planner stp` is empty).
- Strategy confirmation and entry logic, stops and take profits, trade management.
- Phase 1 execution integrity, Phase 2 lifecycle integrity, broker interaction, market hours, news windows, the safety rules.

## 3. Tests

| Suite | Result |
|---|---|
| New technical tests: T 41, TP 110, TR 4 (155) | all pass |
| New functional tests: FD 11, FS overlaps 7, FS days 19 (37) | all pass (FS days run Phase 2's replay twice, about 2.5 min) |
| **Failing-first** (`failing_first_695cfed.txt`): FD on the untouched 695cfed | D1–D7 **fail** (every defect trade is admitted; no `structure unknown`); P1–P4 pass. On this build all 11 pass |
| Full suite with the switch off (the default) | **3116 passed, 3 skipped** (the 3 skips are the opt-in full replays) |
| Opt-in full replay `STP_FULL_REPLAY=1` (`tests/functional/test_stp_integration_20261124.py`) | **33 of 33 passed** |

**Coverage of the brief §4:**
- All ten strategies, on the live (intrabar) and the finished-candle path.
- STP authorisation on and off; the SCA on and off.
- No path bypasses the check (one `sender.place`, after `_structure`).
- The seven states plus UNKNOWN; several opportunities at once; direct, edge-only and chained overlap.
- Confirmed and failed breaks; incomplete and unreconciled evidence (open gap, PD-5 missing candle, lineage uncertainty, review); unavailable STP; ended opportunities at any age.
- Genuine re-arming (FS-12) and duplicate protection (FS-09, TS-28).
- A refusal consumes no rule-11 key, and a later fresh confirmation stays eligible (TS-18, FD D7, TS-17).

## 4. Historical replay (18–27 Nov 2026, the final recovered dataset)

**Method** (`replay/phase3_replay.py`; output in `replay/output/`):
1. **The candle data.** The production candle store was copied after the Saturday recovery. All 144 November files match Phase 2's post-fill checksums (`candle_store_nov_sha256_verified.txt`).
2. **STP's state from 25 Nov 09:15.** Phase 2's own lifecycle replay runs on the deployed code (`695cfed`), with STP's plans computed on that store at production's analysis times, the 27 Nov 12:01:58–12:20 outage, and production's STP trades acknowledged. It runs to 27 Nov 20:35. Up to 18:30 its events equal Phase 2's Saturday recovered run except for two "data gap" events. Those appear only in the fixture run, whose candles end at 18:25.
3. **STP's state before 25 Nov 09:15.** Rebuilt from the single tracker's journal (§7).
4. **The ideas.** 495 ideas reached `_place` in production. Each was assessed by the real `assess()` at the moment `_place` began, with STP's file as it stood. The three gated strategies were also checked by the real Phase 2 gate and rule 11.

### 4.1 Structural coherence decisions

| State | 326 ideas that reached the SCA position in production (BUY / SELL) | All 495 ideas that reached `_place` (BUY / SELL) |
|---|---|---|
| S1 aligned | 25 (0 / 25) | 33 (0 / 33) |
| S2 neutral | 195 (84 / 111) | 260 (104 / 156) |
| S3 approaching opposing (recorded, permitted) | 2 (1 / 1) | 12 (4 / 8) |
| **S4 within unresolved opposing: Watch & Wait** | **25 (20 / 5)** | **88 (53 / 35)**, 17.8% |
| S5 confirmed rejection | 43 (34 / 9) | 45 (35 / 10) |
| S6 confirmed breakout | 18 (16 / 2) | 23 (18 / 5) |
| S7 confirmed continuation | 18 (18 / 0) | 34 (34 / 0) |
| UNKNOWN | 0 | 0 |

- No S4 was *unverifiable*: production's data carry no open Phase 2 gap at any idea time on the recovered candles. The as-lived case is FS-23.
- Of the 25 refusals among ideas that reached the SCA position, 13 were opened in production, 1 is the late-accounted 25 Nov 18:02 order, and 11 were refused anyway by a safety rule.
- By strategy: level reversal 7, slow grind 7, EMA pullback 4, bounce 5m 3, session sweep 2, breakout 2.
- Refusals are not one-directional (53 BUY / 35 SELL over all ideas). On 18–19 Nov one idea was refused, and it was not a trade.

### 4.2 Phase 2 authorisation and duplicate decisions (if STP authorisation were on)

235 gated ideas from 25 Nov 09:15 were checked by the real `stp.authorise.authorise` and rule 11:
- 34 authorised. **None of them is refused by the SCA.**
- 64 refused by rule 11 as a duplicate key.
- 137 refused by the gate (55 of these are also S4).

The STP-authorised trades reproduce Phase 2's Saturday result exactly:
- the 8 legitimate trades and 27 Nov 15:11 are authorised, with their recorded keys (25 Nov 17:06 `1700-34#t1`, 20:05 `1800-35#t1`, 26 Nov 06:01 `0000-37#t1`, 06:30 `0400-38#t1`, 11:40 `0000-37#t2`, 12:51 `0400-38#t2`, 14:22 `1800-35#t5`, 27 Nov 06:55 `0300-56#t1`, 15:11 `1800-35#t8`);
- 27 Nov 12:01 is refused by the gate ("no live STP BUY opportunity…").

### 4.3 Overall admission (production configuration: STP authorisation OFF, STRUCTURAL_COHERENCE ON)

An idea is admitted only if the SCA permits and every other layer admitted it in production.

| | Bot trades (70) | Owner-closed (16, kept apart) |
|---|---|---|
| Refused by the SCA (losers prevented) | **11, all losers, −125.9 pips** | 3: 20 Nov 13:10 LR (−26.1), 25 Nov 12:25 sweep (−6.0), 27 Nov 15:47 slow grind (+4.3) |
| Winners prevented | **0** | — |
| Permitted | 59 (all 25 bot winners included) | 13 |

The 11 losers prevented:
- 20 Nov 13:25 slow grind −15.0 (S4b);
- 23 Nov 06:00 LR −14.6 (S4a), 06:45 EMA pullback −12.0 (S4b), 12:26 bounce 5m −12.0 (S4a), 12:30 session sweep −13.5 (S4a), 13:00 bounce 5m −12.0 (S4a);
- 25 Nov 18:02 slow grind −15.0 (S4a), 18:45 slow grind −5.1 (S4b), 19:10 EMA pullback −5.7 (S4b);
- 26 Nov 11:45 breakout −6.0 (S4a/c), 11:55 slow grind −15.0 (S4a/c).

They are refused for the intended reasons: entries at, or through without a D-20 break, an opposing STP opportunity, or against a live break.

**Winners preserved**, among others:

| Trade | Result | State |
|---|---|---|
| 25 Nov 15:05 session sweep | +61.4 | S2 |
| 23 Nov 14:39 EMA pullback | +30.0 | S2 |
| Slow grind (23 Nov 01:47, 10:57; 25 Nov 03:37) | +20 each | S2 |
| 24 Nov 08:55 breakout | +50.0 | S2 |
| 26 Nov 11:40 re-armed test `0000-37#t2` | +14.0 | S6 |
| 26 Nov 06:01 contested-zone reversal | +4.5 | S5 |
| 26 Nov 14:22 reversal | +2.1 | S1 |
| 23 Nov 09:05 bounce | +14.8 | S1 |
| 20 Nov 13:30–13:35 reversals | | S1 |
| 27 Nov 15:11 (owner-closed) | +9.0 | S5 |

All 86 trades' structural states equal the research pack's revision 2 classification (`classify3`), now computed by the real code on Phase 2's state and the recovered candles.

Profit is not the acceptance criterion. These are recorded results of actual trades, and filtering past trades proves nothing about future results; only the live demo decides.

### 4.4 Behaviour that changes beyond the refused trades

1. **Ideas an SCA refusal could release (not simulated).** If a refused trade is never opened, a later idea that was refused only because that trade was open, or had used its key, could reach the order sender. Seven such ideas exist. Six of them are themselves S4, so they are refused anyway. One is permitted: **27 Nov 16:05 slow grind SELL (S6)**, the fresh confirmation after the 15:47 Watch & Wait. Whether it would have opened depends on every later rule at 16:05. Its result was not simulated.
2. **Contrast with the research's fadf228 view.** On Phase 2's lifecycle the 13:05 republication of BUY 13121.3–13130.3 (production's 1305-58) is withheld (PD-2). So the 27 Nov 13:20–14:23 SELL ideas are S2, not S4(b) as in the research. None was a trade; all were refused by the then-active gate in production.
3. **New journal lines** (`structure assessed / refused / unknown`), one steps line, and a `structure` field on trade records. The daily Telegram summary gains two lines when the check is on.
4. **WP-2.** Bounce 5m, level reversal and range trade candidates now always carry `rejection_candle`. No rule reads it while STP authorisation is off apart from the SCA. The strategies' signals, times, prices, stops and take profits are unchanged (the full suite).

## 5. Deviations from the approved design and specification

All seven are approved (owner, 28 Nov 2026): V-1 as D-18 Option A, V-6 as D-19 Option A, the rest as D-23.

| # | Item | Why | Effect |
|---|---|---|---|
| V-1 | S6 from a BROKEN opportunity, and S5, are also withheld when STP's catch-up reports **incomplete** evidence (PD-5 missing candle, or an unrecognised reason). The design required only `unreconciled()` to be empty for those two | D-14's title ("never resolved on unreconciled **or incomplete** evidence") and the approval's instruction that unrecognised reasons must never count as resolution | Stricter only. It can refuse only while a 5-minute candle is missing after the tracker's last step (normally under a second), marked *unverifiable* |
| V-2 | FS-10 expected "no structure refusal" on 18–19 Nov | STP's single tracker had a live SELL zone at 18 Nov 02:00 | One non-trade idea (02:00:46 LR BUY, refused anyway by a safety limit) is S4. No trade is affected. The test asserts the fact |
| V-3 | FS-08 and FS-22 expected S4(b) past "1305-58" at 13:20–15:00 | Phase 2 withholds that republication (§4.4.2) | Tests rewritten for Phase 2's state. The S4(b)-to-S6 release is shown on 1500-58 (15:00 hour → 16:00 close) |
| V-4 | UNKNOWN also when STP_OPPORTUNITIES or STP_BIDIRECTIONAL is off | Without them STP keeps no opportunities to read. ONE_SIGNAL_ONE_TRADE, the gate's other step-1 condition, is about duplicates and is not used | Production has both on |
| V-5 | For an *agreeing* opportunity, AT/PAST is measured with the far edge plus `planner.break_beyond_pips`, because its own break price lies behind the trade | The design defines PAST by the opposing opportunity's break price | Naming only (S1 vs none). S4(c) applies at AT and PAST alike |
| V-6 | Range trade's rejection candle is its setup's pierce candle, as for bounce 5m and level reversal | D-13 names "the rejection candle". The range version's red candle comes one candle later | It decides only whether S5 can apply to a range idea. No range idea reached S5 in the window |
| V-7 | A pending "destination reached" or "4-hour structure break" from the catch-up is recognised but does not end the barrier | Only STP ends an opportunity; the design reads only the zone-break and PD-5 lines | Conservative. The tracker ends the opportunity on its next run |

## 6. Defects found during implementation (all fixed before this report)

- My replay script first used the `order` journal time, written after IG's reply. That put two on-the-hour ideas after an opportunity created seconds later. Fixed: the SCA's moment is when `_place` began.
- The strategies' re-run gave a rejection candle different from production's in 47 of 122 comparable ideas: while STP authorisation was on, STP's zones were in the strategies' levels. Fixed: production's own recorded rejection candle is used first.

## 7. Evidence limitations

1. **Before 25 Nov 09:15** STP ran as a single tracker. Its state is rebuilt from its own journal, with the break price set to the far edge ± 3 pips (STP's D-20 rule; the tracker did not publish it). No lineage or gap fields existed, and availability is assumed. The forms there are S4(a)/(b), with at most one opportunity at a time.
2. **Rejection candles.** 136 come from production's records. 238 come from the strategies re-run on the recovered store, for ideas production recorded none for. 5 reversal ideas have none and so cannot reach S5; one of them is S4 (27 Nov 03:22 LR SELL, refused anyway by a safety rule).
3. **Timing.** No tick data exists for November 2026. An idea's moment is its recorded tick second. For a finished-candle idea it is its STP/filter decision time or its order time.
4. **Results.** IG-reconciled figures from the research pack. 12 closes from 20–27 Nov have no saved IG evidence (research O-1). The −£23 corrections are not applied (O-2).
5. **Not simulated.** The released ideas (§4.4.1), and any change to trade management caused by a different set of open trades.
6. **Unverifiable refusals** (R3) never occur on the recovered data. Their frequency on the live demo is unknown (research O-6) and is counted separately in the daily summary.

## 8. Final regression results

On the implementation tree (the committed code; only documents were edited during the runs), run alone:

- full suite: **3116 passed, 3 skipped** in 16 min 10 s (`regression_full_suite.txt`);
- opt-in full replay `STP_FULL_REPLAY=1 tests/functional/test_stp_integration_20261124.py`: **33 passed** in 15 min 4 s (`regression_full_replay_optin.txt`). These are the three tests the default run skips;
- the pre-commit hook ran the full suite again on commit.

The full suite was not run with STRUCTURAL_COHERENCE on by default. The existing tests assert today's journal exactly, and with the switch on every idea gains a structure line by design. The on-state is covered by the 185 new tests (TP covers every strategy on both paths).

## 9. Unresolved and for the reviewer

- O-5 / D-16: while STP authorisation is off, Phase 2's STP duplicate protection does not apply to ungated ideas. The SCA adds none.
- The 27 Nov 16:05 slow grind SELL release (§4.4.1) is the designed behaviour (fresh confirmation). Its outcome is unknown.
- Deployment needs the owner's separate approval after this review, and after the Phase 2 Sunday-open validation.

*Resolved 28 Nov 2026: the review is accepted; see §11. O-5 stays a separate owner decision.*

## 10. Independent review of 62bbe5d (28 Nov 2026), items R1–R5

Findings, corrections and evidence: [review_20261128/REVIEW_FINDINGS.md](review_20261128/REVIEW_FINDINGS.md).

- **R1 (defect, corrected).** Zone-break evidence against the trade on an agreeing opportunity, when it is not on
  complete data, is now S4(d) *unverifiable* when the entry is at or past the zone. It was S1 before. Missing data alone
  changes nothing.
- **R3 (defect, corrected).** An agreeing opportunity whose catch-up reports a zone break is never an S5 pair member.
- **R2 and R4.** Investigated; no change. The options for V-1 and V-6 await the owner's decision.
- **R5.** Real-engine replays over 22–27 Nov:
  - switch off: byte-identical to 695cfed, with the gate off and on;
  - switch on: the check is in every admission path in its place and bypasses nothing.

  This is also an opt-in test.
- **Historical replay repeated.** No idea changes state. The same 11 losers are prevented, all 25 winners preserved,
  and no winner prevented.

## 11. Approval and closure (owner, 28 Nov 2026)

- The independent review of `f04bf22c87955cbfaa4ce70b32257c2c3371dc7e` is accepted, including the R1 and R3
  corrections and the R2, R4 and R5 findings and evidence.
- **V-1: Option A.** The incomplete-evidence restriction is retained (D-18).
- **V-6: Option A.** The pierce candle remains the Range strategy's structural interaction evidence (D-19).
- All Phase 3 implementation decisions are approved ([DECISION_REGISTER.md](DECISION_REGISTER.md)). Phase 3
  development is closed.

Confirmed at closure:

| Check | Result |
|---|---|
| No further implementation changes required | Both approved options are the behaviour already committed in `f04bf22`, so no code changes |
| Runtime code unchanged from `f04bf22` | `git diff --stat f04bf22 HEAD` lists only files under `docs/research/phase3_structural_coherence_20261127/` |
| Deployment and rollback procedure valid | `695cfed` is an ancestor of the candidate, so `--ff-only` applies. R-1 is tested by the switch-off digests (R5); R-2 needs only the tag. See [DEPLOYMENT_AND_ROLLBACK.md](DEPLOYMENT_AND_ROLLBACK.md) |
| `STRUCTURAL_COHERENCE` defaults to OFF | `config/switches.py` `OPTIONAL["STRUCTURAL_COHERENCE"] = "off"`; `.env.example` has `off` |
| Production | `/opt/autobot` HEAD `695cfed`; `.env` `STP_AUTHORISES_ENTRIES=off`, no `STRUCTURAL_COHERENCE` line; `autobot-prices` not restarted by this work (running since 28 Nov 14:30:13 UTC, the Phase 2 deployment) |

Deployment waits for:
1. the Phase 2 Sunday-opening and Monday-rollover validation;
2. the owner's separate deployment approval.

Phase 4 and Phase 5 are not started.
