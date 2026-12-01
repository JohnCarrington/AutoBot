# OR-5: observed price events vs structural conclusions in the STP lifecycle (design input, read-only)

Investigated 1 Dec 2026 on production `/opt/autobot` at 695cfed (STP_OPPORTUNITIES=on, STP_BIDIRECTIONAL=on,
STP_AUTHORISES_ENTRIES=off). Nothing was run against production apart from reading code, candles, `gaps.csv`, logs and
`data/planner/GBPUSD/{current.json,recommendations.jsonl,issued.jsonl}`. No IG session. No tests run. No writes under
/opt/autobot. Phase 2 documents read in `/home/autobot/worktrees/autobot-stp-lifecycle-impl/docs/research/stp_lifecycle_integrity_20261127/`
(REPORT.md §2, §10–11; implementation/REVIEW_R1_R4.md; incident_20261130/{INCIDENT_REPORT.md,
recovery/RECOVERY_VALIDATION_REPORT.md, recovery/OPERATIONAL_RESILIENCE_DECISION_REGISTER.md (D-5, D-6, D-8, D-10),
rollover_20261201/ROLLOVER_VALIDATION.md}).

The live tracker is `OpportunityKeeper` (`planner/opportunities.py:843-847`, chosen by STP_OPPORTUNITIES). It reuses
`Keeper.five_minute` (`planner/keeper.py:300-341`) and `destination_end` (`keeper.py:87-105`). The single-tracker paths
in keeper.py (`hourly` 343-384, `replan` 386-448, `run` 452-503) are not live. They are listed only where they are reused.

---

## 0. Facts verified (and new findings)

| # | Fact | Evidence |
|---|---|---|
| F1 | 2200-65 (BUY, zone 13084.1–13093.3, structure break 13090.3, primary 13095.7, zone 13095.7–13105.3) was ended INVALIDATED by `four_hour()` with event time 30 Nov 00:00. The run that decided it was 12:00:04. The 4h Sun 20:00 candle was built at 12:00 from 3/36 parts (21:55, 22:00, 23:05) and its close was 13087.8, the 23:05 part's close. | `recommendations.jsonl` (2200-65 "invalidated"); `data/candles/GBPUSD/archive_rebuilt/4h/2026-11-29.csv`: 3/36 → 6/36 → 18/36 (each still close 13087.8, final slot 23:55 absent) → 28/36, close **13094.7** (IG replacement, 19:08:03, final slot present) |
| F2 | **New:** on the recovered candles, 2200-65 reached its **primary destination** with the 22:05 5m candle: sell H 13096.9 ≥ 13095.7 − 3 pips, and that candle came after creation at 22:00:03. That candle was inside the as-recorded gap 22:05–23:05. Under the tracker's own rules the true ending is "destination reached before entry" (`after_zone_at_or_before_creation`, since "in zone at creation" was recorded). That ending precedes both the 23:10 activation and the structure break. Phase 2's `_reconcile_ended` logged "the ending's classification stands" at 18:45:43 because it only looks for a zone touch on a member that has a `destination_case` (`opportunities.py:486`). | recovered `5m/2026-11-29.csv` 22:05–23:00 rows; `issued.jsonl` 2200-65 destinations; `recommendations.jsonl` 18:45:43 |
| F3 | **New:** with recovery, the later 4h Mon 00:00 candle (48/48, close 13083.9 ≤ 13090.3) is a genuine structure break. It was built by hand at 18:43 (D-8) **before** `h4_checked_until` (12:00), so `four_hour()` would never have read it. Missing 4h and 1h buckets are skipped in the same way as empty hours. | `4h/2026-11-30.csv`; `opportunities.py:815-822` (reads only stored 4h after `h4_checked_until`); gaps.csv 4h row 00:00–08:00 |
| F4 | Lineage counting visits only stored hourly candles: `_hours()` (`lineage.py:104-105`) in `seed_tests`/`count_gap`/`test_number`, and the live loop `opportunities.py:811-814` → `_count_lineages` 550-558. 1h Mon 00:00–10:00 was never built by `build_due` (gaps.csv 1h row, 11 missing) until the 18:43 hand build. 11:00 was built only at 12:05 (final slot 11:55 not "moved on" at 12:00). | gaps.csv; `builder.py:62-72` |
| F5 | R3 sub-claim corrected: an **incomplete hour that touches** the zone while unarmed is not a gap. A touch proves the hour cannot be a re-arm (`lineage.py:94` requires `not touches`). Only *missing* hours and *incomplete clear* hours can hide a re-arm or test. The incomplete clear case is already "uncertain" (`lineage.py:97-99`). | code |
| F6 | Midnight 1 Dec: 23:55 5m stored 00:00:00. 1h 23:00 (12/12) and 4h 20:00 (48/48) were built, but 1d Mon was **not built** (274/288, `builder.py:71` wait). Levels then wrote "no pivots". The planner ran 00:00:03 (rollover). 00:05:00: 00:00 5m stored → `moved_on` → 1d built 274/288 → levels with pivots. **The final part (23:55) was already present at 00:00:00.** The 14 missing parts are IG-has-none mid-day slots that can never arrive on the stream, so the 5-minute wait could not have changed the candle. | `logs/history.log` 00:00:00–00:05:00; ROLLOVER_VALIDATION.md #1 |
| F7 | The planner builds its own level list (`assess.py:634` `levels.current.build`). It does not read `levels/current.json`, so it saw "previous day's daily not stored" (`levels/current.py:86-93`) at 00:00:03. | code |
| F8 | 0000-73 (created 00:00:03, zone 13077–13085.0) has no daily R1 13084.6. At 08:00:02 the same place re-proposed **with** R1 gets a different identity (FC-05), so it became the parallel opportunity **0800-77** in the same lineage 0000-17 (zone 13077–13086.7). 0000-73 is never updated because no later plan reproduced its identity (`opportunities.py:748-757`). Both are live now. | `current.json` 08:50; `recommendations.jsonl` 08:00:02 |
| F9 | There is no persisted "IG has none" record. `run_gap_fill` reports "asked N, received M" (`prices/history_fill.py:331-361`) and keeps nothing. So a gap or hour that IG can never fill stays `open`/`uncertain` forever. Lineage 0400-38 is now permanently blocked by 07:00, 10:00 and 11:00 Mon (D-R2). 1430-64 and 2200-65 members keep `open` gaps that `_reconcile_ended` re-tests on every run. | `current.json` lineages; `planner/gaps.py:49-51` |
| F10 | **New ordering defect in PD-5 C:** `_reconcile_gaps` replays a filled gap's 5m candles against the opportunity's **current** state (`opportunities.py:373-385`). Take an opportunity that was activated after the gap: a destination in the gap ends it COMPLETED `after_zone` (`keeper.py:98-99`, `ever_active`), although truthfully the destination came before the zone (INVALIDATED `before_zone`/`at_creation`). | code |
| F11 | Freshness never gates issuing or the re-plan. It only sets `current` (`opportunities.py:829-835`). 2200-65 was created at 22:00:03 from a one-price 21:55 candle (spread about 20 pips). The rollover "deferral" on 30 Nov was only the absence of planner runs (no 5m candles). The first run, at 12:00:04, performed the Monday rollover on a Sunday daily of 3/36 (D-5). | INCIDENT_REPORT timeline; `recommendations.jsonl` 12:00:04 |

---

## 1. Inventory of STP lifecycle transitions and decisions

Notation. **5m** = a stored IG 5-minute candle, IG's finished streamed candle (`prices/feed.py:201-220`, CONS_END=1) or
IG history. **H1/H4/D1/W1 close** = `cl()` of a candle built by `prices/builder.py` from stored 5m parts (`parts`/`expected_parts`).
**Completeness today** = whether the code checks `complete()` (`lineage.py:68-71`) or the parts. PD-5 marks: A = data-gap
record on the opportunity (`opportunities.py:336-355`); B = authorisation refused (`stp/authorise.py:86-97`, `planner/review.py:33-46`);
C = reconciliation (`opportunities.py:357-500`).

| ID | Transition / decision | Code | Evidence used | Completeness checked today | PD-5 today |
|---|---|---|---|---|---|
| L1 | Creation (new opportunity from a re-plan) | `opportunities.py:775`, `_new_opp` 296-332; plan `assess.py:354-500`, `plan_at` 627-645 | Whole analysis: H1/H4 (H4 from hourly, `measure.py:67-79`, requires every hour present but not each complete), D1/W1 swings, level map incl. daily pivots (`levels/current.py:72-101`), ADR, latest 5m close | No (only "daily missing → no pivots" warning, `levels/current.py:86-99`). Freshness not a gate (F11) | Not covered. B covers only gaps recorded **after** creation (`_record_gaps` skips created ≥ gap end, `opportunities.py:342`) |
| L2 | In zone at creation (record only, sets `zone_before_creation`) | `opportunities.py:779-789`; D-25 in progress 317-320 | Last finished 5m; lineage events | n/a | – |
| L3 | Ambiguous (record only) | `keeper.py:322-332` | 5m running at creation | n/a | – |
| L4 | **Entry-zone touch: WAITING → ACTIVE (Watch & Wait)** | `keeper.py:319, 337-341` via `opportunities.py:616-632` | 5m high/low (`zones.py:291-300` interacts, 3-pip rule), only after creation (`keeper.py:118-126, 313-315`) | 5m is atomic; earlier missing 5m (gap) not considered | A on gap; B blocks; C replays filled gap 5m and activates at that candle (`opportunities.py:373-385`) |
| L5 | **Primary destination reached → COMPLETED / INVALIDATED "before entry"** (four-way `destination_end`) | `keeper.py:316-318, 333-336, 87-105`; while BROKEN `opportunities.py:625-632` | 5m high/low vs destination zone; `destination_first_applies`; `ever_active`; executions (PD-1) | 5m atomic; ordering vs a preceding gap not considered | A/B; C replays live gaps (ordering defect F10); for ended: `_reconcile_ended` 461-500 corrects `before_zone/at_creation → after_zone` only |
| L6 | Intermediate destination | none (recorded in plan only; no transition) | – | – | – |
| L7 | D-1 at re-plan: own primary found reached → end | `opportunities.py:739-745`; `assess.py:460-473`; `zones.py:310-322` | Latest finished 5m only | 5m atomic | not covered |
| L8 | **Zone break: WAITING/ACTIVE → BROKEN** | `opportunities.py:661-670` | H1 **close** ≥ break_beyond beyond far edge | **No** | C: a rebuilt hour closing beyond → "review" (`opportunities.py:393-398`); not decided |
| L9 | **Failed breakout: BROKEN → ACTIVE** (restores authorisation) | `opportunities.py:644-653` | H1 close back inside far edge, within 3 closes | **No.** Missing hours are not counted in `b["candles"]` | not covered |
| L10 | **Break held: BROKEN → INVALIDATED** | `opportunities.py:654-657` | absence of a close-back over 3 stored H1 closes | **No** | not covered |
| L11 | Closed beyond / reclaim / wick sweep (record only, `beyond_close_utc` flag) | `opportunities.py:671-682` | H1 close and H1 high/low | No | – |
| L12 | **Structure break → INVALIDATED** (ARCH 10.2) | `opportunities.py:684-695`, loop 815-822 | H4 **close** at/beyond `structure_break_close` (`assess.py:487-495`) | **No**; missing H4 buckets skipped (F3) | not covered (R1); `_reconcile_ended` ignores INVALIDATED bases |
| L13 | **D-21 rollover retirement → INVALIDATED "structural levels changed"** | `opportunities.py:697-712`, called 735-736, flag 808-809 | Level map from the new plan (`plans[*].structure.levels`); members `fixed and daily_or_weekly` absent | **No**: absence of the previous daily ⇒ every daily pivot/PDH/PDL "gone"; a 3/36 daily accepted (D-5) | not covered |
| L14 | Update in place ("supported"/"changed") | `opportunities.py:750-757`, `keeper.py:264-292` | Plan (same identity, overlapping zone) | No | – |
| L15 | **Supersession → SUPERSEDED + successor inherits lineage/tests** | `opportunities.py:758-763` | Plan: same identity, zone no longer overlaps | No | – |
| L16 | Duplicate rule (not issued) | `opportunities.py:242-275, 765-774`; `rearmed_since` `lineage.py:123-128` | Lineage members' `effective_status`, primary zone; complete clear H1 since completion | Re-arm needs complete H1 (good); missing hours = no re-arm (conservative: suppresses) | `effective_status` corrected by `_reconcile_ended`/`_take_acks` |
| L17 | Lineage join (live / ended / new) | `opportunities.py:277-294, 296-332` | identity / strict zone overlap | n/a | – |
| L18 | **D-25 seeding of a new lineage** | `lineage.py:108-120, 131-147` | Walks back to last **complete** clear H1, counts every stored hour after | Re-arm needs complete; **missing hours skipped** | uncertain recorded only for incomplete clear hours |
| L19 | **D-25 re-arm / test counting (live)** | `opportunities.py:550-558` ← 811-814; `lineage.py:83-101` | H1 high/low vs zone (touch = test if armed; wholly clear + complete = re-arm; incomplete clear = uncertain) | Yes for re-arm; **missing hours skipped** (F4) | B: `tests.uncertain` blocks; C: `_reconcile_uncertain` 426-459 and in-gap 399-415 |
| L20 | **D-25 rejoin gap (`count_gap`)** | `lineage.py:150-164` ← `opportunities.py:313-314`, lineage map 603 | same as L19 over hours nobody tracked | **missing hours skipped** (R3: 0000-17) | as L19 |
| L21 | D-25 test number for the key (authorisation) | `lineage.py:167-190` ← `authorise.py:77-84, 104-111` | lineage events + stored hours after `through_utc` | missing hours skipped | B via `unreconciled` |
| L22 | Rollover successor (new opportunity after D-21, joins ended lineage) | `opportunities.py:735-736` then 775 / `_lineage_for` 291-293 | As L1, on the rollover-time map | No (D-10: 0000-73 without Tuesday pivots) | not covered |
| L23 | Expiry | none by design (H16; module text `opportunities.py:22`) | – | – | – |
| L24 | Executions (PD-1) | `opportunities.py:502-548` | ack file | n/a | corrections recorded |
| L25 | Authorisation catch-up (read only) | `stp/authorise.py:114-176` | unseen 5m (missing ⇒ refuse 133-159), forming candle, tick; H1 close ≥ zone break (160-167); H4 close ≥ structure break (168-175) | 5m strict; H1/H4 closes on incomplete candles **refuse**, which is the fail-closed direction; missing H1/H4 buckets not detected | itself B |
| L26 | "Current" | `opportunities.py:829-835`, `measure.py:169-176` | age of newest 5m and H1 | no | B via `current` |

---

## 2. Classification and rules

### 2.1 Evidence model (the vocabulary the design needs)

- **E-5m (atomic observation):** a stored IG 5-minute candle. Its high/low prove that price printed there. A stored 5m
  candle is never "incomplete": a sparse candle is still IG's own. Wide spread is a separate quality issue and is not in OR-5's scope.
- **Range-complete bigger candle:** `parts ≥ expected_parts` (`lineage.py:68-71`; IG's own candle: 0/0). Needed whenever
  a decision rests on the candle's *whole range*, i.e. on the **absence** of a print: "wholly clear" re-arm, wick sweep extreme.
- **Close-known bigger candle (new):** the bucket's **final expected 5m slot** is stored. `build_from` takes the close from the last
  part (`prices/model.py:110-121`), so with the final slot present the close is exactly IG's close, whatever is missing
  in the middle. Needed for every *close* rule (zone break, close-back, break held, structure break, closed beyond/reclaim).
  F1 shows why "parts > 0" is not enough: 3/36, 6/36 and 18/36 all carried the 23:05 close 13087.8 instead of 23:55's 13094.7.
  The proposed helper is `close_known(settings, store, c)`: `MarketHours.open_slots(c.start, c.end)` last slot ∈ store 5m.
- **Missing interval:** an expected 5m slot not stored (`planner/gaps.py:32-46`). It has three sub-states: `open` (recoverable or
  unknown), `unavailable` (IG history asked and returned nothing: new registry, §2.4), and `recovered`.
- **Missing bucket (new):** an expected 1h/4h/1d bucket (`Boundaries.bucket`, `expected_parts > 0`) with no stored candle.

### 2.2 Classes

**Observed price event (OPE).** One printed 5m candle proves it. It is decided on the 5m evidence even while the
enclosing H1/H4/D1 is incomplete, and it stands. One caveat applies: if a missing interval **precedes** it in the opportunity's
life, an earlier event could have pre-empted it. The decision is then *observed but order-provisional*. PD-5 A/B already
keep it from authorising, and reconciliation must re-evaluate the order (§5, F10).

**Structural conclusion (SC).** It needs a close-known candle (close rules) or a range-complete candle (absence rules), or a
complete level map (rollover). Incomplete or missing → **pending evidence** (new record, fail-closed for authorisation,
status unchanged). Complete → decide **at that run**: the event time is the decision time, and the evidence carries the candle times,
as `_reconcile_gaps` already does with `at=now`.

**Permanent unavailability (IG-has-none).** Such evidence is never recoverable. The rule is per class and needs an owner decision (§7).

### 2.3 Per-transition rule

| ID | Class | Incomplete / missing evidence | Complete evidence | IG-has-none (never recoverable) |
|---|---|---|---|---|
| L4 zone touch | **OPE** | Activate on the 5m print (unchanged). If an open/unavailable gap lies between creation and the print, record `order_provisional` on the activation. B already blocks. | – | Activation stands, flagged `order_unverifiable`. Authorisation: see OR5-D2 |
| L5 destination | **OPE** | End on the 5m print (unchanged), even if every bigger candle is incomplete (fixes the risk of wrongly suppressing it). With a preceding gap, the `destination_case` is order-provisional | Reconcile the case in true time order (§5) | Case stands, flagged `order_unverifiable` (duplicate rule uses it as is) |
| L7 D-1 at re-plan | **OPE** | as L5 | – | – |
| L2/L3 records | OPE | unchanged | – | – |
| L8 zone break → BROKEN | **SC (close)** | H1 not close-known or missing → `pending_evidence{rule:"zone_break", tf:"1h", candle}`. No status change. Authorisation refuses | Decide; if beyond → BROKEN at decision, window counted from that candle | OR5-D1 |
| L9 close-back → ACTIVE | **SC (close)**. Restores authorisation, so it is the *unsafe* direction today | pending. A missing/close-unknown hour inside the window is "window not verifiable" | Replay the BROKEN machine in time order over close-known hours | OR5-D1 (recommend: stays BROKEN; ends by L10/L12/L5) |
| L10 break held → INVALIDATED | **SC (close, absence)** | pending if any window hour is not close-known or is missing; the window is counted over **expected** hours, not stored ones | Decide | OR5-D1 |
| L11 closed beyond/reclaim/sweep | SC (records) | record with "(n/m parts, close unknown)" or skip; flag not set from an unknown close | normal | – |
| L12 structure break | **SC (close)** | H4 not close-known or missing bucket → pending. Enumerate **expected** H4 buckets after `h4_checked_until` (F3) | Decide (may end INVALIDATED at decision time) | OR5-D1 |
| L13 D-21 retirement | **SC (map)** | §4: deferred until the previous daily (and on the week's first rollover the previous weekly) exists; after expiry only the previous-day-derived members are judged | Decide | §4 |
| L14/L15 update / supersession | SC (plan) | No re-plan is taken as superseding while the rollover is pending (§4). Otherwise unchanged: a plan from incomplete inputs supersedes only a *published* opportunity. Recommend recording `basis_incomplete` on the successor (OR5-D6) | normal | – |
| L1/L22 creation, successor | SC (plan) | Allowed (observe-only publication), but tagged `basis_incomplete` when the latest H1/H4/D1 used is not close-known/complete or the level map lacks the previous daily. While tagged it does not authorise (OR5-D6) | tag cleared at the first re-plan on complete inputs, recorded | tag persists → never authorises |
| L16 duplicate re-arm | SC (absence) | missing hour = no re-arm (unchanged, conservative) | normal | unchanged |
| L18–L21 D-25 | touch = **OPE** (test), re-arm = **SC (absence, range-complete)** | §3: missing hour ⇒ uncertain (new); incomplete clear ⇒ uncertain (unchanged) | `_reconcile_uncertain` | OR5-D3 |
| L25 catch-up | fail-closed already | add: missing H1/H4 bucket after the tracker's checkpoint ⇒ refuse | – | – |

**Pending-evidence record (new, additive):** `rec["pending_evidence"] = [{"rule", "timeframe", "candle_start_utc", "parts",
"expected", "final_part": bool, "provisional_value", "found_utc", "status": "open"|"decided"|"unavailable", "decided_utc",
"outcome"}]`. Events: "pending evidence" (found), "evidence decided" (outcome). Reading points: `stp/authorise.py
unreconciled` (86-97) adds "STP pending evidence: …"; `planner/review.py blocked` (33-46) lists it as D-R1. No expiry (H16).

**Where to evaluate:** a new `_decide_pending(now)` called in `run()` right after `_reconcile_gaps` (`opportunities.py:798`).
It re-reads each pending candle by `store.get(tf, start)` (rebuilt candles replace in place, `rebuild_incomplete`,
`builder.py:82-102`) and replays in time order: first the H1 items (break machine), then H4, per opportunity. The live
loops `hourly()` (634) and `four_hour()` (684) call `close_known` first and enqueue instead of deciding.

### 2.4 IG-has-none registry (new; prerequisite for every "never recoverable" rule)

`run_gap_fill` (`history_fill.py:331-361`) knows which asked slots IG did not return. Persist them in
`data/candles/<PAIR>/ig_unavailable.csv` (slot, asked_utc, request range, how), alongside gaps.csv, append-only.
`planner/gaps.py` gains `unavailable(settings, store, gap)`: every still-missing slot is in the registry. A gap whose
missing slots are all registered becomes `status: "unavailable"` (event "data gap unrecoverable"). It does not become `reconciled`.
For the 29–30 Nov incident the registry can be seeded once, owner-approved, from the recovery evidence
(`incident_20261130/recovery/out`, ROLLOVER_VALIDATION #1 lists the 22 slots: 8 Sunday, 14 Monday).

---

## 3. Uncertain hours (R3)

**Today.** Every counting path iterates **stored** hourly candles only (`lineage.py:104-105 _hours`):
- live counting: `run()` reads `store.read_range("1h", validated, h1_end)` (`opportunities.py:811-814`) → `hourly()` →
  `_count_lineages` (550-558) → `count_hour` (`lineage.py:83-101`). `through_utc` jumps over any missing hour at the
  next stored one (`lineage.py:100`);
- seeding: `seed_tests` → `last_rearm_before` (108-120) and the forward count (144-146);
- rejoin: `count_gap` (150-164), from `_new_opp` (`opportunities.py:313-314`) and `_apply_lineage_map` (603). Here the 0000-17 empty
  hours were skipped (Mon 00:00–10:00 were never built until 18:43, F4);
- authorisation: `test_number` (167-190).
Incomplete clear hours **are** marked uncertain (`lineage.py:97-99`). Incomplete touching hours are correct (F5).

**Design.**
1. `expected_hours(settings, start, end)`: the 1h buckets (`Boundaries.bucket("1h", slot)` over `MarketHours.open_slots`)
   with `expected_parts > 0`, in order.
2. `hours_with_missing(store, start, end)`: merges stored candles and `Missing(start, end)` markers in time order (one
   helper used by `_hours` callers).
3. `count_hour` gains a branch for `Missing`: append `start` to `tests["uncertain"]` and record
   `tests["uncertain_basis"][hour] = "missing"`, or `"incomplete n/m"` for the existing branch (additive dict). `through_utc`
   advances as before. A missing hour is uncertain **whether armed or not**: armed, it may hide a test; unarmed, a re-arm.
4. Apply it in all four paths. In `run()`, the hourly loop iterates `hours_with_missing(validated, h1_end)`. `hourly()` itself
   skips `Missing` except to count expected hours for the break window (L10). `_count_lineages` receives the marker.
5. **Reconciliation is unchanged:** `_reconcile_uncertain` (`opportunities.py:426-459`) already looks the hour up with
   `store.read_range("1h", hs, hs+1h)` and acts once it is `complete`. It needs the bucket to be **built**, so D-8
   (`build_due` cannot build buckets missing inside the store, `builder.py:62-65`) is a hard dependency. Without D-8 the
   hour stays uncertain. The in-gap path (399-415) already handles `uncertain` entries. Authorisation and review block automatically
   (`authorise.py:93-94`, `review.py:39-40`), because they read `tests.uncertain`.
6. `seed_tests`: hours after the found re-arm that are missing → uncertain. `last_rearm_before` already demands complete.
7. `test_number` (authorisation): if a missing hour lies between `through_utc` and the rejection hour, refuse
   ("D-25 hour missing"), mirroring the 5m `unseen` rule (`authorise.py:133-159`).

**Direction of the error (for OR5-D3):** a hidden re-arm-then-touch can only make the recorded count **lower or equal**.
A hidden touch while armed is absorbed by the next recorded touch (same number). An understated number reuses a key ≤ n, which rule 11 refuses
if consumed. So uncertainty can cause refusals, not a double trade. RECOVERY_VALIDATION R3 reached the same conclusion. After
the first **complete** re-arm that follows the uncertain hour, the next test gets n+1, which no trade can have consumed
(consumed keys ≤ n). This gives a safe, bounded way to settle unrecoverable hours (OR5-D3 option b).

**Live example.** 0000-17 has `uncertain: ["2026-12-01T06:00:00Z"]`: the 06:40 5m was lost at the 06:44:53 restart (D-11), and
1h 06:00 is 11/12 with the final slot present. It is recoverable if IG has 06:40, and it blocks 0000-73 and 0800-77 now. 0400-38 has
07:00/10:00/11:00 Mon (IG none) followed by a complete re-arm at 12:00 Mon, so it would clear under OR5-D3(b).

---

## 4. Midnight sequencing (D-10)

### 4.1 Exact path today

1. The stream finishes the 23:55 5m candle → `PriceFeed.on_candle` (`feed.py:201-220`) → `add_five_minute` (222-240) →
   `store.add` → `build_due(..., also_for=23:55)` (233; `builder.py:34-79`).
2. `build_due`, 1d bucket Mon 00:00–Tue 00:00: 274 parts < 288 expected, `moved_on` false (latest five 23:55 < end),
   `now < end + 300 s` → **wait** (`builder.py:69-72`). 1h 23:00 and 4h 20:00 are complete → built.
3. `after_new_candle(now)` (`feed.py:240`) runs, in order, `LevelsUpdater` (`levels/current.py:192-219`: "previous day's daily
   not stored: no pivots", lines 86-93), `StatesUpdater`, then `PlannerUpdater` (`service.py:263-275`, `keeper.py:539-564`). The
   planner starts a subprocess `python -m planner run` (`planner/__main__.py:80-95`).
4. `OpportunityKeeper.run` (`opportunities.py:793-840`): `rollover = last_replan_uk_day not in (None, uk_day)` (808-809).
   1h end 00:00 > validated → hourly checks (811-814) → 4h checks (815-822) → `replan(now, rollover=True)` (823) → `_plans`
   → `plan_at` builds **its own** level list (`assess.py:634`), with no daily pivots → `rollover()` (697-712) retires the four
   Monday-level opportunities → new 0000-73 (775) joins lineage 0000-17 → `last_replan_uk_day = 2026-12-01` (825). The
   re-plan is done for the day.
5. 00:05:00: 00:00 5m stored → `moved_on` → 1d built (274/288) → levels with pivots. The planner runs, but there is no new hour and no
   rollover, so no re-plan and nothing revisits 0000-73.
6. There is **no data_fresh gate** on the re-plan or the rollover (F11). The 30 Nov "deferred" Monday rollover was only the
   absence of planner runs. It then ran at 12:00:04 on a 3/36 Sunday daily (D-5).

### 4.2 Builder option (D-10 a): build at the boundary when the final slot is stored. **Recommended first.**

Change `builder.py:70`: `moved_on = (latest_five ≥ e) or (store has the bucket's final expected 5m slot)`. Rationale: the
stream only ever delivers the *current* 5m candle, so once the final slot is stored no earlier missing part can still arrive
live. Only a gap fill can supply it, and `rebuild_incomplete` (`builder.py:82-102`) already rebuilds then. Effects:
- 1 Dec: the daily is built at 00:00:00 from the same 274 parts (identical OHLC), *before* `after_new_candle`. Levels and the
  00:00:03 STP plan then see Tuesday's pivots. R1 13084.6 would have been in the map for 0000-73's place.
- 1 Dec 06:00 hour: built at 07:00:00 (final 06:55 present) instead of 07:05. 0705-76's timing changes.
- The wait remains for the case where the **final** slot is late or missing, i.e. a real outage at the boundary. That is where §4.3 applies.
- Also add a late-part rebuild in `build_due`: when `also_for` lands in a stored bucket that is incomplete and the
  stored parts now exceed `parts`, call `store.replace_with_fuller` (today it only warns, `builder.py:37-39`). Rare
  (the final slot arriving after `e + wait`), but it closes "build immediately, rebuild on late parts".
- Risk: this changes candle timing for every consumer, strategies included (positive: pivots at 00:00, not 00:05). It needs the
  D-8 interplay test (no build over `archive_22h_layout` overlaps, `builder.py:62-65` unchanged).

### 4.3 STP rollover deferral (D-10 b) and controlled revalidation (D-10 c)

**Readiness predicate** `rollover_inputs(now)`: the previous trading day's 1d candle (`levels/current.py:60-69
previous_trading_day`) is stored with `end ≤ now`. On the week's first rollover the last finished 1w is also needed (weekly levels,
`zones.py:108-117`). Quality follows D-5: if the owner adopts D-5(a), a daily below the threshold counts as "no pivots", i.e. not ready.

**Run changes** (`opportunities.py:807-825`):
1. If `rollover` and not ready, and `now < day_start + planner.rollover_wait_minutes` (proposed 10 = the 300 s late wait
   plus one candle):
   - run the 5m checks, the hourly checks and the 4h checks as usual (they are evidence-driven, not map-driven) and set `validated_h1_end`/`h4_checked_until`;
   - **do not** call `replan` or `rollover()`, and **do not** set `last_replan_uk_day`;
   - set `state["rollover"] = {"pending_since", "waiting_for": "1d Mon 30 Nov" [, "1w …"]}`, append "rollover deferred"
     once, and add a `not_current_reasons` entry, so authorisation refuses (`authorise.py:197-200`). No new opportunity can be published from a
     map without the day's pivots.
   - At the next run the existing trigger (`h1_end > validated or rollover`, line 810) fires again because `last_replan_uk_day` is
     still yesterday. The hourly loop is empty (`validated == h1_end`) and the re-plan runs as soon as the predicate holds.
2. If not ready and the wait **expired**: run the rollover **provisionally**:
   - `rollover()` retires only members whose source is the previous trading day's daily candle (daily pivot, daily R/S,
     previous day high/low: zone member families from `zones.py:80+`). These are superseded at every rollover whatever the new values. It
     **does not** conclude "gone" for other `daily_or_weekly` members (historical daily swings, weekly levels) while the map is
     incomplete. For those it records `pending_evidence{rule:"rollover_levels"}`;
   - new opportunities from that re-plan carry `basis_incomplete: "rollover without the previous daily"` (do not authorise);
   - `state["rollover"] = {"provisional": true, "basis": …}`, and `last_replan_uk_day` is set (no repeat re-plan).
3. **Controlled revalidation (event-only, no reopen).** On the first run after the provisional rollover where the predicate holds,
   or whenever that day's previous daily is rebuilt (gap fill: `parts` increased, detectable by comparing the
   `(parts, prices)` recorded in `state["rollover"]`), call `revalidate_levels(now)`:
   - build the full level map (`levels.current.build` + `zones.level_map`, as `assess.py` does);
   - for each **tracked** opportunity (not ended ones): list fixed daily/weekly members no longer in the map, and new
     daily/weekly levels lying inside its zone that are not in its identity (0000-73 ← R1 13084.6). Append "levels revalidated"
     with both lists. **No status change, no identity change, no new opportunity from revalidation itself;**
   - clear `basis_incomplete` and the rollover `pending_evidence` when nothing is missing. If a fixed daily/weekly member is gone, keep
     the opportunity non-authorising ("basis changed at revalidation") under OR5-D4. Recommended: (a) apply D-21 forward,
     i.e. INVALIDATED "structural levels changed (revalidation)", because it is the same conclusion the rollover would have reached with
     the complete map, and the opportunity is still live, so nothing is reopened. Event-only + non-authorising is the alternative;
   - ended opportunities retired by a provisional rollover: if the full map shows the "gone" member actually still present,
     append "ending basis not confirmed" (§5). The ending stands.
   - Then the regular next re-plan proceeds. Proposals with the extended identity still create a parallel opportunity
     (FC-05 unchanged; F8). Whether revalidation should rewrite identity to stop the parallel duplicate is OR5-D5 (recommend: no;
     the lineage already protects keys).

**Interaction with D-21.** Deferral keeps the rule as approved: it is evaluated once, at the 00:00 UK re-plan, on the complete map.
Provisional mode narrows it to the members certainly superseded. Revalidation completes it. On 1 Dec the four
Monday-level retirements (1800-69, 1905-70, 2000-71, 2100-72) remain identical under every variant, because they rest on Monday's daily
pivots/PDL, which change at any rollover. ROLLOVER_VALIDATION #3 matches this.

**Where builder (a) and deferral (b) meet:** with (a) the deferral almost never triggers (only a missing final slot at the
boundary). (b)/(c) remain needed for outages spanning midnight (30 Nov) and for daily rebuilds after a gap fill.

---

## 5. Reconciliation of past endings based on incomplete evidence

Principles (OR-5 and the Phase 2 guarantees, `planner/gaps.py:13-17`, `review.py:19-21`): correction **events only**, the ending,
its time and every recorded event stand, nothing is reopened, no order or delayed entry, no rewrite.

1. **Record the basis at the ending (new, additive):** `_retire` (`opportunities.py:178-205`) writes on the lineage member an
   `ending_evidence = {rule, timeframe, candle_start_utc, parts, expected, close_known, value}` for L8–L13 endings. It also copies
   `data_gaps` and `pending_evidence` (it copies gaps today only when present, 193-196).
2. **Extend `_reconcile_ended`** (461-500) from destination classification to the ending basis:
   - once `ending_evidence.candle` is close-known/complete in the store, re-evaluate the rule. A different verdict appends
     "ending basis not confirmed" (`was`, `recovered`, candle parts) and sets `member.basis_corrected`. `effective_status` is
     unchanged (only COMPLETED drives the duplicate rule);
   - **true-order replay of gap candles** (fixes F10 for ended and live records): evaluate the recovered 5m candles from the gap
     start against the state **as it was at the gap start** (store `status_at`/`ever_active_at` in the gap record when it is
     opened, `opportunities.py:351`). Use the first observed event in time order. If it precedes the recorded ending or activation and changes
     the `destination_case` → "classification corrected" (as today). If it shows the opportunity would have ended **before** the
     recorded ending for a different reason (2200-65: destination at 22:05 before the 00:00 structure break) → "ending basis
     corrected: destination reached before entry at …". The ending status here (INVALIDATED) stands; `destination_case`/
     `effective_status` follow the corrected case;
   - for gaps containing **unavailable** slots: replay the available candles up to the first unavailable slot (positive events found
     are evidence). After that slot, positive events are marked `order_unverifiable`. Today `filled()` requires every slot
     (`gaps.py:49-51`), so nothing is replayed at all.
3. **Live records (not ended):** the same true-order replay in `_reconcile_gaps`. A destination found in the gap before a recorded activation ends
   the opportunity **now** with the corrected case (forward ending, events added; the earlier "active" event is not rewritten,
   an "activation superseded by recovered evidence" event is appended).
4. **One-off for the incident (owner-approved, recorded, event-only):** 2200-65 gets an "ending basis corrected" event citing
   `archive_rebuilt/4h/2026-11-29.csv` (3/36, close 13087.8) vs the store (28/36, 13094.7), plus the recovered 22:05
   destination (F2). Its ending stays INVALIDATED and its lineage (0000-37) is unchanged. 1430-64: no basis correction (D-21, R2 is
   designed behaviour). No historical orders: authorisation was off, and the design never derives an order from a correction.

---

## 6. Risks, migration, acceptance tests, incident replays

### 6.1 Risks
- **More fail-closed time:** pending evidence and uncertain missing hours block STP authorisation longer, and permanently under IG-none
  unless OR5-D1/D3 settle it. Authorisation is off today, so the effect is on future gated strategies.
- **Ordering corrections change `effective_status`**, and through it the duplicate rule (`opportunities.py:251`), in both directions (more
  or fewer publications). Mitigation: only from complete or recovered evidence, always evented.
- **Builder change** affects every consumer's candle timing (strategies' pivots at 00:00, hourly at :00 after a mid-hour gap).
  Mitigation: complete days are unchanged, plus a byte comparison on stored history.
- **Deferral** leaves STP not current for up to `rollover_wait_minutes` after midnight (Asian session; observe-only today).
  Deferring past 01:00 must not skip the 01:00 hour; it cannot with the 10-minute cap.
- **D-8 dependency:** without it, missing buckets inside the store are never built, so pending/uncertain never resolve (F3/F4).
- **State-machine complexity:** the BROKEN window replay over pending hours and parallel same-lineage opportunities (F8) need explicit
  tests. `_slot` reuse (`opportunities.py:167-174`) must stay single-threaded (the lock is `planner/__main__.py:85-90`).
- **Performance:** expected-bucket enumeration per run is O(hours since checkpoint). `_reconcile_ended` already loops over
  lineages every run; unavailable-gap closure stops repeated `missing_fives` calls on dead gaps.

### 6.2 Migration of live records (all additive; no rewrite of `recommendations.jsonl`, `issued.jsonl`, lineage map)
- M1: new optional fields (`pending_evidence`, `uncertain_basis`, `ending_evidence`, `state.rollover`, gap `status:"unavailable"`,
  `status_at`). Loaders default them (`_load`, `opportunities.py:121-143`). The single tracker ignores them.
- M2: seed `ig_unavailable.csv` from the 29–30 Nov recovery evidence (22 slots) and 1 Dec 06:40 if IG confirms none. Then
  the 1430-64/2200-65 member gaps → "unavailable" (events).
- M3: lineage 0400-38 uncertain 07/10/11 Mon → `uncertain_basis "incomplete 9/12…"`, and per OR5-D3 either stays blocked or
  is settled by the 12:00 complete re-arm (event).
- M4: tracked 0000-73 → one "levels revalidated" event listing daily R1 13084.6 inside its zone (event only).
- M5: 2200-65 one-off basis correction (§5.4).
- M6: do **not** retro-scan `count_gap` history for skipped hours beyond the incident. RECOVERY_VALIDATION R3 showed 0000-17's count
  unchanged on the recovered store. Record that as evidence.
- Deploy with STP authorisation off. Run a sandbox first pass on a copy of `data/planner/GBPUSD` (as Phase 2 did,
  `deployment_20261128/first_run_sandbox_*`).

### 6.3 Technical acceptance tests (offline; harness `tests/stp/lifecycle_replay.py` `AvailStore`)
- OR5-T01 close_known: 3/36 with final slot absent → pending, not INVALIDATED. 18/36 final absent → still pending. 28/36 final present → decided
  on 13094.7, "not a break".
- OR5-T02 a 5m destination print inside an incomplete H1/H4 ends the opportunity (OPE not suppressed).
- OR5-T03 a zone touch while H1 incomplete activates; with a preceding open gap the activation is `order_provisional` and B blocks.
- OR5-T04 BROKEN → ACTIVE refused on a close-unknown hour; decided once the hour is close-known; the window is counted over expected hours.
- OR5-T05 missing 4h bucket after `h4_checked_until` → pending. Built later (D-8) → decided (F3).
- OR5-T06 missing hour → `uncertain` (`"missing"`), armed and unarmed. Reconciled by `_reconcile_uncertain` when the bucket is built
  complete. Left for review if later tests are numbered. Never renumbers.
- OR5-T07 `seed_tests`/`count_gap`/`test_number` mark missing hours. Authorisation refuses a missing hour before the rejection hour.
- OR5-T08 true-order gap replay: destination in the gap before a later activation → corrected case, ending stands, no reopen.
- OR5-T09 unavailable registry: a gap with all missing slots registered → "unavailable", not "reconciled". Available candles replayed up
  to the first unavailable slot.
- OR5-T10 builder: final slot stored → daily built at the boundary with the same parts. Complete days byte-identical. A late final part after
  `e+wait` → rebuild with archive. No build over `archive_22h_layout` overlaps.
- OR5-T11 deferral: daily absent at 00:00 → no re-plan, "rollover deferred", not current. Daily at 00:05 → re-plan with
  rollover, D-21 applied once, `last_replan_uk_day` set once.
- OR5-T12 expiry: daily absent through 00:10 → provisional rollover retires only previous-day members, successors
  `basis_incomplete`. Daily at 00:20 → "levels revalidated" event, no reopen, no identity change. OR5-D4 behaviour for a gone member.
- OR5-T13 week's first rollover waits for the 1w as well.
- OR5-T14 no correction path writes the order journal, `trades.jsonl` or acks, or produces an idea/order (spy on `trading/`).

### 6.4 Incident replays (functional)
Stores: **as-recorded** = the current store with the 29–30 Nov files replaced by `incident_20261130/recovery/originals/*`
(5m/1h/4h/1d 29 Nov) and the 30 Nov 00:00–11:55 5m/1h/4h removed. **Recovered** = the current store. Reveal times
follow `found_utc`/build times (AvailStore). Start state = `incident_20261130/state/current.json`.

| Replay | Expected (as-recorded) | Expected (then recovered) |
|---|---|---|
| R-A 2200-65, 29 Nov 22:00 → 30 Nov 19:10 | 22:00:03 created (`basis_incomplete`: 21:55 one-price data, H1 21:00 1/12). 23:10 ACTIVE `order_provisional` (gap 22:05–23:05). 12:00:04 gap 23:10–11:55. **4h Sun 20:00 3/36 → pending, not INVALIDATED.** 4h Mon 00:00/04:00 and 1h 00:00–10:00 missing → pending/uncertain. Never authorising | 18:43–19:08: true-order replay of 22:05–23:05 → the 22:05 candle reaches 13095.7 → ended now, INVALIDATED "destination reached before entry" (case `after_zone_at_or_before_creation`), activation superseded (event). Sun 20:00 4h decided "not a break" (event). No order. (Had the destination not been there: Mon 00:00 4h close 13083.9 → structure break decided at recovery.) |
| R-B 0000-17 uncertain hours, 30 Nov 12:00:04 rejoin (1200-66) | `count_gap` records Mon 00:00–11:00 (and any other missing hour since `through_utc`) as uncertain `"missing"` → 1200-66 non-authorising | After the hand build/D-8: `_reconcile_uncertain` → touch/no change per RECOVERY_VALIDATION R3 (count unchanged; 12:00 complete re-arm) → cleared, events only |
| R-C midnight, 30 Nov 23:50 → 1 Dec 01:05 | Builder (a): 1d built 00:00:00 274/288 identical; 00:00:03 plan map has Tuesday P/R1–R3/S1–S3/PDH/PDL; the four Monday-level retirements identical; the 0000-17 place's zone lists R1 13084.6 if it covers 13084.6. Without (a), with (b): 00:00:03 "rollover deferred", not current, no 0000-73. 00:05:01 rollover re-plan as above. With expiry forced: provisional at 00:10, revalidation event at the daily's arrival naming R1 13084.6 for the provisional successor | complete days unchanged (also replay a normal midnight, e.g. 26→27 Nov, byte-identical events) |

Functional acceptance: the reviewer accepts R-A/R-B/R-C. STP authorisation stays off throughout. The next gap-day morning's first plan lists the new
daily pivots.

---

## 7. Decisions for the owner

| ID | Question | Options | Recommendation |
|---|---|---|---|
| OR5-D1 | A structural close that IG can never supply (unavailable final slot or missing bucket) | (a) pending forever: never authorises, still ends by other rules; (b) settled by the next close-known candle of the same timeframe on the safe side, evented | (a), consistent with D-R1. Re-examine after the first live case |
| OR5-D2 | Activation/destination with `order_unverifiable` (unavailable slot before it) | (a) stands, never authorises; (b) stands, authorises once a later complete re-arm/test occurs | (a) |
| OR5-D3 | Unrecoverable uncertain D-25 hours | (a) block the lineage indefinitely (today); (b) cleared at the first complete re-arm after the hour (proof §3: understatement only) | (b). Unblocks 0400-38 |
| OR5-D4 | Revalidation finds a fixed daily/weekly member gone | (a) D-21 applied forward (INVALIDATED, live only); (b) event-only, non-authorising | (a) |
| OR5-D5 | Revalidation rewrites identity to absorb new in-zone levels (avoid 0800-77-style parallels) | yes / no | no (FC-05 unchanged; the lineage protects keys) |
| OR5-D6 | Opportunities created on incomplete inputs (`basis_incomplete`) | publish and block / publish freely (today) / do not publish | publish and block until a re-plan on complete inputs |
| OR5-D7 | Build order | builder (a) first (small, removes 1 Dec), then the IG-unavailable registry + D-8, then pending evidence + uncertain missing hours, then deferral/revalidation, then the reconciliation extensions | as listed. Phase 2 review route for the lifecycle parts (D-6, D-10 b/c) |
