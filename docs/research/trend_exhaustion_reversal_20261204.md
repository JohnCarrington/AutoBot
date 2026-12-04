# Research 6: trend exhaustion and reversal (4 December 2026)

Status: CLOSED (owner, 4 December 2026). No implementation.

Owner's brief, 4 December 2026. Evidence only. No strategy, setting or production change was made or proposed for
implementation. Production baseline: `6e50e66`, with its own switches read from production's `.env` (read only).

## Decision (owner, 4 December 2026)

**Status: CLOSED.** The owner accepted the Research 6 recommendation:
- Existing functionality is retained unchanged.
- Nothing is implemented.
- The 4h TD Sequential countdown 13 results (fade, 3-pip stop beyond the extreme, 20-pip target: 27 trades, +160.7 pips, PF 2.83, 2024 to 3 Dec 2026) are kept for future reference only.
- No indicator and no monitoring mechanism is to be built for them.

## Summary

* **The analyser's trend-end calls know no more than the pullback already made.** Over 2024 to 3 December 2026,
  2,894 established trends ended.
  - 47% were followed by a genuine reversal (30 pips back from the extreme, the bot's own trend scale).
  - 50% were followed by the old trend making a new extreme.
  - At the same pullback depth, random hourly moments inside a trend do the same. For example, at a 10–15 pip
    pullback, calls reversed 46% and random moments 45%.

  The call is a statement about the pullback, not a forecast.
* **The analyser is late at genuine turns, but rarely misses them.**
  - At 1,886 of 2,385 genuine turning points (79%) it was still reading the old direction at the extreme.
  - Its end call then came a median **18.4 pips and 50 minutes after the extreme**.
  - The call came before price had moved 30 pips back at 80% of those turning points.
* **No observable behaviour separates a pullback from an exhaustion or a reversal** once the pullback depth is held
  fixed. Differences are 0–8 points, inconsistent across depths:
  - a close past the 5m 100 EMA;
  - 5m RSI 3 stretched back;
  - **rule 3's hourly MACD "tiring" test** (slightly *worse* than no signal);
  - time since the extreme, trend size, time of day.

  An hourly close past the last hourly swing (a structure break) almost never happens while the analyser still reads a
  trend. It confirms after the analyser has already ended it.
* **Trend-direction trades after exhaustion are rare on 6e50e66.**
  - Replay 23 Nov–2 Dec: 2 trades, +2.8.
  - The 6e50e66 gates refused 26 more such setups: 1 winner, **−281.5 avoided**.
  - Live (older code, 9 Nov–3 Dec) it was 10 trades, −84.4.
* **Premature reversal trades were the live problem, and 6e50e66's gates now catch most of them.**
  - Live: 39 trades, **−242.2**. Reversal trades opened after the turn: 37 trades, +151.2.
  - 6e50e66 replay: 6 premature, +11.1.
  - The gates refused 79 premature setups (**−547.4 avoided**). Rule 3 was among their gates on 28 (−294.1).
  - Cost: 91 refused setups in the new move, worth +238.5, refused mostly by STP Stage B (no authorisation).
* **Genuine reversals are already captured.** In the 6e50e66 replay window, existing trades took the new direction
  during **8 of the 9 genuine turns** (41 trades, +320.3). Live: 23 of 26.
* **No exhaustion or reversal setup makes money** over 2.9 years, from 3 entry types × 2 exits, plus filters. All
  are negative in total, in most years and in both directions:
  - fading the trend-end call: −2,017.1 on 1,924 trades;
  - the analyser's confirmed reversal: −1,624.3 / −822.6 on 1,056;
  - the hourly structure-break entry: −1,274.6 / −237.2 on 599.

  The only positive cells have 13–20 trades and change sign by year and direction.
* **Exhaustion is not an opportunity in the opposite direction.** Confirmation does not make it one either.
* **Recommendation: build nothing.** Keep the current gates, in particular rule 3, Option A, C2 and STP Stage B,
  which already refuse the premature reversals and the late trend trades. The live demo remains the judge.

## What was already done (reviewed, not repeated)

| Earlier work | Finding | Status |
|---|---|---|
| `report_rules_20261110.md`: "exhaustion at a level" (wick, level, RSI) as an exit | Cost 192–267 pips (close) or 34–103 (stop to swing) | Not adopted |
| `management_and_targets_20261111.md` change 8: hourly exhaustion | All signs held in 14 of 298 hours; no effect | Not adopted |
| `owner_rules_20261111.md` rule 3: wicks + band + flat 100/200 EMA as an exit (27 versions) | 16 worse, 3 better, 8 unchanged | No version picked |
| `exhaustion_entries_20261111.md`: the same signs as an entry block (27 versions) | +5.0 to +40.1 mostly on one trade; loose versions block early trend winners | Nothing built |
| `pace_and_target_20261111.md`: slow pace at a level | Best +50.3, resting on one trade | No decision |
| STP market-phase model (`research/stp-market-phase`, 18–19 Nov): EXHAUSTION phase | 39.7% bounce vs 37.6% random walk; more signs do not help | Descriptive only |
| Hourly band / pierce reversal studies (15 Nov) | No out-of-sample edge (2024–25 −74.2; archive −188.8); candle shapes do not separate turns | Hourly bounce kept |
| Hourly read trend end (14 Nov) | −388.6 | Inert since first-build-plus |
| Stall and "trend still going" (16 Nov) | Every variant worse | TREND_STILL_GOING inert |
| TREND_ENDS_IN_CONSOLIDATION (24 Nov) | Only a replay spot-check | **Live, never evaluated over a period: done here** |
| P1/P2/P3 regime corrections (3 Dec) | Analyser trend calls at chance 12 candles either side | P1+P3 live |
| Missed opportunities, Research 2 (4 Dec) | Counter-trend tiring refused 48 setups −380.8 (shared with other gates) | Keep every gate |

Never tested before:
* a period evaluation of how a trend ends;
* the lag of the end call;
* whether rule 3's MACD test itself predicts turns.

All three are covered here.

## Data and method

* **Candles:** GBPUSD 5-minute candles with buy and sell prices, 1 January 2024 to 3 December 2026. They come from
  the STP validation store (2024–25 from vendor ticks; March 2026 mostly missing) and, from 18 November, a read-only
  copy of the production store. Hourly candles are built from the 5-minute ones.
* **The analyser:** production's code at `6e50e66` and its switches from production's `.env`, including
  TREND_ENDS_IN_CONSOLIDATION and P1.
  - It runs **week by week from each weekly open**, exactly as production replays a week. That gives 28,398 state
    changes.
  - Check: from 3 Dec 11:15 UTC, when P1 went live, it reproduces **all 19 of production's live state changes**.
    Before that, 109 of 130 match; production then ran without P1.
* **Episodes:** a run of analyser states in one direction (emerging trend / trend / a possible reversal watching
  it), ending at the change that ends it, the **end call**.
  - An episode is "established" when it reached the `trend` state. Nearly all are slow grinds; there are only 3
    strong pushes.
  - No episode crosses a weekly open, because the analyser restarts there.
* **Outcome of an end call or decision**, measured from the end of the call's candle:
  - CONTINUED: price goes more than 3 pips beyond the old extreme X (the bot's zone allowance) first;
  - REVERSED: price moves **30 pips** back from X first (`possible_reversal.min_trend_move_pips`, the move the
    analyser itself needs before it considers a reversal);
  - NEITHER: neither within 24 hours.

  These are labels for scoring only, not trading rules.
* **Base rate:** the same classification from every finished hourly candle inside a `trend` state (5,460 points,
  market hours only).
* **Turning points** (Q1 lag, Q3–Q5): a 30-pip zigzag on the chart price, drawn with hindsight. Used **only to label
  what happened**, never as a rule input.
* **Features**, all known at the decision, with existing definitions only:
  - rule 3's hourly MACD 35/45/30 tiring test (as built, with COUNTER_TREND_HOURLY_CONFIRMED);
  - 5m RSI 3 with the bot's 30/70 lines;
  - the 5m 100 EMA;
  - rule 1's hourly swing (2 candles each side, known 2 hours later);
  - time since the extreme, trend move, UK time.
* **Trades:**
  - the 6e50e66 replay of 23 Nov–2 Dec (50 trades) and its audit of every idea, with refused ideas simulated in
    Research 2 (325 unique setups inside trading hours);
  - the live bot's trades, 9 Nov–3 Dec (older code; owner closes left out).
* **Setups (Q6):** IG buy and sell prices from the candles, entries 06:00–20:25 UK, everything closed at 20:30. A
  candle reaching both stop and target counts as the stop.
* **Safeguards:** read only.
  - Network and outside writes are refused by the replay guard.
  - nice 19, with a 50% CPU and 1.5 GB memory cap.
  - The watchdog checks production's memory and the 5-minute candle feed. It never had to act.
  - About 63 minutes of analyser replay in total.

## Q1. How accurately existing functionality identifies exhaustion and reversals

**End calls of established trends (2,894):**

| What ended the trend (analyser's reason) | Calls | Continued | Reversed | Neither |
|---|---|---|---|---|
| The consolidation reading ("ran out of steam") | 1,412 | 68% | 29% | 4% |
| 2 closes back past the 100 EMA | 1,072 | 32% | 67% | 1% |
| Faded: nothing new for 24 candles | 262 | 24% | 69% | 6% |
| The ranging reading ("went flat") | 148 | 54% | 44% | 2% |
| **All** | **2,894** | **50%** | **47%** | **3%** |

* By year: 2024 44% reversed, 2025 52%, 2026 45%.
* Emerging trends that never became a trend (10,605 end calls): 71% continued, 27% reversed.

**Against the base rate at the same pullback depth.** A random hourly moment inside a trend reverses 33% of the time.
The comparison only means anything once matched on how far price had already come back:

| Pullback from the extreme at the decision | End calls reversed | Random hourly moments reversed |
|---|---|---|
| 0–5 pips | 18% (602) | 16% (2,416) |
| 5–10 | 31% (786) | 30% (1,432) |
| 10–15 | 46% (506) | 45% (731) |
| 15–20 | 55% (312) | 59% (417) |
| 20–30 | 81% (392) | 81% (331) |

The calls match the random moments within 1–4 points. The 100 EMA and fade exits look better than the consolidation
reading only because they happen later, after a deeper pullback.

**Lag and misses (2,385 genuine turning points):**
* At the extreme, the analyser was reading the ending direction at 1,886 (1,188 of them in `trend`). It was already
  the new direction at 271, and consolidation or ranging at 228.
* When it was reading the ending direction, the first end call came a median **18.4 pips** (IQR 10.9–27.5) and
  **50 minutes** after the extreme.
* That call came within 30 pips of the extreme at 80% of the turning points with an end call, and within 10 pips at
  353 of them.
* 242 had no end call before the next turning point.

**Rule 3's tiring test** as a detector: at the same pullback depth, "tiring" reversed 27/44/57/82% against "not
tiring" 31/47/55/81% on end calls. It was 27/41/52/78% against 31/45/60/81% on the hourly base. It does not identify
exhaustion. Its value as a gate (Q4) comes from *when* it refuses, not from forecasting the turn.

## Q2. What distinguishes temporary pullbacks from exhaustion and confirmed reversals

Uncontrolled, many features seem to matter:
* a close past the 100 EMA: 68% reversed against 36%;
* RSI 3 stretched back: 65% against 37%;
* a trend move of 25+ pips: 64% against 33%;
* 70+ minutes since the extreme: 60% against 36%.

All of them go with a deeper pullback. **Within the same pullback band they almost vanish** (reversal rate, feature
present / absent):

| Feature at the end call | 5–10 pips | 10–15 | 15–20 | 20–30 |
|---|---|---|---|---|
| Closed past the 5m 100 EMA | 37% / 29% | 49% / 45% | 56% / 54% | 81% / 83% |
| 5m RSI 3 stretched back | 33% / 30% | 48% / 45% | 58% / 51% | 82% / 81% |
| Rule 3 hourly MACD tiring | 27% / 31% | 44% / 47% | 57% / 55% | 82% / 81% |
| 70+ minutes since the extreme | 31% / 30% | 43% / 48% | 56% / 55% | 83% / 79% |
| Trend move 25+ pips | 31% / 30% | 45% / 46% | 60% / 53% | 85% / 78% |
| Call 08:35–15:45 UK | 30% / 31% | 48% / 45% | 55% / 56% | 82% / 81% |
| Ended by the 100 EMA or fade | 37% / 29% | 50% / 43% | 57% / 52% | 82% / 78% |

* **Hourly structure break** (a close past the last hourly swing the other way): 43 of 2,885 end calls and 15 of
  5,437 hourly base points. It happens about 17% of all hours, but almost never while the analyser still reads a
  trend. It confirms a reversal only after the analyser has already called the end.
* **Distinguishing exhaustion from reversal.** "Exhaustion" (the trend stops making progress: the consolidation
  reading, the fade) is followed by a genuine reversal in only 29% and 69% of cases. That reflects the depth already
  given back, not a sign of the turn. A confirmed reversal (the analyser's next emerging trend the other way) is
  tested as a trade in Q6.

**Answer:** in this data, the only thing that separates a pullback from a reversal is how far price has already come
back. That is the outcome itself, not a forecast. No existing indicator or price behaviour adds to it.

## Q3. Does AutoBot keep trading the original trend after it has exhausted?

A trend-direction trade (slow grind, EMA pullback, breakout, Asian range breakout) is counted **after exhaustion**
when the leg in its direction had already made its final extreme before the entry.

| Book | After exhaustion | With the running leg |
|---|---|---|
| **6e50e66 replay** 23 Nov–2 Dec | **2 trades, +2.8** (breakout −6.0, ARB +8.8) | 24 trades, 18 won, +246.4 |
| 6e50e66 refused setups (simulated) | 26 setups, 1 winner, **−281.5 avoided** | 60 setups, +149.5 |
| Live bot 9 Nov–3 Dec (older code) | 10 trades, 1 won, −84.4 (slow grind −50.1, breakout −24.0) | 67 trades, −59.5 |

* The late trend setups refused by 6e50e66 were mostly refused by the analyser-state gate (20, −225.9) and C2 STP
  alignment (11, −106.7). A setup can have several gates.
* The winners refused "with the running leg" (+149.5) were mostly refused by the one-trade-per-strategy and direction
  limit (13, +147.5). That is a different subject, already decided.

**Answer:** on 6e50e66, rarely. The analyser's state gate and C2 already do the job; it was a live problem on older
code.

## Q4. Does AutoBot open reversal trades prematurely?

A reversal-type trade (rule 3's list: Bollinger bounce hourly and 5m, level reversal, session sweep, NY open
reversal) is **premature** when the leg it fades went on to a further extreme after the entry.

| Book | Premature | In the new leg |
|---|---|---|
| **6e50e66 replay** | **6 trades, 4 won, +11.1** | 18 trades, 12 won, +93.9 |
| 6e50e66 refused setups (simulated) | 79 setups, 16 winners, **−547.4 avoided** | 91 setups, 46 winners, **+238.5 prevented** |
| Live bot (older code) | **39 trades, 11 won, −242.2** (bounce −98.5, bounce 5m −56.6, level reversal −64.8) | 37 trades, 21 won, +151.2 |

* **Gates on the premature setups refused by 6e50e66** (a setup can have several):
  - STP Stage B: 45, −385.2;
  - Option A: 29, −278.5;
  - **counter-trend tiring (rule 3): 28, −294.1**;
  - C2: 14, −125.9;
  - RSI stretch: 11, −95.3.
* **Gates on the winners prevented** (new leg):
  - STP Stage B: 56, +230.1;
  - RSI stretch: 22, +159.0;
  - C2: 26, +5.1;
  - rule 3: only 10 (−32.7, losers).
* **As the only gate:**
  - rule 3 refused 4 setups (−9.2);
  - RSI stretch refused 1 (−12.0).

  The winners prevented were nearly all held back by STP Stage B as well.

**Answer:** premature reversals were the largest live loss (−242.2). On 6e50e66 they are mostly refused (−547.4
avoided against +238.5 prevented, a net +308.9 for the gates). The remaining 6 are break-even. Rule 3 refuses
premature trades much more than timely ones (28 against 10), even though its MACD test does not forecast turns
(Q1/Q2). It works as a timing gate, not a forecast.

## Q5. Do existing strategies capture genuine reversal opportunities?

| Window | Genuine turns (30-pip zigzag) | Median new leg | A trade in the new direction during the leg | Those trades |
|---|---|---|---|---|
| 6e50e66 replay, 23 Nov–2 Dec | 9 | 83.1 pips | **8** (all 8 by a reversal-type strategy) | 41 trades, **+320.3** |
| Live bot, 9 Nov–3 Dec | 26 | 70.6 pips | 23 (17 by a reversal-type strategy) | 97 trades, +114.1 |

**Answer:** yes. In the 6e50e66 window the existing strategies took 8 of 9 genuine turns and made money doing it.
Longer-history coverage cannot be measured for 6e50e66: its STP-gated decisions need STP's journal, which starts on 17
November.

## Q6. Could a distinct exhaustion and reversal setup add profitable trades?

**Setups**, built only from existing pieces, after every established trend's end, both directions, 2024–3 Dec 2026:
* **FADE:** enter against the old trend at once on the end call (exhaustion alone).
* **CONFIRMED:** the analyser's first emerging trend the other way the same day (its own level rejection or
  breakout), provided the old extreme has not been exceeded. Filters: +TIRING (rule 3), +STRUCT (hourly structure
  break), +BOTH.
* **STRUCT-ENTRY:** the first hourly close past the last hourly swing against the old trend, the same day.

**Stops and exits:**
* stop 3 pips beyond the old extreme (structural invalidation);
* exits TP20 (the level reversal's production take profit) or STATE (hold while the analyser stays in the new
  direction); everything closed at 20:30.

| Setup | Exit | Trades | W/L | Win rate | Net pips | PF | Max DD | Median risk |
|---|---|---|---|---|---|---|---|---|
| FADE | TP20 | 1,924 | 817/1,104 | 42.5% | −2,017.1 | 0.87 | 2,282.9 | 16.8 |
| FADE | STATE | 1,924 | 676/1,239 | 35.1% | −1,982.3 | 0.78 | 2,033.0 | 16.8 |
| CONFIRMED | TP20 | 1,056 | 502/553 | 47.5% | −1,624.3 | 0.83 | 1,960.5 | 22.9 |
| CONFIRMED | STATE | 1,056 | 351/699 | 33.2% | −822.6 | 0.85 | 1,015.2 | 22.9 |
| CONFIRMED +TIRING | TP20 | 222 | 111/111 | 50.0% | −215.2 | 0.90 | 339.2 | 25.1 |
| CONFIRMED +TIRING | STATE | 222 | 75/147 | 33.8% | −201.5 | 0.84 | 278.5 | 25.1 |
| CONFIRMED +STRUCT | TP20 | 20 | 12/8 | 60.0% | +13.0 | 1.07 | 96.6 | 31.9 |
| CONFIRMED +STRUCT | STATE | 20 | 5/15 | 25.0% | −43.5 | 0.66 | 46.0 | 31.9 |
| CONFIRMED +BOTH | TP20 | 13 | 8/5 | 61.5% | +23.5 | 1.20 | 95.6 | 32.1 |
| CONFIRMED +BOTH | STATE | 13 | 1/12 | 7.7% | −88.0 | 0.21 | 90.2 | 32.1 |
| STRUCT-ENTRY | TP20 | 599 | 313/285 | 52.3% | −1,274.6 | 0.81 | 1,524.0 | 40.3 |
| STRUCT-ENTRY | STATE | 599 | 239/358 | 39.9% | −237.2 | 0.94 | 621.3 | 40.3 |

**By year (net pips):**
* FADE TP20: 2024 −660.5, 2025 −547.7, 2026 −808.9.
* CONFIRMED STATE: −440.8, −63.7, −318.1.
* STRUCT-ENTRY STATE: +12.2, −239.8, −9.6.
* Both directions lose in every main setup. For example, CONFIRMED TP20 loses −858.7 on SELLs after up trends and
  −765.6 on BUYs after down trends.

**The two positive cells:**
* +STRUCT TP20: 20 trades, +13.0. 2025 is −48.0 and BUYs are −47.0.
* +BOTH TP20: 13 trades, +23.5. 2025 is −55.6, and the same trades lose −88.0 with the state exit.

Neither is evidence of an edge.

**In the 6e50e66 replay window** the setups would have been small and mixed (FADE 15 trades +5.9; CONFIRMED 8, +26.9;
STRUCT-ENTRY 5, +46.1), and partly alongside existing same-direction trades. Ten days do not outweigh 2.9 years of
losses.

**Accounting:**
* No setup adds profitable trades.
* Adding any of them would add losses: the best large one, STRUCT-ENTRY STATE, is −237.2.
* Nothing in this study removes an existing winner.
* The existing gates already account for **−281.5** (late trend setups) and **−547.4** (premature reversals)
  avoided, against **+238.5** of reversal winners prevented in the replay window.

**Statistical progression versus achievable profit.** After an end call, a deeper pullback makes a reversal more
likely. But the bot cannot know the depth ahead, and price beyond a reversal entry rarely pays more than the
structural stop costs. The win rate rises to about 50–60% with confirmation, but the median risk rises to 23–40 pips
against a 20-pip target.

## Conclusions

1. **Existing functionality does not forecast exhaustion or reversal.** The analyser's trend-end calls match a random
   moment at the same pullback depth. They are late (median 18.4 pips, 50 minutes after the extreme) but rarely miss
   a genuine turn.
2. **No observable behaviour separates pullbacks from reversals beyond the depth already given back.** This includes
   rule 3's MACD test, RSI, the 100 EMA, time, trend size and an hourly structure break, which arrives too late.
3. **6e50e66 rarely keeps trading an exhausted trend:** 2 trades, +2.8, with −281.5 of late setups refused.
4. **Premature reversals were the main live loss** (−242.2 on older code). On 6e50e66 the gates refuse most of them:
   −547.4 avoided against +238.5 of winners prevented. Rule 3 is useful as a timing gate.
5. **Genuine reversals are captured** by the existing strategies: 8 of 9 turns, +320.3, in the 6e50e66 window.
6. **No exhaustion or reversal setup is profitable**, confirmed or not. Exhaustion does not mean an opposite-direction
   opportunity.
7. **Recommendation: build nothing; keep the current gates.** The live demo remains the judge.

## Limits

* **Data:** 2.9 years of 5-minute data. 2024–25 come from vendor ticks, not IG; March 2026 is missing.
* **The analyser replay** uses today's switches throughout. It matches production exactly only from 3 December
  11:15 UTC.
* **Labels:** the 30-pip outcome and the zigzag are scoring labels on the bot's own scale. Other scales were not
  tried, to avoid choosing one after the event.
* **Trade-level questions (Q3–Q5)** rest on 23 Nov–2 Dec for 6e50e66 and 9 Nov–3 Dec live. Strategy behaviour on
  6e50e66 cannot be replayed further back without STP's journal.
* **Fills:** simulated in 5-minute candles; a candle reaching both stop and target counts as the stop.

## Files

`research/trend_exhaustion_20261204/`:
* `states_hist.py`: the 6e50e66 analyser over history, outputs `states.jsonl` and `states_snap.jsonl`;
* `common.py`: shared helpers;
* `episodes.py` and `episodes_feats.py`: end calls, outcomes and the base rate, output `episodes.json`;
* `analyse_a.py`: Q1 and Q2, output `analyse_a_output.txt`;
* `trades_q345.py`: Q3–Q5, output `q345_output.txt`;
* `setups.py`: Q6, output `setups_output.txt`.

`episodes.json` (9 MB) and `setups.json` (1.6 MB) are not committed; `episodes.py` and `setups.py` rebuild them in
minutes from `states.jsonl`.

## Extension: TD Sequential exhaustion counts (owner's request, 4 December 2026)

The owner asked whether TD Sequential exhaustion counts help. No earlier AutoBot research had tested them. The study is in
`docs/research/td_sequential_exhaustion_20261204.md`.

- **Prediction:** the nine count and the thirteen count, on 15m, 1h and 4h and in both directions, reverse no more often than ordinary bars at the same pullback depth.
- **Advance warning:** none; price still runs a median 26–30 pips beyond a count, as it does after a random bar.
- **Pullbacks vs reversals:** a count adds no meaningful separation to the analyser's trend-end calls.
- **Trading:** no executable rule is robust. The only all-years row is the 4h countdown 13 fade with a 20-pip target: 27 trades, +160.7 pips. It is one of about 84 rows tested, so it is not significant once the number of tests is allowed for.
- **Recommendation:** unchanged. Build nothing.
