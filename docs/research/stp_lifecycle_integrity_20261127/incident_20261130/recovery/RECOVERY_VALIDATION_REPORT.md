# Candle recovery and validation, 30 Nov 2026 (IG DEMO price-stream incident)

**Status at 19:15 UTC:**
- Historical data is restored as far as IG DEMO holds it. **22 five-minute candles that IG DEMO does not have stay
  recorded as missing.**
- Services are running on 695cfed with `STP_AUTHORISES_ENTRIES=off`.
- **The pause switch is ON**, so no new entries are made.
- There are no open or unresolved positions.

Nothing in the code, `.env` or settings was changed. No trading record was altered, no opportunity was reopened and
Phase 3 was not deployed.

## 1. What was done (all owner-authorised)

| Time (UTC) | Step |
|---|---|
| 18:20:21 | The last open trade (slow grind SELL AB261130145639) was stopped at IG at 13038.2 (−15.0) |
| 18:26:52 | Pause switch ON (`data/control/pause_new_trades`, the dashboard's switch). The service confirmed `paused: true` |
| 18:27:44 | Backup `/home/autobot/backups/candle-recovery-20261130_182744`: candles, planner/analyser/levels/orders/records/trade manager/trading/history/alerts/control, logs, journals since Sat, `.env`, settings, commit; checksums verified |
| 18:31:03 | The owner stopped autobot-prices |
| 18:42:44–18:43 | **One IG session** (`recovery/recover.py`): login, GET /positions (**0**), production gap fill for the 3 recorded gaps (176 points), IG's versions of the 4 unreliable candles (comparison only, 4 points), logout confirmed. 11 IG calls |
| 18:43 | The production gap fill rebuilt the incomplete 1h/4h/1d candles. It could not build the 1h Mon 00:00–10:00 or 4h Mon 00:00/04:00 candles (see D-8), so `recovery/build_missing.py` built them with the production builder (`build_from`, `store.add`, never replacing) |
| 18:45:40 | The owner restarted the service. The stop window, 18:30–18:40 (3 candles), was recorded as a gap |
| 19:08:03–05 | The owner ran one command: stop, backup `candles-before-replace-20261130_190803.tgz`, **replacement of the two approved candles** (`recovery/replace_two.py`), **fill of the stop window** (production `gap-go`, one IG session, 3 points, logout confirmed), start. It ran inside the 19:05 candle, so no new gap |

IG history used: 183 points in total, leaving 9,831 of 10,000 (bot budget: 194 of 7,000 used in 7 days).

## 2. Candles: what IG returned and what remains missing

**Recovered from IG:**
- the 154 of 176 that IG holds (from 11 + 12 + 153 requested);
- the 3 candles of the stop window.

**Still missing, all recorded in `gaps.csv`.** IG DEMO's own history has nothing for them. The 21:00 row had a bid but
no ask and was not used.

| Window (UTC) | Candles |
|---|---|
| Sun 29 Nov 21:00–21:10 | 3 |
| Sun 21:30–21:50 | 5 |
| Mon 30 Nov 05:45–05:55 | 3 |
| Mon 07:00–07:10 | 3 |
| Mon 08:15–08:25 | 3 |
| Mon 10:30–10:40 | 3 |
| Mon 11:45–11:50 | 2 |
| **Total** | **22** |

The service's start-up check reports "0 problems, 0 new gaps, 21 recorded". Nothing was interpolated or made up.

**The four unreliable candles, compared with IG's versions:**

| 5m (UTC) | Stored (buy O/H/L/C, sell O/H/L/C) | IG's | Action |
|---|---|---|---|
| Sun 21:55 | 13107.7×4, 13087.9×4 | identical | kept |
| Sun 22:00 | 13105.2/13105.2/13102.2/13102.2, 13090.4/13090.4/13087.4/13087.4 | 13116.5/13116.5/13113.1/13113.1, 13093.6/13096.9/13093.6/13096.9 | **replaced** (approved) |
| Sun 23:05 | 13101.7×4, 13087.8×4 | 13100.4/13101.0/13098.7/13098.7, 13098.7/13099.5/13097.2/13097.2 | **replaced** (approved) |
| Mon 11:55 | 13065.7/13066.7/13061.3/13061.3, 13064.2/13065.2/13060.4/13060.4 | identical | kept |

Checks on the two replacements:
- the instrument is `CS.D.GBPUSD.TODAY.IP` (the production epic, asserted);
- IG's `snapshotTimeUTC` equals the slot exactly;
- buy is the ask and sell is the bid;
- on both sides the high is at or above the open and close and the low at or below them, and the ask is at or above
  the bid.

The originals are archived in the store (`archive_replaced/5m/2026-11-29.csv`; the rebuilt aggregates are in
`archive_rebuilt/`) and in `recovery/after/archives/`. The pre-recovery originals are in the 18:27 backup, and the
raw IG replies in `recovery/out/ig_raw_replies.json`.

IG's own Sunday-open candles, 21:15–23:00, have spreads of 13–26 pips. That is IG DEMO's Sunday-open pricing, not an
AutoBot defect. From 23:10 the spread is 1.5.

**Aggregates:** every 1h, 4h and 1d candle for 29–30 Nov was rebuilt from the 5-minute candles, with 0 mismatches.
The incomplete ones say so:

| Timeframe | Incomplete candles (parts / expected) |
|---|---|
| 1h | Sun 21:00 4/12; Mon 05:00, 07:00, 08:00 and 10:00 9/12; Mon 11:00 10/12 |
| 4h | Sun 20:00 28/36; Mon 04:00 42/48; Mon 08:00 40/48 |
| 1d | Sun 29 Nov 28/36 |

- Every other 1h candle since Sun 22:00, including 18:00 after the stop-window fill, is 12/12.
- The 4h Mon 00:00, 12:00 and 16:00 candles are complete.
- The weekly candle is built at Friday's close, so it isn't due yet. It will carry the 22 missing candles: 1,430 of
  1,452 expected parts if the week is otherwise complete.

## 3. Pivots

**Monday, now live** (sell side, from Sun 29 Nov, 28/36: H 13101.6, L 13087.9, C 13094.7):

| | P | S1 | S2 | S3 | R1 | R2 | R3 |
|---|---|---|---|---|---|---|---|
| **Now live** | 13094.7 | 13087.9 | 13081.0 | 13074.2 | 13101.6 | 13108.4 | 13115.3 |
| Used until 18:43 (3-candle daily) | 13088.5 | 13086.7 | 13085.5 | 13083.7 | — | — | — |

The 8 missing Sunday candles (21:00–21:10, 21:30–21:50) lie between candles already in the high and low range, so
the H/L could only be wider. The pivots are reliable to that extent.

**Effect on Monday's decisions:** the 13 EMA pullback sells refused by the S3 filter, at 13020–13059.7, are all below
the corrected S3 of 13074.2. They would have been refused anyway.

**Tuesday:** the pivots come from Monday's daily, built at 00:00 UTC.
- It will lack only IG DEMO's 14 missing candles; the stop window is now filled.
- The day's high is 13094.6 (sell, 00:00) and its low 13013.9 (15:00).
- The candles on either side of every hole are at least 10 pips from both extremes.
- The close comes from the live 23:55 candle.

**Tuesday's pivots can be calculated reliably** if the service runs through midnight. The residual risk is a spike
hidden inside a 10–15-minute IG hole, which can't be ruled out but isn't indicated. The next ready check (06:00) and
`data/levels/GBPUSD/current.json` will show the values.

## 4. Analyser and indicators

- At each restart the service replays the week from the store. The current state, consolidation since 18:20, is the
  same in the replay and the live record.
- The remaining replay differences (`replay_differences_2026-11-30.jsonl`) are the live entries made on gap-affected
  data.
- **On the recovered candles, the live states of 12:00 ("trend down, strong push") and 12:25 ("slow grind") would not
  have occurred.** The replay has "emerging trend down" from 09:50, "consolidation" from 12:40, "emerging" 13:00,
  "trend strong push" 13:30 and "slow grind" 14:05.
  - Slow grind is allowed only in "trend" (`analyser/states.py` ALLOWED).
  - So **trade 1 (12:15, closed by the owner, +0.1) and trade 2 (12:59, +20.0) would not have been opened on complete
    data.**
  - Trade 3 (14:56, −15.0) is consistent with the replay.
  - The results are left as recorded, as instructed.
- **Indicators now:**
  - 5m EMA7–200, the Bollinger bands and RSI are computed on the recovered store. The only holes in the last 200
    five-minute candles are IG's 3-candle holes this morning, between closely neighbouring prices.
  - The 1h indicators include the 6 incomplete hours above.
  - The 4h, daily and weekly indicators are unaffected, apart from the Sunday daily at 28/36.
  - STP reports some long EMAs as "warming up" (the 4h EMA200, the 1w EMA100/200). That predates the incident.

## 5. STP and Phase 2

- **Tracking:** five-minute tracking is current (m5 to 19:10, last run 19:10:01) and the hourly plans ran at 19:00 and
  19:05. `data_fresh` and `current` are true.
- **Reconciliation done by Phase 2:**
  - the Sun 22:05–23:05 gap on 1430-64 and 2200-65 ("the ending's classification stands");
  - tonight's stop gap on 1800-69 ("status WAITING → WAITING; eligible again");
  - the uncertain 18:00 hour ("no change for the D-25 count").
- **Gaps that stay open:** 1430-64 (Sun 21:00–21:55, Sun 23:10 – Mon 11:55) and 2200-65 (Sun 23:10 – Mon 11:55). They
  can't be reconciled because IG has no data for part of each gap. Both opportunities have ended, so this affects only
  their classification for the duplicate rule.
- **Live opportunities:**
  - **1800-69** (SELL, WAITING, lineage 0000-17) is not blocked. Its zone (13077–13087.4) was chosen at 18:00 with the
    old Monday pivots (S1 13086.7, S2 13085.5, S3 13083.7, previous-day low 13087.4) among its members. It is not
    re-planned; the 00:00 UK rollover will retire those daily members under D-21.
  - **1905-70** (SELL, WAITING, lineage 0400-38) is **blocked fail-closed** by `planner.review` for the uncertain hours
    07:00, 10:00 and 11:00. Those are IG's own holes and can't be recovered.
- **The lineage map** is still applied once (4fe08711…), and new opportunities joined their lineages.

### R1–R3

| | Finding | Classification |
|---|---|---|
| **R1** | 2200-65 (BUY) was ended INVALIDATED by "structure break: the Sun 20:00 4-hour candle closed at 13087.8, at or below 13090.3". That 4h candle was built from 3 of 36 parts. On the recovered candles its close is **13094.7, above 13090.3**, so the break did not happen. `four_hour()` (ARCH 10.2, older than Phase 2) has no completeness check. Phase 2's `_reconcile_ended` re-checks only the destination classification of an ending, never an INVALIDATED basis, and logged "the ending's classification stands" | **Confirmed defect** in the lifecycle rules. The tracker rule is older than Phase 2; the gap in reconciliation coverage is Phase 2's. No trading effect (STP authorisation off). The ending stands and is not reopened. Needs the reviewer's decision |
| **R2** | 1430-64 was invalidated at the rollover because the Friday low 13088.1 left the level map. By design Monday's "previous day" is Sunday, so with the complete Sunday daily (low 13087.9) it would have left as well | **Not a data defect.** It is designed behaviour; the incident only delayed it from 00:00 to 12:00. Whether a Sunday stub should count as a "previous day" is a design question (see the resilience proposals, P-5) |
| **R3** | `count_gap` and `count_hour` visit only stored hourly candles. Hours with no candle at all, and incomplete hours that touch the zone while the count is unarmed, leave no uncertain mark, and nothing revisits them once recovered. **Re-run on the recovered store** with the production `count_hour` on copies: lineage 0000-17's count is **unchanged** (touched continuously Sun 21:00 → Mon 09:00 while unarmed; 12:00 is a complete clear re-arm). The new 1905-70 shows the rule working for 0400-38: the incomplete clear hours were marked uncertain | **Confirmed gap in the mechanism, with no understated count in this incident.** A hidden re-arm then test can only understate a count, and only when an hour is entirely missing at the moment the lineage is counted |

**Confirmed Phase 2 functionality:**
- gap marks;
- reconciliation on IG's candles for the reachable cases;
- uncertain-hour reconciliation;
- fail-closed blocking (1905-70);
- lineage continuation and the single application of the map;
- the deferred re-plan.

**Prevented by the IG DEMO incident; must be repeated:**
- the Sunday 21:00 open on real prices (next Sunday);
- the 00:00 Monday rollover on time with a usable Sunday daily (next Monday);
- the Tuesday 00:00 rollover (tonight) is the first chance to watch a daily rollover end to end.

## 6. Operational validation (19:11 UTC)

| Check | Result |
|---|---|
| Fresh ticks | Yes, last 19:11:21 (bid 13041.0, offer 13042.5); the stream socket receives ~77 B/s. It is quiet evening trade: 3 price changes in a 30 s sample |
| Spread | 1.5 pips |
| Continuous 5m candles | 11:55 → 19:05 with no hole after the stop-window fill; the restart at 19:08:05 caused none ("No gap since the last stored candle") |
| Higher-timeframe aggregation | 27 of 27 candles for 29–30 Nov match a fresh aggregation |
| Daily pivots | Corrected (above) |
| Analyser | Consistent with the recovered store (section 4) |
| STP | Current; hourly planning; reconciliation as above |
| Broker reconciliation | The 18:42 session read 0 IG positions. Each start-up took over 0 trades; the after-candle checks show no foreign position, read failure or size difference. The local order journal has no unresolved send and no opened trade without a close; the trade manager holds nothing |
| Pause switch | **ON** since 18:26:52 (`status.json` `paused: true` at 19:10:12) |

## 7. Do the 22 missing candles compromise current trading decisions?

**Not materially, for decisions made now.**
- They sit 7–21 hours back, in 2–5-candle holes between closely matching neighbours.
- The current 5m indicators are dominated by the complete data since 11:55.
- The 1h indicators include 6 hours built from 9–10 of 12 parts, a small bias in their highs and lows.
- Today's pivots move by at most a fraction of a pip within the possible range of the holes.
- Tuesday's pivots look reliable (section 3).
- The STP opportunities that rest on those hours are correctly held fail-closed (1905-70), and STP authorisation is
  off anyway.

They do permanently limit:
- the Phase 2 reconciliation of the two ended opportunities;
- the completeness of this week's weekly candle.

## 8. Can automated entries resume?

**Data integrity no longer stands in the way.** I recommend resuming once these conditions are met:

1. **Your decision to switch the pause off:** the dashboard switch, or remove `data/control/pause_new_trades`.
2. **An interim operating rule until D-1 to D-3 are fixed:** if a "NO PRICES" or "GAP in 5m candles" alert arrives
   during market hours, pause new entries at once. Resume only after prices have flowed again for at least ~2 hours
   (about the analyser's look-back) or the gap has been recovered. Today's 12:15 and 12:59 trades show why.
3. **A check of the Tuesday 00:00 rollover** (the daily candle, the pivots, the STP re-plan) before London opens: the
   06:00 ready check, or ask me.
4. **Before Sunday's open:** restart the price service once (the interim measure for D-1), and watch the 21:30 ready
   check.

Resuming now in the quiet evening session, or at 00:05 after the rollover, are both defensible. The more cautious
choice is to resume after the 00:00 rollover has been checked.

## 9. Operational defects (not Phase 2 or Phase 3)

These are written up separately in `OPERATIONAL_RESILIENCE_PROPOSALS.md`, as proposals only:
- **D-1** no detection or recovery of a silent stream;
- **D-2** the stream is not renewed after a REST re-login;
- **D-3** the dashboard and ready check say "stream connected" while there are no prices;
- **D-4** the analyser and strategies resume immediately after a long gap;
- **D-5** pivots are taken from a daily candle however few parts it has;
- **D-6** STP lifecycle decisions are made on incomplete higher-timeframe candles (R1);
- **D-7** the test suite writes to production logs;
- **D-8** `build_due` cannot build bigger candles missing inside the store;
- **D-9** there is no supported store operation to replace a candle with IG's version.

## Evidence

`/home/autobot/incidents/20261130_price_stream_stall/recovery/`:
- the scripts (`recover.py`, `build_missing.py`, `replace_two.py`);
- `out/`: recovery output, raw IG replies, comparison, positions read, replace and gap-go outputs;
- `originals/`: the 29 Nov day files just before the replacement;
- `after/`: store files, archives, gaps, levels, planner, analyser, status, review, journal.

Backups:
- `/home/autobot/backups/candle-recovery-20261130_182744`;
- `/home/autobot/backups/candles-before-replace-20261130_190803.tgz`.
