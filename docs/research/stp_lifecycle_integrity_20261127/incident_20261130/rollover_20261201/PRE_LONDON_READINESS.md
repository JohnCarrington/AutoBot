# Pre-London readiness: Tue 1 Dec 2026 (checked 06:57–07:15 UTC, read-only)

Nothing was changed by this session. No IG session was opened. The pause switch is still on.

## Findings

**1. The 01:00 STP plan used Tuesday's pivots.**
- 0100-74 (SELL) was created at 01:00:02 with zone 13049.3–13055.7, which includes the "daily pivot 13049.3" from the
  Mon 30 Nov daily.
- Its primary destination, 13003.9–13014.2, includes Tuesday's S1 13003.9.

**2. 0000-73 is still live without Tuesday's pivot context.**
- It was not superseded or updated: SELL, WAITING, zone 13077–13085.0.
- Its members are the 4h/1h swing lows 13077 and 13077.5, the weekly pivot 13080.8, the historical daily low 13084.1 and
  the H1 EMA100.
- Tuesday's R1 13084.6 lies inside the zone but is not a member.
- It has had no hourly re-check event since creation.
- It carries the 06:40 data gap mark.

**3. Later plans used Tuesday's levels.**
- 0400-75 (BUY) was created at 04:00 on the same daily-pivot zone.
- Every plan since 01:00 used the level map written after 00:05. That map holds P 13049.3, R1 13084.6, R2 13130.0,
  R3 13165.3, S1 13003.9, S2 12968.6 and S3 12923.2, unchanged at 06:55.

**4. The 06:00 ready check said "AutoBot READY for the day".**
- It was sent to Telegram at 06:00:07 (message 13389).
- It does not consider pivot completeness or tick age (D-3, D-5).

**5. Streaming and candles: one new gap, caused by the restart.**
- 00:00–06:35 was continuous: 1h 00:00–05:00 at 12/12 each, 4h 00:00 at 48/48, spread 1.5.
- **Both services received SIGTERM at 06:44:53**, not from this session. The prices service is now PID 1506924, the
  dashboard PID 1506864, with no reboot.
- The stream subscribed again at 06:45:16, after the 06:40 candle ended, so **5m 06:40–06:45 is missing**. It was
  recorded, alerted (Telegram 13390), and marked on all three STP opportunities as PD-5 "authorises nothing" (D-11).
- Streaming since then is normal: live price at 06:57:30, spread 1.5. Commit and configuration are unchanged.

**6. Analyser.**
- At 06:50 it was in consolidation (no direction): bands 7 pips wide.
- Before that it was in emerging trend up from 06:30, which was replayed at the restart.
- `live_through_utc` is current.

**7. STP opportunities.** Planner `current` is true, run 06:55, H1 validated to 06:00, m5 to 06:55.

| Opportunity | Status | Zone | Intermediate | Primary | Uncertain | Gap |
|---|---|---|---|---|---|---|
| 0000-73 SELL (lineage 0000-17) | WAITING | 13077–13085.0 | 13063–13071.5 | 13009.7–13019.6 | [] | 06:40 |
| 0100-74 SELL | ACTIVE 01:45 | 13049.3–13055.7 | 13037.3–13047.3 | 13003.9–13014.2 | [] | 06:40 |
| 0400-75 BUY (lineage 1000-28) | ACTIVE 04:10 | 13049.3–13055.7 | 13063–13071.5 | 13077–13088.2 | Sun 21, Mon 05, 07, 08, 10 | 06:40 |

- 0100-74 and 0400-75 are opposite directions on the same zone. The analyser direction is TRANSITIONAL / NEUTRAL, and
  the condition is INDETERMINATE.
- `planner.review` reports nothing blocked.

**8. Positions and orders.**
- 0 open trades: `trade_manager/GBPUSD/open_trades.json` is `{}`.
- The start-up record at 06:44:58 shows "ready, open_trades 0".
- No reconciliation, positions-not-read or size alerts today.

**9. Reports.** Committed and pushed on `stp-lifecycle-integrity`; see the commit that adds this file.

**10. Dashboard.**
- There is no external HTTPS URL.
- nginx listens on `http://100.66.71.2:3000` (Tailscale address; also
  `http://ubuntu-s-2vcpu-4gb-120gb-intel-lon1.tailc2e189.ts.net:3000`). It answered 200 at 07:10. There is no TLS, no
  Tailscale serve and no funnel.
- It works on mobile through the Tailscale app: responsive viewport, web-app manifest, touch icon and login.

## Readiness

**Independent strategy trading: GREEN with conditions.**
- The feed, candles and levels are current and correct from the stored data.
- The single 06:40 gap is short, recorded, and outside the strategies' decision windows for long.
- Conditions:
  - Monday's high and low remain unproven (14 IG-missing parts).
  - Interim rule: pause on any NO PRICES or gap alert.
  - No restarts during the session unless timed (D-11).

**STP-controlled trading: RED.**
- Authorisation is off and must stay off.
- All three live opportunities carry the 06:40 PD-5 data gap.
- 0000-73 lacks Tuesday's levels (D-10).
- 0400-75 carries 5 uncertain hours.
- R1–R3 and D-10/D-11 need the Phase 2 reviewer.

**Phase 3 deployment: RED / hold.**
- The Phase 2 Sunday and Monday validation was prevented by the incident and has not been repeated.
- The Phase 2 review is open.

## Resumption (owner-approved, 1 Dec 2026)

**Final check at 07:16:18 UTC:**
- Live price at 07:16:11, spread 1.5.
- 5m continuous to 07:10, apart from the recorded 06:40.
- Open trades `{}`; last order record "ready, open_trades 0".
- No reconciliation alerts.
- Both services active.

**Resumption:**
- The pause file was removed at **07:16:29 UTC**. Its contents are kept as `pause_new_trades.removed`.
- At 07:17:30 `status.json` showed `trading_on: true`, `paused: false`, `open_trades: []`.
- `STP_AUTHORISES_ENTRIES=off` is unchanged. Phase 3 is not deployed.

**Cause of the 06:44:53 restart:** unattended-upgrades plus needrestart (`libexpat1` at 06:44:52). See D-12 in the
decision register.
