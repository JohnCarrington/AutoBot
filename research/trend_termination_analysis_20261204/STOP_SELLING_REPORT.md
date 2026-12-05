# 4 Dec 2026: why AutoBot kept selling into the external analyst's turning area

Owner's brief, 4 December 2026. Read-only: nothing in production was changed.

- Baseline: production 6e50e66.
- Records used: `data/records/GBPUSD/trades.jsonl`, `data/records/GBPUSD/decisions.jsonl`, `data/analyser/GBPUSD/state_changes.jsonl`, `data/planner/GBPUSD/recommendations.jsonl` and `data/planner/GBPUSD/technical.jsonl`.
- Evidence script: `sells.py`.
- Prices are on the sell price. 12925 means 1.2925. UK time is UTC.

## Answer

AutoBot has no rule that stops entries in the trend's direction because the trend is stretched.

Two things normally hold sells back. Both were inactive today, for reasons inside AutoBot itself:

1. **The RSI stretch guard was off for sells all day.** This is rule 2b: no sell when the 5-minute RSI(3) is under 30.
   - At 06:00, the 01:08 slow grind sell was 5.2 pips in profit, so a "slow-grind trend day" started.
   - That switches rule 2b off for sells until 20:30.
   - 06:00 is 13 minutes before the external analyst's exhaustion call.
   - In any case, the slow grind and Asian range breakout strategies are always exempt from rule 2b.
2. **The STP alignment check (C2) had nothing to refuse with.** C2 refuses a sell only when it opens into a live STP BUY zone.
   - STP could not create a BUY zone below the last 4-hour swing low, 13013.9 (`planner/assess.py:294`).
   - So there was never a BUY zone in the 1.29 area, and C2 never applied.

The analyser's trend-end rule did not fire until 11:35. That was 1 hour 20 minutes after the low (10:15) and after all four losing trend sells had opened. STP's own observe-only forecaster had put its SELL target at 12912.6–12925.1 since 06:00, but no rule links that target to entries.

## 1. Every SELL opened today

| Opened | Strategy | Entry | Stop | Closed | Result (pips) |
|---|---|---|---|---|---|
| 01:08 | slow grind | 12955.8 | 12970.8 (15) | 07:06, profit lock | +8.7 |
| 07:10 | Asian range breakout | 12944.9 | 12956.9 (12) | 07:35, trailed stop | +5.0 |
| 07:40 | EMA pullback | 12936.8 | 12948.8 (12) | 08:23, stop | −12.0 |
| 07:45 | slow grind | 12936.3 | 12951.3 (15) | 08:24, stop | −15.0 |
| 08:50 | EMA pullback | 12940.9 | 12952.9 (12) | 12:10, stop | −12.0 |
| 09:29 | slow grind | **12925.4** | 12940.4 (15) | 11:22, stop | −15.0 |
| 14:17 | Bollinger bounce 5m (STP-authorised) | 12983.6 | 12995.6 (12) | 14:44, stop | −12.0 |

- **Total: 7 sells, 2 winners and 5 losers, −52.3 pips, which is −£523 at £10 a pip.**
- All seven were closed by the bot or by IG. None was an owner close.
- **The 09:29 slow grind sold at 12925.4, the external analyst's buy price.**
- The 14:17 trade came after the turn. It was an STP-authorised reversal sell at the 12989.9–13000 resistance zone, after the Non-Farm Payrolls rally.
- No BUY opened today. Three bounce BUYs in the low area were refused by STP: 09:15 at 12932.9, and 10:30 at 12930.2 and 12931.2.
- **The external analyst's trade:** the buy limit at 12925 filled at 09:40, and the target of 13000 was reached at 13:30. That is about +75 pips.

## 2. What the analyser and STP reported at each entry

| Entry | Analyser state | STP planner (in control) | STP forecaster (observe only) |
|---|---|---|---|
| 07:10 | emerging trend down (since 06:15) | BEARISH CONTINUATION; no SELL plan ("no Major support zone below the entry zone"); BUY impossible | SELL pullback; entry zone 12958.9–12970.5, 17 pips above; target **12912.6** |
| 07:40 | trend down, slow grind (since 07:10) | same | same |
| 07:45 | same | same | same |
| 08:50 | same | same | SELL zone 12956.3–12967.9, 15 pips above; target **12931.8**, 9 pips below the entry |
| 09:29 | same | same | SELL zone 12952.8–12964.4, 27 pips above; target **12925.1**, 0.3 pips below the entry |
| 14:17 | emerging trend down (since 13:45) | BEARISH CORRECTION_ACTIVE; SELL opportunity 12989.9–13000 live, and it authorised this trade | REVERSAL SELL at 12989.9 |

**Trend-following strategies need no STP authorisation.** The slow grind, EMA pullback and Asian range breakout are not gated by Stage B. Only C2 applies to them, and C2 had no BUY zone to work with.

**Analyser after the entries:**
- 11:35: "price closed back above the 100 EMA 12941.1 for 2 candles: the down trend is over".
- 11:40: emerging trend up.

**STP after the entries:**
- 13:00: the condition changed to CORRECTION_ACTIVE.
- 17:00: the first STP BUY appeared, above 13000.

## 3. Why AutoBot kept authorising sells as price approached 12925

Each sell passed every check that applies to it:

- **Analyser state:** trend or emerging trend, which allows these strategies.
- **Entry filters:**
  - Rule 1 (hourly context) is a with-trend check, so it allows sells in a down context.
  - Rule 2b (RSI stretch) does not apply to the slow grind or the Asian range breakout. For the EMA pullback it was switched off by the trend day.
    - The 08:50 EMA pullback entered with the 5-minute RSI(3) at 23.6 (`sells.py`). On a normal day, rule 2b would most likely have refused it.
  - The EMA pullback S3 rule (no sell at or below daily S3) only applies at 12873.6, which price never reached.
- **The one-trade-per-strategy limit and the opposite-position rule:** nothing conflicted.
- **C2 alignment:** no live STP BUY zone, so no refusal.

No check looks at:
- how far price is below the day's pivots;
- how much of the daily or weekly range has been used;
- the room left to STP's own target;
- the number of sells already stopped out today.

## 4. Did the existing exhaustion, trend-end and watch-and-wait functions notice anything?

| Function | Live switch | What it did today |
|---|---|---|
| Analyser trend end (100 EMA hold, ends in consolidation) | `ANALYSER_TREND_HOLDS_TO_100EMA`, `TREND_ENDS_IN_CONSOLIDATION` on | Ended the trend at 11:35, 24 pips off the low and after the last losing trend sell (09:29) |
| Watch and wait (the consolidation state) | `ANALYSER_CONSOLIDATION_FIRST` on | Consolidation only at 02:00–02:55, 03:50–04:20 and 05:35–05:40, then from 11:35. Nothing between 06:15 and 11:35 |
| Analyser emerging-up call | | 05:45: "rejected at a level against the emerging down trend", near the 12943.1 low. Cancelled at 06:15 |
| STP EXHAUSTION / CORRECTION_LIKELY | | Never. CONTINUATION from 06:00 ("new lows, momentum building"); CORRECTION_ACTIVE only from 13:00 |
| STP observations (recorded only) | | Recorded "4-hour RSI 3.2", "close back inside the Bollinger band after closing outside it" and "impulse 118 pips = 1.53 ADR", but still classed CONTINUATION |
| Counter-trend tiring (rule 3) | `COUNTER_TREND_TIRING` on | Applies to counter-trend bounces only. It never limits with-trend entries |
| RSI stretch (rule 2b) | `RSI_STRETCH` on | Off for sells from 06:00 (the trend day). Slow grind and Asian range breakout are always exempt |
| STP forecaster target | observe only | Target reached by 09:00 (12925.1), with nothing done about it |

**Answer:** only the analyser's 05:45 emerging-up call registered a weakening, and it was overturned 30 minutes later. STP recorded oversold readings but did not count them, and the analyser's real trend end came after the losses.

## 5. Evidence before each losing sell that the move was stretched

This is on finished candles only (`sells.py`). ADR20 is 77.4 pips.

| Entry | 5m RSI(3) | 1h RSI14 | 4h RSI14 | Below the H1 EMA20 | Day range so far | Against the pivots | Room to STP's target |
|---|---|---|---|---|---|---|---|
| 06:13 (the external analyst) | 73.9 | 34.4 | 27.8 | 14.5 | 24.7 (0.32 ADR) | 13.9 above S1 | (40 to S2) |
| 07:40 EMA pullback | 61.3 | 31.4 | 27.8 | 27.9 | 36.0 (0.47 ADR) | 1.9 below S1 | 24.2 |
| 07:45 slow grind | 46.3 | 31.4 | 27.8 | 28.4 | 36.0 (0.47 ADR) | 2.4 below S1 | 23.7 |
| 08:50 EMA pullback | **23.6** | 29.5 | 23.5 | 21.2 | 36.0 (0.47 ADR) | 2.2 above S1 | **9.1** |
| 09:29 slow grind | 28.3 | **25.4** | 23.5 | **33.2** | 42.8 (0.55 ADR) | 13.3 below S1, at the S1/S2 midpoint | **0.3** |

**Visible before the losing sells, and worsening entry by entry:**
- **Already in place at 06:13:** a new 20-month low; daily RSI 28; price 2 ADR below the daily EMA20; the week near its average range.
- **From 07:40:** each sell was below or at daily S1, which put it in the external analyst's buy area.
- **From 08:50:** the room to STP's own target fell from 24 pips to 9, then to 0.3.
- **1h RSI** fell to 25 and the 4h RSI to 23.5. Distance below the H1 EMA20 grew to 33 pips.
- **Two sells had already been stopped** (07:40 and 07:45, at 08:23–08:24) before the 08:50 and 09:29 sells.
- **No 1h bullish divergence was confirmed before 09:29.** It appeared only with the 10:00 hourly candle, the low.
- **The day's range was only 0.47–0.55 ADR,** so day-range room did not signal exhaustion. The stretch showed on the higher timeframes and in the location, not in the day's range.

## 6. Compared with 06:13

| | 06:13 (the external analyst) | Losing sells, 07:40–09:29 |
|---|---|---|
| Location | 14 above S1; 12925 planned 27 below | at or below S1, reaching 12925 |
| Daily RSI / 4h RSI | 28 / 28 | same daily; 4h 28 → 23.5 |
| 1h RSI | 34 | 31 → 25 |
| Below the H1 EMA20 | 14.5 | 21 → 33 |
| STP target room | 40 to S2 12912.6 | 24 → 0.3 |
| Sells stopped today | 0 | 0 → 2 |
| AutoBot's verdict | trend day started (06:00); STP CONTINUATION | trend down; all checks passed |

The external analyst read the 06:13 conditions as "stretched, wait lower to buy". Every condition the external analyst could see at 06:13 was still there, and stronger, at each losing sell. AutoBot read the same conditions as a trend day and continuation. The difference is not in the data. It is that AutoBot has no rule that treats location and stretch as a reason to stop entering in the trend's direction.

## Findings for the owner (no changes made)

1. The slow-grind trend day switched off the only stretch guard for sells at 06:00. It was triggered by a 5.2-pip profit from a trade opened at 01:08.
2. The STP reachability rule removes support zones below the last 4-hour swing low. That disables both counter-trend BUYs and C2's "don't sell into support" protection, in every extended selloff.
3. STP's own forecaster target (12912.6 → 12925.1) was reached before the 09:29 sell. Nothing in trading reads it.
4. The analyser's trend end (the 100 EMA reclaim) comes after the turn by design. Research 6 measured a median lag of 18.4 pips.
5. Nothing counts repeated stop-outs in the same direction during a session.

Each of these touches an approved rule. Whether any changes is the owner's decision.
