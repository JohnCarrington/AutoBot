# Operational resilience proposals (IG DEMO stream incident, 29–30 Nov 2026; D-10 to D-12 added 1 Dec)

These are proposals only. Nothing is implemented. They concern operational resilience, not strategy optimisation, and
are separate from Phase 2 and Phase 3. Each needs the owner's approval before it is built.

## D-1 Silent stream: detection and controlled recovery

**Seen:**
- Sun 21:00 → Mon 11:58 (46,113 s): the Lightstreamer session stayed ESTABLISHED and received keep-alives, but no
  prices arrived.
- `ig/stream.py` reconnects only on a drop or a refused login.
- The "NO PRICES" warning fires once per silence.

**Proposal:**
- **Threshold:** a stale-price threshold during market hours (from `market_hours`). Suggested: no tick for 5 minutes in
  the main sessions, 15 minutes in the quiet hours, and none applied in the first 30 minutes after the Sunday open.
- **First step, in the same process and session:** unsubscribe, then subscribe again. One attempt.
- **If prices still don't come:** a full stream reconnect (a new Lightstreamer session) using the existing REST login.
  - At most one attempt every 10 minutes, with capped backoff.
  - Never a second REST login in parallel; respect the one-session rule.
- **Visibility:** each step is logged and alerted, and the alert repeats every 30 minutes while the silence lasts,
  rather than being held back as a repeat.
- **Tests:** replay this incident's timeline with a fake stream.
- **Note:** a reconnect may not have helped here, if IG DEMO itself was down. Detection and visibility are the main
  gain.

## D-2 Renew the stream after a REST re-login

**Seen:** `client-token-invalid` at 22:00:02 and 12:00:03 led to the client's one controlled re-login, but the stream
kept its old session.

**Proposal:**
- After any REST re-login, use the new tokens (`relogin_for_stream`, `stream_login`) to re-establish the stream at the
  next candle boundary.
- Or at least check the stream's health then: did a tick arrive within N seconds?
- Make it a single-session sequence; don't open a second session.

## D-3 Accurate price-feed health on the dashboard and in the ready checks

**Seen:** the 06:00 ready check reported "logged in: OK, stream connected: OK" while no price had arrived for 7 hours.
The dashboard showed only the planner's age.

**Proposal:**
- Show a price-feed indicator: "last tick" age, the time of the last 5m candle, and ticks in the last 5 and 60 minutes.
  The service can publish these in `status.json`, which it already writes.
- Colour it GREEN, AMBER or RED by market hours.
- In the ready check, replace "stream connected" with "prices arriving (last tick N s ago)".
- Add an hourly tick-count line, which already exists in the log, to `status.json`.

## D-4 Analyser and strategies after a significant candle gap

**Seen:**
- At 12:00 and 12:25 the analyser classified "trend" from indicators spanning a 13-hour gap and a 28-pip jump.
- Two slow grind trades followed (12:15, 12:59).
- On the recovered candles neither state would have occurred.

**Proposal:**
- After a recorded 5m gap of more than N candles (suggested: 6, i.e. 30 minutes) during market hours, mark the analyser
  "warming up" until enough candles after the gap exist for the indicators that decide states. Suggested: 21 for the
  state EMAs and bands, or a fixed 2 hours.
- While warming up, no new entries: a refusal reason in `decide()` alongside the pause.
- Trade management of open trades continues.
- After a successful recovery, warming up ends early, because the store is complete again.
- The analyser's start-up replay already detects that the live record differs from the replay. It could raise an
  alert instead of only writing a file.

## D-5 Daily pivots from an incomplete daily candle

**Seen:** Monday's pivots came from a Sunday daily built from 3 of 36 parts, which put P, S1, S2 and S3 inside a 3-pip
band. Even complete, the Sunday daily is a 3-hour, wide-spread session (13–26-pip spreads at IG DEMO's open).

**Proposal (design decision for the owner):**
- **(a)** Pivots are refused, with no levels and a warning, when the previous daily candle has less than X% of its
  parts (suggested: 80%). The strategies that use them then refuse rather than use bad levels.
- **(b)** For Monday, use Friday's daily, or Friday plus Sunday combined, as many platforms do.
- Either way, the ready check should flag pivots built from incomplete candles as AMBER or RED.

## D-6 STP lifecycle decisions on incomplete higher-timeframe candles (R1)

**Seen:** 2200-65 was invalidated by a 4h close from 3 of 36 parts. On the recovered data that close was not a break.
Phase 2 reconciliation re-checks only destination classifications.

**Proposal:**
- **(a)** A terminal decision (invalidation, structure break) needs a complete candle, as a D-25 re-arm already does.
  An incomplete candle that would end an opportunity marks it "pending evidence" (fail-closed for authorisation)
  instead.
- **(b)** Extend PD-5 reconciliation so that, once the candles are recovered, an INVALIDATED ending whose basis was an
  incomplete candle is re-checked. The result is a recorded correction event; the ending stands and nothing is
  reopened, consistent with PD-5.
- **(c, R3)** When a lineage is rejoined across hours with no stored candle at all, record those hours as uncertain,
  so that a later recovery revisits them.
- This is Phase 2 territory: route it through the Phase 2 review, not Phase 3.

## D-7 Test suite isolation from production logs

**Seen:** the tests write `/opt/autobot/logs/history.log` (fake account CC55, EURUSD, 4 Nov dates). They load the real
`settings.toml`, whose folders are absolute production paths. During this recovery the pre-commit suite ran while the
price service was stopped and the candle store was about to be written.

**Proposal:**
- A test fixture that points every folder setting (logs, data, candles, control) at a per-session temporary directory,
  plus an autouse guard that fails a test if it opens any path under `/opt/autobot/data` or `/opt/autobot/logs`.
- Run the suite from the worktree with its own config copy.

## D-8 `build_due` cannot build bigger candles missing inside the store

**Seen:** after the gap fill, the 1h Mon 00:00–10:00 and 4h Mon 00:00/04:00 candles weren't built. Buckets before the
newest stored candle are skipped as "would overlap" even when nothing is stored there. They were built by hand with
the production builder.

**Proposal:**
- In the gap fill, build every missing bigger candle whose bucket now has stored 5m candles and no stored candle.
- Or add a `build-missing` command to `prices.history_fill`, with the same never-replace rule.

## D-9 No supported store operation to replace a candle with IG's version

**Seen:** replacing the two approved 5m candles, and their complete aggregates, needed a one-off script.
`replace_with_fuller` refuses complete candles or ones with the same number of parts.

**Proposal:**
- A `history_fill replace --from --to` command, run only with the owner's approval and the price service stopped. It
  would:
  - fetch IG's candles for the named slots;
  - show the differences and require an explicit confirmation;
  - archive the old candles (`archive_replaced/`);
  - rebuild the aggregates that hold them, archiving those too (`archive_rebuilt/`).

## D-10 Midnight sequencing: rollover consumers run before an incomplete daily candle exists (added 1 Dec 2026)

**Seen (Tue 1 Dec):**
- Monday's daily had 274 of 288 parts. `build_due` (`prices/builder.py:71`) holds an incomplete candle back so that a late
  5-minute part can still arrive. So the 1d candle was built at 00:05:00, not 00:00:00. On complete days (25–27 Nov) it
  was built at 00:00.
- At 00:00:00 the level update ran with no previous daily candle: "no pivots and no previous day high or low".
- STP's once-a-day re-plan ran at 00:00:03 on that level map.
  - The D-21 retirement of Monday's levels was correct: four opportunities were ended.
  - 0000-73 was created without Tuesday's daily levels. Tuesday's R1 13084.6 lies inside its zone (13077–13085.0) but
    is not a member, so its class and family count are understated.
  - Plans from 01:00 onwards include Tuesday's pivots, e.g. 0100-74 and 0400-75 at the daily pivot 13049.3.
  - 0000-73 is not revised. It stays live with its 00:00 composition.
- Strategies used correct pivots from 00:05.

**Proposal:**
- **(a)** At the day boundary, build the previous day's daily at once from what is stored, with no wait. The ordinary
  late-part rule then rebuilds it if a part arrives. `rebuild_incomplete` already exists.
- **(b)** Or make the level update and STP's daily re-plan wait for the previous daily candle, or for the wait to expire.
  A re-plan run without the previous daily should be deferred, like the existing data-not-fresh deferral, rather than
  marking the UK day as re-planned.
- **(c)** When the pivots appear after a plan was issued that day, re-check the day's live opportunities against the new
  level map, recording an event, not reopening anything.
- Either way, the ready check should report "pivots from an incomplete daily (N of M)".
- This is in the Phase 2 lifecycle area. Route (b) and (c) through the Phase 2 review.

## D-11 A restart that spans a 5-minute boundary loses that candle (added 1 Dec 2026)

**Seen:**
- Both services received SIGTERM at 06:44:53 UTC on 1 Dec, not from this session.
- The price service was back at 06:44:54, but the stream subscribed at 06:45:16, after the 06:40–06:45 candle had ended.
- IG's 5MINUTE subscription delivers only the current candle, so 06:40 was not received. It was recorded as a gap at
  06:50 and alerted (Telegram 13390). STP marked 0000-73, 0100-74 and 0400-75 as authorising nothing until it is
  recovered (PD-5).
- The 30 Nov 18:45 and 19:08 restarts lost nothing because the stream was back inside the same candle.

**Correction to the interim measure "stops should begin and end within one 5-minute candle":**
- The stream must be **subscribed again before that candle ends**. The service takes about 22 s from start to
  subscription.
- In practice, restart only in the first 3 minutes of a 5-minute candle, e.g. at :x0:10–:x3:00 or :x5:10–:x8:00.

**Proposal:**
- At start-up, if the newest stored 5m candle is older than the current candle's start, fetch the missing finished
  candles from IG history in the same session, using the login the service already makes.
  - This is the existing gap-fill path, limited to the last hour.
  - It needs the history budget and the one-session rule respected.
- Or at least have the start-up check offer the `gap-plan` command for it.

## D-12 Automatic OS-update restarts of both AutoBot services during market hours (added 1 Dec 2026)

**Seen:**
- `unattended-upgrades` runs daily at 06:00 plus up to 60 minutes of random delay, weekdays included.
- needrestart (called by apt, Ubuntu mode = automatic) restarts every service that maps an upgraded library.
- 1 Dec: `libexpat1` was upgraded at 06:44:52 and both AutoBot services got SIGTERM at 06:44:53, losing the 06:40
  candle (D-11).
- 27 Nov: the same pattern at 06:38:50/51.

**Proposal:**
- Add a needrestart `conf.d` drop-in setting `override_rc` to 0 for `autobot-prices` and `autobot-dashboard`.
- Updates still install; other services are still restarted; the AutoBot restarts are deferred to the owner's weekend
  window.
- Exact file, verification and rollback are in `OPERATIONAL_RESILIENCE_DECISION_REGISTER.md`; the proposed file is
  `50-autobot.conf`, not installed.

## Interim operating measures (until these are built)

- Restart the price service before each Sunday open.
- On any "NO PRICES" or 5m gap alert during market hours, pause new entries until prices have flowed for about 2 hours
  or the gap is recovered.
- Stops for candle-store maintenance should begin and end within one 5-minute candle, and the stream must be subscribed
  again before that candle ends (start-up to subscription takes about 22 s). See D-11.
