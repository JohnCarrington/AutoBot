# Case study: GBP/USD S3 → S2, Thursday 3 December 2026

Evidence only. Nothing was built, no rule or strategy was changed, production was not touched, and no approved work
was interrupted. Scripts and outputs: `research/s3_s2_case_20261203/` (they read `/opt/autobot/data` and change
nothing). Prices are the bot's chart (sell) prices. 1 pip = 1.0 in the bot's price units. Times are UTC.
Today's data runs to 11:35 UTC, so the after-the-fact figures for today are provisional.

Levels for the day (from Wednesday's daily candle H 13035.6, L 13000.4, C 16.9): **S3 12964.5, S2 12982.4**, S1 12999.7.

## 1. What happened

| Time | Event |
|---|---|
| 09:00–09:10 | Price falls through S3 to 12951.5 (London low). Analyser: *trend down, slow grind* from 09:00. |
| 09:15 | The session sweep sees the Asian low (12956.7) swept and a close back above it (12961). |
| **09:25:02** | **Session sweep BUY** opened at 12964 (stop 12950.0, take profit 100). |
| 10:00 | STP issues **SELL STP-GBPUSD-20261203-1000-95**: zone 12981.2–12991.8 (London high, S2, historical daily swing high 12991.8), *BEARISH CONTINUATION, healthy-trend pullback*, primary destination 12956.7. Invalidation: an hourly close at or above 12994.8. |
| 10:05–10:35 | The BUY's trail (from 12 pips up, 3 candles) moves the stop five times: 12964.7 → 12966.8 → 12970.5 → 12975.4 → **12976.9**. |
| 10:15 | Analyser: *consolidation* ("closed back above the 100 EMA for 2 candles: the down trend is over"). It never called an up trend during the 33-pip rise. |
| 10:20–10:35 | The rise reaches S2: highs 12983.1 (10:25) and **12985.0 (10:35)**, 2.6 pips beyond S2. The BUY is +20.0 at best. |
| **10:45:10** | **Bollinger bounce 5m SELL** opened at 12977.8 (stop 12, take profit 100), STP-authorised at 1000-95. The level reversal SELL on the same signal is refused (same signal already traded). |
| 10:45 | The 10:45 candle dips to **12973.9**. Analyser: *emerging trend down, rejected at S2*. |
| **10:45:42** | The BUY's trailed stop 12976.9 is hit: **+11.9 pips**. |
| 11:01:52 | Bollinger bounce 5m BUY and level reversal BUY at 12981.9: **refused by STP** ("no live STP BUY opportunity"). |
| 11:05 | Close 12989.4. Analyser: *consolidation* ("the emerging down trend was cancelled: 2 closes in a row back above S2"). |
| **11:07:05** | The SELL is stopped at 12989.5: **−12.0 pips** (best +2.1). |
| 11:13–11:15 | The service restarts for the P1+P3 deployment. There is no 11:10 candle. |
| 11:20 / 11:30 | Analyser: *emerging trend up* at 11:20, then *trend up, slow grind* at 11:30. |
| 11:30:51 | Bollinger bounce 5m BUY and level reversal BUY at 12988.3: refused by STP again. |
| 11:35 | Price 12985–12990, holding above S2. The bot is flat. |

Net for the sequence: **−0.1 pips** (+11.9, −12.0). After the BUY's exit, price has gone 12.5 pips beyond the exit
and 5.4 beyond the BUY's best so far.

## 2. Issue 1: why the profitable BUY was closed, and whether the evidence justified it

**Why it closed.** It was not a judgement about S2 or about a reversal. The session sweep has the owner's trail
(16 November 2026: from 12 pips up, the stop sits a tenth of a pip beyond the last 3 finished candles). At 10:35 the
last three candles' lowest low was 12977.0 (10:20 and 10:30), so the stop went to 12976.9, 8.1 pips under the
high. The only thing that closed the trade was the 10:45 candle dipping 3 pips below that line. The trade manager has
no level-based exit for the session sweep (its "confirmed rejection at a level" close applies only to the bounce and
the range trade), and it recorded no other decision for this trade.

**Was termination justified?** What the market showed at 10:45:

* The dip was 11.1 pips (12985.0 → 12973.9), **33% of the 33.5-pip rise**.
* It held above the last higher low of the rise (12966.9 at 10:05), so the rising structure was not broken.
* The 10:45 close (12975.6) stayed above the 5m 100 EMA (≈12974.8) and above S3. Only the 21 EMA was lost, and only briefly.
* The analyser itself took back its *emerging trend down* 20 minutes later on its own rule (2 closes back above S2).

**Verdict: the evidence did not show the up move was over.** It showed a shallow pullback at a level. The trail is a
fixed distance rule and cannot tell a pause from an end. Across 2,043 historical rejections at daily levels
(section 6), a rejection this shallow (under 30% of the approach) was followed by continuation slightly more often
than by reversal: 40% versus 34% for ±20 pips at equal distance.

## 3. Issue 2: why the SELL was authorised, and whether there was evidence of a real bearish reversal

**Why it was authorised.** Three approved rules allowed it together:

1. **The strategy's own setup** (Bollinger bounce 5m, first build). The 10:25 candle pierced the upper band 12982.7,
   the London high 12981.2 and S2 together. The 10:35 candle was the "reversal" (O 12982.2, C 12981.7). The 10:40
   close 12979.1 was the confirmation, below the reversal low 12979.8. The trigger was below 12977.8.
2. **STP Stage B authorisation.** The 10:25 rejection candle reached the live SELL opportunity 1000-95. With that,
   the analyser state, hourly context, RSI stretch, counter-trend-tiring and one-view filters are **not applied**
   (OD-05, OD-30). The analyser said *consolidation*. On its own, the first-build bounce is allowed only *against*
   a trend or in a *possible reversal*, so **it would have been refused without STP**.
3. **C2 alignment** allows a reversal that Stage B authorised at a live STP zone in its own direction.

**What the evidence amounted to:**

* The "reversal candle" had a **0.5-pip body** (high–low 5.2). Its "2.50× the piercing candle's body" compared it
  with a 0.2-pip body.
* The confirmation close was 0.7 pips below the reversal low.
* At the trigger, price had pulled back 7.2 pips from the high: **21% of the rise**. Price was still above the 5m
  21 and 100 EMAs. The direction rule said "no clear direction" (below the pivot, above the 100 EMA).
* This was the **second test of S2 from below** that day. The first test (07:40–08:00) gave a deep rejection
  (62% of the approach, back under both EMAs). The bot's 08:14 SELL from it won +5.0.
* STP's case was a higher-timeframe idea: 4-hour BEARISH, so the rise from S3 was read as a *healthy-trend
  pullback* to sell. In the history (section 6), whether a move into a level runs with or against the hourly trend
  makes **no difference** to what follows: 39/47 versus 40/48 (continuation % / reversal %).
* A buy was still open when the sell opened, 32 seconds before the buy's stop was hit. This was an opposite-position
  entry.

**Verdict: there was not enough evidence of a genuine bearish reversal.** The signal was a pause at a level: a
near-doji, a shallow pullback, short-term trend intact. Its STP authorisation rested on a higher-timeframe framing that
shows no predictive value in the base rates.

**Rules now live that bear on this.** Since 11:15 today, P3 (`STP_KEEPS_CONSOLIDATION=on`) makes consolidation refuse
STP-gated strategies (strategies/common.py `allowed`). The analyser said *consolidation* at 10:45, so **this SELL would
now be refused**. The opposite-position rule under research (not deployed) would refuse it under option A (refuse
any entry opposite an open position) but not under option B (STP-authorised entries exempt).

## 4. Issue 3: could any existing strategy have re-opened a BUY on bullish continuation?

**No. Every route was closed, by approved rules.** What each strategy would have needed after 11:05, when price
reclaimed S2:

| Strategy | What it needs | What happened |
|---|---|---|
| Breakout | analyser *emerging trend* or *trend* in the buy's direction, plus a band break | consolidation until 11:20, emerging up from 11:20; no breakout idea formed |
| EMA pullback | *trend* up only (EMA_PULLBACK_TREND_ONLY) | no up trend until 11:30 |
| Slow grind | *trend* up only | refused 11:00 and 11:30:00 (state *emerging trend*); allowed from the 11:30 state change |
| Bollinger bounce 5m / level reversal | STP authorisation (Stage B): a live STP **BUY** opportunity | refused 11:01:53 and 11:30:51: STP had no BUY |
| Bollinger bounce (hourly) | STP authorisation, as above | — |
| Range trade | *ranging* | never ranging |
| Session sweep / Asian range breakout / NY open reversal | their own sweep, range or time-window setups | none present (they are not continuation entries) |

Two structural blocks sit behind every buy idea:

* **STP cannot issue a BUY here.** For a BUY, `planner/assess.py choose_zone` marks any support zone whose top is
  below the last 4-hour swing low as UNLIKELY. That swing low is **13013.9**, above price all morning, so every
  support zone was ruled out. Every hourly analysis from 08:00 to 11:00 said: *"no defensible entry zone: no support
  zone of at least Moderate class that is NEAR or PLAUSIBLE before the last 4-hour swing low 13013.9"*. Until a new
  4-hour swing low is confirmed (40-pip turn), STP-gated buys cannot happen.
* **C2 refuses any buy into the live SELL zone.** Zone 1000-95 (now 12982.4–12991.8) stays live until an hourly close
  at or above 12994.8. Any buy at or above 12979.4 (zone bottom less the 3-pip touch distance) from any strategy is
  refused until then, unless Stage B authorised it as a reversal at a BUY zone, which cannot happen here (point above).
  So even the slow grind, allowed by state since 11:30, would be refused by C2 at today's prices.

**Why there is no continuation re-entry.** The book has reversal entries (bounce, level reversal, sweep) and
trend-following entries (breakout, EMA pullback, slow grind). Nothing enters on **"a reversal at a level failed and the
prior move resumed"**. The trend-following entries wait for the analyser. The analyser read the 33-pip rise as
*trend down* → *consolidation*, then flipped to *emerging down* at S2 and back to *consolidation*, and only called up
at 11:20/11:30, after the move through S2.

## 5. Does it recur? Live records 9 November – 3 December 2026

Bot trades only. Owner closes (channel SYSTEM/WEB) are not counted as the bot's exits. Pips are IG's actual results.
Levels used for "at a level": the day's pivots P/R1–3/S1–3, previous day high/low, and 50-pip round numbers.
Session and turning levels are not included, so "at a level" is undercounted.

### 5.1 Profitable trades closed by a mechanical exit (Issue 1 pattern)

27 bot trades reached at least +10 and were closed by a trail (14), the trade manager's level-rejection close (6), the
slow grind's profit lock (4) or the emerging ladder (3). They banked **305.6 pips of 520.2 best pips reached**.
What price did after the exit, within 4 hours:

| Test | continued | reversed | neither |
|---|---|---|---|
| ≥5 beyond the trade's best before a further 15 against | **18** | 7 | 2 |
| ≥10 beyond best vs 10 further against | 14 | 11 | 2 |
| ≥10 beyond best vs 20 further against | 15 | 7 | 5 |

18 of the 27 turned at a structural level: 11 continued, 6 reversed, 1 neither. Exits at levels are roughly a coin
flip that leans towards continuation. The exit did not mark the end of the move in most cases. Examples: 23 Nov
09:05/09:10 (+14.8/+12.2 exits at 13100; price went on 54 pips beyond best), 24 Nov 08:55 slow grind and Asian range
breakout (+10.0/+8.4; then +37), 11 Nov slow grind (+10.3 at the previous day low; then +44).

### 5.2 Entries against a profitable trade (Issue 2 pattern)

Bot entries opened against a trade (bot's or owner's) that was open or had closed within the last 60 minutes, where
that trade won or reached +10:

* **32 entries, 10 winners, net −98.0 pips.**
* The 22 losers: **−233.6 pips** (4 were STP-authorised Bollinger bounce 5m entries, including today's).
* Across all 69 opposite entries (any trade A): 26 winners, net −10.7. STP-authorised: 8, net −26.4.

### 5.3 After the failed reversal: did price resume, and did the bot rejoin? (Issue 3 pattern)

For the 22 losing entries in 5.2:

* Price moved **≥10 pips further in the original direction within 4 hours in 17 of 22** (median 15.8 pips beyond the
  losing trade's stop).
* The bot re-entered in the original direction in 12 of 22 episodes. The bot closed **7 distinct re-entry trades:
  6 winners, +136.4 pips** (11 Nov EMA pullback +30 / breakout +50 / level reversal +20 / slow grind −15; 23 Nov
  level reversal +20 / EMA pullback +30; 24 Nov level reversal +1.4). The owner closed another 3. When the bot
  rejoins, it has mostly worked.
* In the other **10 episodes it never rejoined**: 11 Nov 17:37, 16 Nov, 17 Nov, 23 Nov 16:10, 26 Nov ×4, 1 Dec and
  3 Dec.
* Across the 22 four-hour windows, original-direction ideas were refused mainly by:
  * the analyser state: *emerging trend* or *consolidation* do not allow slow grind or EMA pullback (56 idea records);
  * one-per-strategy and same-signal limits (87);
  * the first-build bounce's "only against the trend" rule (44);
  * STP having no opportunity in that direction (18).

  The outcomes of the refused ideas were not worked out (that would be a replay verdict).

**The pattern recurs.** Over 3½ weeks: mechanical exits at levels that the move then ran through, losing reversal
entries against profitable trades (−233.6), and in 10 of 22 cases no re-entry for the continuation. 26 November is
the closest twin of today: a +14.0 bounce buy closed at a level, then four sells against it (−6.0, −15.0, −6.4,
+2.1, two of them STP-authorised), price up a further 11–18 pips, no buy re-entry.

## 6. Temporary rejection vs genuine reversal vs continuation pullback: base rates

2,043 rejections at daily levels, January 2024 – 3 December 2026 (2024–25 and early 2026 on vendor prices close to
IG's, IG's own from 23 March 2026). Definition, mirrored for both directions:

* **Touch:** price comes within 3 pips of a level (P, R1–3, S1–3, previous day high/low) after a move of at least
  20 pips towards it in the previous 2 hours.
* **Rejection:** within an hour, a 5m close at least 8 pips back from the high, before price got 10 pips through the level.
* **Outcomes**, within 4 hours of the rejection close:
  * Continuation (temporary rejection): price goes 5 beyond the high.
  * Reversal: price falls the larger of 20 pips or 61.8% of the approach.
  * Equal-distance check: whether +20 or −20 from the rejection close comes first.
  * Trade check: whether a 12-pip stop placed above the rejection close is hit before +12.

Full tables: `research/s3_s2_case_20261203/level_tables.txt`.

| Group | n | cont% | rev% | ±20: cont / rev | 12-pip stop hit first |
|---|---|---|---|---|---|
| **All rejections** | 2043 | 40 | 47 | **37 / 33** | **49%** |
| Approach *against* the hourly trend ("continuation pullback", today's STP framing) | 765 | 39 | 47 | 38 / 33 | 48% |
| Approach *with* the hourly trend | 785 | 40 | 48 | 37 / 34 | 48% |
| 2nd+ test of the level that day | 470 | 38 | 50 | 39 / 32 | 50% |
| Shallow rejection (<30% of approach) | 945 | 50 | 36 | 40 / 34 | 51% |
| Deep rejection (≥50% of approach) | 214 | 20 | 74 | 34 / 41 | 47% |
| Close back across the 5m 21 EMA | 525 | 29 | 60 | 32 / 32 | 46% |
| Close broke the last 5m swing of the approach | 206 | 26 | 54 | 28 / 29 | 40% |
| Approach of 45+ pips | 468 | 51 | 30 | 43 / 38 | 50% |
| **Today-like** (against hourly, 2nd+ test, still above 100 EMA) | 92 | 39 | 46 | **43 / 29** | 49% |

What this shows:

1. **A rejection at a daily level carries almost no information on its own.** A 12-pip-stop reversal entry at the
   rejection close is stopped first about half the time (49%). At equal distance, continuation slightly outnumbers
   reversal (37 vs 33).
2. **The "continuation pullback" framing does not separate outcomes.** Moves into a level against the hourly trend
   behave the same as moves with it (38/33 vs 37/34). Calling the S3 → S2 rise a healthy-trend pullback to sell into
   had no measurable edge.
3. **Depth and structure tilt the odds, weakly.** Deep rejections, closes back across the 21 EMA and broken swings
   lean towards reversal. Shallow ones lean towards continuation. On the equal-distance check the gaps shrink to a few
   points. The large gaps in the cont%/rev% columns are partly built in: a deeper rejection starts nearer the reversal
   mark and further from the continuation mark. **No tested feature gives a reliable split.**
4. **The morning and late-morning S2 tests fit this.** 08:00 was deep (62%), back under both EMAs, and was followed by
   a reversal. 10:45 was shallow (28%), above both EMAs, a 2nd test, and was followed by a continuation (provisional).

Working definitions this evidence supports (for discussion, not rules):

* **Temporary rejection:** a shallow pullback (well under half the approach) that keeps the approach's swing structure
  and short EMAs. Most common; tends to resolve in the original direction.
* **Genuine reversal:** a deep pullback (half the approach or more) that breaks the approach's last swing and closes
  back across the short EMAs. Shows a tendency, not a certainty.
* **Continuation pullback** (at the higher-timeframe scale): the move into the level is against the hourly or
  4-hour trend. On its own this predicts nothing about the outcome at the level.

## 7. Summary for the owner

1. **The BUY** was closed by its 3-candle trail on an 11-pip, 33% pullback at S2. The structure, the 100 EMA and the
   analyser's own cancellation rule all said the move was intact. Not justified by the evidence. The trail is
   mechanical by design.
2. **The SELL** was a near-doji "reversal" (0.5-pip body) on a 21% pullback at a second test of S2. It passed only
   because STP authorisation bypassed the analyser state (consolidation). Insufficient evidence of a bearish reversal.
   P3, live since 11:15, would now refuse it.
3. **No BUY re-entry was possible.** STP cannot produce a BUY while price is below the last 4-hour swing low (13013.9).
   C2 refuses buys into the live SELL zone until an hourly close ≥12994.8. The trend-following strategies wait for an
   analyser that called up only after the break. No strategy enters on a failed reversal or a reclaimed level.
   The opposite-position research and P3 both touch the SELL side of this; neither touches the missing re-entry.
4. **It recurs:** 27 profitable mechanical exits (305.6 of 520.2 best pips banked; price resumed in 18 of 27); 32
   entries against profitable trades (net −98.0; the 22 losers −233.6); price resumed after 17 of those 22 losses;
   no re-entry in 10.
5. **Base rates** (2,043 events): reaching a structural level does not by itself end a directional move. A rejection
   there is close to a coin flip, and the higher-timeframe "pullback" framing adds nothing measurable.

Limits:

* Small live sample (3½ weeks).
* "At a level" leaves out session and turning levels.
* The base-rate levels come from 5m candles per UTC day, which can differ slightly from the bot's daily candles.
* Today's after-the-fact figures are provisional.
* No hypothetical P&L has been worked out for any alternative rule.

## 8. Addendum: the 10:45 Bollinger bounce 5m SELL in detail

Added at the owner's request on 3 December 2026. Data runs to 12:08 UTC. Evidence only; nothing changed.

The SELL's direction was right, but its stop was a fixed 12 pips that sat inside STP's sell zone. The trade was
stopped on a brief spike at the ask, then price fell back below its entry within the hour. Three later SELL setups
were all refused by approved rules.

### 8.1 Entry and stop

| | Price |
|---|---|
| Trigger (chart, sell price) | 12977.8, reached 10:45:10 (bid 12977.6 / offer 12978.5) |
| IG fill | **12977.5** |
| Stop | **12989.5**: IG's fill + 12 pips, sent to IG as a 12-pip distance |
| Take profit | 12877.5 (100 pips) |
| Stopped | 11:07:05 at 12989.5, **−12.0**; best was +2.1 |

A sell's stop at IG triggers on the offer. The 11:05 candle's offer high was 12990.9, which hit 12989.5. The chart
(sell) high was only 12989.4.

### 8.2 Why it triggered at that point

This is the strategy's fixed sequence, from the trade record:

1. **10:25, pierce:** the high of 12983.1 reached the upper Bollinger band (12982.7), the London high (12981.2) and
   S2 (12982.4).
2. **10:35, reversal candle:** O 12982.2, C 12981.7, so the body was 0.5 pips.
3. **10:40, confirmation:** a close of 12979.1, below the reversal candle's low of 12979.8. This set the trigger
   1.0 pip under the confirmation candle's low (12978.8), at 12977.8.
4. **10:45:** price went through 12977.8.

STP authorised it: the 10:25 rejection candle reached the live SELL zone of STP-GBPUSD-20261203-1000-95
(12981.2–12991.8). That authorisation skipped the analyser-state check (the analyser said consolidation) and the
hourly-context, RSI and counter-trend filters.

### 8.3 Stop versus STP's zone and invalidation

| Level | Price | Relative to the stop |
|---|---|---|
| Entry | 12977.8 | 3.4 pips **below** the zone bottom: the sell came after price had already left the zone |
| Zone bottom | 12981.2 (12982.4 from 11:00) | |
| **Stop** | **12989.5** | **inside the zone**, 2.3 pips under its top |
| Zone top (historical daily swing high) | 12991.8 | |
| STP invalidation | an hourly close at or above **12994.8** | 5.3 pips above the stop |

The stop is a flat 12 pips (`stop_loss_pips`) for this first-build strategy. It doesn't look at STP's zone or
invalidation at all. STP's own plan stayed valid the whole time:

* The highest offer after entry was 12991.4 (11:30), never above the zone top.
* No hourly close came near 12994.8. The 10:00 hour closed 12980.4 and the 11:00 hour 12978.8, back under S2.
* The SELL recommendation stayed ACTIVE, and STP issued an identical one (1205-96) at 12:05.

The trade was taken out by an intrabar wick into the upper half of STP's own zone. With bid and offer about 1.5 pips
apart, the stop sat roughly 1 pip above the chart high that hit it.

### 8.4 Premature entry or wrong stop? Both, but mostly the stop

* **Stop:** the trade's reason to exist was STP's zone, but its stop was well inside that zone, short of both the
  zone top and the invalidation level. A retest of the zone's upper half was enough to stop it while STP's plan stayed
  intact. Price then fell to 12974.6 by 12:00, below the entry. A stop beyond the zone top would not have been reached
  by any price so far today. That is a fact about prices since, not a rule tested.
* **Entry:** it was early. It came on a near-doji reversal and a pullback of only 21% of the rise, with price still
  above the 5m 21 and 100 EMAs. The rise had not finished: it went on to 12989.4 at 11:05. The later setups came after
  that high had failed, a better-evidenced point.
* In the base-rate study (section 6), a 12-pip stop above a rejection at a daily level is hit first 49% of the time.
  That is about the size of normal noise there.

### 8.5 Why no later SELL opened as price fell

| Time | Idea | Outcome |
|---|---|---|
| 11:56:29 | Bollinger bounce 5m SELL and level reversal SELL at 12979.7 | STP authorised them at 1000-95, test 1; **then refused by safety rule 11**: "same signal already traded by Bollinger bounce 5m" |
| 12:00:13 | the same two at 12977.5 | **STP refused**: STP was not current; its 12:00 hourly run didn't finish until 12:05:04 |
| 12:05:14 | the same two at 12974.6 | authorised at 1000-95, test 1 again; **refused by rule 11** again |

The reason it is still "test 1":

* The STP signal key is the opportunity plus a test number (OD-32, `stp/authorise.py which_test`). The test number
  only goes up after an hourly candle closes wholly clear of the zone, which re-arms it.
* The 10:00 and 11:00 hours both touched the zone, so every rejection since 10:00 counts as the same test. The 10:45
  trade used up that test.
* The new, identical opportunity 1205-96 didn't help. Authorisation binds to the oldest opportunity (1000-95), so the
  key didn't change.

The trend-following SELL strategies (slow grind, EMA pullback) were also unavailable. The analyser has said trend
**up** (slow grind) since 11:30 and has held it while price fell 15 pips to 12974.6.

The approved rules worked as designed and produced this sequence. The cost came from three of them together:

* the fixed 12-pip stop sitting inside the zone;
* one trade per STP test, where a test only advances after a fully clear hourly candle;
* STP being briefly out of date at 12:00 while its hourly run caught up.

## 9. Completed follow-up: STP-authorised trades, stops and signal consumption

Full report: `stp_stop_and_signal_consumption_20261203.md`. Scripts: `research/stp_stop_study_20261203/`. The scope is
every live STP-authorised trade under Stage B: 16 Bollinger bounce 5m trades, winners and losers. Hypothetical results
come from the bot's own exit code on stored candles. The simulation gives the same kind of exit as live on all 14
bot-closed trades, and averages about 0.4 pips a trade on the pessimistic side.

| Question | Finding |
|---|---|
| Broker stop inside the authorising STP zone | **3 of 16** (11 beyond the far edge, 2 short of the zone); every stop a flat 12 pips; 10 of 16 short of STP's invalidation price |
| Stopped out while the recommendation stood | **1 of 16** hit its broker stop (3 Dec 10:45). 5 bot trades lost by any exit while the recommendation stood (−27.4). The trade manager's level-rejection close ended **10 of the 14** bot exits |
| Reached STP's destinations | intermediate 7 of 16, primary 2 of 16; usually after the level-rejection close had already ended the trade |
| Later setups refused because the STP signal was used | 85 distinct; **42 refused only by rule 11** (6 STP signals) |
| Would they have made money | **No.** Each on its own: 39 trades, 8 wins, −111.8 pips. One at a time (existing limit): 18 trades, 4 wins, **−45.5 pips** |
| Wider stops (zone edge / invalidation + 2) | risk +23% / +38% a trade (+38% / +58% on the refused setups), net unchanged (−5.1 → −5.4); today's 10:45 SELL would still have closed at −12.3 |

**Owner's decision (3 December 2026).** The evidence does not support widening stops or relaxing the
one-trade-per-STP-signal restriction. **Both existing rules are retained.**

**Next.** The investigation moves to the trade manager's level-rejection exit for STP-authorised trades. Three
versions are compared on identical data and entries:

1. existing management;
2. the level-rejection exit switched off for STP-authorised trades only;
3. management by STP's destinations and structural invalidation, with the existing broker stop.

It runs after the opposite-position replays have finished.

## 10. Completed follow-up: the level-rejection exit for STP-authorised trades

Full report: `stp_level_rejection_exit_20261203.md`. All 16 STP-authorised trades were run through the bot's own exit
code, with identical data, entries, fills, 12-pip stops and other rules. Only the exit differs.

| | Existing | Level exit off | STP primary + invalidation | STP half intermediate + primary |
|---|---|---|---|---|
| Win rate | 43.8% | 50.0% | 56.2% | 56.2% |
| Net pips | −5.1 | −13.6 | +15.7 | +16.9 |
| Profit factor | 0.90 | 0.83 | 1.26 | 1.28 |
| Max drawdown | 12.2 | 45.1 | 22.7 | 22.7 |

* **The level-rejection exit protects on balance.** On the 12 trades it closed, it saved +30.8 pips on losers and
  cost −22.3 on winners. Switching it off alone is the worst version.
* **STP destinations as take-profit levels are the one positive lead** (+20.8 pips against existing), at almost twice
  the drawdown. The gain rests mainly on three trades; with 16 trades it is not proof of an edge.

### 10.1 Follow-up: destinations as take-profit levels with the level-rejection exit kept (six variants)

The combination noted in section 10 as untested, run the same way (`research/stp_stop_study_20261203/exit_compare6.py`;
same 16 trades, data, entries, fills, 12-pip stops and exit code; only the exit differs).

| | V1 existing | V2 level exit off | V3a STP primary + invalidation | V3b half intermediate + primary | V4a = V3a, level exit kept | V4b = V3b, level exit kept |
|---|---|---|---|---|---|---|
| W/L/flat | 7/8/1 | 8/8/0 | 9/7/0 | 9/7/0 | 8/7/1 | 8/7/1 |
| Win rate | 43.8% | 50.0% | 56.2% | 56.2% | 50.0% | 50.0% |
| Net pips | −5.1 | −13.6 | +15.7 | +16.9 | +8.4 | +6.1 |
| Profit factor | 0.90 | 0.83 | 1.26 | 1.28 | 1.21 | 1.15 |
| Max drawdown | 12.2 | 45.1 | 22.7 | 22.7 | 12.0 | 12.0 |

* **V4a keeps the existing drawdown (12.0 against 12.2) and improves net by +13.5 pips** against V1. The level exit
  still closes the trades it closed before; the STP take-profit only changes trades that reach STP's primary
  destination first.
* **Where the +13.5 comes from:** 27 Nov 12:01 buy −7.6 → +2.6 (+10.2), 3 Dec 08:14 sell +5.0 → +10.0 (+5.0),
  26 Nov 12:51 sell −6.2 → −5.0 (+1.2, invalidation close), offset by 27 Nov 15:11 (−1.3) and 2 Dec 12:10 (−1.6),
  where the nearer take-profit banked less than the level exit.
* **Most of the gain is one trade the owner closed by hand live** (27 Nov 12:01). Without it, V4a − V1 is +3.3 pips
  over 16 trades. The 25 Nov 17:06 and 26 Nov 14:22 trades, which reach their destinations in V3, are still closed
  early by the level exit in V4.
* **Half at the intermediate destination (V4b) does not help** (+6.1 against +8.4).
* **Conclusion:** the combination removes V3's drawdown cost, but the improvement rests on one or two trades and is
  within chance. It remains a lead for observation, not evidence for a build. Nothing was built or changed.
