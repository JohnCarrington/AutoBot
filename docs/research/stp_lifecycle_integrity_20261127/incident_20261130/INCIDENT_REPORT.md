# Incident: price stream stalled after the Sunday open (29–30 Nov 2026)

Read-only investigation, Mon 30 Nov 2026, 10:07–10:30 UTC. Nothing was restarted, changed or sent to IG.

## Root cause

IG's price stream (Lightstreamer, opened Sat 28 Nov 14:31 UTC) stayed connected but **delivered almost no prices
from the Sunday 21:00 open**. In 13 hours there were 6 ticks (2 unusable) and 3 five-minute candles; the last price was
Sun 23:05:00. The TCP/WebSocket connection to IG's streaming server is ESTABLISHED and receives ~10 bytes/s of
keep-alives (last receive 0.5 s before the snapshot). The bot has sent nothing on it since subscribing, 43.6 h before.
So the connection is alive but carries no price updates: a "zombie" stream.

Why nothing recovered it (existing code, `ig/stream.py`, unchanged since 7 Nov):
- it reconnects only when the stream **drops** or IG **refuses** its login; a connected-but-silent stream is
  treated as healthy ("Stream connections 1, drops 0, re-logins 0" every hour);
- the "NO PRICES" warning fires once per silent spell. The last one was at 23:12 (Telegram held back as a repeat of
  23:07), then nothing until the 06:00 ready check;
- at 22:00:02 IG rejected the REST session (`client-token-invalid`; the session had been idle since Saturday) and
  `ig.client` made its one controlled re-login. The stream kept its old session; there is no rule to renew the stream
  after a REST re-login.

Contributing: the service ran through the weekend (31 h connected before the open). The same expired-token
re-login happened at the 22 Nov open, and the stream survived it that time. This week the stream was already silent
at 21:00, **before** the 22:00 re-login, so IG's side of the session had probably lapsed over the weekend. IG's
reason cannot be seen from here.

**Phase 2 did not contribute.** The `ig/` and `prices/` code is identical to `fadf228`: two intermediate review
commits touched it and the final commit reverted that, so the net diff is empty. The planner/tracker is a
subprocess started on each stored candle. It ran on all 3 (22:00, 22:05, 23:10) without error and stopped because no
candle followed. Its gap handling worked as designed: the gaps were recorded and the affected opportunities were
marked fail-closed.

## Timeline (UTC = UK time in November)

| Time | Event |
|---|---|
| Sat 28 14:30:13 | Price service started (PID 1440138) after the Phase 2 deployment; one IG login; stream connected 14:31:06 |
| Sat 14:31 → Sun 21:00 | Market closed; 0 ticks (normal) |
| Sun 21:00:00 | 2 ticks, both unusable (OFR blank); 21:02 "NO PRICES" alert (Telegram 13369) |
| 21:05 | IG's finished 21:00 candle had a missing value: not stored |
| 21:30 | **Sunday ready checks FAILED**: no candle since the reopen (Telegram 13370) |
| 21:55 | First price for 50 min; 21:57 "NO PRICES" (Telegram 13371) |
| 22:00:00 | 5m 21:55 stored (buy 13107.7 / sell 13087.9, spread ~20 pips); gap 21:00–21:55 recorded (11 candles) |
| 22:00:02 | IG `client-token-invalid` on the open-positions read → one controlled REST re-login (stream not renewed) |
| 22:00:03 | Tracker: 1430-64 ACTIVE (21:55 candle in zone) and a data-gap mark; **2200-65 created** (BUY, lineage 0000-37) |
| 22:03:26–27 | Last prices for an hour; 22:05 5m 22:00 stored; 1h 21:00 built from 1/12 |
| 23:05:00 | One price after 3,599 s silence |
| 23:07 | "NO PRICES" (Telegram 13373) |
| 23:10:00 | 5m 23:05 stored (buy 13101.7 / sell 13087.8); gap 22:05–23:05 recorded (12 candles, Telegram 13374); 1h 22:00 built from 1/12 |
| **23:10:01** | **Last tracker run**: data-gap marks on both opportunities; 2200-65 ACTIVE. Matches the dashboard's "23:10" |
| 23:12 | Last "NO PRICES" warning (Telegram held back as a repeat) |
| Mon 30 00:00 | No candle → no daily or weekly candle, no 00:00 UK re-plan, no new pivots |
| 06:00:01 | **Daily ready checks FAILED**: candles not arriving, no Sunday daily candle (no pivots), analyser out of date (Telegram 13376). "Logged in" and "stream connected" both showed OK |
| 10:04 | Dashboard: PLANNER NOT RUNNING, 653 min |
| 10:07 | Investigation: both services up since Sat 14:30:13, 0 restarts; stream socket ESTABLISHED, no data |

## The 11 questions

1. **Services:** autobot-prices active, PID 1440138; autobot-dashboard active, PID 1440140. Both started Sat 28 Nov
   14:30:13 (up 1 d 19 h 37 m), 0 restarts. Process healthy (hourly status lines, calendar fetches at 02:32 and 08:32).
2. **IG stream:** connected at the transport level, not delivering prices. The REST session was renewed at 22:00:02;
   whether IG still accepts it is unknown without a call.
3. **Last data:** tick Sun 29 Nov 23:05:00 (buy 13101.7, sell 13087.8; the dashboard's 1.30878 is the sell price).
   M5: 23:05–23:10. H1: 22:00–23:00 (1 of 12 parts). H4: 27 Nov 20:00–22:00; none built since the open.
4. **23:05–23:10:** a single update at 23:05:00 after an hour of silence; at 23:10:00 it closed the 23:05 candle, the
   gap 22:05–23:05 was recorded and the tracker ran (23:10:01). Silent since.
5. **Tracker:** stopped because its upstream stopped. It runs on each stored candle; no candle has been stored since
   23:10.
6. **Phase 2:** no contribution (see Root cause). Its gap handling recorded both gaps and set the fail-closed marks
   as designed.
7. **Sunday-opening validation:** **failed / not achieved.** The 21:30 ready check failed. The tracker's checks ran
   only on 3 single-tick candles with gaps, so test counting and activation on real price action could not be
   validated. 1430-64 activated and 2200-65 was created on those sparse candles; both carry data-gap marks.
8. **Monday midnight:** **did not happen.** No Sunday daily or new weekly candle, no pivots (06:00 check), no 00:00 UK
   re-plan (`last_replan_uk_day` still 29 Nov).
9. **Trades:** AutoBot has **0 open trades** (trading status 23:05, open_trades []). The order journal has nothing
   since Sat 14:30:25 (start-up `funds`/`ready`). trades.jsonl is unchanged since 27 Nov 16:25 and no decision has
   been recorded since Fri 27 Nov 22:00. The last IG check (Sat 28 Nov 13:00) showed 0 positions.
   **Not verified: IG's positions now.** Only a position opened by hand on IG could exist.
10. **Signals and management since the last price:** none. No decisions, ideas, orders or trade-manager events
    (records, orders and trade_manager files unchanged).
11. **Dashboard:** accurate, not a reporting defect. The planner has truly not run since 23:10, because no candle
    arrived. Weakness: the dashboard (and the ready check's "stream connected: OK") does not say that the price feed
    itself is stale.

## Operational impact

- No trading Sun 21:00 → now (about 13 h of Monday Asian and London session): no strategy evaluated, no trade.
- No open AutoBot position was left unmanaged. IG's own state is to be confirmed (below).
- Candle store: gaps 21:00–21:55 and 22:05–23:05 recorded; 23:10 onward missing, not yet recorded (it will be
  recorded at the next stored candle). Sunday's daily, the new week's weekly, and Monday's pivots are missing.
- STP: 1430-64 (SELL) and 2200-65 (BUY) are ACTIVE on sparse, wide-spread data, both with data-gap marks.
  STP authorisation is off, so there is no trading effect.

## Configuration (unchanged)

`/opt/autobot` 695cfed5bca6414df8dd92adfe8cb4153514cd27, clean; `.env` c414e0ff… (`STP_AUTHORISES_ENTRIES=off`);
settings.toml e4f9106f….

## Recommended recovery (each step needs the owner)

1. **Confirm IG positions now.** Either the owner looks on IG's platform (no bot session), or the running service's
   read-only records check runs (`data/orders/ig_check_request.json`; on the existing login). Note that if IG has
   expired that REST session too, the check makes the client's one controlled re-login inside the same process.
2. **Restart the price service** (owner: `sudo systemctl restart autobot-prices.service`): logs out, then a fresh
   login and stream. Watch for ticks and the next 5-minute candle stored, Trading ON with 0 trades taken over, and
   the tracker running again.
3. After the restart, the store records the gap 23:10 Sun → restart. The tracker will mark both opportunities for
   that gap (fail-closed) and run the deferred 00:00 UK re-plan.
4. **Candle recovery** (separate approval, a quiet moment, price service stopped: one IG session): `gap-plan`/`gap-go`
   for Sun 29 Nov 21:00 → restart. That restores the Sunday daily, the weekly and the pivots; Phase 2 then reconciles
   the uncertain hours.
5. **Fix (separate approval; not Phase 3):** a stale-stream rule in `ig/stream.py`. If no price arrives for N minutes
   while the market is open, reconnect the stream (and renew it after any REST re-login); repeat the alert while the
   silence lasts; have the ready check and the dashboard report "price feed stale". Also: restart the price service
   before each Sunday open until that rule exists.
6. Re-run the Sunday-opening validation on the first healthy hour after recovery.

## Evidence (this folder; SHA256SUMS)

`logs/`: price-service and dashboard journals since Sat 14:29, prices.log*.
`state/`: planner current.json, recommendations.jsonl, lineage_map.json, gaps.csv, 5m and 1h 29 Nov, trading
status.json, orders.jsonl, analyser current, alerts sent/ready.
`process_and_socket_snapshot.txt`: services, the stream socket's counters, commit and config hashes.

Side finding (not related): the test suite writes its logs to `/opt/autobot/logs/history.log` (fake account,
EURUSD, 4 Nov dates; Sat 14:50 and 19:58), because the tests load the real settings' log folder.
