# OR-2 / OR-3 investigation: feed health, IG sessions, candle store, recovery sequencing

Read-only investigation of `/opt/autobot` at 695cfed (live on IG DEMO), 1 Dec 2026. No tests run, nothing written
under `/opt/autobot`, no IG session opened. Line numbers are for the checked-out tree.

Prior work this builds on (branch `stp-lifecycle-integrity`, commit 5f9532f / bac9688):
`docs/research/stp_lifecycle_integrity_20261127/incident_20261130/recovery/OPERATIONAL_RESILIENCE_PROPOSALS.md`
(D-1..D-9) and `OPERATIONAL_RESILIENCE_DECISION_REGISTER.md` (D-1..D-12, D-11 at line 301). This document maps
those proposals onto the code and turns them into one design that answers OR-2 and OR-3.

---

## 1. Process and thread architecture

### 1.1 systemd units

| Unit | File | ExecStart | Restart policy |
|---|---|---|---|
| autobot-prices | `deploy/autobot-prices.service` (identical to `/etc/systemd/system/autobot-prices.service`) | `python -m prices.service` | `Restart=on-failure`, `RestartSec=30`, `StartLimitBurst=5` per hour, `RestartPreventExitStatus=78` (IG login failure: never auto-restart), SIGTERM → stream stop + logout, `TimeoutStopSec=30` |
| autobot-dashboard | `deploy/autobot-dashboard.service` | `python -m dashboard.server` | `Restart=on-failure`, `RestartSec=5`, exit 78 = missing secrets |

D-12 (owner, 1 Dec 07:21) defers needrestart restarts of both units (`/etc/needrestart/conf.d/50-autobot.conf`).

**autobot-dashboard** never talks to IG. It reads `data/trading/<PAIR>/status.json` (`dashboard/server.py:94`),
reads the candle store for the STP tab (`dashboard/stp.py:219-220`), and writes ONE control file: the pause switch
`data/control/pause_new_trades` (`dashboard/server.py:252-257`; setting `config/settings.toml:120`).

**autobot-prices** is everything else: the IG login, the stream, the candle store writer, the analyser, the
strategies, the order sender, the trade manager, alerts, ready checks, the news calendar, and the launcher of the
STP planner.

### 1.2 Inside autobot-prices: one main loop, not many threads

The service is effectively **single-threaded**. Lightstreamer library threads only enqueue events; every consumer
runs on the main thread inside `PriceStream.run_until` (`ig/stream.py:309-313`):

```
loop (about once a second):
  stream.pump(timeout=1.0)   # drain queued Lightstreamer events → handle() → feed.on_tick / feed.on_candle
  stream.check()             # healthy-reset + NO PRICES check   (ig/stream.py:274-292)
  every_second()             # prices/service.py:155-182
```

| Component | Where it runs | Trigger | Consumes |
|---|---|---|---|
| Lightstreamer client (`LightstreamerTransport`, `ig/stream.py:318-392`) | library threads; `emit` → `self.events` queue (`ig/stream.py:180`) | IG pushes | – |
| `threading.Timer(2.0)` for DISCONNECTED (`ig/stream.py:344-347`) | timer thread → queue | status change | – |
| Tick handling `PriceFeed.on_tick` (`prices/feed.py:165-199`) | main | each TICK update | **ticks**; keeps `last_tick` only, not stored |
| 5m candle store `PriceFeed.on_candle` → `add_five_minute` (`prices/feed.py:201-241`) | main | CONS_END=1 update | **IG's finished 5m candle** |
| Candle builder `build_due` (`prices/builder.py:34-79`) | main, inside `add_five_minute` (`prices/feed.py:233`) and `start_up` (`prices/feed.py:145`) | each stored 5m | stored 5m candles |
| `after_new_candle` chain (`prices/service.py:233-238, 271-274`) in order: `LevelsUpdater` (levels/current.py:197-208), `StatesUpdater` (analyser/market_state.py:257-300, its own `StateTracker`), `trading_after_candle` → `Trading.on_candle` (trading/engine.py:228-246), `PlannerUpdater` | main | start-up and each stored 5m | **finished candles** (each re-reads the store) |
| Trading engine `on_candle`: engine's own `StateTracker.advance`, `StrategyRunner.step`, `TradeManager.on_bar(finished=True)`, `_sync_ig`, `sender.reconcile`, recoveries (`trading/engine.py:228-293`) | main | after each stored 5m | **finished candles** |
| Trading engine `on_price` (`trading/engine.py:616-635`): daily summary, `write_status`, live entries (`_live_entries` 650-678, `StrategyRunner.peek` on the forming candle), `TradeManager.on_bar` on a tick bar | main, from `every_second` (`prices/service.py:164-172`) | **only when `feed.last_tick` is a new object** (`trading/engine.py:620`) | **ticks** |
| STP planner `PlannerUpdater` (`planner/keeper.py:539-564`) | **separate process** `nice -n 10 python -m planner run`, one at a time (flock `planner/__main__.py:85-88`) | after each stored 5m | finished candles, reads store |
| status.json writer `Trading.write_status` (`trading/engine.py:736-748`) | main, inside `on_price` | every `status_every_seconds` (5) **but only when a new tick arrives** | ticks + state |
| Ready checks `ReadyAlerts.tick` (alerts/ready.py), news `NewsKeeper.tick`, owner test order, IG records check | main, `every_second` | wall clock | – |
| Telegram `Alerts.problem` (alerts/telegram.py:141, 175) | main, **synchronous HTTP** (15 s timeout) | events | – |
| Status log line | main, `every_second` (`prices/service.py:175-182`) | hourly | counters |

Consequences that matter for OR-2/OR-3:

* **Everything stops when ticks stop.** `on_price` returns early if no new tick (`trading/engine.py:620`), so with
  a silent stream: no live entries (good), but also **no tick-driven trade management, no status.json update, no
  daily summary**; and with no candles: no `on_candle`, so **no `sender.reconcile` against IG positions, no
  `_sync_ig`, no trail/ladder updates, no forced-close checks** (see §4).
* Because all store writes in the service happen on the main thread, the service is internally race-free. Any
  concurrency risk comes from **other processes** (CLIs, planner reads, dashboard reads) — §6.
* Start-up order (`prices/service.py:112-202`): `feed.start_up()` (store check, gap record, `build_due`, first
  `after_new_candle` → analyser replay) → `client.connect()` → `_start_trading` (sender start = REST position
  reads, engine replay: **18 s on 1 Dec**) → **only then** `PriceStream.start()`. On 1 Dec: login 06:44:57,
  "Trading ON" 06:45:16, subscribed 06:45:16 — the 06:40 candle closed at 06:45:00 in between (D-11).

---

## 2. IG session handling

### 2.1 REST login and re-login

* One `IGClient` per process (`ig/client.py:112-143`). `login()` under `_login_lock`, refuses a second login in the
  same process (`ig/client.py:206-211`). `connect()` = login + `list_accounts` + switch (`ig/client.py:365-369`).
* Every post-login call goes through `_call` (`ig/client.py:279-312`): slow-down waits (bounded by
  `slowed_down_waits_seconds`), and on 401 `SESSION_EXPIRED` (includes `client-token-invalid`) **one** controlled
  re-login per call (`_Tries.may_relogin`, `ig/client.py:100-109`) via `_relogin` (`ig/client.py:265-275`), which
  re-uses another thread's fresh session if the session number already moved.
* `_relogin` replaces CST/XST but **nothing tells the stream** — the Lightstreamer session keeps the tokens it
  connected with. This is D-2. Seen 29 Nov 22:00:02 and 30 Nov 12:00:03 (`logs/prices.log.2:82-84`,
  `logs/prices.log.1`), both triggered by `GET /positions` in `sender.reconcile` after a candle.
* `stream_login()` returns account id + `CST-…|XST-…` from the **current** tokens (`ig/client.py:405-410`);
  `relogin_for_stream()` (`ig/client.py:412-419`) is called only by the stream on Lightstreamer error 1
  (`ig/stream.py:249-263`), once per healthy period (`relogin_allowed`, reset after `healthy_after_minutes`=60,
  `ig/stream.py:277-282`); a second refusal raises `IGLoginFailure` → exit 78 → no systemd restart.
* `logout()` single call, no retries (`ig/client.py:421-434`).

### 2.2 One-session rule: how it is enforced

* **In-process only**: `_login_lock` and the "Already logged in" guard (`ig/client.py:137-139, 208-210`).
* **No cross-process lock, pid file or flock.** Six modules construct their own `IGClient`: `prices/service.py:115`,
  `prices/run.py:60` (docstring "Stop the price service first", `prices/run.py:4`, not enforced),
  `prices/history_fill.py:472` (one-off `go`) and `:524` (`gap-go`), `prices/long_history.py`, `ig/check.py`,
  `ig/find_market.py`. Only `prices/move_to_pairs.py:15,125-130` refuses while `systemctl is-active` says the
  service is running. **`history_fill gap-go` does not check** — it logs in a second time while the service runs if
  the operator forgets to stop it. On 30 Nov the operator stopped the service by hand (SIGTERM 18:31, restart 19:08).
* systemd's `StartLimitBurst=5/h` + exit 78 is the only guard against a login loop across restarts.
* Note: whether a second IG login invalidates the first session's tokens was not tested here; the design must assume
  it can (a CLI login could produce exactly the `client-token-invalid` the service then sees).

### 2.3 History: the "history door" and allowance

* `ig/history.py` is the only path to `/prices` (`ig/client.py:175-182` refuses otherwise; door opened by
  `_open_history_door`, `ig/client.py:393-401`). `HistoryDoor.fetch` (`ig/history.py:190-269`) checks in order:
  a. block marker `BLOCKED.json` (`:162-175`), b. bot weekly budget `weekly_budget_points`=7000 over 7 rolling days
  (`:154-158, 207-210`), c. IG's last reported remaining minus request ≥ `min_ig_allowance_remaining`=2000
  (`:212-218`), d. `max_points_per_request`=500 (`:220-222`) — settings `config/settings.toml:629-644`.
* Points are counted and written **before** sending (`:224-229`), IG figures saved after each reply (`:281-292`),
  allowance-exceeded → block marker ≥ `min_block_hours`=24 (`:177-186, 244-252`).
* Files: `data/history/ledger.json`, `ig_allowance.json`, `daily_record.csv`, `BLOCKED.json` — shared by all pairs.
  Written with `safe_write` but as **read-modify-write without a lock** (`_save_ledger` after `ledger()`,
  `:225-228, 294-309`): two processes fetching at once can lose ledger entries (under-count the budget).
* The door does **not** open a session: it uses whatever client it is handed (`HistoryDoor(client, …)`,
  `ig/history.py:111`). The service never constructs one (`prices/service.py:13-16` docstring and a test). The CLIs
  construct `IGClient` + `HistoryDoor` themselves (`prices/history_fill.py:521-528`). So today **every history fetch
  is a second IG session unless the service is stopped**.
* Current figures (`data/history/ig_allowance.json`): remaining 9831/10000, resets 2026-12-05T06:19Z. The 29–30 Nov
  recovery used 176 + 4 + 3 points (`data/history/ledger.json` last 8 entries). IG DEMO did not hold 22 of the 176
  requested slots (ig_size 4 for 11 asked, 139 for 153).
* Read-only status for the ready checks: `ig/allowance_status.py` (`HistoryStatus`, used at `prices/service.py:121-122`).

---

## 3. Stream handling

* Items per pair (`ig/stream.py:47-59, 374-385`): `CHART:<epic>:TICK` (DISTINCT, snapshot "no"; BID/OFR/UTM) and
  `CHART:<epic>:5MINUTE` (MERGE, snapshot "yes" = **the current candle only**; OHLC bid/ask, UTM, CONS_END,
  CONS_TICK_COUNT). A finished candle is stored only on CONS_END=1 (`prices/feed.py:201-204`). A candle that closes
  before the subscription exists is never delivered → D-11.
* Listener mapping (`ig/stream.py:334-353`): `CONNECTED:*STREAMING|POLLING` → Connected; `DISCONNECTED:WILL-RETRY` /
  `TRYING-RECOVERY` → Dropped; `DISCONNECTED` → Dropped after 2 s unless a server error came; **`STALLED` → log only**;
  `onServerError` → Refused; subscription error → SubscriptionFailed.
* Reconnect logic (`ig/stream.py:205-215, 242-263`): Dropped / SubscriptionFailed / non-auth Refused → close, wait
  `reconnect_waits_seconds` [5,10,20,40,80,160,300] (last repeated, unbounded count), reopen with current tokens, no
  re-login. Auth refused (code 1) → one `relogin_for_stream` then reopen; again before healthy → exit 78.
  `_reconnect` **blocks the main loop** for the wait (`self._wait(wait)`, `ig/stream.py:213`) — trade management is
  frozen during up to 300 s waits.
* **No reconnect on silence.** The 29–30 Nov session stayed `CONNECTED:WS-STREAMING` (connected since Sat 28 Nov 14:31,
  per the 06:00 ready check) with keep-alives and no item updates; no status change → nothing happened.
* NO PRICES warning (`ig/stream.py:283-292`): if market open (`market_open_since`, `prices/feed.py:107-110`) and
  `now - max(last_price_at, week_open) ≥ no_prices_warning_seconds` (120, `config/settings.toml:592`) → warn once,
  `quiet_warned=True`, `on_quiet` → Telegram `stream-quiet` (`prices/service.py:199`). Reset only when a price
  arrives (`ig/stream.py:265-270`). Telegram de-duplicates within 10 min. On 29 Nov the last warning was 23:12:00;
  then 12 h 46 m of silence with no further alert (`logs/prices.log.2`, `logs/prices.log.1` → "after 46113 seconds").
  The 06:00 daily ready check did FAIL on "candles arriving" but still said "Price stream connected: OK"
  (`alerts/ready.py:70-73` checks `connected_since`, not ticks).
* Normal silences (from all `prices.log*`, 11–30 Nov): ≥120 s silences cluster in **22:00–23:00 UK** (IG roll; e.g.
  30 Nov 22:00:10→22:04:59, 289 s) and the **Sunday first hour** (29 Nov: 298 s, 2999 s, 3599 s; 22 Nov many), plus
  thin holiday evenings (26 Nov 20:17–22:30, up to 256 s). Outside those windows no silence ≥120 s was logged.
  The largest "normal" silence is ~300 s (excluding Sunday's first hours, where 50–60 min silences occurred on
  29 Nov and IG's own history also lacks those candles).
* `MarketHours` (`prices/calendar.py:53-97`) knows only the weekly window: open Sunday 21:00 Europe/London, close
  Friday 17:00 America/New_York (`config/settings.toml:567-585`). It has **no** knowledge of the daily 22:00 roll,
  holiday hours, or session (Asia/London/NY) boundaries. The 21:55–22:15 UK rollover appears only as strategy entry
  blocks (`config/settings.toml:227-231, 260-264`). `session(t)` returns (week open, week close).

---

## 4. Trade management dependency on the stream

* **Stops and limits are broker-side.** Every order carries `stopDistance` and `limitDistance` (`orders/sender.py:7-10,
  884-901`; never stopLevel on open, `guaranteedStop: False`). Trailing/ladder moves are `PUT /positions/otc/{dealId}`
  with a stop LEVEL, counted only once IG confirms (`orders/sender.py:50-58`). So **open positions stay protected at
  IG with no stream at all**.
* What needs prices from the stream (`trade_manager/manager.py:1-60`, `trading/engine.py:616-635, 248-276`):
  1. scheduled closes (20:30 UK, Friday close, 15 min before big news: `plan`, `trade_manager/manager.py:209-225`) —
     evaluated only inside `on_bar`, which needs a tick bar or a finished candle;
  2. slow grind profit lock (bot-sent close) and the range trade half close;
  3. trail after each finished candle and the emerging ladder after each price (stop moves at IG);
  4. close on a confirmed rejection (needs analyser + candles);
  5. close retries (`retry_close_at`, `close_retry_seconds`=30, `trade_manager/manager.py:428-443`) — re-tried only on
     the next bar.
* What needs candles: `sender.reconcile("after the candle")` (`trading/engine.py:242-243`, `orders/sender.py:482-527`,
  `GET /positions` v2), `_sync_ig` (IG's stop/TP expected but not confirmed, `trading/engine.py:579-590`),
  `_take_gone`, `_take_recovered`, `_take_corrections`.
* **If prices are stale today**: nothing is done on purpose. No tick → `on_price` returns (`trading/engine.py:620`) →
  no bot exits, no ladder, no forced close, no status.json; no candle → no reconcile. IG's stop/TP still work, but a
  trade that should have been force-closed at 20:30 stays open until prices return; an owner close or IG stop is not
  booked until the next candle. `status()` warns "No live price for over a minute" (`trading/engine.py:690-691`) but
  that file is not rewritten while silent; the dashboard flags it stale after `status_stale_seconds`=30
  (`config/settings.toml:134`).
* Quote staleness guard: `quote()` returns None if the last tick is older than 60 s (`prices/service.py:246-250`).
  This blocks the level-reversal/session-sweep stop distance (`orders/sender.py:846-849`) and paper trades, but not a
  market order with a fixed stop distance, and not a live close (a live close is a market order with no price,
  `orders/sender.py:1063-1071`).
* REST position reads available without the stream: `GET /positions` v2 (`orders/sender.py:321-323`), `GET
  /positions/{dealId}` (`:376-383`, includes IG's market snapshot bid/offer, used by `_market_now` `:1165-1180`),
  `GET /markets/{epic}` v3 (`ig/markets.py:45-50`, also has the snapshot), `GET /history/activity` v3 (`:588-597`).
  None of these touch the history allowance.

**Conclusion for OR-2 ("existing position management must stay operational")**: position management can keep
working without the stream if (a) reconcile/_sync_ig/_take_gone run on a wall-clock schedule, not only after a
candle, and (b) the time-based exits (scheduled close, news close, close retries) are evaluated against a REST price
(position snapshot) when the stream is stale. Price-path exits (lock, ladder, trail) cannot be run faithfully without
a price stream and should be suspended with an alert rather than run on sparse REST samples — IG's stop/TP remain.

---

## 5. Entry gating today

All entries — live (`_live_entries`, `trading/engine.py:650-678`) and candle-based (`_take_new_candles` → `_send`,
`:248-309`) — pass through **one** function, `Trading._place` (`trading/engine.py:321-367`), in this order:

1. STP authorisation when `STP_AUTHORISES_ENTRIES` gates the strategy (`:323-344`; PD-5 refusals in
   `stp/authorise.py:87-158`);
2. entry filters (`strategies/entry_filters.check`, `:346-360`);
3. `sender.place(idea, paused=self._paused(), …)` (`:363-364`) → `safety.rules.decide` (`safety/rules.py:237-261`),
   whose reasons include: pause switch (`:245-246`), idea blocked, strategy switch off, `may_open` (hours, rollover,
   news), limits, size, risk, funds unknown, one view, once a day, one signal. Plus sender refusals: start-up not
   done (`orders/sender.py:864-866`), no quote for a price-based stop (`:877-880`).

* The pause switch is a file (`trading.pause_file`), read on every `_paused()` call and recorded on change
  (`trading/engine.py:311-319`). The dashboard toggles it.
* `Trading.ready` is False until start-up finishes (`trading/engine.py:138, 178`); `on_candle`/`on_price` return
  until then.
* **Plug-in point for a feed/warm-up gate without touching strategy logic**: a single `EntryGuard.verdict(now)`
  consulted at the top of `Trading._place` (before STP), returning refused with reasons recorded as
  `book.decision("entry guard refused", …)` and `Result(False, "feed not healthy"/"warming up")`. Alternatively pass it
  into `decide()` as a sibling of `paused` (`safety/rules.py:245`) so the refusal appears in the same list; the
  `_place` hook is preferred because it also runs before STP authorisation (avoids STP side effects such as "STP
  authorised" records for an entry that is then refused). Strategies keep running (state, setups, `fired` set) so the
  replay record is unchanged; only the send is refused. The dashboard status already has `paused` and `warnings`
  (`trading/engine.py:722, 690-702`) to show the guard.

---

## 6. Candle store write paths

### 6.1 Format and write mechanics

* `prices/store.py:1-21`: one CSV per UTC day per timeframe, `<candles>/<PAIR>/<tf>/<YYYY-MM-DD>.csv` (gz after
  `compress_after_days`=30), columns `start_utc,end_utc,8 prices,parts,expected_parts` (`:41`). `gaps.csv` in the
  pair folder (`:279-317`), `archive_rebuilt/<tf>/<day>.csv` (`:158-198`), `archive_replaced/5m/…` (written by the
  one-off `replace_two.py` of 30 Nov, not by the store), `archive_22h_layout/`, `ig_history/` (long_history holding).
* Every write is `safe_write` (`housekeeping/files.py:20-31`): temp file `<name>.tmp-<pid>`, fsync, `os.replace`,
  fsync dir. Crash-safe per file. **But every mutation is read-modify-write of a whole day file with no lock**:
  `add` (`prices/store.py:200-219`), `replace_with_fuller` (`:161-198`), `relabel` (`:136-154`), `record_gap` /
  `note_gap` (`:299-317`), `compress_old` (`:254-275`). Two processes writing the same day file → last rename wins,
  the other's candle is silently lost; same for `gaps.csv`.
* `remove_leftover_temp_files` at service start deletes **every** `*.tmp-*` under the pair folder (`:240-252`,
  called from `prices/feed.py:116`) — it would delete a running CLI's temp file mid-write.
* Rule: a stored candle is never overwritten (`add` returns "different" + warning); only `replace_with_fuller`
  replaces an incomplete aggregate with a fuller one, archiving the old.

### 6.2 Writers

| Writer | Process | What | Code |
|---|---|---|---|
| Live feed | service | 5m on CONS_END, gaps on check, compress daily | `prices/feed.py:222-241, 248-269` |
| `build_due` | service (and CLIs) | 1h/4h/1d/1w | `prices/builder.py:34-79` |
| `start_up` | service | gap since newest candle (to `floor_5m(now)`, so the in-progress candle is excluded) | `prices/feed.py:114-153` |
| `history_fill gap-go` | CLI, own IG session | 5m into recorded gaps only, `rebuild_incomplete`, `build_due(also_for=)`, gaps after check | `prices/history_fill.py:331-361, 145-162, 496-548` |
| `history_fill rebuild` | CLI, no IG | `rebuild_incomplete` for a window | `:559-578` |
| `history_fill go` (one-off) | CLI, own IG session | records 2 weeks as gaps, fills, `one_off_fill_done.json` | `:233-303` |
| `prices/long_history.py` | CLI | holding folder `ig_history/` | `prices/long_history.py:13, 65` |
| Hand scripts (30 Nov) | CLI | `recover.py`, `replace_two.py`, `build_missing.py` (on branch stp-lifecycle-integrity) | – |
| `prices/run.py` | CLI, own session | same as live feed | `prices/run.py` |

There is **no guard** that stops a CLI writer while the service writes (except `move_to_pairs`). During the 30 Nov
recovery the service was stopped by hand for 37 minutes, which itself created a 3-candle gap (18:30–18:45) that then
had to be filled.

### 6.3 gaps.csv lifecycle

* Appended by `record_gap` from: start-up gap since newest (`prices/feed.py:133-139`), store checks after a new
  candle (`:254-260`), the gap-fill CLI after its check (`prices/history_fill.py:423-426`), the one-off fill
  (`:249-254`). Rows are never removed; `note_gap` appends notes.
* "Filled" is never written: it is derived by checking whether the store holds the slots
  (`requests_for_recorded_gaps` → `missing_slots`, `prices/history_fill.py:100-142`; STP's `planner/gaps.py:filled`).
  Slots IG does not hold stay "missing" forever and would be re-requested by every future gap-plan over that window
  (they cost points each time: 22 slots on 30 Nov).
* The live 1 Dec 06:40 gap (`gaps.csv` last row) is still unfilled (`5m/2026-12-01.csv` has 06:35 then 06:45; 1h 06:00
  is 11/12).

### 6.4 Builder edge cases

* `build_due` scans from the newest stored aggregate's end (`prices/builder.py:43-52`); a bucket that starts before
  that end and has no stored aggregate is skipped "would overlap" (`:62-65`) — so aggregates for buckets that were
  empty when later buckets were built are never built after a fill (D-8; 30 Nov: 1h 00:00–10:00 and 4h 00:00/04:00
  built by hand). A bucket with no 5m at all is skipped (`:67-68`), so it never "reserves" its place.
* Incomplete buckets are built after `wait_for_late_candle_seconds`=300 or once a later 5m exists (`:69-72`),
  recorded with `parts < expected_parts`; `rebuild_incomplete` (`:82-102`) later replaces them from a fuller set,
  only for buckets containing the filled slots.

### 6.5 How downstream consumers see recovered data

* **Analyser (`StateTracker.advance`, `analyser/market_state.py:119-141`)**: reads the week's 5m afresh but steps by
  **index**: `week[self.done:]`, `self.done = len(week)`. Candles inserted earlier in the week by a fill while the
  service runs shift the index: the next advance re-steps already-stepped candles and the tracker state is corrupt
  until restart. `StrategyRunner.step` uses the same pattern on `tracker.history` (`strategies/replay.py:209-245`).
  Both `StatesUpdater` (journal writer) and the engine's tracker are affected. Recovered data is picked up correctly
  **only by a start-up replay** (`Trading.start` → `tracker.replay(now)` + `runner.step()`,
  `trading/engine.py:171-175`; `StatesUpdater` first call). The replay compares itself with the live journal and
  writes differences to a file with a warning only (`analyser/market_state.py:217-240`; e.g. 30 Nov 19:08:08
  "differs … in 5 state change(s)").
* **STP planner** (separate process each candle): `_record_gaps` (`planner/opportunities.py:336-355`) marks open data
  gaps on tracked opportunities; `_reconcile_gaps` (`:357-424`) runs every planner run (`:798-803`) and detects
  recovery purely by **polling the store** (`planner/gaps.py:filled` = no missing expected 5m in the interval);
  `_reconcile_uncertain` (`:426-459`) re-checks a lineage's uncertain hour once the 1h candle is **complete**
  (`complete(h)` = parts == expected). So STP reconciliation is triggered automatically by the next planner run
  after the store holds the 5m candles and the rebuilt 1h. Slots IG does not hold keep the gap open forever (fail
  closed). `stp/authorise.py:132-158` also refuses while a finished candle is not yet in the store.
* **Levels** (`levels/current.py:197-208`) rebuild from the store after each candle; pivots come from the previous
  daily as stored (D-5/D-10).

---

## 7. Design proposal

### 7.1 Principles

1. **Three roles, one owner each**:
   * **FeedHealthDetector** — pure observer; computes the state from evidence; never acts.
   * **EntryGuard** — pure policy; maps detector state + store/analyser readiness to allow/refuse new entries.
   * **RecoveryController** — the only component allowed to unsubscribe/resubscribe, reopen the stream, ask for a
     REST re-login on behalf of the stream, fetch history, write recovered candles, trigger rebuild/replay.
2. All three live in **autobot-prices, on the main loop**, stepped from `every_second`. No new threads: recovery
   steps are cooperative (each tick does at most one IG call), so store writes stay serialised with the live feed
   without in-process locks, and the existing `IGClient` (one session) is reused.
3. **Detection is never suppressed**, only its thresholds and consequences vary by market phase (OR-2).
4. Position management is decoupled from the price feed (§7.6).
5. Fail closed for entries, fail open for exits.

### 7.2 Market phases (calendar extension)

Add `prices/calendar.py: MarketPhase.at(t)` (pure, tested), returning one of:

| Phase | Default window (UK unless noted) | Why |
|---|---|---|
| `closed` | weekend per `MarketHours` | no expectation |
| `sunday_open` | Sun 21:00 → +60 min | sparse ticks; 5–60 min silences observed; IG history also lacks candles |
| `daily_roll` | 21:55 → 23:15 daily (Mon–Thu, and Sunday after `sunday_open`) | IG roll pause ~5 min at 22:00; thin until ~23:00 |
| `quiet` | 23:15 → 06:00, Fri after 20:00 NY-relative, configured holiday dates | Asia/thin |
| `active` | 06:00 → 21:55 Mon–Fri | London/NY |

Config `[feed_health]` (new section, validated in `config/settings_loader.py` like `[stream]` at :607-610):

```toml
[feed_health]
# seconds without any price update before SUSPECT / STALE, per phase
suspect_after_seconds = { active = 120, quiet = 300, daily_roll = 480, sunday_open = 600 }
stale_after_seconds   = { active = 300, quiet = 900, daily_roll = 1200, sunday_open = 1800 }
# a finished 5m candle not received this long after its end (only counts if the REST probe saw trading)
candle_late_seconds = 75
# REST probe (GET /markets/{epic}): at most one per this many seconds, only while SUSPECT or worse
probe_min_interval_seconds = 60
# prices must flow this long, with candles, before HEALTHY again
recovered_after_seconds = 300
roll_window_uk = ["21:55", "23:15"]
sunday_open_minutes = 60
holiday_dates = []          # thin-market dates: quiet thresholds all day
alert_repeat_minutes = 30
```

Values come from the observed silences (§3): ≤300 s outside roll/Sunday; roll up to ~300 s; Sunday up to 60 min.
Sunday is **not** exempt: a 30-minute stale threshold still catches a 15-hour silence, and the REST probe
discriminates "no trading" from "dead stream" at any phase.

### 7.3 FeedHealthDetector (state machine)

Evidence (all already available or cheap):
* `last_price_at` per epic (stream, `ig/stream.py:158, 270`), `last_candle_end` (store newest 5m), Lightstreamer
  status (add `STALLED` and `CONNECTED:*` events instead of log-only, `ig/stream.py:348-349`),
* **REST probe** `GET /markets/{epic}` (no history points): `snapshot.updateTime`, bid/offer, `marketStatus`. If IG
  reports `TRADEABLE` with a quote/updateTime newer than the last stream price by more than the suspect threshold,
  the stream is **proven** stale regardless of liquidity; if `marketStatus` is `CLOSED/EDITS_ONLY` or the quote equals
  the last stream price, silence is market silence.

States:

```
           market closes                       any price
  CLOSED <───────────── (any) ──────────>  ...         
     │ market opens
     ▼
  WARMING_UP ──(prices flow ≥ recovered_after & no open gap)──> HEALTHY
     ▲                                                              │ silence ≥ suspect(phase)
     │                                                              ▼
     │                                                          SUSPECT ── price arrives ──> HEALTHY
     │                                                              │ silence ≥ stale(phase)
     │                                                              │   OR probe proves IG moved
     │                                                              │   OR finished candle late & probe saw trading
     │                                                              ▼
     └──── recovery done (store complete, replay done) ─────── STALE ──> (RecoveryController owns)
                                                                    │ login/stream refused beyond budget
                                                                    ▼
                                                                 FAILED (owner action; exit 78 path unchanged)
```

* `WARMING_UP` is entered at service start, after any STALE, after a recorded 5m gap > `max_gap_candles` during
  market hours (D-4), and after a recovery write until the analyser replay completes.
* Every transition is logged, journalled (`data/feed_health/<PAIR>/events.jsonl`) and published in status.json
  (D-3: `feed: {state, phase, last_tick_age_s, last_candle_end, ticks_5m, ticks_60m, since}`); status.json must be
  written on the wall clock, not only on ticks (move `write_status` call out of `on_price`'s early return).
* Alerts: SUSPECT → info once; STALE → problem, **repeated every `alert_repeat_minutes`** while it lasts (bypass the
  10-min de-dup by a distinct key per repeat); HEALTHY after STALE → recovered message with the gap size.
* The ready check uses the detector (`alerts/ready.py:70-73`: "prices arriving (last tick N s ago)").

### 7.4 EntryGuard

`EntryGuard.verdict(now) -> (allowed, reasons)` called once at the top of `Trading._place` (`trading/engine.py:321`).
Refuses when any of:
* feed state ≠ HEALTHY (SUSPECT included: fail closed for entries);
* the store has an unreconciled 5m gap within the analyser's look-back (`indicator_warm_up_candles` / `max_gap_candles`
  config, default 6 candles = 30 min) — D-4 — until either the gap is filled and replayed, or N clean candles
  (default 24 = 2 h, config `warm_up_candles_after_gap`) exist after it;
* the analyser/strategy runner has not replayed since the last store insertion (`replay_epoch` < `store_epoch`, §7.7);
* a recovery is in progress;
* the latest tick is older than `max_entry_tick_age_seconds` (default 10) for a live entry.
Refusals recorded via `book.decision("entry guard refused", …)` with the reasons. Strategies, the analyser and STP
continue to run (their records unchanged); only sending is refused. The pause switch remains separate and
owner-controlled; the guard never writes the pause file.

### 7.5 RecoveryController (single owner of corrective actions)

Owns a small state machine stepped each second; at most one IG call per step; all actions logged + journalled.

```
IDLE ─STALE─> RESUBSCRIBE (same LS session: unsubscribe+subscribe both items; 1 attempt; wait 60 s for a price)
   └─fail─> RECONNECT (new LS session with CURRENT REST tokens; backoff 60,120,300,600 s, max 4 per stale episode,
                       min 10 min between full reconnects)
   └─fail with auth refused, or a REST call reports token invalid─> RELOGIN (the existing single controlled re-login
                       via client._relogin under _login_lock; never a second IGClient) then RECONNECT once
   └─all exhausted─> GIVE_UP_ALERT: stay STALE, alert every 30 min, keep probing REST every 5 min; resume the ladder
                       when the probe shows IG trading and the stream still silent, at most once per hour
On first price after any step ─> BACKFILL (7.7) ─> REPLAY ─> WARMING_UP ─> IDLE
```

* **D-2**: on any REST re-login (`IGClient._relogin` bumps `_session_number`), the controller schedules a stream
  renewal at `next 5m boundary + 20 s` (just after IG publishes the finished candle), then BACKFILL closes any loss.
  Hook: an `on_relogin` callback on `IGClient` (new) or the controller polling `client._session_number`.
* Non-blocking waits: replace `self._wait(wait)` in `PriceStream._reconnect` (`ig/stream.py:213`) with a scheduled
  "reopen at" time so `every_second` (trade management, reconcile, status) keeps running during backoff.
* Budget/caps (config `[recovery]`): `max_reconnects_per_hour` 6, `max_relogins_per_day` 3 (beyond → FAILED + owner),
  `history_points_per_episode` 300, `history_points_per_day_auto` 600 (above → plan only, alert, owner runs gap-go),
  plus the history door's own checks unchanged.
* **One-session guard (cross-process)**: an exclusive `fcntl.flock` on `data/control/ig_session.lock` held by the
  service for its lifetime (taken before `client.connect()`, `prices/service.py:191`) and by every CLI that constructs
  `IGClient` (`prices/run.py`, `history_fill go/gap-go`, `long_history`, `ig/check.py`, `ig/find_market.py`). The CLI
  refuses with "the price service holds the IG session; use the service's recovery or stop it first". Put the lock in
  `IGClient.login()` so no caller can forget it. Holder pid + since written into the lock file for diagnosis.
* **Store write lock**: an exclusive `flock` on `<candles>/<PAIR>/.store.lock` around every `CandleStore` mutation
  (`add`, `replace_with_fuller`, `relabel`, `record_gap`, `note_gap`, `compress_old`, `remove_leftover_temp_files`),
  shared lock optional for multi-file reads by the planner/dashboard. With the session lock, CLIs that write candles
  cannot run while the service runs anyway; the store lock protects offline tools and future pairs.
  `remove_leftover_temp_files` should only remove temp files whose pid is not alive.

### 7.6 Position management independent of the feed (OR-2 last sentence)

* Move `sender.reconcile`, `_sync_ig`, `_take_gone`, `_take_recovered`, `_take_corrections` to a **wall-clock**
  schedule (every 60 s while trades are open or orders unresolved; every 5 min otherwise), in addition to after each
  candle. Bounded REST use: ≤1 `GET /positions` per minute.
* While feed ≠ HEALTHY and a trade is open: once per 30 s read `GET /positions/{dealId}` (snapshot bid/offer) and feed
  a **REST bar** to `TradeManager.on_bar` restricted to **time-based decisions only** (scheduled close, news close,
  close retries). Profit lock / ladder / trail / rejection exits are not evaluated on REST samples (they are
  path-dependent); the owner gets one alert "price-path exits suspended for trade X; IG stop and limit in force".
* Never block the main loop for stream backoff (§7.5), so these keep running.
* Live close needs no price (market order), so a forced close works during a stream outage.

### 7.7 Sequenced recovery pipeline (OR-3)

Two counters make sequencing checkable: `store_epoch` (incremented on every non-live store insertion/replacement,
persisted in `data/feed_health/<PAIR>/epochs.json`) and `replay_epoch` (set by the engine after a full replay).

1. **Stream back first.** The pipeline starts only when the detector sees live prices again (HEALTHY-candidate). Live
   5m candles keep being stored by the feed as normal. Entries stay refused (WARMING_UP).
2. **Wait for the boundary.** Start backfill at the first `5m boundary + 20 s` after prices resume, so the first live
   finished candle is in the store and the gap is closed on both sides (`gap = (newest stored before outage, first
   live candle)`).
3. **Plan within budget.** `requests_for_recorded_gaps(store, hours, max_points, within=gap)`
   (`prices/history_fill.py:127-142`), minus slots already marked "IG does not hold" (new note on the gaps row via
   `note_gap`, so they are not re-requested every time). If points > episode cap → no fetch, alert with the plan
   (owner runs gap-go after stopping or via a new service-side "approved gap fill" request file, the pattern used by
   `orders/test_order.py`).
4. **Fetch through the history door on the service's own client** (`HistoryDoor(client, settings.history, …)`) — one
   request per loop step; refusals (budget, block marker, floor) stop the pipeline and alert, never retry in a loop.
5. **Store write** on the main thread (store lock held): `apply_fill` (only asked-for missing slots, never overwrite,
   `prices/history_fill.py:145-162`), mark unreturned slots "IG does not hold", `store_epoch += 1`.
6. **Aggregate rebuild**: `rebuild_incomplete` (`prices/builder.py:82-102`) for the filled slots, then a
   `build_missing` pass that builds every aggregate bucket with stored 5m and no stored candle, ignoring the
   "would overlap" skip for empty slots (D-8); then `build_due`. Then the store check; gap rows noted "filled by
   recovery <ts>".
7. **Analyser + strategy replay**: rebuild the engine's `StateTracker` + `StrategyRunner` from the week's open
   (`Trading.start` path `trading/engine.py:171-176` factored into `Trading.rebuild(now)`; keep `fired`, open trades,
   meta) and reset `StatesUpdater` (new tracker, replay with journal comparison). Never send ideas for the past
   (`runner.step()` as at start-up). Replay differences → alert (D-4 last bullet). `replay_epoch = store_epoch`.
   This is mandatory: the index-based `advance`/`step` (§6.5) would otherwise re-step shifted candles.
8. **Levels** recomputed (`LevelsUpdater(now)`), pivots validated (D-5 policy).
9. **STP reconciliation**: start one planner run (`PlannerUpdater`), which reconciles automatically from the store
   (`planner/opportunities.py:357-459`); wait for its exit (flock released) or a timeout; read its result. STP
   authorisation stays fail-closed on any gap left in "review" or IG-not-held slots (`stp/authorise.py:87-158`).
10. **Entry admission** — EntryGuard allows again only when all hold:
    * detector HEALTHY for `recovered_after_seconds` with candles arriving on time;
    * no unreconciled 5m gap inside the analyser look-back, or `warm_up_candles_after_gap` clean candles since it
      (slots IG does not hold count as permanent gaps: entries resume only by the clean-candle rule);
    * `replay_epoch == store_epoch`;
    * planner run after the last store write completed (or STP gating off);
    * no recovery step pending, no unresolved order.
    Admission is journalled with the evidence.

**Start-up catch-up (D-11)**, same pipeline, different trigger:
* Reorder `serve()`: `client.connect()` → **`stream.start()` immediately** → then `_start_trading` (events queue until
  the main loop pumps them; single thread, so no race) — shortens the blind window from ~22 s to ~3 s.
* After the first live finished candle (or at `boundary + 20 s`), if the newest stored candle before it is older than
  its predecessor slot, BACKFILL the missing slots (≤12 points, the last hour only; older gaps → plan + alert).
  A refused/failed history call never delays the stream (stream already running).
* Entries stay refused until steps 6–10 complete (WARMING_UP at every start).

### 7.8 Risks

| Risk | Mitigation |
|---|---|
| Reconnect loop against an IG outage burns logins / trips `StartLimitBurst` / IG throttling | ladder caps, min interval, no re-login unless auth refused or REST token invalid; FAILED state; exit 78 path unchanged |
| A second IG session (CLI) invalidates the service tokens | cross-process flock in `IGClient.login` |
| False STALE in thin markets → needless reconnects | per-phase thresholds + REST probe confirmation before RECONNECT |
| REST probe/positions polling consumes the non-history request allowance | ≤1 probe/min only while SUSPECT+, ≤1 positions read/min with trades open |
| Resubscribe/reconnect at a boundary loses the forming candle | schedule at boundary + 20 s; BACKFILL closes any loss |
| History allowance exhausted by repeated recovery | per-episode/day caps, IG-not-held marker, door checks unchanged |
| Replay mid-session changes analyser state seen by open trades (rejection exits, ladder market_state) | open trades keep their recorded `market_state`; replay never sends; differences alerted |
| Concurrent store writes (CLI vs service, planner reads mid-write) | session lock prevents CLI writers while service runs; store flock; planner reads tolerate per-file atomicity |
| Main-loop blocking (Telegram 15 s timeout, history fetch ~1 s, sender confirms) delays pump | cooperative one-call steps; consider async Telegram later |
| Time-based exits on REST snapshot differ from the replay's bar rules | limited to scheduled/news closes and retries; logged as "REST price" |
| Status.json write cadence change affects dashboard | wall-clock write every 5 s, same file and schema plus `feed` block |
| Changes to `ig/stream.py` regress candle storage | keep `PriceStream` API; existing stream tests unchanged; fake-transport replays |

### 7.9 Acceptance tests (offline, fake transport/clock/client; none touch production paths — see D-7)

Detector / phases
1. `MarketPhase` boundaries incl. BST/GMT and NY close; Sunday 21:00, 21:55/23:15 roll, holiday date.
2. Silence 120 s active → SUSPECT; 300 s → STALE; same silences in `daily_roll` → no STALE; Sunday open 29 Nov
   pattern (298 s, 2999 s gaps) → SUSPECT, STALE only if probe shows IG trading or silence ≥ 1800 s.
3. Probe: IG `TRADEABLE` with newer updateTime → STALE at once; `EDITS_ONLY/CLOSED` → stays SUSPECT/CLOSED.
4. STALE alert repeats every 30 min; recovered alert once.
EntryGuard
5. Each refusal reason blocks `_place` for live and candle ideas; strategies' records unchanged vs. a no-guard run
   except the order rows; pause switch independent.
6. Gap > 6 candles inside look-back → refused until 24 clean candles or recovery + replay.
Recovery controller
7. Ladder order, caps, min interval; no `IGClient()` constructed; ≤1 `_relogin` per episode; FAILED after caps.
8. Non-blocking backoff: `every_second` keeps running during a 300 s wait (trade manager called with REST bars).
9. Fake `client-token-invalid` on `GET /positions` → one re-login → stream renewed at boundary+20 s → no candle lost.
Session/store locks
10. A CLI `IGClient.login()` while the lock is held → refused before any HTTP call.
11. Two writers on one day file under the store lock → both candles present; temp cleanup keeps live-pid temps.
Pipeline
12. Fill inserts earlier candles while running → tracker/runner rebuilt; state equals a fresh start-up replay
    (regression for the index bug, `analyser/market_state.py:136-140`).
13. `build_missing` builds 1h 00:00–10:00 and 4h 00:00/04:00 for the 30 Nov shape (D-8); never replaces a stored
    candle.
14. IG returns fewer candles than asked → slots marked IG-not-held, not re-requested, STP gap stays open
    (fail-closed), EntryGuard uses the clean-candle rule.
15. Budget refusal / block marker → pipeline stops, alert, stream unaffected.
16. Start-up with store ending one candle back (D-11) → stream subscribed before trading start; 1 history request;
    candle stored; no gap row left open; with history refused, stream still starts and the gap is recorded.
Position management
17. Silent stream with an open trade crossing 20:30 UK → forced close sent on the REST bar; reconcile runs every
    60 s; owner close detected without candles.

### 7.10 Incident replays needed (fake transport driven from the real logs)

1. **29–30 Nov silent stream**: events from `logs/prices.log.2` and `logs/prices.log.1` (connected since Sat 14:31; Sun
   21:00 sparse; last tick 23:05; resume 11:58:33). Expect: SUSPECT/STALE timing per phase (Sunday not exempt;
   STALE by ~23:40 at the latest, earlier with the probe), RESUBSCRIBE then RECONNECT ladder, no second IGClient,
   30-min repeat alerts (≈25 instead of 1), trade manager and reconcile still running, no entries 12:00–12:59 (the
   12:15 and 12:59 slow grind entries are refused), BACKFILL of 153 slots within one episode cap of 300 points (or
   plan+alert if the cap is lower), aggregates incl. 1h 00:00–10:00 built, replay, planner reconciliation, admission
   only after the clean-candle/replay criteria.
2. **Token-invalid re-logins** (29 Nov 22:00:02 and 30 Nov 12:00:03, both on `GET /positions`): expect one REST
   re-login each, a stream renewal at 22:05:20 / 12:05:20, no candle lost, `relogin` caps respected.
3. **1 Dec 06:44:53 restart**: SIGTERM at 06:44:53, start 06:44:54, store newest 06:35. Expect stream subscribed ≈06:44:58
   (before the 06:45:00 close) so 06:40 arrives live; in the variant where the restart is later (06:45:05), BACKFILL
   of 1 slot after the 06:45 candle, 1h 06:00 rebuilt 12/12, PD-5 opportunities reconciled, entries refused until
   replay done.
4. Optional: 30 Nov 18:31–19:08 maintenance stop (3-candle gap) replayed as a start-up catch-up of 3 slots (≤12 points).

### 7.11 Suggested build order (fits the register's order)

D-3 feed metrics in status.json + ready check → detector + phases (D-1 detection) → EntryGuard (D-4) →
non-blocking backoff + controller ladder (D-1 recovery, D-2) → session flock + store flock → start-up reorder +
catch-up (D-11) → `build_missing` (D-8) → pipeline with replay and planner reconciliation → wall-clock position
management. Each behind a switch, defaults off, per the project's pattern.
