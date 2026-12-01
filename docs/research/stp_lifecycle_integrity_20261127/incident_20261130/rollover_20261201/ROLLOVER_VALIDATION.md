# Midnight rollover validation: Tue 1 Dec 2026 (checked 00:12–00:20 UTC, read-only)

Nothing was changed. No IG session was opened. The pause switch is still on.

| # | Check | Result |
|---|---|---|
| 1 | Monday daily | Built at 00:05:00 from 274 of 288 parts (288 − 14). Sell O 13094.6, H 13094.6, L 13013.9, C 13039.3; buy H 13096.1, L 13015.4, C 13040.8. Recomputed independently from the 5m store: identical. The 14 missing parts are exactly the recorded IG-has-none slots: 05:45–05:55, 07:00–07:10, 08:15–08:25, 10:30–10:40 and 11:45–11:50. 1h: 05, 07, 08, 10 at 9/12 and 11 at 10/12; 4h: 04 at 42/48 and 08 at 40/48. |
| 2 | Tuesday pivots | Independent: P 13049.3, R1 13084.6, R2 13130.0, R3 13165.3, S1 13003.9, S2 12968.6, S3 12923.2. Production matches all 7. PDH 13094.6, PDL 13013.9. Production warns that the daily is missing 14 parts. |
| 3 | Monday levels retired | No 29-Nov daily-derived pivots or PDH/PDL remain in the level map. 1800-69, 1905-70, 2000-71 and 2100-72 were all ended at 00:00:03 under D-21 ("no longer in the level map"). One 29-Nov item remains: the hourly turning high 13101.6 from the Sun 21:00 hour (4/12, IG's own recovered candles). |
| 4 | STP midnight re-plan | Ran at 00:00:03, `last_replan_uk_day` 2026-12-01, data_fresh/current true. New 0000-73 SELL WAITING, zone 13077–13085.0, joined lineage 0000-17. **Finding:** the re-plan ran before Monday's daily existed, so the level map had no daily pivots at 00:00 (incomplete candle → builder waits; see below). 0000-73's zone does not list Tuesday's R1 13084.6, which lies inside it. |
| 5 | Lineage and uncertainty | Lineage map applied once (4fe08711…). 0400-38 uncertain: 07:00, 10:00, 11:00 Mon (recorded, IG has no candles). 0000-17 uncertain: [] (R3, known). `planner.review`: no opportunity blocked. |
| 6 | Analyser | `live_through_utc` 00:10; emerging trend down since 23:25 on continuous data. |
| 7 | Stream, spread, candles | 5m continuous 18:30 → 00:05, no new gap. Spread 0.9–1.5, except 21:55–23:00 at 10.5–16.9: the same as 24/25/26 Nov (IG's daily roll). Live price at 00:13:51. Stream connections 1, drops 0, re-logins 0. |
| 8 | Positions and orders | Open trades 0; last order record "ready, open_trades 0" (19:08:08); no reconciliation alert since restart. |
| 9 | Commit and configuration | 695cfed, clean; .env c414e0ff…, STP_AUTHORISES_ENTRIES=off; settings e4f9106f…. Prices PID 1489850 since 19:08:05, 0 restarts. |
| 10 | Pause | `data/control/pause_new_trades` present (18:26:52). |

## Historical (recorded) versus new

**Historical, recorded, unchanged:**
- 22 IG-has-none 5m slots: 8 Sunday, 14 Monday.
- Incomplete 1h/4h/1d candles built from them.
- Uncertain hours on 0400-38.
- R1–R3.

**New operational observation:**
- Because Monday's daily was incomplete, `build_due` waited for late parts and built it at 00:05 instead of 00:00. That is the wait rule at `prices/builder.py:71`, which on complete days builds at 00:00.
- The STP 00:00 re-plan and the 00:00 level update therefore ran without Tuesday's pivots.
- Strategies have used correct pivots since 00:05.
- STP is observe-only (authorisation off), so there is no trading effect.
- It is a sequencing gap, not a fault. It belongs with D-5 and D-6.

## Monday high and low are not proven

- The high 13094.6 is the 00:00 candle's open.
- Neighbours of the holes reach at most 13084.9, 9.7 pips below the high, and at least 13060.4, 46.5 pips above the low.
- A higher true high moves P by a third of the difference, R1 likewise, and S1 by two-thirds.
- The holes most plausibly contain neither extreme, but IG DEMO has no candle there, so this cannot be confirmed.
- Tuesday's levels stand as computed from the stored data, with the production warning.

## Readiness: AMBER

- The data and feed support entries.
- STP's Tuesday re-plan is missing the daily pivots until its next plan (01:00), which may or may not add them.
- Monday's extremes are uncertain.
