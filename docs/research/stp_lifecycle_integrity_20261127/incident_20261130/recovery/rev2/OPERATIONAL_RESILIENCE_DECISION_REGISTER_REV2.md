# Operational resilience decision register, revision 2 (1 Dec 2026)

**Supersedes** the solutions in `../OPERATIONAL_RESILIENCE_DECISION_REGISTER.md` (commit `013e498`) for D-1 to D-11.
- That file stays authoritative for the D-12 installation detail.
- The design is in `OPERATIONAL_RESILIENCE_ARCHITECTURE_REV2.md`; §-references below point there.

**Status:**
- D-12 was installed on 1 Dec at 07:21 UTC.
- D-1 to D-11 are not implemented.
- The twelve findings are accepted as the workstream's basis by the initial independent review. The solutions await the
  owner's decisions below.

## 1. Findings, review response and work packages

| ID | Finding | Review | Revision 2 response | WP | Route | Status |
|---|---|---|---|---|---|---|
| D-7 | Tests write production logs; no isolation from data, config, credentials or broker | **OR-1** | Moved **first**. Seven isolation layers: temp root before collection; whole-run file, credential and network guards; subprocess guard; log hygiene; hook refuses `/opt/autobot` (§3.1). Source of the `history.log` writes identified (`test_long_history` via `pretend()` and `setup_logging`). | WP-1 | code review | pending |
| D-3 | "Connected" shown without prices | OR-2 | The detector is separate from the guard and from recovery. Wall-clock `status.json` with a `feed` block. Ready check "prices arriving" (§3.2 B). | WP-2 | code review | pending |
| D-1 | Silent stream not detected or recovered | OR-2 | Per-phase thresholds; **Sunday not exempt** (stale at 1800 s, REST probe earlier). RecoveryController with a bounded, non-blocking ladder and caps (§3.2 D). | WP-2, WP-4, WP-7 | code review | pending |
| D-2 | Stream not renewed after a REST re-login | OR-2 | Renewal at boundary + 20 s, then backfill (§3.2 D) | WP-7 | code review | pending |
| — | Position management stops with the feed (new from the investigation) | OR-2 | Wall-clock reconcile; REST time-based exits during an outage only (§3.2 E) | WP-4, WP-5 | code review + **OR2-D5** | pending |
| D-11 | A restart across a 5m boundary loses the candle | OR-3 | Stream started before trading; start-up catch-up through the pipeline (§3.3 C) | WP-8 | code review | pending |
| D-8 | `build_due` skips missing aggregates inside the store | OR-3 | `build_missing` at pipeline step 6 (§3.3 B) | WP-8 | code review | pending |
| D-9 | No supported replace operation | OR-3 | `history_fill replace`, offline, lock-proven (§3.3 D) | WP-8 | code review | pending |
| — | Concurrent writers and duplicate sessions possible (new) | OR-3 | Cross-process IG session lock in `IGClient.login`, store lock, PID-aware temp cleanup, IG-unavailable registry (§3.3 A) | WP-3 | code review | pending |
| — | Index-based analyser and strategy stepping breaks on inserted candles (new) | OR-3/OR-4 | Mandatory rebuild at pipeline step 7; `store_epoch`/`replay_epoch` (§3.3 B) | WP-8 | code review | pending |
| D-4 | Entries straight after a long gap | **OR-4** | Not time-based. Per-strategy admission: (a) reconstructed, or (b) continuous resolved candles per dependency, from the measured look-backs (§3.4 A) | WP-6 | code review | pending |
| D-5 | Pivots from an incomplete daily | **OR-4** | Investigated and quantified over 105 Mondays (`evidence/pivots/REPORT.md`). **No convention or threshold selected.** Provenance reporting can be built now; convention and policy only on the owner's decision (§3.4 B) | WP-9a, WP-9b | code review + owner | pending; owner decision |
| D-6 | STP terminal decisions on incomplete candles; empty hours skipped | **OR-5** | Observed price events kept, structural conclusions wait for close-known evidence (`pending_evidence`); uncertain missing hours; time-ordered reconciliation; correction events only (§3.5 A–C, E) | WP-11 | **Phase 2 review** | pending |
| D-10 | Midnight consumers before the daily exists | **OR-5** | Builder fix first (final slot means moved on); STP rollover deferral with bounded wait; event-only revalidation (§3.5 D) | WP-10a, WP-10b/c | code review (a); **Phase 2 review** (b, c) | pending |
| D-12 | OS updates restart services in market hours | — | Unchanged | WP-0 | owner sudo | **installed 1 Dec 07:21 UTC**; Wed 2 Dec PID check; Sat 5 Dec reboot |
| PP | 21 local commits and untracked files before the reboot | **Production preservation** | All 21 commits are already on GitHub on other branches (`695cfed` is an ancestor of `origin/stp-lifecycle-integrity`). Six untracked research files exist nowhere else. Proposal P-1 to P-4 (`../PRODUCTION_PRESERVATION_PROPOSAL.md`). | — | owner | pending decision before Sat 5 Dec |

## 2. Outstanding owner decisions

The recommendations are Claude's. "None" means the owner chooses without a recommendation.

### General
| ID | Decision | Options | Recommendation |
|---|---|---|---|
| G-1 | Development base for the operational packages | `695cfed` (production) / Phase 2 review tip / after Phase 3 | `695cfed`, a new branch `operational-resilience`; rebase later as approved |
| G-2 | Merge order with Phase 2 and Phase 3 (WP-11 and WP-10b/c touch the same planner files) | operational first / Phase 3 first / per package | operational WP-1–WP-10a first; STP packages after the Phase 2 reviewer's decision, rebased on the approved base |
| G-3 | Accept the WP sequence and "one trading week of observation between behaviour-changing steps" | accept / amend | accept |
| G-4 | Every package behind its own switch, default off, deployed in the weekend window only | accept / amend | accept |

### OR-1 Test isolation
| ID | Decision | Options | Recommendation |
|---|---|---|---|
| OR1-D1 | Tests that read production data (about 16 modules) | (a) freeze inputs into committed fixtures / (b) opt-in marker reading a copy | (a) |
| OR1-D2 | The hook refuses to run the suite in `/opt/autobot`; commits are made from worktrees only | yes / no | yes |
| OR1-D3 | Production-code seam: `ig/secrets.py` honours `AUTOBOT_ENV_FILE` (no runtime effect when unset) | yes / guards only | yes |
| OR1-D4 | Clean up the test-polluted production files (`logs/history.log*` test lines; `data/records_test_junk_20261108`) | archive and annotate / leave | archive and annotate, after WP-1, with approval |

### OR-2 Feed health and recovery
| ID | Decision | Options | Recommendation |
|---|---|---|---|
| OR2-D1 | Phase windows and thresholds (§3.2 B table; recovered 300 s; repeat 30 min) | accept defaults / amend | accept; review after WP-2's observation week |
| OR2-D2 | REST `/markets` probe while SUSPECT or worse, at most once a minute (non-history allowance) | yes / no | yes |
| OR2-D3 | Recovery caps: 6 reconnects an hour; 3 re-logins a day; 300 history points per episode; 600 a day automatic | accept / amend | accept |
| OR2-D4 | Automatic backfill by the service within the caps, or plan-and-alert only (owner runs the fill) | automatic / plan only | automatic within the caps |
| **OR2-D5** | Position management during a feed outage. This changes *when* management runs, not its rules. | (a) wall-clock reconcile + REST time-based exits only (20:30, news, retries) / (b) wall-clock reconcile only / (c) none | (a). Path-dependent exits are never evaluated on REST samples. |
| OR2-D6 | SUSPECT refuses new entries (fail closed) | yes / only STALE | yes |

### OR-3 Candle recovery
| ID | Decision | Options | Recommendation |
|---|---|---|---|
| OR3-D1 | Cross-process IG session lock: CLIs refuse while the service runs, so `gap-go` needs the service stopped or the service's own recovery | accept / amend | accept |
| OR3-D2 | IG-unavailable registry, and the one-off seed of the 22 slots of 29–30 Nov from the recovery evidence | registry yes or no / seed yes or no | yes / yes |
| OR3-D3 | `replace` CLI scope: offline only, typed confirmation, archives | accept / amend | accept |

### OR-4 Analyser and pivot integrity
| ID | Decision | Options | Recommendation |
|---|---|---|---|
| OR4-D1 | Admission gate shape | per strategy / global | per strategy |
| OR4-D2 | IG-has-none policy: registered empty slots count as continuous for runs of at most K slots | K = 3 / other K / never | K = 3 |
| OR4-D3 | Required candle counts | adopt the analytical counts now, tighten after a gap-injection study / study first | adopt now, study in parallel (committed evidence) |
| OR4-D4 | Telegram alert while reconstruction (a) is pending | yes / no | yes |
| OR4-D5 | Session strategies refused when their session window has unresolved missing candles (admission, not strategy logic) | confirm it is admission / treat as a strategy change for separate approval | owner to confirm |
| **OR4-D6** | Monday pivot convention: A Sunday daily (current) / B Friday only / C Friday + Sunday / first verify on IG's chart which daily IG uses | none; evidence in `evidence/pivots/REPORT.md` | **none.** A stays until decided. |
| **OR4-D7** | Pivot completeness policy: report only / refuse below an owner-chosen completeness / refuse only when the final slot is missing | none; Sundays are routinely 28–34 of 36 | **none.** WP-9a (report only) can be built meanwhile. |

### OR-5 STP lifecycle (Phase 2 review)
| ID | Decision | Options | Recommendation |
|---|---|---|---|
| OR5-D1 | A structural close IG can never supply | (a) pending for ever, non-authorising, still ends by other rules / (b) settled by the next close-known candle on the safe side | (a) |
| OR5-D2 | An event whose order cannot be proven (unavailable slot before it) | (a) stands, never authorises / (b) authorises after a later complete re-arm | (a) |
| OR5-D3 | Unrecoverable uncertain D-25 hours | (a) block the lineage indefinitely (today) / (b) clear at the next complete re-arm | (b); unblocks 0400-38 |
| OR5-D4 | Revalidation finds a fixed daily or weekly member gone | (a) D-21 forward: INVALIDATED, live only / (b) event only, non-authorising | (a) |
| OR5-D5 | Revalidation rewrites identity to absorb new in-zone levels | yes / no | no |
| OR5-D6 | Opportunities created from incomplete inputs | publish and block / publish freely (today) / don't publish | publish and block |
| OR5-D7 | STP build order | builder → registry and D-8 → evidence model → deferral and revalidation → reconciliation extensions | as listed |
| OR5-D8 | One-off additive migration events: 2200-65 (destination before entry), 0000-73 (built without Tuesday's daily levels) | yes / no | yes, at WP-11 deployment |
| OR5-D9 | Rollover wait before a provisional rollover | 10 min / other | 10 min (the 300 s late wait plus one candle) |

### Production preservation, before Sat 5 Dec
| ID | Decision | Options | Recommendation |
|---|---|---|---|
| PP-1 | Local bundle of all refs, plus the untracked files and worktree diffs, to `~/backups/pre-reboot-<date>/` (no sudo, no GitHub change) | yes / no | yes; Claude can run it on approval |
| PP-2 | Annotated tag `prod-695cfed-20261201` pushed to GitHub; no branch moved | yes / no | yes |
| PP-3 | Off-host copy of the six unique untracked research files | (a) a new branch from a separate worktree, pushed / (b) the owner downloads the tarball | (a) |
| PP-4 | Fast-forward `origin/deploy-23nov` from `fc4db27` to `695cfed` | yes / no | optional; P-2 already preserves |

## 3. Dependencies (summary)

```
WP-1 ──┬─> WP-2 ──┬─> WP-6 ─────────────┐
       │          ├─> WP-9a ─> WP-9b*   │
       │          └─> WP-5* (with WP-4) │
       ├─> WP-3 ──┼─> WP-6              ├─> WP-8
       │          └─> WP-11† ─> WP-10b/c†
       ├─> WP-4 ──┴─> WP-7 ─────────────┘
       └─> WP-10a ─> WP-11†
*  needs an owner decision first (WP-9b: OR4-D6/D7; WP-5: OR2-D5)
†  Phase 2 review route
```

## 4. Risks carried by the design

| Risk | Package | Mitigation |
|---|---|---|
| Isolation breaks many tests | WP-1 | A record-only guarded run first, in a throwaway worktree; test-only fixes |
| False STALE in thin markets causes needless reconnects | WP-2, WP-7 | Per-phase thresholds; probe confirmation before RECONNECT; observation week first |
| Reconnect loop against an IG outage | WP-7 | Caps, minimum interval, FAILED state, existing exit-78 path |
| A second IG session | WP-3 | Lock inside `IGClient.login` |
| History allowance exhausted | WP-8 | Per-episode and per-day caps; registry; door checks unchanged |
| A mid-session rebuild changes the analyser state seen by open trades | WP-8 | Open trades keep their recorded state; the replay never sends; differences alerted |
| Entries suppressed too long (1h dependencies) | WP-6 | Reconstruction (a) as the normal route; alert with what is needed; per-strategy shape; pause switch independent |
| REST-driven exits differ from bar rules | WP-5 | Limited to time-based closes; owner decision OR2-D5 |
| STP evidence changes interact with Phase 2/3 code | WP-11, WP-10b/c | Phase 2 review; rebase on the approved base; switch off by default; STP authorisation stays off |
| Monday convention changes direction input on 39–46% of Mondays | WP-9b | Owner decision only; default A |
