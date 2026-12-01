# OR-1: test isolation from production — inventory and design input

Read-only investigation of /opt/autobot at 695cfed (branch deploy-23nov), 1 Dec 2026. No test was run, no module
imported, nothing written under /opt/autobot. All refs are `path:line` at 695cfed.

---

## 0. Headline facts

1. **Source of the history.log writes (confirmed):** `tests/technical/test_long_history.py:144-152`
   (`test_go_refuses_while_the_price_service_is_logged_in`) calls `lh.main(["go","--pair","EURUSD"])`.
   `prices/long_history.py:389-390` then runs `setup_logging(settings.housekeeping, "history", console=False)`.
   The settings come from `pretend()` (`tests/technical/test_pairs.py:78-86`). That helper rewrites only lines matching
   `^folder = "/opt/autobot/data/(\w+)"`, so `[housekeeping] log_folder = "/opt/autobot/logs"`
   (`config/settings.toml:622`) is left as the production path. `housekeeping/logs.py:81-101` attaches a
   `SizeAndAgeRotatingHandler` for `/opt/autobot/logs/history.log` to the **root logger** and never removes it. Unlike
   `tests/technical/test_planner.py:524,592`, `test_stp_technical.py:166` and `test_stp_review_20261125.py:175`, this test
   does **not** patch `setup_logging`. From then until the end of the session, every log record from every later
   test is appended to the production history.log (EURUSD analyser lines, the fake IG login with account ****CC55,
   tracebacks, 4 Nov dates).
   - Evidence: `logs/history.log` has 7,805 lines. About 1,524 test lines come from each of 6 pytest runs
     (30 Nov 18:40–18:42 and 19:27–19:29; 1 Dec 07:13–07:15, 07:32–07:34, 07:48–07:49). They are interleaved with
     **real** IG history-door lines (30 Nov 19:08, account ****G4CJ). The test runs' fake "Logged in to IG … ****CC55"
     lines look the same as real ones, which is an audit hazard.
   - The handler also **rotates and deletes production logs**. `shouldRollover`/`doRollover`/`remove_old_files` are at
     `housekeeping/logs.py:59-78`. `history.log.started` was rewritten at 30 Nov 18:40:43 by the test run, and the
     rotation at that moment pushed the real log to history.log.1.
2. **Earlier pollution of trading records:** `data/records_test_junk_20261108/GBPUSD/trades.jsonl` holds a fake trade
   (deal_id `DIAAA1`, 4 Nov, entry_price "100"). Tests wrote it into the production records on 8 Nov.
3. **Tests protect paths by convention only.** No central mechanism exists. Each test (or helper) overrides the
   folders it knows about, and anything it forgets resolves to `/opt/autobot/...`.
4. **The network guard exists but is limited.** `tests/conftest.py:15-37` is a function-scoped autouse monkeypatch.
   It does not cover collection or import time, session fixtures, threads that outlive a test, subprocesses,
   `socket.connect_ex`, DNS (`getaddrinfo`), or UDP `sendto`.
5. **The secrets path is not redirectable.** IG credentials always default to the hard-coded real `.env`
   (`ig/secrets.py:12,41`: `load_credentials(path=ENV_PATH)`, default bound at definition time). `AUTOBOT_ENV_FILE`
   redirects only the switches, Telegram, Finnhub and dashboard secrets.

---

## 1. How settings and config are loaded

### 1.1 Loader
- `config/settings_loader.py:25` `DEFAULT_PATH = Path(__file__).resolve().parent / "settings.toml"`. This is the
  settings.toml **of the checkout the module was imported from** (worktree or /opt/autobot).
- `config/settings_loader.py:26` `PATH_ENV_VAR = "AUTOBOT_SETTINGS"`, and `:847-851`
  `load_settings(path=None, *, switches_from=None)`: path = argument, else `$AUTOBOT_SETTINGS`, else `DEFAULT_PATH`.
  **An override hook already exists.** Only one test uses it, in a subprocess (`tests/technical/test_settings.py:774`).
- `config/settings_loader.py:909-913` `load_or_exit()` = `load_settings(path, switches_from=env_path())`. Every program
  calls it at start-up.
- Path validators: `_absolute_file` (`:255-258`) and `_absolute_folder` (`:261-264`) require a leading `/` and nothing
  more. The schema entries that use them are at `:301, 312, 326, 329, 333 (pause_file), 339 (status_folder), 349, 357,
  376, 588, 613, 623 (log_folder), 631, 643`. Because the schema is explicit, **every path setting can be listed by
  introspecting `SCHEMA`** for these two validators.

### 1.2 .env
- `config/env_file.py:15` `ENV_PATH = <checkout>/.env`, `:17` `ENV_PATH_VAR = "AUTOBOT_ENV_FILE"`,
  `:20-21` `env_path()` = `$AUTOBOT_ENV_FILE` or `ENV_PATH`.
- Readers that honour `env_path()`: switches (`settings_loader.py:913`), Telegram `alerts/telegram.py:61-71`
  (`load_telegram`), Finnhub `news/finnhub.py:47-56` (`load_key`), dashboard `dashboard/auth.py:43-44`
  (`load_secrets`), and `trading/replay_check.py:76`.
- Readers that **ignore** it and always use the hard-coded `ENV_PATH` (the IG secrets):
  - `ig/secrets.py:41` (default argument, bound at import)
  - `ig/check.py:20,28`
  - `ig/find_market.py:29`
  - `prices/service.py:115` (`client or IGClient(settings.ig, load_credentials(ENV_PATH))`)
  - `prices/run.py:60`
  - `prices/history_fill.py:472,524`
  - `prices/long_history.py:358,442`
- Only `/opt/autobot/.env` exists (mode 600, owner autobot, so readable by the test process). None of the ~60
  worktrees has one, so a worktree run would get `IGLoginFailure("missing-env-file")`. **A pre-commit run inside
  /opt/autobot would read the real IG credentials** if any test reached one of these defaults without passing
  `creds`/`client`. No test does so today (statically checked: `test_ig_connection.py:228-545` uses tmp files;
  `find_market.main` and `check.run` get injected creds), but nothing enforces it.

### 1.3 Every folder and path setting (config/settings.toml)
| setting | line | production value | contents |
|---|---|---|---|
| news.folder | 52 | /opt/autobot/data/news | calendar.json |
| orders.folder | 74 | /opt/autobot/data/orders | `<PAIR>/orders.jsonl` (journal, `orders/sender.py:209`); test_queue / ig_check files |
| trade_manager.folder | 108 | /opt/autobot/data/trade_manager | `<PAIR>/open_trades.json` (`trade_manager/manager.py:353`), decisions.jsonl |
| records.folder | 113 | /opt/autobot/data/records | trades.jsonl, decisions.jsonl, summary_sent.json (`trading/engine.py:600`) |
| trading.pause_file | 120 | /opt/autobot/data/control/pause_new_trades | read `trading/engine.py:314`, `dashboard/server.py:107`; written `dashboard/server.py:252` |
| dashboard.status_folder | 132 | /opt/autobot/data/trading | `<PAIR>/status.json` (`trading/engine.py:744-748`) |
| safety.folder | 153 | /opt/autobot/data/safety | |
| levels.folder | 167 | /opt/autobot/data/levels | |
| analyser.folder | 524 | /opt/autobot/data/analyser | state_changes.jsonl, replay_differences |
| candles.folder | 601 | /opt/autobot/data/candles | the live candle store |
| housekeeping.log_folder | 622 | /opt/autobot/logs | `<name>.log` + `.started` |
| history.folder | 631 | /opt/autobot/data/history | ledger.json, ig_allowance.json (the IG budget) |
| alerts.folder | 655 | /opt/autobot/data/alerts | sent.json (`alerts/telegram.py:37`), ready.json (`alerts/ready.py:42`) |
| planner.folder | 686 | /opt/autobot/data/planner | current.json, recommendations.jsonl, technical.json |

Network endpoints in settings: `news.finnhub_url` (:31), `alerts.telegram_url` (:647 region,
`https://api.telegram.org`), and `ig.demo_base_url` (:547). The last is pinned by `_exactly(...)` at
`settings_loader.py:651`.

### 1.4 What tests can override today
- `tests/conftest.py:82-89` `pretend_switches` (autouse, **function** scope): sets `AUTOBOT_ENV_FILE` to a basetemp
  file holding `PRETEND_SWITCHES` (`:53-79`, no secrets). It does **not** set `AUTOBOT_SETTINGS`. Because it is
  function-scoped, import, collection and session-fixture code still sees the real `.env` through `env_path()`.
- No fixture redirects settings paths. Ad-hoc patterns:
  - `pretend()` regex (`test_pairs.py:78-86`). It misses `log_folder`, `pause_file` and `status_folder`. Used by
    test_pairs and test_long_history.
  - `Over(...)` overrides in `tests/technical/test_trading.py:28-37` (`S`). It covers orders, tm, safety, records,
    pause and status. It does **not** cover candles, levels, analyser, alerts, news, history, planner or log_folder.
    Re-exported to test_records, test_dashboard, test_test_order and several functional tests.
  - `tests/stp_fixtures.py:22-23` and `tests/stp/harness.py:29-31` (pause and status).
  - `tests/planner_helpers.py` `Over/section`. `with_folder` is in test_planner.
  - `test_service.py:71-80` `_settings` copies candles and levels but uses `housekeeping=copy(SETTINGS.housekeeping)`
    unchanged. It is safe only because `serve(..., logs=False)`.
- **15 test modules call `load_settings()` (production paths) at module level during collection:**
  - functional: `test_rejection_real_candles.py:24`, `test_market_states_real_candles.py:32`,
    `test_execution_integrity_real_candles.py:20`, `test_trend_day_real_candles.py:17`,
    `test_bounce_real_candles.py:27`, `test_levels_real_candles.py:22`, `test_planner_scenarios.py:29`,
    `test_news_real_calendar.py:20`, `test_live_entries_real_candles.py:14`, `test_analyser_real_candles.py:23`
  - technical: `test_ig_connection.py:24`, `test_planner.py:33`, `test_rules_9_and_11.py:15`, `fake_stream.py:15`,
    `test_trend_day.py:13`

  Every object built from these without a per-test override points at production.

---

## 2. Tests and test-imported modules that touch production paths

### 2.1 Writes (confirmed or evidenced)
- **history.log:** see §0.1. Writer chain: `test_long_history.py:150` → `prices/long_history.py:385-390` →
  `housekeeping/logs.py:81-101` (root handler) → `:34-78` (rotation and deletion).
  `prices/history_fill.py:445-446` has the same `setup_logging("history")` pattern. Today it is reached only through
  `history_fill.main(["plan"])` with no `--pair` (`test_pairs.py:307-309`), which exits in argparse before logging.
  It is one argument away from the same leak.
- **Import-time handlers:** none. No module-level `FileHandler`, `basicConfig` or `addHandler` exists in production
  packages. The only root-handler installer is `setup_logging`, called from `planner/__main__.py:82`,
  `dashboard/server.py:366`, `prices/service.py:76` (gated by `logs=True`), `prices/run.py:45`,
  `prices/long_history.py:390` and `prices/history_fill.py:446`. Module-level side effect: `config/__main__.py:17`
  (`load_or_exit()` at import). It runs only via `python -m config`.
- **Records:** fake trade DIAAA1 in `data/records_test_junk_20261108` (8 Nov). The test-side cause was fixed then,
  but no guard was added.
- **Repo-local writes on each pre-commit run in /opt/autobot:** `/opt/autobot/.pytest_cache/` (cacheprovider) and
  `__pycache__/*.pyc` next to the code the services import. These are benign but are writes into the production tree.
- An mtime scan of all /opt/autobot files over the 6 test windows found only `logs/history.log` and `.started`.
  `data/candles/GBPUSD/archive_rebuilt/4h/2026-11-30.csv` (18:42:47) shows reason "gap fill", the real 30 Nov
  recovery, not a test.

### 2.2 Latent write risks (static, not proven to fire)
- Any test that builds a writer from a module-level `SETTINGS`/`S` (§1.4) without overriding that writer's folder.
  Examples: the analyser `StatesUpdater`, `LevelsUpdater`, `Alerts`/`Telegram._save` → `alerts.folder/sent.json`,
  `HistoryDoor` → `history.folder/ledger.json`, planner `Keeper`. Only a guarded run can enumerate these reliably;
  static coverage is too broad.
- `pretend()` (`test_pairs.py:80`) leaves `pause_file` (prod, read by the engine) and `status_folder` (prod, written
  by the engine every 5 s) unredirected for every caller.
- `serve()` called without `alerts=` (`test_pairs.py:214`) → `Alerts.from_env(settings)` (`alerts/telegram.py:168-173`).
  It is safe only because the pretend env has no TELEGRAM_* keys.

### 2.3 Reads of production state (non-hermetic; results drift with live data)
- Live candle store or calendar through module-level `SETTINGS`: the 10 functional `*_real_candles` /
  `*_real_calendar` / `test_planner_scenarios` modules (§1.4). 13 modules `skipif` when the folder is missing, so
  they would silently skip once redirected.
- Hard-coded production data paths:
  - `tests/stp/harness.py:13` (LIVE_DATA candles 2026-11-24)
  - `tests/functional/test_stp_integration_20261124.py:34`
  - `tests/technical/test_stp_integration.py:25`
  - `tests/functional/test_stp_stage_b_20261125.py:22`
  - `tests/functional/test_stp_final_validation_20261120.py:27` (data/research/stp_validation_store)
  - `test_stp_structural_history_20261120.py`
- The engine reads the real `pause_file` (`trading/engine.py:314`) whenever a test's settings do not override it.
  If the owner pauses trading, a test outcome could change.
- `tests/stp/fixtures/lifecycle_20261127/make_fixtures.py:31` inserts `/opt/autobot` into `sys.path`. It is a
  generator script, not collected.

---

## 3. Broker connectivity and alert sending

### 3.1 Where connections are made
- **IG REST:** `ig/client.py:112-128` `IGClient(ig_settings, credentials, http=None, ...)`. The base URL is
  `ig_settings.demo_base_url` (`:124`; `https://demo-api.ig.com/gateway/deal`, settings.toml:547). `:128` creates
  `requests.Session()` if no `http` is injected, and `:185` calls `self._http.request(method, base_url+path, ...)`.
  Login is `:206-217` `POST /session` v2, account switch `:349` `PUT /session`, logout `:426` `DELETE /session`.
  Historical prices go only through `ig/history.py` (HistoryDoor).
- **Lightstreamer:** `ig/stream.py:319-369` `LightstreamerTransport.open`. It lazily imports `lightstreamer.client`
  (lightstreamer_client_lib 2.2.3, which uses aiohttp, its own threads and an event loop) and calls
  `LightstreamerClient(endpoint, None)` with the user and password (CST/XST tokens) from the REST login. The endpoint
  comes from the login reply (`ig/client.py:252-256`).
- **Telegram:** `alerts/telegram.py:88-92` (`requests.Session()` unless `http=` is injected). The URL is
  `alerts.telegram_url`; credentials come from `load_telegram` via `env_path()`.
- **Finnhub:** `news/finnhub.py:101` `requests.Session()`. The key comes from `load_key` via `env_path()`.

### 3.2 Existing fakes and guards
- `tests/conftest.py:15-37` blocks AF_INET/AF_INET6 `socket.connect` (**including loopback**, so the current suite
  already passes with loopback blocked), `socket.create_connection`, and `requests.adapters.HTTPAdapter.send`.
- Guard self-tests: `tests/technical/test_ig_connection.py:559-567` (real `requests.get` to the IG session URL, and an
  `IGClient` without an injected http, both raise "Test tried to").
- Fakes:
  - `FakeIG`, `Reply`, `login_ok` etc. (used in test_ig_connection, test_pairs, test_service)
  - `PretendIG` (`tests/technical/test_orders.py`)
  - `FakeTransport` / `new_transport` (`tests/technical/fake_stream.py:35-60`). The stream tests always pass
    `transport_factory=`.
  - Pretend alerts `SimpleNamespace` (`test_trading.py:102-104`)
- Gaps in the current guard:
  - Function scope means it does not cover collection or import, session fixtures, or leaked threads after teardown
    (Lightstreamer and aiohttp threads, `serve()` threads in `test_trading.py:290,330` and `test_pairs.py:214`).
  - It does not patch `socket.connect_ex`, `sendto` (UDP/DNS), `getaddrinfo` (a DNS lookup of demo-api.ig.com
    still leaves the host), or `urllib`/`http.client` before connect.
  - Subprocesses do not inherit monkeypatches: `test_planner.py:532,583` (`python -c` in ROOT, inheriting env),
    `test_stp_dashboard.py:307`, `test_settings.py:772,784`, `test_stp_chart_follows_live.py:78` (node).
  - IG credentials can be read from the real `.env` (§1.2) before any request is blocked. A blocked request is
    caught, but by then the secret is loaded and may surface in tracebacks or logs.
  - Many production paths catch broad `Exception` and log it (`planner/__main__.py` run, `prices/service.py:84-91`
    trading_after_candle, `Alerts.from_env`). A `RealNetworkUsed` raised inside them is **swallowed**, the test can
    pass, and the attempt goes unnoticed.
- No `pytest-socket` or similar plugin is installed. Only pytest 9.2.0 is in `.venv`.

---

## 4. Pre-commit hook and run_tests.sh
- `core.hooksPath = hooks` (`.git/config`, relative, so each worktree uses its own `hooks/`).
  `hooks/pre-commit`: `cd "$(git rev-parse --show-toplevel)"` → `./run_tests.sh -q`.
- `run_tests.sh`: `cd "$(dirname "$0")"`; `exec .venv/bin/python -m pytest "$@"`.
- `pytest.ini`: `testpaths = tests`, `addopts = -v`. There is no `--basetemp` and no `-p no:cacheprovider`.
- Effective cwd and rootdir are the committing checkout. `tests/conftest.py:8` puts that checkout first on
  `sys.path`, so `DEFAULT_PATH` = that checkout's `config/settings.toml`. **Its contents are absolute `/opt/autobot/...`
  paths, so a run from any worktree still writes to and reads from production `/opt/autobot/logs` and `/data`.**
  The six polluting runs above prove this; the 1 Dec runs came from other sessions' commits.
- Every worktree's `.venv` is a symlink to `/opt/autobot/.venv` (checked for 7 of ~60 worktrees). The interpreter and
  site-packages are shared with production (read-only use).
- pytest basetemp `/tmp/pytest-of-autobot/pytest-N` is shared by all concurrent sessions and worktrees.

---

## 5. Proposed isolation design

Principles:
- **Deny by default.** Enforce at the interpreter level for the whole process lifetime, not per test.
- **Redirect every path from the schema** rather than by regex.
- **Fail the session on any swallowed violation.**
- **No production code change needed** for steps 1–5. An optional small production hardening is listed in step 6.

### 5.1 M1: session-wide test root and settings redirect (tests/conftest.py, `pytest_configure`)
`pytest_configure` runs before collection. This matters because 15 modules call `load_settings()` at import.
1. Create `TEST_ROOT = tempfile.mkdtemp(prefix="autobot-test-")`, or `$AUTOBOT_TEST_ROOT` exported by run_tests.sh.
2. Load `config/settings.toml` with `tomllib`. For every `(section, key)` whose `SCHEMA` validator is
   `_absolute_folder` or `_absolute_file`, rewrite `/opt/autobot/...` → `TEST_ROOT/...`; any other value →
   `TEST_ROOT/<section>/<key>`. Write the result to `TEST_ROOT/settings.toml` (tomli-w is not installed, so emit a
   small writer or rewrite the matched lines textually). Set `os.environ["AUTOBOT_SETTINGS"]`. This needs no
   production change (`settings_loader.py:26,851`).
3. Write the `PRETEND_SWITCHES` env file into TEST_ROOT and set `os.environ["AUTOBOT_ENV_FILE"]` at session start, not
   just per test. Keep the function fixture (`conftest.py:82-89`) for its per-test monkeypatch semantics.
4. Remove inherited `IG_*`, `TELEGRAM_*`, `FINNHUB_*` and `DASHBOARD_*` variables from `os.environ` (defence in depth).
5. Point `pretend()` (`test_pairs.py:79`) and `test_emerging_ladder.py:301` at the redirected file
   (`os.environ["AUTOBOT_SETTINGS"]`) instead of `DEFAULT_PATH`/`Path("config/settings.toml")`. Tests that check the
   committed production values (`test_settings.py:250` `load_settings()` vs `:195` expecting `/opt/autobot/logs`;
   `:272,299`) must use `load_settings(DEFAULT_PATH)` explicitly. That is a legitimate read of a git-tracked file.

### 5.2 M2: filesystem guard through `sys.addaudithook` (Python 3.12.3, installed in `pytest_configure`)
Audit hooks fire in every thread, for `open`/`io.open`/`os.open`/pathlib, and cannot be removed, so they cover
collection, session fixtures, leaked threads and logging handlers. Monkeypatching `builtins.open` misses `os.open`,
C code and code that bound `open` early.
- `PROTECTED = {realpath("/opt/autobot"), realpath(<checkout root>)}`. For worktrees, the checkout root covers its own
  data/, logs/ and .env.
- **Deny writes:**
  - `open` events with a write, append, create or truncate mode or flags (`w a x +`, `O_WRONLY|O_RDWR|O_CREAT|O_TRUNC`)
  - `os.rename`, `os.replace`, `os.remove`, `os.unlink`, `os.rmdir`, `os.mkdir`, `os.truncate`, `os.chmod`,
    `os.chown`, `os.utime`, `os.symlink`, `os.link`, `shutil.rmtree`, `shutil.copy*` dst

  any of these under a protected root, after `realpath` (catches symlinks). Allowed: `TEST_ROOT`, pytest basetemp,
  `/tmp/claude*`.
- **Deny reads** of `<protected>/.env` (real secrets) always.
- **Deny reads** of `/opt/autobot/data/**` and `/opt/autobot/logs/**` unless the test carries
  `@pytest.mark.production_data` **and** the run sets `AUTOBOT_ALLOW_PROD_READS=1`. Owner decision; see M7.
- On violation: append `(nodeid, event, path, stack summary)` to a session ledger **and** raise `ProductionAccess`.
  `pytest_runtest_makereport` fails the current test if the ledger grew during it, even when production code
  swallowed the exception. `pytest_sessionfinish` sets `session.exitstatus = 1` if the ledger is non-empty, including
  violations from collection or threads.
- Permitted: `.pyc` writes are avoided via `PYTHONDONTWRITEBYTECODE=1` (M6) rather than allowlisted.

### 5.3 M3: network guard, session-wide audit hook (keep `conftest.py:15-37` as a second layer)
- `socket.connect` audit event (CPython raises it for both `connect` and `connect_ex`): deny every AF_INET/AF_INET6
  address. Loopback is denied too, as today; the suite needs none.
- `socket.getaddrinfo` / `socket.gethostbyname`: deny any host other than `localhost`/`127.0.0.1`/`::1`/empty. This
  stops DNS leaks from requests, urllib3, aiohttp and Lightstreamer.
- `socket.sendto` / `socket.sendmsg` to an INET address: deny.
- Named denylist for clear messages: `demo-api.ig.com`, `api.ig.com`, `*.ig.com`, Lightstreamer endpoints
  (`*.lightstreamer.com`, IG's `*-apd.marketdatasystems.com`), `api.telegram.org`, `finnhub.io`.
  Message: "Test tried to reach IG (demo-api.ig.com)".
- Keep `HTTPAdapter.send` patched (fails before DNS, gives a clear URL). Make it session-scoped
  (`pytest.MonkeyPatch.context()` in `pytest_configure`/`pytest_unconfigure`) rather than per test.
- Violations go to the same ledger and session fail as M2.

### 5.4 M4: subprocesses
- Add `tests/_guard/sitecustomize.py`, which installs the same audit hooks when `AUTOBOT_TEST_GUARD=1`. In
  `pytest_configure`, export `AUTOBOT_TEST_GUARD=1` and prepend `tests/_guard` to `PYTHONPATH`.
  `test_planner.py:532,583` and `test_stp_dashboard.py:307` inherit it automatically.
- `test_settings.py:772,784` build a minimal `env={...}`. Add the guard variables and `AUTOBOT_SETTINGS`/
  `AUTOBOT_ENV_FILE` there. `:774` already passes `/nonexistent`.
- Audit `subprocess.Popen`: allow `sys.executable`, `node` (`test_stp_chart_follows_live.py:78`) and `git`
  read-only. Deny `systemctl`, `sudo` and anything else, for example `prices/move_to_pairs.py:127` `systemctl
  is-active` when a test forgets to patch `service_state`.

### 5.5 M5: credentials and logging hygiene
- **Sentinel and fail-fast:**
  - The pretend env file carries no IG keys.
  - M2 makes any read of the real `.env` raise, so `load_credentials(ENV_PATH)` fails before a secret is loaded.
  - Add a session assertion that `config.env_file.env_path()` resolves inside TEST_ROOT.
  - Add a canary test that `ig.secrets.load_credentials()` (no argument) raises `ProductionAccess`.
- **Logging:**
  - Add an autouse fixture that snapshots `logging.getLogger().handlers` before each test. Afterwards it removes and
    closes any handler added during the test, and fails if that handler's `baseFilename` is outside TEST_ROOT.
  - Also make `test_long_history.py:144` patch `setup_logging`, as `test_planner.py:524` does.
  - With M1, `log_folder` points into TEST_ROOT anyway.

### 5.6 M6: run_tests.sh and the hook
- Add `export PYTHONDONTWRITEBYTECODE=1`, `export AUTOBOT_TEST_ROOT="$(mktemp -d)"`, and
  `--basetemp="$AUTOBOT_TEST_ROOT/pytest"` plus `-p no:cacheprovider` to the pytest call (or to `pytest.ini`
  `addopts`). This gives no writes into the checkout and no basetemp shared between concurrent sessions.
- The hook itself is fine (it runs the committing checkout's tests). Optionally refuse to run when
  `show-toplevel == /opt/autobot` and HEAD != the deployed commit, which would push commits to worktrees.

### 5.7 M7: production-data tests (owner decision)
- Option A: freeze the needed candle days and calendars into `tests/fixtures/` and point the modules there. The
  precedent is `tests/stp/fixtures/lifecycle_20261127`. This makes the suite hermetic and stable.
- Option B: mark them `production_data`, skip by default in the pre-commit run, and allow read-only access on demand
  (M2 read allowlist).
- Under M1 alone, the 13 `skipif(folder missing)` modules would silently become skips. Make that explicit with a
  reported skip reason, and add a count check so coverage is not lost unnoticed.

### 5.8 Optional production hardening (needs owner approval, separate change)
- `ig/secrets.py:41` → `load_credentials(path=None)` using `Path(path or ENV_PATH)`, and the call sites at
  `prices/service.py:115`, `prices/run.py:60`, `history_fill.py:472,524`, `long_history.py:358,442`, `ig/check.py:28`
  and `ig/find_market.py:29` use `env_path()`, so the IG secrets follow `AUTOBOT_ENV_FILE` like everything else.
  This is not required if M2 is in place.
- `IGClient` refuses to construct with `http=None` when `AUTOBOT_TEST_GUARD=1`. This is belt-and-braces.

### 5.9 Expected breakage on first guarded run
- `test_long_history.py:144-152` fails (writes /opt/autobot/logs). Intended; fix as in M5.
- `test_settings.py` value tests that call no-argument `load_settings()` (`:250`) fail on path values until switched
  to `DEFAULT_PATH`.
- `pretend()` callers, if `pretend()` keeps reading `DEFAULT_PATH`: their `pause_file`/`status_folder`/`log_folder`
  writes are now blocked, so the tests fail until `pretend()` reads the redirected file.
- Real-data modules (§2.3): about 10 module-level-SETTINGS modules skip, and about 6 hard-coded-path modules fail on
  the read guard, until M7 is decided.
- Unknown remainder: tests that write through un-overridden module-level settings. **Recommended rollout:** run once
  with the guard in "record only" mode (ledger, no raise) **in a disposable worktree** to list them, then switch to
  enforce. Note that even that first run must already have M1 in place, or it would itself write to production.
- Subprocess tests, once guard variables are added: expected to pass.

### 5.10 Acceptance tests
1. **Fingerprint invariance:**
   - A wrapper script (outside pytest, for example `tools/check_test_isolation.sh`) records a manifest of
     `(path, size, mtime_ns, sha256)` for `/opt/autobot/logs/**`, `/opt/autobot/data/**`, `/opt/autobot/config/**`
     and `/opt/autobot/.env`. Hash only the small files plus logs, or use size+mtime for the candle store.
   - It runs the full suite from a **worktree**, then re-records the manifest.
   - Pass condition: no differences, except files the live services legitimately changed. Diff against service-owned
     paths (prices.log, candles/GBPUSD today, status.json) by also recording which PIDs hold them, or run while
     markets are closed.
   - Also assert that `/opt/autobot/.pytest_cache` and new `.pyc` files were not created.
2. **Deliberate violations (in-suite meta-tests, each expecting `ProductionAccess` or a session-ledger entry):**
   - `open("/opt/autobot/logs/x.log","a")`
   - `Path("/opt/autobot/data/control/pause_new_trades").touch()`
   - `os.replace` into `/opt/autobot/data/records/...`
   - a logging handler created on a production path
   - reading `/opt/autobot/.env`
   - a write swallowed by `try/except Exception: pass`. The test must still be reported as failed. Use
     `pytester`/`subprocess` to run an inner pytest and assert the inner exit code is non-zero.
3. **Network canaries:**
   - `IGClient(SETTINGS.ig, CREDS).login()` without `http` raises (the existing `test_ig_connection.py:564`)
   - `socket.getaddrinfo("demo-api.ig.com", 443)` raises
   - `socket.socket().connect_ex(("127.0.0.1", 9))` raises
   - a raw connect from a `threading.Thread` started in one test and run after teardown is recorded in the ledger
   - `LightstreamerTransport().open(...)` against a pretend endpoint raises at DNS or connect
   - `Telegram(creds, alerts).send(...)` and Finnhub fetch without `http` raise
   - a subprocess `python -c "import socket; socket.create_connection(('demo-api.ig.com',443))"` fails through
     sitecustomize
4. **Redirect completeness:** for the settings loaded in tests, every `SCHEMA` key with an absolute-path validator
   resolves under `TEST_ROOT`. This auto-covers new path settings. `config.env_file.env_path()` is under TEST_ROOT.
5. **Handler hygiene:** after the session, the root logger has no `_autobot` handlers outside TEST_ROOT.
6. **Hook path:** a commit in a scratch worktree triggers the hook, and acceptance test 1 holds.
