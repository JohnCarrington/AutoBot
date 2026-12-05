# The external analyst's 4 Dec 06:13 exhaustion BUY: how it was found and why AutoBot missed it

Owner's brief, 4 December 2026. Read-only: nothing in production was changed. Research 6 stays open.

- Baseline: production 6e50e66.
- Prices are GBPUSD on the sell (chart) price unless marked "buy". 12925 means 1.2925.
- UK time is UTC.
- Scripts are in this folder; `reference_forecasts_register.md` lists every external analyst call on record.

## Summary

1. **The forecast is a resting buy order at a level worked out in advance.** It is not a reaction to a reversal that had already happened.
   - At 06:13, price was 12952.6, and 12925 was 27.6 pips below it.
   - The order filled at 09:40 (buy price). The low was 12917.3 at 10:15. At 11:40 the trade was still open, about +20.
   - The 13:30 Non-Farm Payrolls is still to come, so the outcome is not known yet.
2. **The 06:13 market had readable signs that the selloff was stretched.** These are set out in section 3:
   - a new low for the year;
   - daily and 4h RSI below 30;
   - price 2 ADR below the daily EMA20;
   - the pace of the decline had slowed sharply;
   - the week had nearly used up its average range.
3. **12925 sits on standard pivot arithmetic:**
   - the midpoint of daily S1 and S2, 12925.6;
   - daily Camarilla L4, 12929.1;
   - the midpoint of weekly S2 and S3, 12918.2;
   - an equal leg: the 3 Dec fall of 65.1 pips, measured down from the 12990.5 lower high, ends at 12925.4.

   **But this does not identify the external analyst's method.** There are about 36 such formula levels, so any price lands within about 2 pips of one. A random level is as close as 12925 is 18% of the time (section 6).
4. **AutoBot saw the same area, but only as a place to sell into.** At 06:00, the STP forecaster gave daily S2 12912.6 as the target for its SELL. The low came 4.7 pips from it.
5. **AutoBot's bounce strategies fired BUYs in the external analyst's buy area, and the STP gate refused every one.**
   - Bollinger bounce at 09:15 (12932.9) and 10:30 (12930.2).
   - Bollinger bounce 5m at 10:30 (12931.2).
   - Reason given each time: "no live STP BUY opportunity".
6. **STP cannot produce a counter-trend BUY while a selloff is extending.** Its zone-selection rule (`planner/assess.py:294`) rejects any support zone below the last 4-hour swing low.
   - That swing low was 13013.9, about 60 pips above price.
   - The 3 Dec low, 12951.5, missed counting as a swing by one pip: it moved 39.0 against the 40 needed.
   - Even if it had counted, price was already below it, so the result would be the same.
7. **Across the five external analyst calls on record, the only common features are:**
   - a limit order 11 to 52 pips away from price;
   - in a stretched market;
   - at a pivot-family level.

   The exhaustion calls so far:

   | Date | Call | Outcome |
   |---|---|---|
   | 17 Nov | rally to 13245 | never reached |
   | 23 Nov | BUY | stopped, −52 |
   | 4 Dec | BUY | open, in profit |

   That is too few calls to pin down a method, and the record does not show the external analyst picking turns better than chance.

## 1. The market at 06:13, using only what was known then

The last finished 5m candle was 06:05–06:10, closing at 12952.6 (buy 12954.1).

**Price and structure**

- **The longer decline:** from 13503.1 (4 Nov) to 12943.1, a fall of 560 pips. Daily structure showed lower highs and lower lows.
- **4-hour legs:**

  | Leg | Size | Time | Pace |
  |---|---|---|---|
  | 13134.7 → 13013.9 | 120.8 pips | 76 hours | 1.6 pips/h |
  | 13092.4 → 13000.4 | 92.0 pips | 32 hours | 2.9 pips/h |
  | 13016.6 → 12951.5 (3 Dec) | 65.1 pips | 9 hours | 7.2 pips/h |
  | 12990.5 → 12943.1 | 47.4 pips | 17.7 hours | 2.7 pips/h |

  The fastest leg was 3 Dec; since then the selling has slowed sharply.
- **At 05:35, price broke the previous day's low, 12951.5.** That was also the 2026 low, so price was at its lowest since April 2025. After a low of 12943.1 at 05:40, it bounced back to retest 12951.5 from below.

**Momentum (RSI14)**

| | RSI | Other |
|---|---|---|
| Daily | 28.3 | close 151 pips below the EMA20 (about 2 ADR); lower Bollinger band at 12954.2 |
| 4h | 27.8 | |
| 1h | 34.4 | |

- **On 1h:** the lows were 12956.7, then 12951.5, then 12943.1, while RSI read 27.3, then 36.6, then 34.4. That is a bullish divergence.
- **The divergence came early.** RSI then fell to 25.1 before the real low. The divergence only became valid in the 10:00 hour.

**How much the day and the week had moved**

- **ADR20 is 77.4 pips.** Today's high minus the ADR is 12890.4. Today's range at 06:13 was 24.7 pips.
- **The average weekly range is 165.7 pips.** This week's range at 06:13 was already 158.5. The week's high minus the average range gives 12935.9. At 12925, the week would have moved 176.6 pips, past its normal range.

**Pivots**

| | Values |
|---|---|
| Daily | P 12977.7, S1 12938.7, S2 12912.6, S3 12873.6 |
| Daily, other formulas | Camarilla L3 12947.0, L4 12929.1; Fibonacci S2 12937.4; Woodie S1 12932.3 |
| Weekly | P 13080.8, S2 12948.8, S3 12887.6 |
| Monthly | P 13184.2, S1 12865.2 |

**Historical support**

- **No recent support at 12925.** Price last traded through 12915–12935 in March and April 2025; there were 19 such days in March 2025.
- **The nearest older daily swings** are 12907.0 (23 Oct 2024) and 12887.3 (21 Mar 2025). They are 20 months old or more.
- **No Fibonacci level of the 2025–26 rally** (12099.2 to 13868.5) lies near 12925.

**Round numbers**

- The stop, 12900, is just under the big figure.
- The target, 13000, is the broken big figure. Under it is the 13000–13014 support that was broken (the 2 Dec low of 13000.4 and the 4h swing low of 13013.9).
- Reward to risk is 75:25, which is 3:1.

## 2. What AutoBot reported at 06:13 and afterwards

**Analyser** (`data/analyser/GBPUSD/state_changes.jsonl`)

| Time | State |
|---|---|
| 05:45 | **Emerging up**: rejected at a level, closing above a reversal high, near the 12943.1 low |
| 06:15 | Emerging down again |
| 07:10 | Trend down, slow grind. Still in place at 11:35, after a 27-pip bounce off the low |

**STP planner** (`data/planner/GBPUSD/recommendations.jsonl`)

- Its reading was BEARISH. The condition changed from CORRECTION_ACTIVE to **CONTINUATION** at 06:00.
- The 11:00 evidence: "4-hour MACD line −14.66 … moving away from zero"; "new lows, momentum building".
- It also recorded:
  - 4h RSI(3) 3.2;
  - "4-hour close back inside the Bollinger band after closing outside it";
  - an impulse of 118 pips, which is 1.53 ADR.
- **Counter-trend BUY plan, every hour from 3 Dec 20:00 to 4 Dec 11:00:** "no defensible entry zone: no support zone of at least Moderate class … before the last 4-hour swing low 13013.9".
- **Every hour:** "a 4h turn at 12951.5 moved 39.0 pips … short of the 40.0 needed: not counted as a swing".

**STP forecaster** (`technical.jsonl`, observe only)

- From 3 Dec 20:00 onwards, every hourly forecast was a SELL pullback.
- **Targets:** 12912.6 (daily S2) at 06:00 and 07:00; then 12931.8, 12925.1 and 12922.5 (each the latest low).

**Trades** (`data/records/GBPUSD/trades.jsonl`)

- Six SELLs: slow grind ×3, Asian range breakout, EMA pullback ×2.
- The five closed trades made +8.7, +5.0, −12.0, −15.0 and −15.0, so −28.3 in all.
- The EMA pullback opened at 08:50 is still open.

**BUY ideas** (`decisions.jsonl`)

| Time | Strategy | Price | Result |
|---|---|---|---|
| 09:15 | Bollinger bounce | 12932.9 | **STP refused** |
| 10:30 | Bollinger bounce | 12930.2 | **STP refused** |
| 10:30 | Bollinger bounce 5m | 12931.2 | **STP refused** |
| 09:10 | range trade | | blocked: the analyser's state was trend |
| 10:55 | slow grind | | blocked: slow grind trades only in the trend's direction |

## 3. What may have led the external analyst to call exhaustion

The external analyst's method is unknown, and nothing the external analyst wrote today is on file. These are the features visible at 06:13 that an analyst could fairly read as a stretched selloff:

1. **Extension**
   - a new 2026 low and a 20-month low;
   - a 560-pip decline over four weeks;
   - price 2 ADR below the daily EMA20;
   - the week close to its average range.
2. **Oversold**
   - daily RSI 28 and 4h RSI 28: the first daily reading under 30 since 1 Oct;
   - the planner's own 4h RSI(3) read 3.2 by 11:00.
3. **Slowing pace**
   - 7.2 pips an hour on 3 Dec, then 2.7 pips an hour overnight;
   - a 1h bullish divergence was showing, though it was premature.
4. **A reaction at the break**
   - the break of the year low at 05:35 met buying straight away, at 05:40–05:45;
   - the analyser's own 05:45 "emerging up" call came from this reaction.
5. **A pre-computed level a leg lower, with a 3:1 trade around it**
   - the entry sits where one more down leg (an equal leg) and the daily S1/S2 midpoint meet;
   - the stop goes under the big figure, and the target is the broken big figure.

The forecast came "several hours in advance" because it is a resting limit order with a fixed stop. It needs no confirmation when price arrives. That is the main difference from AutoBot, whose every entry needs a finished candle and an open gate.

## 4. How 12925 relates to each reference

| Reference | Value | Distance from 12925 |
|---|---|---|
| Daily S1 / S2 | 12938.7 / 12912.6 | between them; their midpoint is 12925.6 (+0.6) |
| Daily Camarilla L4 | 12929.1 | +4.1 |
| Weekly S2 / S3 | 12948.8 / 12887.6 | between them; their midpoint is 12918.2 (−6.8) |
| Monthly S1 | 12865.2 | −60 |
| Equal leg (3 Dec fall from the 12990.5 lower high) | 12925.4 | +0.4 |
| Week high − average weekly range | 12935.9 | +10.9 |
| Day high − ADR20 | 12890.4 | −34.6 |
| Historical support | 12907.0 (Oct 2024), 12887.3 (Mar 2025) | −18 / −38; old |
| 1h structure | lower high 12990.5; lows 12951.5 / 12943.1 | 18–27 pips below the latest lows |
| 4h structure | swing low 13013.9 (last counted); 12951.5 (not counted) | far below both |
| Extent of the selloff | 13092.4 (1 Dec) → 12925 = 167 pips; 13503.1 → 12925 = 578 pips | |

**AutoBot's level list between 12900 and 12950** has only 12900, daily S2 12912.6, daily S1 12938.7 and 12950. It has no pivot midpoints, Camarilla levels or measured-move levels. STP grouped 12912.6–12917.3 as a Moderate zone and used it only as a SELL target.

## 5. Why AutoBot found no comparable opportunity

The reasons below are in order of effect. Every point is the approved design working as specified, not a fault.

1. **The STP gate (Stage B) refused the bounce BUYs.** These were the strategies that did react at the low, at 09:15 and 10:30.
2. **STP cannot form a counter-trend BUY while a selloff is extending.**
   - `choose_zone` marks any BUY zone whose top is below the last 4h swing low as UNLIKELY (`planner/assess.py:294`).
   - In a falling market, price is below that swing low by definition, so every support zone under price is excluded.
   - The same rule makes sense for a with-trend pullback. Applied to a counter-trend plan (OD-06/16/17 "every approved criterion unchanged"), it rules the plan out in exactly the case that matters.
   - The 40-pip swing threshold (12951.5 missed by 1.0 pip) only moves the cut-off. It does not change the outcome.
3. **STP judges exhaustion only on the 4-hour MACD and the impulse since the last counted 4h swing.**
   - The 4h impulse from 13035.6 was young, and MACD was still pulling away from zero.
   - So the reading was CONTINUATION. The daily oversold reading and the 1h slowdown do not enter the test.
4. **STP sees the area only as a destination.** It found the turning area (12912.6, 4.7 pips from the low), but no rule turns "destination reached" into the opposite opportunity. The reachability rule forbids it.
5. **AutoBot works on finished candles, and its gates follow the trend.**
   - The analyser read the turn as a downtrend.
   - Research 6 found its trend-end calls are no better than chance at the same pullback depth, and late: a median of 18.4 pips after the extreme.
   - AutoBot has no resting orders at levels planned in advance.
6. **Missing levels.** AutoBot's level list has no pivot midpoints, Camarilla levels or measured moves, so 12925 was empty space to it.

## 6. The external analyst's earlier calls: recurring characteristics

The full register, with sources, is in `reference_forecasts_register.md`. Five calls are on record. Nothing the external analyst wrote is stored; the values come from the owner's messages and GitHub issue #3.

| # | Issued | Call | Level vs price | Nearest formula level | Outcome |
|---|---|---|---|---|---|
| 1 | 11 Nov ~11:51 | "pivot" 13295, down then bounce | −17.9 | weekly Fibonacci S2 13297.2 / weekly S1 13291.2 | reached 13:35; no bounce, fell to 13219.9 |
| 2 | 17 Nov 07:32 | corrective rally to "bespoke resistance" 13245 | +51.5 | daily R2 13243.7 | peaked at 13227.9; never reached |
| 3 | 20 Nov 08:57 | SELL 13111.4, stop 13116.1 (with the trend) | +11.0 | daily Camarilla H3 13111.4 / daily P 13111.6 (also the H1 EMA20) | stopped, about −4.7 |
| 4 | 23 Nov 09:11 | **exhaustion BUY** 13081, stop 13029, target 13222 | −43.7 | daily Camarilla L4 13080.1 | stopped, −52 |
| 5 | 4 Dec 06:13 | **exhaustion BUY** 12925, stop 12900, target 13000 | −27.6 | daily S1/S2 midpoint 12925.6; daily Camarilla L4 12929.1 | filled 09:40; open, about +20 at 11:40 |

**Common to all five**

- A level placed in advance, 11 to 52 pips from price (0.15 to 0.7 ADR). The external analyst waits for price to come to the level.
- Each sits within 0 to 2.2 pips of a standard pivot-family level. In both exhaustion BUYs, the entry is about 1 to 4 pips from the daily Camarilla L4.
- Each was issued in a stretched market: daily RSI 31 to 36 in calls 2 to 4, and 28 on 4 Dec.

**These links are not proof of method.**

- About 36 daily and weekly formula levels sit within about 80 pips of price, so a random level is usually about 2 pips from one.
- A random level comes as close as the external analyst's level in 18% (4 Dec), 23% (23 Nov), 32% (17 Nov) and 41% (11 Nov) of draws (`chance.py`).
- Only call 3 (0.0 pips, 1%) is unusual, and its level is the H1 EMA20, which the external analyst named itself.
- Two Camarilla L4 matches in two exhaustion calls is suggestive, but it is two cases.

**Results**

- Of the three counter-trend calls, one was never reached, one lost 52 and one is open in profit.
- The with-trend sell and the "pivot" call both failed.
- On this record, the external analyst's turning calls are not shown to beat chance. Today's call worked out well so far, but it is a single case.

**What the record cannot tell us**

- The external analyst's wording for most calls: only fragments, such as "bullish divergence and weakening bearish momentum" (23 Nov) and "declining bearish momentum" (17 Nov).
- Its timeframe and its exact levels.
- Any calls the owner did not pass on.

Collecting the external analyst's notes verbatim, with their timestamps, is the only way to go further. IG's API does not provide them (`docs/research/management_and_targets_20261111.md`).

## 7. Answers

1. **Conditions at 06:13:** a fresh 20-month low just under the previous day's low, oversold on daily and 4h, selling slowing down, and the week near its normal range (section 1).
2. **What AutoBot said:**
   - the analyser: briefly emerging up at 05:45, then down from 06:15 and a downtrend from 07:10;
   - STP: BEARISH CONTINUATION, a SELL forecast targeting 12912.6, and no counter-trend BUY possible;
   - the bounce BUYs at 09:15 and 10:30 refused by STP (section 2).
3. **The likely basis of the external analyst's call:** extension, oversold momentum, slowing pace and a reaction at the year-low break, together with a level calculated a leg lower (section 3).
4. **How 12925 relates to the references:** between daily S1 and S2 (on their midpoint), on the daily Camarilla L4 and an equal leg, and between weekly S2 and S3. It is not historical support from the last 20 months (section 4).
5. **Why AutoBot did not find it:** the STP reachability rule makes counter-trend BUYs impossible below the last 4h swing low, and the STP gate then refused the bounce strategies that did fire. STP's exhaustion test looks only at the 4h MACD. STP saw 12912.6 only as a target. AutoBot has no planned-level orders and lacks those levels (section 5).
6. **Recurring characteristics:** limit orders at pre-computed pivot-family levels in stretched markets. Pivot proximity is no better than chance in four of five calls. The results so far are mixed, and five calls cannot reveal the method (section 6).

Nothing is recommended for building, and nothing was changed. If the owner wants to go further, the decisions available are set out in the chat reply.
