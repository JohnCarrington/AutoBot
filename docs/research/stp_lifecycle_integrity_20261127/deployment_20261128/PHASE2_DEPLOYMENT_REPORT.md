# Phase 2 (STP lifecycle integrity) deployment report: Saturday 28 November 2026

**Status: deployed. STP authorisation OFF (Stage A, observe only). Awaiting independent review.**

Not done, as instructed: STP re-activation, Phase 3, historical financial corrections, shadow trading or shadow
deployment, and any code or configuration change beyond the approved commit and its migration.

## 1. What is installed

| Item | Value |
|---|---|
| Deployed commit | **`695cfed5bca6414df8dd92adfe8cb4153514cd27`** (the approved frozen code), `/opt/autobot` branch `deploy-23nov`, fast-forward from `fadf228` (7 commits) |
| Working tree | no tracked change; untracked files are the pre-existing research files only |
| Against GitHub | `695cfed` is an ancestor of `origin/stp-lifecycle-integrity` (`347b2b6`, fetched from GitHub); no runtime file differs between the installed tree and `347b2b6` (`git diff HEAD 347b2b6 -- . ':!docs'` empty) |
| Runtime files changed by the deployment | dashboard/static/stp/stp.js, dashboard/stp.py, orders/executions.py, orders/sender.py, planner/{gaps,keeper,lineage,migrate_lineage,opportunities,review}.py, stp/authorise.py, trading/engine.py |
| Unchanged | analyser, strategies, trade_manager, prices, ig (`git diff fadf228 HEAD` empty for each) |
| `.env` | sha256 `c414e0ff…`, **unchanged** (`STP_AUTHORISES_ENTRIES=off`, `STP_OPPORTUNITIES=on`, `STP_BIDIRECTIONAL=on`, `PLANNER_OBSERVE=on`, `ONE_SIGNAL_ONE_TRADE=on`, `TRADING=on`) |
| `config/settings.toml` | sha256 `e4f9106f…`, **unchanged** |

## 2. Timeline (UTC)

| Time | Step |
|---|---|
| 12:56 | Pre-deployment checks. Price service found stopped since 06:18:35 (owner confirmed this is intended) |
| 13:00 | The one owner-authorised IG login, read-only (price service stopped): **0 open positions**, funds 96,879.61; only activity since 27 Nov 16:00 = the two known 16:20 closes. Logout confirmed |
| 13:02–13:03 | Fresh deployment backup taken and verified; migration dry run on the backup copies |
| 14:28:14 | Owner had stopped both services; state re-checked identical to the backup |
| 14:28 | Fast-forward to `695cfed`; migration dry run in production (twice) then `--apply` with `--as-of 2026-11-28T14:28:00Z` |
| 14:30:13 | Owner started `autobot-prices` (PID 1440138) and `autobot-dashboard` (PID 1440140) |
| 14:30:25 | First tracker run: lineage map applied (once) |
| 14:31:05 | Trading ON, 0 open trades taken over; stream connected 14:31:06 |

## 3. Pre-deployment verification

| Check | Result |
|---|---|
| Market | closed (Saturday) |
| Production commit / tree | `fadf228`, clean |
| Services | prices inactive (since 06:18:35), dashboard active (since 27 Nov 12:13:51); no cron job, no other process running production code |
| IG positions | 0 (ig_check_result_predeploy_20261128_1300.json; no account number) |
| AutoBot | 0 open trades, 0 unresolved orders (state byte-identical to the Saturday 06:19 backup) |
| STP authorisation | `STP_AUTHORISES_ENTRIES=off` |
| Recovered candle store | all 1968 files match the Saturday post-fill checksums |
| Changes since Saturday maintenance | none except the three history-ledger files written by gap-go at 06:19 (expected) |
| Evidence commit `347b2b6` | documents only on top of `695cfed`; no runtime change |
| Procedures | readiness pack §9 (deploy, rollback) re-read; fast-forward possible; no untracked file collides with the deployment |

## 4. Backup

`/home/autobot/backups/phase2-deploy-20261128_130257`

| File | Content |
|---|---|
| candles-GBPUSD.tgz | the whole recovered candle store, gaps.csv and archive_rebuilt included |
| data-state.tgz | data/planner, orders (incl. stp_executions acknowledgements), records, trade_manager, trading, history, analyser, alerts, levels, news: every journal |
| code-tree.tgz, production-repo.bundle | the production code tree and the full git history (bundle verified) |
| env (600), settings.toml, PRODUCTION_COMMIT (`fadf228`), GIT_STATUS.txt | configuration |

`sha256sum -c SHA256SUMS`: all 8 OK (backup_SHA256SUMS.txt). Restore test: the candles extract to 1968 files matching
the post-fill checksums; planner, orders, records, trade_manager, trading and history extract byte-identical to
production.

## 5. Migration

| Check | Result |
|---|---|
| Deployment timestamp (`--as-of`) | 2026-11-28T14:28:00Z |
| Deterministic | two production dry runs byte-identical, sha256 `4fe08711…3ba3261e`; the applied file is byte-identical to the dry run |
| Against the reviewed map | identical except `as_of_utc` to the pre-deployment dry run (13:03), to a build as of Sun 29 Nov 21:00, and to Saturday's post-fill map: with the market closed the deployment time changes nothing |
| Ambiguous mappings | none |
| Consumed STP keys | all 10 trades' keys protected: 6 as their lineage's own key, 4 as aliases (1800-35#t1 → 1700-23#t2; 1400-44#t1 → 1700-23#t6; 1500-59#t1 → 1700-23#t9; **1200-57#t1 → 0300-56#t1**, the 12:01 duplicate) |
| Live opportunities at migration | 1700-61 → lineage 0400-38; 2200-63 → lineage 0000-17 |
| Lineage uncertainty | no uncertain hour in any lineage; `planner.review`: "No opportunity is blocked by missing or uncertain evidence" |
| Sunday-opening gaps | all remaining gaps are on or before 22 Nov, before the map's 24 Nov start: they restrict no current opportunity |
| Production state written | only `data/planner/GBPUSD/lineage_map.json` |

Applied exactly once: the tracker's state records `lineage_map_applied = 4fe08711…`, and the journal has one
"lineage map applied" event (14:30:25) with two "lineage reconciled" events (1700-61, 2200-63). It re-applies only
if the file's contents change.

## 6. Post-deployment verification (completed)

| Check | Result |
|---|---|
| Service start-up | both active, 0 restarts; store check 0 problems, 0 new gaps, 14 recorded gaps |
| IG | **one** login ("Logged in to IG" ×1), account unchanged, stream connected and subscribed; no second session (the 13:00 check had logged out) |
| Errors | none. One WARNING: the analyser's week replay differs from its live record in 4 state changes (below) |
| Lineage registry | 13 lineages in state; consumed keys and aliases equal the map's |
| Orders and trades | the order journal gained only the routine start-up `funds` and `ready` (0 open trades) lines; records, trade_manager and trading unchanged; journals append-only (prefixes byte-identical) |
| Opportunities | see 6.1: one created by the existing 00:00 UK re-plan, none reopened |
| Strategies, trade management | code unchanged; "Trading ON: 0 open trade(s) taken over"; no decision yet (market closed) |
| Dashboard | the installed code serves STP mode **Stage A, `authorises_entries: false`**, label "STAGE A — OBSERVE ONLY: STP TRACKS OPPORTUNITIES, DOES NOT CONTROL TRADING"; 1430-64 shown as Waiting, lineage 0400-38, not authorising. The stale Stage B label is gone (dashboard restarted) |
| Candle store | 1964 files unchanged; 4 files of 28 Oct compressed at start-up by the routine 30-day rule, their contents identical |

### 6.1 The first tracker run (14:30:25): the existing 00:00 UK re-plan

The tracker last ran Fri 27 Nov 22:00:03, so its first run on Saturday's UK day is the 00:00 UK re-plan
(`last_replan_uk_day` 27 → 28 Nov). It did what production's existing rule does (D-21, OD-13):

- **1700-61 (ACTIVE) and 2200-63 (WAITING) INVALIDATED**, "structural levels changed at the pivot rollover" (daily
  S1 13094.1 and previous day low 13095.7; daily S2 13081.3);
- **STP-GBPUSD-20261128-1430-64 created and WAITING**: SELL, Major zone 13084.1–13093.3, from market data to 27 Nov
  22:00. Not retrospective (created now, from closed-market data) and not a reopening.

**Same as `fadf228`.** Offline, on copies of the pre-start state, the levels and the candle store, one tracker run at
14:30:25 with each code (scripts/first_run_compare.py):
- the branch run reproduces production **byte for byte** (recommendations.jsonl, issued.jsonl, current.json);
- `fadf228` gives the same invalidations, the same creation and the same WAITING, and nothing else;
- the only differences are Phase 2's: the lineage events, and 1430-64 continuing lineage 0400-38 (whose tests 1 and
  2 are consumed by AB261126063004 and AB261126125133) instead of a lineage of its own. Its count is on test 4
  (tests at 26 Nov 03:00, 11:00, 21:00 and 27 Nov 15:00), with no uncertain hour.

With STP authorisation off, 1430-64 authorises nothing.

### 6.2 The analyser warning

`analyser_replay_differences_20261128.jsonl`: 4 differences, all on 27 Nov 12:00–12:55: two state changes found
10–15 minutes earlier in the replay than in the live record. The live analyser ran without the 12:00–12:10 candles,
recovered on Saturday; the replay has them. The analyser code is unchanged, the live record (state_changes.jsonl)
is not rewritten, and production logs such a file at other restarts (19, 24, 25 Nov). Expected.

## 7. Tests

| Run | Result |
|---|---|
| Full suite on `695cfed` (pre-commit hook) | 2924 passed, 3 skipped |
| The 3 skips | `tests/functional/test_stp_integration_20261124.py` FT_A15, FT_A16, FT_A18, opt-in (`STP_FULL_REPLAY=1`); the file is identical in `fadf228`, so unchanged from the baseline. Run with the switch: **33 of 33 passed** (full_replay_optin_tests.txt) |
| 39 targeted lifecycle tests, after deployment | 39 passed |

## 8. Pending Sunday-opening validation (from 22:00 UTC, 29 Nov)

These need live prices; none was manufactured and no test order was sent.
1. The first 5-minute and hourly candles stored; the Sunday-open gaps recorded as before (IG may send none).
2. The tracker's 5-minute and hourly checks on 1430-64 with live candles: activation, test counting on lineage
   0400-38 (test 4 onward), no new uncertain hour.
3. The first strategy decisions and ideas: gated strategies on their non-STP filters, decisions as before.
4. Any trade's execution acknowledgement (`stp_executions.jsonl`) and its trade management as before.
5. The 00:00 UK re-plan of Monday 30 Nov and the weekly level roll.
6. The dashboard's STP tab rendering in your browser (served data verified above; the page itself needs your login).

## 9. Remaining uncertainties

- The dashboard has no installed-version display; the version was verified from the checkout.
- 14 Sunday-open gaps (1–22 Nov) can never be filled; they are before every lineage's window.
- The 15:11 SELL result of the Saturday replay remains a counterfactual, not a trade.
- The 1200-57 classification correction (to after_zone) did **not** occur in production, and no "uncertain hour
  reconciled" or "classification corrected" event was written. `fadf228` never recorded the 27 Nov 12:00 hour as
  uncertain (a Phase 2 concept), so there was nothing to reconcile. 1200-57 stays INVALIDATED with its recorded
  classification; the offline reconciliation (Saturday evidence) is the record of the correction. Changing it in
  production would be a historical correction, which is not authorised.
- One gap-fill log line looked out of order on Saturday; the stored candles are verified.

## 10. Rollback (readiness pack §9)

1. You stop both services: `sudo systemctl stop autobot-prices.service autobot-dashboard.service`.
2. `git -C /opt/autobot reset --hard fadf228`.
3. To return the state exactly as well: `cd /opt/autobot && tar xzf /home/autobot/backups/phase2-deploy-20261128_130257/data-state.tgz`
   (`fadf228` otherwise ignores lineage_map.json and the Phase 2 state keys).
4. You start both services.

## 11. Evidence in this folder

backup_SHA256SUMS.txt, ig_check_result_predeploy_20261128_1300.json, lineage_map_dryrun_predeploy_20261128T1303Z.json,
lineage_map_dryrun_asof_20261129T2100Z.json, lineage_map_production_dryrun_20261128T1428Z.json,
migration_production_dryrun.txt, lineage_map_applied_20261128T1428Z.json, startup_log_20261128_1430.txt (account
masked), tracker_events_after_start.jsonl, order_journal_after_start.jsonl, first_run_sandbox_{branch,fadf228}_events.jsonl,
analyser_replay_differences_20261128.jsonl, state_sizes_{prestart,poststart}.txt, full_replay_optin_tests.txt,
scripts/ (ig_positions_check.py, first_run_compare.py).
