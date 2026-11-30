# Follow-up: has the IG DEMO feed recovered? (Mon 30 Nov 2026, 18:08–18:20 UTC, read-only)

Nothing was restarted or changed, and no IG session was opened. `gap-plan` was run offline: it contacts nobody and
writes nothing.

## 1. Price feed: recovered by itself at 11:58:33 UTC

- **Recovery:** at 11:58:33 the service logged "Prices are arriving again (after 46113 seconds with none)".
  - There was no restart: PID 1440138 has run since Sat 14:30:13, with 0 restarts.
  - There was no stream reconnect: the socket is the same 167.99.95.19:53724 → 195.234.39.34:443 as this morning's
    snapshot. The hourly status still says "Stream connections 1, drops 0, re-logins 0".
  - The stream resumed on its existing subscription. That matches the owner's IG DEMO chart, whose gap ended at
    about 11:55.
- **REST login:** at 12:00:03 IG again rejected the REST session (`client-token-invalid`). The client made its one
  controlled re-login. This had no effect on the stream.
- **Ticks:** the hourly cumulative counts give these rates.

  | Hour | Ticks |
  |---|---|
  | 12:30–13:30 | 3,365 |
  | 13:30–14:30 | 3,925 |
  | 14:30–15:30 | 5,062 |
  | 15:30–16:30 | 5,576 |
  | 16:30–17:30 | 3,769 |

  That is 5–93 a minute; 3 ticks were skipped since the start. There is no tick-level store, so exact counts for the
  last 5, 15 and 30 minutes can't be computed.
- **Live sample:** a 60 s sample at 18:11:49–18:12:49 saw 9 price changes in `status.json`, the last at 18:12:45
  (bid 13029.4, offer 13030.9).
  - The stream received 4,728 bytes in that minute (~79 B/s), against ~10 B/s of keep-alives this morning.
  - At 18:09:34 the status was bid 13028.3, offer 13029.8.
- **Spread:** 1.5 pips, which is normal. Every 5m close since 12:00 has a spread of 0.9–1.5. On Sunday it was 14–20.
- **Revised cause:** the owner saw a gap on the IG DEMO chart (≈10:25–11:55) while LIVE was continuous, and the
  stream resumed without any action. Together these make an **upstream IG DEMO streaming fault** the most likely
  cause.
  - AutoBot's weakness is that it neither detected nor worked around the fault: it has no stale-stream rule.
  - Whether a reconnect would have helped earlier can't be known.
  - The DEMO chart had candles 23:10–10:20 that our stream never received. It may fill them from history; that
    can't be seen from here.

## 2. Candles

Missing 5-minute candles, all recorded in `gaps.csv`:

| Window (UTC) | Candles |
|---|---|
| Sun 21:00–21:50 | 11 |
| Sun 22:05–23:00 | 12 |
| Sun 23:10 – Mon 11:50 | 153 |
| **Total** | **176** |

Higher timeframes: 1h Mon 00:00–10:00 is missing (11 candles), and so is 4h Mon 00:00 and 04:00. None were recovered
automatically.

**Continuous since 11:55:** 75 five-minute candles (11:55–18:05), with no gap. 1h 12:00–17:00 and 4h 12:00 are
complete (12/12 and 48/48).

Stored but **unreliable**:

| Candle | Built from | Problem |
|---|---|---|
| 5m Sun 21:55 | 1 tick | spread ~20 |
| 5m Sun 22:00 | — | spread ~15 |
| 5m Sun 23:05 | 1 tick | spread ~14 |
| 5m Mon 11:55 | about 1.5 minutes of ticks (from 11:58:33) | — |
| 1h Sun 21:00, 22:00, 23:00 | 1 of 12 each | — |
| 1h Mon 11:00 | 1 of 12 | — |
| 4h Sun 20:00 | 3 of 36 | — |
| 4h Mon 08:00 | 1 of 48 | — |
| **1d Sun 29 Nov** | **3 of 36** | sell H 13090.4, L 13087.4, C 13087.8 |

**Daily and weekly candles:**
- Monday's daily is due at 00:00. As things stand it will be built from about 145 of 288 parts, missing Monday's
  whole Asian and London morning.
- This week's weekly is built at Friday's close, which is normal and not yet due. It will be incomplete unless the
  gaps are filled.

**Monday pivots: wrong.** By design they come from Sunday's daily, which here was 3 candles spanning 3 pips. The
results were P 13088.5, S1 13086.7, S2 13085.5 and S3 13083.7, all inside one 3-pip range. For comparison, Sunday 22
Nov's daily was 32/36 with a 26-pip range.
- The EMA pullback R3/S3 filter refused 13 sells, at "24–63 pips below S3".
- STP zones counted these as "pivot" levels.
- **Tuesday's pivots will also be wrong** unless the morning is recovered before 00:00 UTC.

**Recovery requirement:**
- `gap-plan` gives 3 requests and 176 points. The bot's budget is 7,000 a week, 11 already used. IG last reported
  9,993 of 10,000 remaining. No block marker.
- IG DEMO may have no candles itself for ≈10:25–11:55, and possibly for the Sunday hours. Those slots would stay as
  recorded gaps.
- `gap-go` never overwrites a stored candle. The 4 unreliable stored 5m candles, and Sunday's daily built from them,
  would stay as they are unless that is decided separately.

## 3. AutoBot

- **Services, commit and configuration:** both services active since Sat 14:30:13 with 0 restarts. Production is on
  695cfed and clean. `.env` c414e0ff… (`STP_AUTHORISES_ENTRIES=off`); settings e4f9106f….
- **Analyser:** running. It went to trend down "strong push" at 12:00, "slow grind" at 12:25, and consolidation at
  17:00.
  - **The first states after the gap were computed across 13 h of missing candles.** The 12:00 state reads "EMAs
    7/13/21 stacked down for 18 candles" and the 12:25 state "bands 12.8x as wide as 12 candles ago". Only 2–7
    candles existed after the gap; the 28-pip jump from Sunday's 13088 counted as price movement.
  - 5m EMA100/200 still lean on pre-gap candles: 75 candles exist since the gap.
- **STP:** five-minute tracking is current (m5 checked to 18:10, last run 18:10:01). It planned every hour from 12:00
  to 18:00.
  - The deferred 00:00 UK re-plan ran at 12:00 (`last_replan_uk_day` 2026-11-30).
  - The 5 data-gap marks were recorded.
  - The lineage map has been applied once (4fe08711…).
- **Live opportunity:** only STP-GBPUSD-20261130-1800-69 (SELL, WAITING, zone 13077–13087.4, lineage 0000-17).
  - `planner.review` reports "No opportunity is blocked by missing or uncertain evidence."
  - Its zone includes daily S1/S2/S3 and the "previous day low 13087.4" taken from the 3-candle Sunday daily.
  - Its lineage's D-25 count runs through Sun 21:00 → Mon 12:00 with `uncertain: []`: a 12:00 re-arm, with the last
    test on 27 Nov 18:00.
- **Strategies and trades since the morning investigation:** 3 live slow grind sells, 10 pips a point each, all with
  IG stop and limit.

  | Trade | Deal | Opened | Outcome |
  |---|---|---|---|
  | AB261130121505 | DIAAAAYYLCDX2BF | 12:15:06 at 13059.2 | Closed 12:20:53 at 13059.1, channel SYSTEM, recorded as closed by the owner (+0.1). Not counted. |
  | AB261130125951 | DIAAAAYYMCLF2A9 | 12:59:52 at 13055.7 | Take profit 13035.7 hit, found at the 14:00:01 check: +20.0 (£200) |
  | AB261130145639 | DIAAAAYYMQPJ4A6 | 14:56:39 at 13023.2 | **OPEN**. Stop 13038.2, limit 13003.2, live −6.6, best +7.8, decision hold |

  - The one-trade limit refused 2 further slow grind sells (13:30:34 and 16:30:13).
  - Trades 1 and 2 were opened on the analyser state computed across the gap.
- **Positions:** 1 open, the bot's own. It is tracked by the trade manager (`open_trades.json` updated 18:09) and
  protected at IG by a stop and a limit.
  - The bot compares its trades with IG's open positions after every candle. It alerts on a position it didn't open,
    or when the read fails.
  - Since 12:00 there has been no "not ours", no `positions-not-read` and no size difference. So IG held only the
    bot's trade at the 18:10 check.
  - No unresolved order. Nothing is unmanaged.

## 4. Phase 2

**Confirmed working:**
- Gaps recorded against the opportunities that were live across them: 5 marks, for 1430-64 and 2200-65.
- The lineage map applied once.
- New opportunities joined their lineages: 2200-65 to 0000-37; 1200-66, 1600-68 and 1800-69 to 0000-17.
- The deferred 00:00 UK re-plan ran once data returned.
- Five-minute and hourly tracking resumed: activation, completion (1400-67), and the "in zone at creation" and
  "ambiguous" handling.
- STP authorisation is off and there were no STP decisions.

**Prevented by the IG DEMO incident (repeat later):**
- the Sunday 21:00 open on real price action;
- the 00:00 Monday rollover on time with a usable Sunday daily;
- PD-5 C reconciliation of the uncertain hours on IG's recovered candles.

**Review items** (not shown to be defects; needs the reviewer):
- **R1.** 2200-65 was ended INVALIDATED ("structure break: the Sun 20:00 4-hour candle closed at 13087.8") on a 4h
  candle built from 3 of 36 parts. It carries data-gap marks; whether reconciliation reconsiders a terminal ending is
  to be checked after recovery.
- **R2.** 1430-64 was invalidated at the pivot rollover (the Friday low 13088.1 left the level map). This is the D-21
  rule working as designed, but the rollover ran on the 3-candle Sunday daily.
- **R3.** Lineage counting (`count_hour`/`count_gap`) visits only stored hourly candles.
  - Hours with no candle at all, and incomplete hours that touch the zone while the count is not armed, leave no
    uncertain mark.
  - 0000-17, 0000-37 and 0400-38 all show `uncertain: []` across the 13 h gap.
  - Missing data can only hide a re-arm, so a count can be understated by one test.
  - No trading effect while authorisation is off.

**Real AutoBot defects, all pre-existing and not Phase 2:**
- no stale-stream detection or recovery;
- the analyser and strategies resume immediately after a long gap, treating pre-gap candles as adjacent;
- the dashboard and ready check show "stream connected" while there are no prices;
- Monday pivots come from Sunday's daily however few parts it has.

## 5. Recommendation

- **IG DEMO:** recovered at about 11:55–11:58.
- **AutoBot:** recovered at 11:58:33.
- **Restart:** not necessary now.
- **Candle recovery:** recommended **before 00:00 UTC tonight**, so that Monday's daily, Tuesday's pivots and the
  weekly are built from complete data.
  - It needs the price service stopped, so it would interrupt live trading and the open trade's management. Choose a
    moment after trade AB261130145639 has closed, or accept that IG's stop and limit protect it meanwhile.
  - After recovery, `rebuild` re-derives the incomplete 1h/4h/1d candles. Phase 2 then reconciles the uncertain
    hours.
  - Decide separately whether to replace the 4 unreliable stored 5m candles with IG's.
- **Rebuild and reconcile:** after recovery, rebuild levels, the analyser and STP. Treat 1800-69's pivot members, and
  Monday's EMA pullback S3 refusals, as resting on bad pivots.
- **Automated trading:** it has run since 12:15. The data since 11:55 is clean. The analyser's gap contamination
  fades as new candles come in; from about 20:00 the 5m EMA100 no longer reaches back before the gap. Today's pivots
  remain wrong.
  - Continuing is a business decision. Pausing new entries until recovery is the cautious choice.
- **Phase 3:** keep on hold. The Phase 2 Sunday and Monday validation has not been achieved, and R1–R3 need the
  reviewer.
