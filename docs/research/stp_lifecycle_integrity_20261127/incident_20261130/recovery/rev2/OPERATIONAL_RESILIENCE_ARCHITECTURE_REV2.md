# Operational resilience architecture, revision 2 (1 Dec 2026)

**Status: design and investigation only. Nothing is implemented.**
- Production is unchanged: `/opt/autobot` at `695cfed`, both services running since 06:44 (PIDs 1506924 and 1506864).
- Independent strategy trading continues on IG DEMO. STP authorisation is off. Phase 3 is on hold.
- D-12 (needrestart override) was installed by the owner on 1 Dec at 07:21 UTC and is outside this revision's scope.

**This revision responds to** the initial independent architectural review of the decision register at `013e498`
(findings OR-1 to OR-5 and Production preservation). The twelve findings D-1 to D-12 are the accepted basis of the
workstream. The solutions below are proposals; each needs the owner's decision, listed in
`OPERATIONAL_RESILIENCE_DECISION_REGISTER_REV2.md`.

| Deliverable | Where |
|---|---|
| 1. Revised architecture | §1–§3 of this document |
| 2. Updated decision register, all outstanding owner decisions | `OPERATIONAL_RESILIENCE_DECISION_REGISTER_REV2.md` |
| 3. Work-package dependencies and implementation sequence | §4 |
| 4. Technical and functional acceptance tests | §5 |
| 5. Historical incident replay requirements | §6 |
| 6. Production preservation proposal | `../PRODUCTION_PRESERVATION_PROPOSAL.md` |
| 7. Deployment and rollback approach for each package | §7 |
| Investigation evidence, file:line references | `evidence/` (OR1, OR2_OR3, OR4, OR5, `pivots/`) |

**Investigation method:**
- The code was read at `695cfed`. Logs and data in `/opt/autobot` and the incident backups were read only.
- Nothing was written under `/opt/autobot`. No test was run in production, and no IG session was opened.
- Key claims were re-checked against the code and stored candles. Examples:
  - `Trading.on_price` returns early on no new tick (`trading/engine.py:620`).
  - The stream's reconnect wait blocks the loop (`ig/stream.py:213`).
  - The `build_due` wait rule (`prices/builder.py:62-73`).
  - The 3/36, 6/36 and 18/36 rebuilds of the Sun 20:00 4h candle all closed at 13087.8; at 28/36, 13094.7
    (`archive_rebuilt/4h/2026-11-29.csv`).

---

## 1. What the investigation established (facts that shape the design)

### 1.1 Runtime structure (`evidence/OR2_OR3…` §1)
- **`autobot-prices` is a single main loop**: pump stream events, then `check()`, then `every_second`
  (`ig/stream.py:309-313`, `prices/service.py:155-182`).
  - Lightstreamer threads only enqueue events.
  - Finished candles drive levels, the analyser, `Trading.on_candle` and the planner launcher
    (`prices/service.py:271-274`).
  - Ticks drive `Trading.on_price`.
  - The STP planner is a separate niced process under a flock (`planner/__main__.py:85`).
- **`autobot-dashboard` never talks to IG.** It reads `status.json` and the store, and writes only the pause file.
- **Every new entry, live or candle-based, passes through `Trading._place`** (`trading/engine.py:321`) and then
  `decide(paused=…)` (`safety/rules.py:237-261`). This is the single admission point. A gate here changes *whether* an
  idea may be sent, never *how* a strategy forms it.

### 1.2 What stops when prices stop (OR-2's position-management concern)
- **Stops and limits are held at IG**, sent as distances (`orders/sender.py:884-901`). An open position stays protected
  by the broker with no stream.
- **But the bot's own management stops with the feed.** `on_price` returns at once when no new tick arrives
  (`trading/engine.py:620`). Candle-driven work needs finished candles. With a silent stream:
  - no forced 20:30 or news closes;
  - no profit lock, trail or ladder;
  - no `reconcile` or `_sync_ig`;
  - no `status.json` writes.
- **The reconnect wait `self._wait(wait)` blocks the main loop** (`ig/stream.py:213`). During a backoff, nothing
  else runs.
- **A live close needs no price**: it is a market order. REST snapshot reads (`GET /positions/{id}`, `/markets/{epic}`)
  cost no history points.

### 1.3 IG sessions and the history allowance
- **REST re-login** (`ig/client.py:265-275`) never renews the stream (D-2).
- **The one-session rule is enforced only inside one process** (`_login_lock`, `ig/client.py:137`). Separate processes
  can log in at the same time:
  - `history_fill gap-go` creates its own `IGClient` (`prices/history_fill.py:524`) without checking whether the service
    runs;
  - so can `long_history`, `ig/check.py` and `ig/find_market.py`.
- **The history door** (`ig/history.py:190-269`) enforces a 7000-point weekly budget, a 2000-point floor and 500 points
  per request. Its ledger is read-modify-write with no lock.

### 1.4 Candle store
- **Writes are atomic per file but not locked.** A write rewrites a whole day file (`housekeeping/files.py:20-31`). A CLI
  writing while the service runs can lose candles or `gaps.csv` rows.
- **Start-up deletes every `.tmp-*` file** (`prices/store.py:240`), including one a running CLI is writing.
- **No record keeps which slots IG has no candle for** (`history_fill.py:331-361`). The 22 IG-has-none slots of 29–30 Nov
  are indistinguishable from slots never requested, so STP PD-5 gaps over them stay open for ever.
- **Index hazard:** `StateTracker.advance` and `StrategyRunner.step` step by index into the week
  (`analyser/market_state.py:136-140`, `strategies/replay.py:217-245`).
  - Inserting earlier candles under a running process misaligns them.
  - The 30 Nov fill was safe only because a restart followed (18:45).
  - **Any recovery write needs a full rebuild of analyser and strategy state.**

### 1.5 Analyser and strategy dependencies (`evidence/OR4_analyser…`)
- **Nothing notices a gap, with one exception.** Indicators join stored candles in order, so a 13-hour hole looks like a
  weekend. The exception is the hourly Bollinger bounce, which needs 19 contiguous hours (`prices/hourly_chart.py:72`).
- **The analyser counts candles, not time.** The "emerging trend down" set at Sun 21:55 was still in force at Mon 11:55,
  because few candles had arrived. **An elapsed-time warm-up would have admitted both 30 Nov slow grind trades
  (12:15 and 12:59).**
- **The code's own warm-up convention** (2% seed weight) means an EMA of period p needs about 2(p+1) candles.
  - The analyser's features need **208 5m candles**: EMA100 compared with 12 candles earlier.
  - The hourly inputs need **104 1h candles**.
  - The longest per-strategy look-back is counter-trend rule 3, at **149 1h candles**.
- **Measured on 30 Nov** (store as it was live minus the recovered store):
  - 5m EMA21: +23.3 pips at 12:00.
  - 5m EMA100: +22.9 at 12:00, +3.4 at 20:00, +0.5 at 04:00 Tue.
  - 1h EMA50: +4.2 at 08:00 Tue.
- **The replay over the recovered store disagrees with the live record.**
  - It does not reproduce the 12:00 or 12:25 states.
  - Live and replay still differed at 18:50.
  - So the analyser's state depends on its history, and wash-out time alone does not prove recovery.
- **Session strategies don't check that their session is complete.** On 30 Nov the London range was the 11:55 candle
  alone.

### 1.6 STP lifecycle (`evidence/OR5_stp_lifecycle…`)
- **Zone touches and destination reached** are decided on stored 5m candles (`planner/keeper.py:300-341`). They remain
  valid when an hourly or 4h candle is incomplete.
- **Close-based conclusions have no completeness check:**
  - zone break, BROKEN (`planner/opportunities.py:661-670`);
  - close-back, ACTIVE (644-653). This one is unsafe because it *restores* authorisation;
  - break held, INVALIDATED (654-657);
  - 4h structure break (684-695);
  - rollover retirement (697-712), which treats "previous daily missing" as "every daily level gone".
- **A candle's close is its last part's close.** What matters for a close is the final 5m slot, not the part count.
- **2200-65's true ending was earlier than recorded.**
  - On the recovered candles, its primary destination 13095.7 was printed at 22:00–22:05 (sell high 13096.9), before
    the 23:10 activation and the structure break.
  - `_reconcile_ended` (line 486) checks only zone touches, so it logged "classification stands".
- **Reconciliation ordering defect.** `_reconcile_gaps` (373-385) replays gap candles against the opportunity's
  *current* state. A destination inside a gap that came before a later activation is booked COMPLETED instead of "before
  entry".
- **Uncertain hours.** All lineage counting reads stored hourly candles only (`planner/lineage.py:104-105`), so wholly
  missing hours are skipped.
- **Midnight, 1 Dec.**
  - 23:55 was stored at 00:00:00, but `builder.py:71` waited because the daily had 274 of 288 parts. The 14 missing
    parts can never arrive by stream, so the wait achieved nothing.
  - STP re-plans at the UK rollover without checking that the daily exists (`opportunities.py:808-825`).
  - When R1 entered the map at 08:00, the re-plan created a separate opportunity, 0800-77, in the same lineage as
    0000-73.

### 1.7 Test isolation (`evidence/OR1_test_isolation.md`)
- **Source of the `history.log` writes:**
  - `tests/technical/test_long_history.py:144-152` runs `prices/long_history.main()`.
  - Lines 389-390 of that file call `setup_logging(…, "history")` with settings from `pretend()`
    (`tests/technical/test_pairs.py:78-86`).
  - `pretend()` rewrites only the `folder =` lines, so `log_folder`, `pause_file` and `status_folder` stay production
    paths.
  - `housekeeping/logs.py:81-101` then attaches a rotating handler to the root logger and never removes it. Every later
    test logs into production `history.log`, and the handler also rotates production logs. The 30 Nov 18:40:43 rotation
    was the test's.
- **`AUTOBOT_SETTINGS` exists but no test sets it** (`config/settings_loader.py:26,851`). 15 test modules call
  `load_settings()` at import time.
- **IG secrets ignore `AUTOBOT_ENV_FILE`** and always read the real `.env` (`ig/secrets.py:41`). Only `/opt/autobot` has
  a `.env`, so a pre-commit run there could load real credentials. No test does today, but nothing prevents it.
- **The network guard (`tests/conftest.py:15-37`) works per test only.** It misses:
  - collection time and session fixtures;
  - threads still running after a test;
  - subprocesses;
  - `connect_ex`, DNS and UDP.
- **The hook runs from the committing checkout**, whose `settings.toml` holds absolute `/opt/autobot` paths. So
  worktree runs also hit production.
- **Earlier pollution:** `data/records_test_junk_20261108` (a fake deal DIAAA1, 8 Nov).

---

## 2. Architectural principles (revision 2)

1. **Test isolation comes first (OR-1).** No resilience code is built or tested until the suite provably cannot touch
   production files, real credentials or the broker.
2. **Detection, entry protection and recovery are separate components with one owner each (OR-2):**
   - the **FeedHealthDetector** observes and never acts;
   - the **EntryGuard** decides whether a new entry may be sent and never repairs anything;
   - the **RecoveryController** is the only component allowed to resubscribe, reconnect, re-login for the stream, fetch
     history or write recovered candles.
3. **Detection is never suppressed (OR-2).** Thresholds and consequences vary by market phase, including the first hour
   after the Sunday open, but evidence is always evaluated, published and alerted.
4. **Fail closed for entries, fail open for exits.**
   - Uncertainty refuses new entries.
   - Nothing in this workstream may prevent an existing position from being managed or closed.
   - IG's stops and limits are never touched.
5. **One IG session, enforced across processes (OR-2 and OR-3).**
6. **Evidence, not elapsed time (OR-4).** Recovery is proven by successful reconstruction, or by enough continuous fresh
   data per dependency.
7. **Observed price events are kept; structural conclusions wait for complete evidence (OR-5).**
8. **History is never rewritten.**
   - No ended opportunity is reopened, and no historical order is generated.
   - Corrections are additive events.
   - Candle replacement archives what it replaces.
9. **No strategy, entry confirmation, stop-loss, take-profit or trade-management rule changes.** Where a package
   touches *when* management runs (WP-5), that is called out as a separate owner decision.
10. **Every package sits behind its own switch, default off.** Deployment is in the weekend window only, and rollback is
    switch off.

---

## 3. Revised architecture by finding

### 3.1 OR-1: test isolation (D-7), WP-1

**Isolation layers**, all in the test tree plus `run_tests.sh`. No production module changes, except one optional
seam (layer 3).

1. **A temporary root before collection.**
   - Done in the root `conftest.py` via `pytest_configure`, before any test module is imported.
   - It creates a temp root and writes a settings file generated from the schema: every `_absolute_folder` or
     `_absolute_file` setting (`settings_loader.py:255-264`) is rewritten into the temp root.
   - It sets `AUTOBOT_SETTINGS` and `AUTOBOT_ENV_FILE` to the temp copies, and clears every `IG_*`, `TELEGRAM_*` and
     `FINNHUB_*` variable.
   - **Acceptance:** an assertion that every resolved path setting lies inside the temp root.
2. **A whole-run file guard**, using a `sys.addaudithook` hook for `open`, `os.rename`, `os.remove`, `shutil.*` and
   `os.mkdir`.
   - It refuses writes under `/opt/autobot` and under the committing checkout outside the temp root.
   - It refuses any read of a file named `.env` outside the temp root.
   - Violations are written to a ledger that fails the test and the run at session end, even when production code
     swallows the exception with a broad `except`.
3. **A credential guard.**
   - The test settings carry sentinel credentials (`IG_API_KEY=TEST-NEVER-REAL`, and so on).
   - `ig/secrets.py:41` must honour `AUTOBOT_ENV_FILE`. This is the one production-code seam: a test-safety fix with no
     runtime effect when the variable is unset. It needs owner approval; see OR1-D3.
   - Without the seam, layer 2 still blocks the read.
4. **A whole-run network guard**, using an audit hook on `socket.connect`, `socket.getaddrinfo` and `socket.sendto`.
   - It allows loopback only.
   - Refusals name the target: IG REST `*.ig.com`, Lightstreamer, Telegram `api.telegram.org`, Finnhub.
   - Active from `pytest_configure`, so it covers collection, session fixtures and background threads.
5. **Subprocess coverage.**
   - A `sitecustomize.py` on `PYTHONPATH` for child Python processes installs layers 2 and 4.
   - `subprocess` calls to `systemctl` or `sudo` are refused.
6. **Logging hygiene.** An autouse fixture removes any handler added to the root logger during a test.
   `test_long_history` patches `setup_logging`.
7. **`run_tests.sh` and the hook:**
   - `PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider`, so no `.pyc` or `.pytest_cache` is written into
     `/opt/autobot`;
   - a temp directory per run;
   - **the hook refuses to run the suite when the checkout is `/opt/autobot` itself** (owner decision OR1-D2). The
     suite runs from a worktree.
8. **Production-data tests.** About 16 modules read live candles, the news calendar or research stores, and 13 of them
   skip quietly if the folder is missing. Under isolation they would silently skip. Owner decision OR1-D1:
   - **(a)** freeze the inputs into committed fixtures (recommended); or
   - **(b)** make them opt-in with an explicit marker and a read-only mount of a *copy*.

**Expected breakage:**
- `test_long_history:144`, `test_settings.py:250` and callers of `pretend()`.
- The production-data modules.
- The remainder is found by a **record-only** guarded run in a throwaway worktree first: the guards log without failing.

### 3.2 OR-2: feed health and recovery (D-3, D-1, D-2)

**A. Market phases** (`prices/calendar.py`: `MarketPhase.at(t)`, pure and tested)

| Phase | Default window (UK) | Basis |
|---|---|---|
| `closed` | weekend per `MarketHours` | no ticks expected |
| `sunday_open` | Sun 21:00 → +60 min | sparse ticks; 5–60 min silences observed; IG history also lacks candles there |
| `daily_roll` | 21:55 → 23:15 | IG's roll pause; spreads 10–17 pips until ~23:00 |
| `quiet` | 23:15 → 06:00, plus configured holiday dates | Asia, thin |
| `active` | 06:00 → 21:55 Mon–Fri | London and New York |

**B. FeedHealthDetector** (observe only)

*Evidence:*
- last price time per epic;
- the newest stored 5m candle and whether finished candles arrive on time;
- Lightstreamer status, with `STALLED` turned into an event rather than only a log line (`ig/stream.py:348`);
- a **REST probe** `GET /markets/{epic}` (no history points), used only while SUSPECT or worse, at most once a minute.
  - If IG shows `TRADEABLE` with a quote newer than the stream's, the stream is **proven** stale whatever the
    liquidity.
  - If `CLOSED` or `EDITS_ONLY`, or the quote equals the last stream price, the silence is market silence.

*States:*
- **CLOSED:** the market is shut.
- **WARMING_UP:** entered at start-up, after any STALE, and after a recovery write until replay completes.
- **HEALTHY.**
- **SUSPECT:** silence ≥ the phase's `suspect_after`.
- **STALE:** silence ≥ `stale_after`, or the probe proves IG moved, or a finished candle is late while the probe shows
  trading.
- **FAILED:** the recovery caps are exhausted; owner action needed.

*Thresholds* (config `[feed_health]`, all owner-adjustable, OR2-D1). Proposed defaults come from the silences observed
in the logs:

| Phase | suspect_after | stale_after |
|---|---|---|
| active | 120 s | 300 s |
| quiet | 300 s | 900 s |
| daily_roll | 480 s | 1200 s |
| sunday_open | 600 s | **1800 s**, not exempt; the probe can declare STALE earlier |

- `recovered_after_seconds` = 300: prices flowing *with candles on time* before HEALTHY again.
- `alert_repeat_minutes` = 30: a STALE alert repeats while it lasts, under a distinct de-dup key per repeat.

*Publication (D-3):*
- `status.json` gains a `feed` block: `{state, phase, last_tick_age_s, last_candle_end, ticks_5m, ticks_60m, since}`.
- `status.json` is written on the wall clock every 5 s, not only on ticks.
- The ready check reads "prices arriving (last tick N s ago)" in place of "stream connected" (`alerts/ready.py:70-73`).
- Transitions are journalled to `data/feed_health/<PAIR>/events.jsonl`.

On 29 Nov this would have reported SUSPECT by about 23:15 and STALE by about 23:40, with about 25 repeat alerts instead
of one.

**C. EntryGuard** (WP-6, covered in §3.4): a feed state other than HEALTHY refuses new entries. SUSPECT refuses too,
failing closed (OR2-D6).

**D. RecoveryController** (single owner of corrective actions; at most one IG call per loop step; non-blocking)

```
IDLE --STALE--> RESUBSCRIBE  same Lightstreamer session; 1 attempt; wait 60 s for a price
     --fail---> RECONNECT    new Lightstreamer session on the CURRENT REST tokens
                             backoff 60, 120, 300, 600 s; at most 4 per episode; at least 10 min between full reconnects
     --auth refused or REST token invalid--> RELOGIN  the existing single controlled re-login (_relogin under
                             _login_lock; never a second IGClient), then RECONNECT once
     --caps exhausted--> GIVE_UP: stay STALE; alert every 30 min; REST probe every 5 min; restart the ladder at most
                             hourly when the probe shows IG trading and the stream is still silent
On the first price after any step --> BACKFILL pipeline (§3.3) --> WARMING_UP --> IDLE
```

- **D-2:** after any REST re-login, the controller schedules a stream renewal at the next 5m boundary + 20 s, and BACKFILL
  closes any loss.
- **Non-blocking waits:** `PriceStream._reconnect` no longer calls `self._wait()`. It records a "reopen at" time, so
  `every_second` keeps running during backoff.
- **Caps** (config `[recovery]`, OR2-D3):
  - `max_reconnects_per_hour` 6;
  - `max_relogins_per_day` 3; beyond that, FAILED and an alert to the owner;
  - `history_points_per_episode` 300 (the 30 Nov fill of 153 slots fits);
  - `history_points_per_day_auto` 600; above that, plan only and alert, and the owner runs the fill.
- **Recovery ownership:** the controller lives in `autobot-prices`. CLIs never repair a running service. With the
  session lock (§3.3 A) a CLI cannot log in while the service holds the session.

**E. Position management during a feed outage** (WP-5; **owner decision OR2-D5** because it changes *when* management
runs, though not its rules)
- **Already true, unchanged:** IG holds every position's stop and limit.
- **Proposed:**
  - `reconcile`, `_sync_ig` and the gone, recovered and correction handlers run on a **wall-clock** schedule: every 60 s
    with open trades or unresolved orders, every 5 min otherwise. They also still run after each candle.
  - Bounded REST use: at most one `GET /positions` a minute.
- **While the feed is not HEALTHY and a trade is open:**
  - a REST snapshot every 30 s feeds the trade manager **for time-based decisions only**: the scheduled 20:30 close, news
    closes and close retries;
  - path-dependent exits (profit lock, ladder, trail, rejection) are **not** evaluated on REST samples;
  - the owner gets one alert: "price-path exits suspended for trade X; IG stop and limit in force".
- **Alternative (OR2-D5 b):** only the non-blocking wait and the wall-clock reconcile, with no REST-driven time exits.

### 3.3 OR-3: candle recovery (D-8, D-9, D-11)

**A. Concurrency guards** (WP-3)

| Guard | Mechanism | Protects against |
|---|---|---|
| IG session lock | Exclusive `fcntl.flock` on `data/control/ig_session.lock`, taken inside `IGClient.login()` so no caller can forget it. The service holds it for its lifetime; holder PID and start time are written into the file. | Two IG sessions (service and a CLI). A CLI refuses: "the price service holds the IG session" (OR3-D1). |
| Store write lock | Exclusive `flock` on `<candles>/<PAIR>/.store.lock` around every `CandleStore` mutation | Lost candles or `gaps.csv` rows from concurrent writers (offline tools, future pairs) |
| Temp-file cleanup | Remove `.tmp-*` only when its writer PID is dead | Start-up deleting a live CLI's temp file |
| History ledger | Under the same lock as the store, or its own | Lost budget accounting |
| IG-unavailable registry | Append-only `data/candles/<PAIR>/ig_unavailable.csv` (slot, asked_utc, range, how), written by every fill for asked-but-not-returned slots | Re-requesting slots IG never holds; gaps that stay open for ever; the "gap or IG-has-none?" ambiguity (OR3-D2) |

**B. The recovery pipeline** (WP-8). This is a strict order, one step at a time on the service's main loop. Each step's
outcome is journalled.

| # | Step | Gate to proceed | Entries |
|---|---|---|---|
| 1 | **Stream back.** The pipeline starts only when live prices flow again. Live candles keep being stored normally. | detector sees prices | refused (WARMING_UP) |
| 2 | **Wait for the boundary:** the first 5m boundary + 20 s after prices resume, so the gap is closed on both sides | first live finished candle stored | refused |
| 3 | **Plan within budget.** `requests_for_recorded_gaps` (`history_fill.py:127-142`), minus slots in the IG-unavailable registry | points ≤ episode cap, otherwise stop, alert with the plan, and the owner decides | refused |
| 4 | **Fetch** through the history door on the service's own client, one request per loop step. A refusal (budget, block marker, floor) stops and alerts, with no retry loop. | door allows | refused |
| 5 | **Store write** under the store lock. `apply_fill`: only missing slots, never overwrite. Unreturned slots go to the registry. `store_epoch += 1`. | write succeeded, store check clean | refused |
| 6 | **Aggregate rebuild.** `rebuild_incomplete` for affected buckets, then `build_missing` (D-8: build every bucket with stored 5m and no stored candle, ignoring the "would overlap" skip for empty slots, never replacing), then `build_due` | store check: 0 problems | refused |
| 7 | **Analyser and strategy rebuild.** `Trading.rebuild(now)` re-runs the week from the store, as at start-up (`trading/engine.py:171-176`). It keeps `fired`, open trades and meta, and never sends ideas for the past. `StatesUpdater` is reset. Replay-versus-live differences raise an alert. `replay_epoch = store_epoch`. **Mandatory** because of the index hazard (§1.4). | `replay_epoch == store_epoch` | refused |
| 8 | **Levels** recomputed. Pivot provenance is checked (D-5 policy). | levels written | refused |
| 9 | **STP reconciliation.** Start one planner run and wait for its flock to be released (with a timeout). PD-5 reconciliation runs from the store. STP stays fail-closed on any unreconciled gap. | planner run completed after the last store write | refused |
| 10 | **Entry admission.** The EntryGuard criteria (§3.4) are evaluated per strategy. | per strategy | admitted per strategy |

**C. Start-up catch-up (D-11)**, the same pipeline with a different trigger:
- Reorder `serve()` to `client.connect()`, then **`stream.start()` at once**, then `_start_trading`.
  - Events queue until the loop pumps them, on a single thread, so there is no race.
  - This shortens the blind window from about 22 s to about 3 s.
  - On 1 Dec it would have received 06:40 live.
- If the newest stored 5m is older than the slot before the first live candle, BACKFILL the last hour only (≤12 points).
  Older gaps get a plan and an alert.
- A refused history call never delays the stream, which is already running.
- WARMING_UP applies at every start until steps 6–10 complete.

**D. D-9 replace command** (`history_fill replace --from --to`, WP-8, offline maintenance only)
- Refuses unless the service is stopped, which the session lock proves.
- Fetches IG's candles, shows the differences and requires typed confirmation.
- Archives the old candles to `archive_replaced/` and the rebuilt aggregates to `archive_rebuilt/`.
- Writes an audit row.
- Reproduces the 30 Nov `replace_two.py` result byte for byte (acceptance).

**E. Premature-entry protection:** entries stay refused from step 1 until step 10 passes for the strategy concerned. The
admission evidence is journalled.

### 3.4 OR-4: analyser and pivot integrity (D-4, D-5)

**A. Entry admission after missing data** (WP-6; a gate in `Trading._place`, per strategy; strategy logic unchanged)

**Slot resolution.** A missing 5m slot inside a dependency window is resolved when either:
- it is filled from IG; or
- it is recorded in the IG-unavailable registry. Owner decision OR4-D2: a recorded empty IG reply counts as continuous
  for runs of at most K = 3 consecutive slots; longer runs still break continuity.

**A strategy is admitted when every dependency satisfies (a) or (b):**

- **(a) Reconstructed.** All three must hold:
  - every missing slot in the gap is resolved;
  - the aggregates covering it are rebuilt (step 6);
  - the running analyser and strategy state was rebuilt after the last store write (`replay_epoch == store_epoch`,
    step 7).

  Once (a) holds, the gap no longer counts against any dependency, including hourly and daily ones.
- **(b) Enough continuous fresh data.** Since the gap, the dependency has its required count of continuous resolved
  candles; for the session strategies, the session is complete; the previous daily is accepted under the D-5 policy.

**Minimum continuous candles** (analytical, from the code's 2% convention; owner decision OR4-D3 on adopting them now or
after a gap-injection study):

| Strategy | Own logic | Including analyser and entry filters |
|---|---|---|
| Slow grind | 5m 42 | 5m 208, 1h 104, previous daily accepted |
| EMA pullback | 1h 43, 5m 196 | 5m 208, 1h 104 |
| Breakout | 5m 42 | 5m 208 (exempt from rule 1) |
| Bollinger bounce (hourly) | 1h 20 (already guarded) | 1h 104; 1h 149 with counter-trend rule 3 |
| Bollinger bounce 5m, range trade, level reversal | 5m 20 | 5m 208, 1h 104, previous daily accepted |
| Asian range breakout | complete Asian session + 5m 42 | same (filters exempt) |
| Session sweep | complete Asian and London sessions | plus 1h 104 and rule 3 |
| New York open reversal | complete 07:00–13:30 window | plus 1h 104 and rule 3 |

**Consequences:**
- **Fresh data alone is impractical for the hourly dependencies**: 1h 104 is about 4.3 trading days. Reconstruction (a)
  is the realistic route back after a long gap.
- **A global gate is the wrong shape.** It would block strategies over inputs they do not use. Recommended: per strategy
  (OR4-D1).
- **Open-trade management is untouched**, because the gate sits only in `_place`.
- **Alert when (a) is pending:** "entries refused for data recovery: gap X; reconstruction needs …" (OR4-D4).
- **The session-completeness checks are admission rules, not strategy changes.** They refuse an idea whose session window
  has unresolved missing candles, but the owner should confirm that reading (OR4-D5).

**B. Pivot integrity** (WP-9; investigation complete, `evidence/pivots/REPORT.md`; **no convention or threshold
selected**)

*Existing methodology:*
- Monday's pivots come from the Sunday daily: 21:00–24:00 UK, 36 parts (`levels/current.py:60-69`).
- Incomplete dailies are used with only a warning.
- This dates from Stage 5 (c803d53, 6 Nov), on the assumption that it matches IG's chart, which is not verified
  (`docs/LEVELS.md:30-35,112-113`).

*Quantified over 105 Mondays (Nov 2024 – Nov 2026)*, A = Sunday (current), B = Friday only, C = Friday + Sunday:

| | A vs B | A vs C | B vs C |
|---|---|---|---|
| P, median / p90 (pips) | 12.2 / 42.1 | 11.8 / 33.2 | 3.4 / 18.7 |
| R1, median / p90 (pips) | 29.2 / 66.2 | 26.2 / 59.7 | 6.6 / 24.9 |

- The S3–R3 band has a median width of 73 pips under A, 224 under B and 235 under C. Monday's range has a median of 73.
- Under A the band was narrower than Monday's range on 59 of 105 Mondays.
- The side of P that Monday opened on (an analyser direction input) differs between A and B on 39% of Mondays.
- The Sunday open spread has a median of 19 pips, and the Sunday sell low falls in the 21:00 hour on 12 of 17 measured
  Sundays.
- Every bot-built Sunday since 25 Oct had 28–34 of 36 parts. Any completeness rule mostly acts on Sundays.

*Design without pre-empting the decision:*
- **WP-9a: provenance only. Can be built before any decision.**
  - Every level map records `{source_day, parts, expected, final_slot_present}`.
  - `status.json` and the ready check report "pivots from N of M parts (source: Sun 29 Nov)" as AMBER when incomplete.
  - No consumer behaviour changes.
- **WP-9b: convention and refusal policy, only after OR4-D6 and OR4-D7.**
  - It implements whichever the owner chooses: A, B, C or "check IG's chart first".
  - Optionally a refusal rule at an owner-chosen completeness, or "final slot present", which is what decides the
    close.
  - Behind a switch; the default keeps A.

### 3.5 OR-5: STP lifecycle integrity (D-6, D-10), **Phase 2 review route**

**A. Evidence model**
- An **observed price event (OPE)** is proven by a stored IG 5m candle (or tick) that printed the price: zone touch,
  activation, destination reached. It stands even when the containing 1h, 4h or 1d candle is incomplete.
  - **Exception:** where an unavailable slot *precedes* the event in the same window, the order of events cannot be
    proven. The event stands but is marked `order_unverifiable` and does not authorise (OR5-D2).
- A **structural conclusion (SC)** depends on a candle's close, or on the absence of something over a window: zone break,
  close-back, break held, 4h structure break, D-25 re-arm, D-21 retirement.
  - It needs a **close-known** candle, meaning its final 5m slot is stored. That is what determines the close.
  - Absence rules additionally need every expected candle in the window to be present.
- **Incomplete or missing evidence → `pending_evidence`** (additive record; fail-closed for authorisation; no status
  change). It is re-decided in time order by a new `_decide_pending` step after `_reconcile_gaps`, when the candle is
  rebuilt.
- **Evidence IG can never supply** (registered unavailable):
  - the item stays pending, never authorises, and can still end by other rules (OR5-D1 a, recommended);
  - or it is settled by the next close-known candle of the same timeframe on the safe side (OR5-D1 b).

**B. Per-transition rules** (full table in `evidence/OR5…` §2.3)
- **Close-back to ACTIVE** (the unsafe direction) never fires from an unknown close. Recommended: the opportunity stays
  BROKEN and ends by the other rules.
- **Break held to INVALIDATED and 4h structure break** count **expected** hours and 4h buckets, not stored ones. The
  structure-break enumeration also covers buckets hand-built behind `h4_checked_until`.
- **Opportunities created from incomplete inputs** carry `basis_incomplete`. They are published but do not authorise until
  a re-plan on complete inputs (OR5-D6).

**C. Uncertain hours (R3)**
- Counting enumerates **expected** market hours. An hour with no stored candle is recorded as `uncertain_hours`, the
  existing mechanism, and reconciled by the existing `_reconcile_uncertain` (`opportunities.py:426-459`) once recovered.
- **Correction from the investigation:** an *incomplete* hour that touches the zone can never be a re-arm
  (`lineage.py:94`). That part of R3 is not a gap.
- Uncertainty can only lower the test count. So an unrecoverable uncertain hour can safely be cleared at the next
  complete re-arm (OR5-D3 b, recommended). This would unblock lineage 0400-38.

**D. Midnight sequencing (D-10)**
1. **Builder (WP-10a, small, first).**
   - `build_due` treats "the candle's final 5m slot is stored" as moved on; a late part triggers the existing
     `rebuild_incomplete`.
   - On 1 Dec this builds the Monday daily at 00:00:00 with identical values.
   - It also stops the 06:00 hour waiting until 07:05 after the 06:40 gap.
   - It is a candle-store timing change, not STP. Normal review route.
2. **Rollover deferral (WP-10b, Phase 2 review).**
   - If the previous trading day's daily (and on the week's first rollover the previous weekly) is missing:
     - run the 5m, 1h and 4h evidence checks as usual;
     - **do not** re-plan, run `rollover()` or set `last_replan_uk_day`;
     - record "rollover deferred" and set a `not_current_reasons` entry, so authorisation refuses.
   - It re-tries at every run while within `planner.rollover_wait_minutes` (proposed 10; OR5-D9).
   - **After expiry:** a provisional rollover that retires only members derived from the previous day's daily (daily
     pivots and R/S, PDH/PDL). These are superseded at every rollover whatever the new values. Other daily or weekly
     members get `pending_evidence{rule: "rollover_levels"}`. New opportunities carry `basis_incomplete`.
3. **Controlled revalidation (WP-10c, Phase 2 review), event only.**
   - Triggered when the daily appears, or when it is later rebuilt with more parts.
   - For each *tracked* opportunity it records a "levels revalidated" event listing members no longer present and new
     in-zone levels not in its identity. On 1 Dec that is 0000-73 ← R1 13084.6.
   - No status change, no identity change, and no new opportunity from revalidation itself.
   - A fixed daily or weekly member that has genuinely gone: apply D-21 forward (INVALIDATED, live only; OR5-D4 a,
     recommended) or keep event-only and non-authorising (OR5-D4 b).
   - Identity is not rewritten to absorb new levels (OR5-D5).
4. **Interaction with D-21:** unchanged as approved. On 1 Dec the four Monday-level retirements are identical under
   every variant.

**E. Past endings**
- Re-checking endings that rested on incomplete evidence produces **correction events only**: "ending basis not
  confirmed", "destination reached before entry (recovered evidence)". The ending stands.
- Nothing is reopened and no order is generated.
- `_reconcile_ended` is extended from zone touches to destinations and breaks.
- `_reconcile_gaps` replays in time order against the state at the time, not the current state (fixes the ordering
  defect).
- **One-off migration** (OR5-D8): additive events for 2200-65 (destination 13095.7 printed at 22:00–22:05 before
  activation) and 0000-73 (built without Tuesday's daily levels), plus seeding the IG-unavailable registry with the
  22 slots of 29–30 Nov.

---

## 4. Work packages, dependencies and sequence

| WP | Name | Covers | Depends on | Route | Switch |
|---|---|---|---|---|---|
| WP-0 | needrestart override | D-12 | none | owner sudo | **installed 1 Dec 07:21**; Wed 2 Dec check pending |
| **WP-1** | **Test isolation** | D-7, OR-1 | none | code review | none (tests only); OR1-D3 seam |
| WP-2 | Market phases, feed detector, feed publication | D-3, D-1 detection | WP-1 | code review | `FEED_HEALTH` (observe only) |
| WP-3 | Session lock, store lock, temp cleanup, IG-unavailable registry | OR-3 guards | WP-1 | code review | `IG_SESSION_LOCK`, `STORE_LOCK` |
| WP-4 | Non-blocking stream backoff | OR-2 enabler | WP-1 | code review | always on once deployed (rollback = previous build) |
| WP-5 | Position management during a feed outage | OR-2 last sentence | WP-2, WP-4 | code review + **OR2-D5** | `FEED_OUTAGE_MANAGEMENT` |
| WP-6 | EntryGuard: feed state and data-integrity admission, per strategy | D-4, OR-4 | WP-2, WP-3 (registry) | code review | `ENTRY_GUARD` |
| WP-7 | RecoveryController ladder and stream renewal after re-login | D-1 recovery, D-2 | WP-2, WP-3, WP-4 | code review | `FEED_RECOVERY` |
| WP-8 | Recovery pipeline: start-up catch-up, `build_missing`, rebuild/replay, planner reconciliation trigger, `replace` CLI | D-11, D-8, D-9, OR-3 | WP-3, WP-6, WP-7 | code review | `AUTO_BACKFILL` |
| WP-9a | Pivot provenance in status and ready check | D-5 visibility | WP-2 | code review | `PIVOT_PROVENANCE` |
| WP-9b | Monday convention and refusal policy | D-5 | **OR4-D6/D7**, WP-9a | code review + owner | `MONDAY_PIVOT_SOURCE` (default A) |
| WP-10a | Builder: final slot means moved on | D-10 (a) | WP-1 | code review | `BUILD_ON_FINAL_SLOT` |
| WP-11 | STP evidence model: pending evidence, uncertain missing hours, time-ordered reconciliation, correction events, migration | D-6, OR-5 | WP-3 (registry), WP-10a | **Phase 2 review** | `STP_EVIDENCE_RULES` |
| WP-10b/c | STP rollover deferral and revalidation | D-10 (b, c) | WP-10a, WP-11, WP-9a | **Phase 2 review** | `STP_ROLLOVER_DEFERRAL` |

**Implementation sequence** (each step ends with acceptance, a weekend deployment and one trading week of observation
before the next behaviour-changing step):

```
1. WP-1  test isolation                                    (prerequisite for everything)
2. WP-2  detector + publication (observe only)    WP-3 locks + registry     WP-10a builder
3. WP-4  non-blocking backoff
4. WP-6  EntryGuard (feed state first, then data-integrity admission)       WP-9a pivot provenance
5. WP-7  recovery ladder + D-2                    WP-5 outage management (if OR2-D5 approved)
6. WP-8  recovery pipeline + D-11 catch-up + D-8 + D-9
7. WP-11 STP evidence model ──> WP-10b/c rollover deferral + revalidation   (Phase 2 review)
8. WP-9b Monday convention, only when the owner decides
```

**Why this order:**
- WP-1 makes it safe to test everything else.
- Observation (WP-2) before action lets the thresholds be checked against a live week before anything acts on them.
- The locks and registry (WP-3) are needed before anything writes or fetches automatically.
- The EntryGuard comes before automatic recovery, so a recovery can never admit entries early.
- STP changes wait for the Phase 2 reviewer and don't block operational protection.

**Relation to Phase 2 and Phase 3:**
- The workstream branches from the production base `695cfed` (owner decision G-1).
- WP-11 and WP-10b/c modify the same files as Phase 2 (`planner/opportunities.py`, `lineage.py`, `gaps.py`). The Phase
  3 runtime (`f04bf22`, not deployed) also touches the planner. The owner should set the merge order (G-2).
  Recommended: operational packages first, on `695cfed`; the STP packages rebased onto whatever Phase 2 and Phase 3 base
  is approved.

---

## 5. Acceptance tests

All technical tests run offline under WP-1's isolation, with a fake transport, clock and `IGClient` and temporary store
copies. None touches production paths or the network. IDs are referenced from the register.

### WP-1 Test isolation
- **T1.1** A full suite run from a worktree leaves `/opt/autobot/logs`, `data`, `config` and `.env` with identical
  mtime, size and sha256 (fingerprint before and after).
- **T1.2** Deliberate violation tests: a write to `/opt/autobot/logs/x`, a read of a real `.env`, and a violation whose
  exception production code swallows. Each fails the run.
- **T1.3** Network canaries fail with a named target: an IG login, a DNS lookup, `connect_ex`, a thread still connecting
  after its test ends, and a child Python process.
- **T1.4** Every resolved path setting lies inside the temp root.
- **T1.5** The hook refuses to run in `/opt/autobot` (if OR1-D2 is approved). No `.pyc` or `.pytest_cache` appears in
  `/opt/autobot`.
- **Functional F1:** a commit-hook run during market hours leaves no trace in production logs (`history.log` unchanged).

### WP-2 Detector and publication
- **T2.1** Phase boundaries, including BST/GMT changes, Sunday 21:00, the 21:55–23:15 roll and a holiday date.
- **T2.2** Active: 120 s silence gives SUSPECT, 300 s gives STALE. The same silences in `daily_roll` give no STALE. The
  29 Nov Sunday pattern (298 s and 2999 s gaps) gives SUSPECT, and STALE only when the probe shows trading or at 1800 s.
- **T2.3** Probe: `TRADEABLE` with a newer quote gives STALE at once; `CLOSED` or `EDITS_ONLY` gives no STALE.
- **T2.4** The STALE alert repeats every 30 min; the recovered alert is sent once.
- **T2.5** `status.json` is written on the wall clock during silence, with the `feed` block and an unchanged schema
  otherwise. The dashboard reads it.
- **T2.6** The ready check with a stale feed reads RED ("last tick N s ago").
- **Functional F2:** for one week, the detector's states are compared with `prices.log` silences. No STALE during
  normal sessions, and the owner sees feed age and colour on the phone.

### WP-3 Locks and registry
- **T3.1** A CLI `IGClient.login()` while the service holds the lock is refused before any HTTP call.
- **T3.2** Two writers on one day file under the store lock: both candles are present.
- **T3.3** Temp cleanup keeps a live PID's temp file.
- **T3.4** A fill whose IG reply omits slots: the slots are recorded in `ig_unavailable.csv` and are not re-requested.
- **Functional F3:** with the service running, `history_fill gap-go` refuses with the lock message.

### WP-4 and WP-5 Position management
- **T4.1** During a 300 s reconnect backoff, `every_second` keeps running.
- **T5.1** A silent stream with an open trade crossing 20:30 UK: the forced close is sent from the REST snapshot and
  `reconcile` runs every 60 s.
- **T5.2** Trade-by-trade comparison on a normal week: management decisions are identical with the switch on and off.
- **T5.3** An owner close (SYSTEM or WEB) is detected without candles.

### WP-6 EntryGuard
- **T6.1** Each refusal reason blocks `_place` for live and candle ideas. Strategy records are identical to a run without
  the guard, apart from the order rows. The pause switch is independent.
- **T6.2** No gap, or only resolved gaps: decisions are byte-identical with the guard on and off.
- **T6.3** A gap of more than K unresolved slots inside a strategy's window refuses until reconstruction (a) or the table
  count (b). Breakout and the Asian range breakout are not blocked by dependencies they do not use.
- **T6.4** The IG-has-none rule: runs of ≤K registered slots count as continuous; longer runs break continuity.
- **T6.5** Session strategies on 30 Nov as recorded are refused (incomplete London range, Asian session and NY window).
- **Functional F6:** after an induced or naturally occurring gap on DEMO, the dashboard shows "entries refused: data
  recovery" with reasons, and entries resume per strategy when the evidence criteria pass.

### WP-7 Recovery ladder
- **T7.1** Ladder order, caps and minimum interval are respected. No `IGClient()` is constructed. At most one
  `_relogin` per episode. FAILED after the caps.
- **T7.2** A fake `client-token-invalid` on `GET /positions` gives one re-login, then a stream renewal at boundary + 20 s,
  with no candle lost.
- **Functional F7:** on DEMO, at the weekend (market closed, or on a test epic as the owner chooses), an induced
  unsubscribe recovers without a second session.

### WP-8 Recovery pipeline
- **T8.1** Start-up with the store one candle behind: the stream subscribes before trading starts, one history request is
  made, the candle is stored and no gap is left open. With history refused, the stream still starts and the gap is
  recorded.
- **T8.2** A fill inserted while running: the tracker and runner are rebuilt, and their state equals a fresh start-up
  replay (regression for the index hazard).
- **T8.3** `build_missing` builds exactly the 13 hand-built candles of 30 Nov with identical OHLC. It never replaces a
  stored candle and leaves `archive_22h_layout` cases untouched.
- **T8.4** A budget refusal or block marker stops the pipeline and alerts; the stream is unaffected.
- **T8.5** The `replace` CLI reproduces `replace_two.py` byte for byte, refuses while the service holds the lock, and
  refuses without confirmation.
- **T8.6** Entries stay refused from step 1 until step 10 passes for each strategy.
- **Functional F8:** a DEMO restart at :x4:50 in the weekend window leaves no gap.

### WP-9 Pivots
- **T9.1** The 30 Nov Monday map (Sunday 3/36) reports AMBER "pivots from 3 of 36 parts". The 1 Dec map reports 274/288.
  Complete days report nothing.
- **T9.2** (WP-9b, once decided) The chosen convention reproduces the `evidence/pivots/monday_pivots.csv` values for every
  Monday. Weekdays are unchanged.
- **Functional F9:** the Monday levels after deployment match the chosen rule, and the ready check shows provenance.

### WP-10a Builder
- **T10.1** On 30 Nov 23:50 → 1 Dec 00:10 stored data, the Monday daily is built at 00:00:00 with values identical to
  the 00:05 build. A late part rebuilds it, archiving the earlier build.
- **T10.2** Complete days are unchanged. The 06:00 hour on 1 Dec is built at 07:00, not 07:05.

### WP-11 and WP-10b/c STP (Phase 2 review)
- **T11.1** 2200-65 on the as-recorded store: the structure break from the 3/36 4h candle is `pending_evidence`, not
  INVALIDATED. On the recovered store it is decided, and a correction event "destination reached before entry" is
  recorded. Nothing is reopened.
- **T11.2** A close-back to ACTIVE never fires from a candle whose final slot is missing.
- **T11.3** 0000-17 records its 13 empty hours as uncertain. After recovery they are reconciled by `_reconcile_uncertain`.
- **T11.4** Under OR5-D3 b, an unrecoverable uncertain hour is cleared at the next complete re-arm (0400-38).
- **T11.5** Time-ordered `_reconcile_gaps`: a destination inside a gap before a later activation is classified "before
  entry".
- **T10.3** Midnight 30 Nov 23:50 → 1 Dec 01:05:
  - with the daily missing, the re-plan is deferred and STP is not current;
  - once it appears, the re-plan sees Tuesday's levels;
  - in the provisional variant, 0000-73 gets a "levels revalidated" event listing R1 13084.6;
  - Monday's four retirements are identical.
- **T10.4** Revalidation never changes identity or status, except under OR5-D4 a, and never creates an opportunity.
- **Functional F11:** the Phase 2 reviewer accepts the replay evidence. STP authorisation stays off throughout.

---

## 6. Historical incident replay requirements

### 6.1 Harness requirements (common)
- Built only after WP-1. It runs under the isolation guards with no network and no production paths.
- **Inputs:**
  - store snapshots from the incident backups, using the candle and state tarballs only:
    - `~/backups/saturday-recovery-20261128_061908/candles-GBPUSD.tgz`;
    - `~/backups/candle-recovery-20261130_182744/candles-GBPUSD.tgz`, the pre-recovery store;
    - the current recovered store, copied;
  - plus `archive_rebuilt/`, `archive_replaced/`, `gaps.csv`, the logs (`prices.log.*`) and the planner records.
  - **Never** the `env` copies in those backups.
- **A fake IG transport** replays the stream event timeline reconstructed from `prices.log` (connect, ticks, silences,
  `client-token-invalid` replies). It also replays the history responses as IG returned them, including the slots IG
  did not return.
- **A fake clock** drives `every_second` and the planner runs.
- **Outputs** are written to the temp root: detector transitions, controller actions, IG calls made (counted by type),
  store writes, the entry admission log, and STP events.
- Each replay states its expected outcome in advance (below). Its evidence is committed with the package under review.
- **Replays check code behaviour on named events only.** They are not used for profit totals or strategy verdicts (the
  live demo is the judge).

### 6.2 Required replays

| ID | Incident window | Store | Expected outcome | Packages |
|---|---|---|---|---|
| R-1 | Silent stream, Sat 28 Nov 14:31 → Mon 30 Nov 12:30 (Sunday open 21:00, last tick 23:05, resume 11:58:33) | pre-recovery | SUSPECT then STALE by about 23:40 (Sunday not exempt; earlier with the probe); ladder RESUBSCRIBE → RECONNECT, no second `IGClient`, caps respected; about 25 repeat alerts; reconcile keeps running; BACKFILL of 153 slots within the episode cap (or plan and alert); 22 slots registered IG-unavailable; aggregates including 1h 00:00–10:00 built; replay; planner reconciliation; **12:15 and 12:59 slow grind entries refused** | WP-2, 3, 4, 6, 7, 8 |
| R-2 | Token-invalid re-logins, 29 Nov 22:00:02 and 30 Nov 12:00:03 | as recorded | one REST re-login each; stream renewed at 22:05:20 and 12:05:20; no candle lost; re-login cap respected | WP-7 |
| R-3 | Restart 1 Dec 06:44:53 | 1 Dec as recorded | stream subscribed about 06:44:58, so 06:40 arrives live. Variant with the restart at 06:45:05: BACKFILL of 1 slot, 1h 06:00 rebuilt 12/12, PD-5 opportunities reconciled, entries refused until replay done | WP-8 |
| R-4 | Maintenance stop 30 Nov 18:31 → 19:08 | as recorded | start-up catch-up of the missed slots, ≤12 points, no gap left | WP-8 |
| R-5 | Entry admission 30 Nov 11:55 → 14:00 (also to 1 Dec 08:00 for the 1h dependencies) | pre-recovery, then recovered with the reconstruction at 18:42–19:08 | as recorded: slow grind refused at 12:15 and 12:59, session strategies refused. Recovered plus replay: admission per strategy by (a) from the replay time | WP-6 |
| R-6 | 2200-65, Sun 29 Nov 22:00 → Mon 30 Nov 19:10 | pre-recovery, then recovered | pending evidence, not INVALIDATED; after recovery, decided plus a correction event; ending stands | WP-11 |
| R-7 | Lineage 0000-17 across the 13 empty hours | pre-recovery, then recovered | uncertain hours recorded, then reconciled | WP-11 |
| R-8 | Midnight 30 Nov 23:50 → 1 Dec 01:05 | as recorded | WP-10a: daily at 00:00:00. WP-10b/c: deferral or revalidation as T10.3 | WP-10a, 10b/c |
| R-9 | 27 Nov 12:00–12:15 (3-candle gap) | as recorded | small-gap policy exercised; gate behaviour as configured | WP-6 |
| R-10 | A clean week (e.g. 23–27 Nov) | as recorded | **no-op proof**: every package switched on produces byte-identical trading decisions and STP events, except new informational fields and events | all |
| R-11 | Mondays 2 and 30 Nov | as recorded | WP-9a provenance flags; WP-9b, if decided, reproduces `monday_pivots.csv` | WP-9 |

---

## 7. Deployment and rollback for each package

**Common rules:**
- **When:** deployment only in the weekend window (Friday close → Sunday open, at the latest Sun 19:00 UTC). The owner
  performs the restart, inside the first 3 minutes of a 5-minute candle (D-11) until WP-8 is live.
- **Before:**
  - a tag `pre-<wp>-<date>` on the production commit;
  - a backup of `.env` and `settings.toml` hashes and of `data/` state to `~/backups/`;
  - preservation per `PRODUCTION_PRESERVATION_PROPOSAL.md`.
- **Switches:** each package adds its switch to `.env` **off**. Turning it on is a separate owner action after the
  deployment check.
- **After:**
  - start-up log shows "0 problem(s); 0 new gap(s)" and "Price stream connected";
  - the dashboard answers 200;
  - `status.json` is current;
  - Sunday-open observation and the 06:00 Monday ready check.
- **Rollback:** switch off and restart, or check out the `pre-` tag and restart. New files written by a package (journals,
  registry, lock files) are additive and are left in place on rollback.

| WP | Deploy | Verify | Roll back |
|---|---|---|---|
| WP-0 | done (owner sudo) | Wed 2 Dec PID check; Saturday functional check | `sudo rm /etc/needrestart/conf.d/50-autobot.conf` |
| WP-1 | merge to the development base; no production restart (tests only). Hook change installed in `hooks/` | T1.1–T1.5; one week of commits with no production log change | revert the commit |
| WP-2 | weekend; `FEED_HEALTH=on` (observe only) | F2 over one week; dashboard on the phone | `FEED_HEALTH=off` and restart |
| WP-3 | weekend; `IG_SESSION_LOCK=on`, `STORE_LOCK=on`; registry created empty, 22-slot seed only if OR3-D2/OR5-D8 approved | F3; start-up holds the lock; `gap-go` refuses while running | switches off and restart; lock file harmless |
| WP-4 | weekend, no switch | T4.1; reconnect log shows a scheduled reopen | `pre-` tag and restart |
| WP-5 | weekend, only if OR2-D5 approved; `FEED_OUTAGE_MANAGEMENT=on` | T5.2 no-op on a normal week; alert wording | switch off and restart |
| WP-6 | weekend; `ENTRY_GUARD=on`, in two steps: feed state first, data integrity after one clean week | T6.2 no-op in the live week; refusal reasons visible | switch off and restart (the pause switch remains the manual fallback) |
| WP-7 | weekend; `FEED_RECOVERY=on` after WP-6 has been on for a week | F7; caps in the config | switch off and restart (manual restart remains the fallback) |
| WP-8 | weekend; `AUTO_BACKFILL=on`; `replace` CLI available offline | F8; budget ledger unchanged except the expected points | switch off and restart; the manual `gap-go` procedure remains |
| WP-9a | weekend; `PIVOT_PROVENANCE=on` | T9.1 live on Monday | switch off |
| WP-9b | only after OR4-D6/D7; `MONDAY_PIVOT_SOURCE=<choice>` | F9 on the first Monday | set back to A and restart |
| WP-10a | weekend; `BUILD_ON_FINAL_SLOT=on` | the next midnight: daily at 00:00, values identical to a recompute | switch off and restart; rebuilt candles stay archived |
| WP-11 | after Phase 2 review; `STP_EVIDENCE_RULES=on`; one-off migration events only if OR5-D8 approved | F11; STP authorisation **stays off** | switch off and restart; additive events remain as history |
| WP-10b/c | after Phase 2 review and WP-11; `STP_ROLLOVER_DEFERRAL=on` | the next midnight's events | switch off and restart |

**Not in scope of any package:**
- STP authorisation reactivation;
- Phase 3 deployment;
- Phase 4 or 5;
- any strategy, entry confirmation, stop-loss, take-profit or trade-management rule change.
