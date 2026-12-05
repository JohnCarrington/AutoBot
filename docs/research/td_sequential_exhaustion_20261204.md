# Research 6 extension: TD Sequential exhaustion counts (GBPUSD, 4 December 2026)

Status: CLOSED (owner, 4 December 2026). No implementation.

Evidence only. Nothing implemented, deployed or changed in production. Production baseline 6e50e66.
Branch `research/trend-exhaustion-20261204`; scripts in `research/td_sequential_20261204/`.

## Decision (owner, 4 December 2026)

**Status: CLOSED.** The owner accepted the Research 6 recommendation:
- Existing functionality is retained unchanged.
- Nothing is implemented.
- The 4h TD Sequential countdown 13 results (fade, 3-pip stop beyond the extreme, 20-pip target: 27 trades, +160.7 pips, PF 2.83, 2024 to 3 Dec 2026) are kept for future reference only.
- No indicator and no monitoring mechanism is to be built for them.

## 0. Has TD Sequential been tested before?

**No.** The searches covered:

- AutoBot's code, docs and research on every local and remote branch;
- the research sandboxes under `~/research`;
- the memory files;
- every earlier Claude session transcript.

None mentions TD Sequential, DeMark, a setup or countdown count, or an "exhaustion count". The only matches were the word "trademark" in font and charting licence files.

The bot's observe-only technical forecaster (`planner/assess.py`) does have a condition named `EXHAUSTION`. It means "a new extreme that momentum does not confirm", which is momentum divergence (the STP exhaustion phase), not a count. Research 6 had already found it has no edge.

The external analyst's method is unconfirmed. This study tests standard TD Sequential only, and does not assume the external analyst uses it (see section 6).

## 1. Method

**Data.** The Research 6 dataset: GBPUSD 5-minute candles, 1 January 2024 to 3 December 2026, with IG buy and sell prices.
- Bars of 15 minutes, 1 hour and 4 hours are built from the chart (sell) price.
- 4-hour bars start at 00/04/08/12/16/20 UTC, the same as the bot's own 4-hour candles.
- A bar counts only once it has closed. The decision is the next 5-minute candle; there is none when the market is shut.

**TD Sequential: DeMark's published rules, with nothing tuned.**

| Element | Rule (buy side; the sell side mirrors it) |
|---|---|
| Setup | Nine consecutive closes, each below the close four bars earlier, started by a price flip. |
| Perfected setup | The low of bar 8 or 9 is at or below the lows of bars 6 and 7. |
| TDST | The setup's true high. |
| Countdown | Thirteen closes, not necessarily consecutive, each at or below the low two bars earlier. |
| Bar 13 qualifier | Bar 13's low must reach countdown bar 8's close; otherwise bar 13 is deferred. |
| Countdown cancellation | An opposite setup completes, or a close goes past TDST. |
| Countdown recycling | DeMark's rule: a new same-side setup whose size is 1 to 1.618 times the original restarts the countdown. |
| TD risk level | The setup's extreme, minus that bar's true range. |

- A **BUY** count marks the exhaustion of a **down** move (bearish exhaustion). A **SELL** count marks the exhaustion of an **up** move (bullish exhaustion). Both are tested.
- A synthetic self-test (`selftest.py`) checks the rules by hand.

**Outcome rule (Research 6, unchanged).** X is the move's extreme, known at the count. From the decision, the outcome is whichever comes first within 24 hours:
- CONTINUATION: price goes more than 3 pips beyond X;
- REVERSAL: price comes 30 pips back from X;
- NEITHER: neither happens within 24 hours.

**Matched comparisons.** Every comparison holds the pullback depth at the decision equal, using Research 6's bands. The counts are compared against two bases:
- **Base A:** every other bar of the same timeframe, using the setup's own direction test, with X the extreme of the last nine bars.
- **Base B:** Research 6's hourly points inside the analyser's "trend" state.

"Reversal edge" means the signal's reversal share minus the base's, among decided outcomes, weighted by the signal's pullback bands.

**Execution (Research 6, unchanged).**
- Entries 06:00–20:25 UK on the IG buy or sell price.
- Exits on the closing side.
- Everything is closed at 20:30.
- A candle that reaches both the stop and the target counts as the stop.

**Signal counts, 2024 to 3 December 2026.**

| Timeframe | Setup 9 | Countdown 13 |
|---|---|---|
| 15m | 1,762 | 545 |
| 1h | 420 | 146 |
| 4h | 118 | 37 |

## 2. Question 3: do the counts give meaningful advance warning of exhaustion?

### 2a. Accuracy at the same pullback depth (both directions)

| Count | Signals | Reversed (raw) | Edge vs base A | Edge vs base B |
|---|---|---|---|---|
| 15m setup 9 | 1,762 | 22% | −0.9 pts | −0.7 pts |
| 15m setup 9, perfected | 1,394 | 21% | −1.8 | −1.5 |
| 15m countdown 13 | 545 | 32% | +0.2 | +0.3 |
| 1h setup 9 | 420 | 38% | −0.4 | +0.6 |
| 1h setup 9, perfected | 329 | 35% | +0.2 | +1.2 |
| 1h countdown 13 | 146 | 51% | −0.2 | +0.7 |
| 4h setup 9 | 118 | 57% | −5.0 | −3.9 |
| 4h setup 9, perfected | 93 | 51% | −6.6 | −5.4 |
| 4h countdown 13 | 37 | 59% | +2.4 | +3.6 |

- **Raw reversal rates rise with the timeframe only because the pullback is already deeper by the time a longer bar closes.** At the same pullback depth, every count reverses no more often than an ordinary bar: within ±2 points, apart from the small 4h samples.
- **Bullish and bearish counts behave the same.** For example, 1h setup 9: BUY −0.5 and SELL −0.2 against base A.
- The 4h countdown 13 splits into BUY +7.7 (15 signals) and SELL −1.6 (21 signals). Both samples are too small to read.
- **Years.** The 1h setup 9 reversed 35% in 2024, 39% in 2025 and 43% in 2026. The bands are flat.
- **Individual pullback bands.** No band reaches |z| ≥ 2 apart from the 4h setup 9 at 5–10 pips (z = −2.3, the wrong way). One such result in about 36 band tests is what chance produces.

### 2b. Warning before the turn

There were 2,384 genuine turning points (Research 6's 30-pip zigzag, hindsight labels only). A turning point counts as "warned" if a count in the ending direction completed after the previous turning point and before this turn was confirmed.

| Count | Turns warned | Same number of random bars | Price ran on beyond the first warning (median) | Random bars |
|---|---|---|---|---|
| 15m setup 9 | 47% | 36–39% | 27.6 pips | 30.4 |
| 15m countdown 13 | 19% | 15–16% | 25.8 | 29.4 |
| 1h setup 9 | 16% | 13–14% | 28.1 | 28.7 |
| 1h countdown 13 | 6% | 5% | 26.0 | 28.1 |
| 4h setup 9 | 4% | 4% | 30.1 | 30.9 |
| 4h countdown 13 | 1% | 1% | 29.0 | 25.3 |

- The counts sit inside turning legs only slightly more often than random bars.
- When a count fires before the extreme, price still runs about 26–30 pips further: almost the bot's whole 30-pip trend scale, and no less than after a random bar.
- For comparison, the analyser's own end call comes a median 18.4 pips after the extreme (Research 6).

**Answer: no.** Neither the nine count nor the thirteen count gives statistically meaningful advance warning on any timeframe, in either direction.

## 3. Question 4: do the counts separate temporary pullbacks from genuine reversals?

This uses Research 6's 2,894 analyser trend-end calls in established trends, and its 5,460 hourly base points. Each group is split by whether a count in the trend's direction had completed. The comparison is matched on pullback band; the figures are reversal edge, with the count minus without it.

| Count | End calls, count during the episode | End calls, count in the last 4 bars | Base points, count in the last 4 bars |
|---|---|---|---|
| 15m setup 9 | −0.3 (1,046 calls) | −2.6 (393) | −1.9 (1,030) |
| 15m countdown 13 | +4.2 (277) | −1.4 (63) | −0.2 (277) |
| 1h setup 9 | +5.1 (198) | +5.1 (232) | +2.4 (559) |
| 1h countdown 13 | +2.1 (104) | +0.3 (102) | −2.4 (268) |
| 4h setup 9 | +6.0 (40) | +1.4 (146) | +0.2 (305) |
| 4h countdown 13 | +22.8 (21) | +13.1 (57) | +6.6 (128) |

The four-bar window is DeMark's expected 1–4 bar reaction.

- **Answer: no meaningful improvement.** The 15m and 1h counts change the split by −3 to +5 points, the same size as Research 6's own features (0–8 points), and not consistently in one direction.
- **The 4h countdown 13 is the only consistently positive line, but it is not independent evidence.** The 21, 57 and 128 points come from only 21, 32 and 34 distinct countdowns (of 37 in three years) (`td_checks.py` C2). In 2a, the same countdowns are only +2.4 points better than ordinary bars at the same depth.

## 4. Question 5: executable trading results

The comparison points from Research 6: its FADE lost 2,017.1 pips (1,924 trades); its CONFIRMED setup lost 1,624.3 with TP20 and 822.6 with the STATE exit (1,056 trades).

### 4a. FADE: the count alone (enter against the exhausted move)

Two stops were tested:
- **X3:** 3 pips beyond the move's extreme X;
- **TDRISK:** DeMark's TD risk level.

Two exits were tested:
- **TP20:** a 20-pip take profit;
- **EOD:** the stop or 20:30 only.

| Rule | Trades | W / L | Win rate | Net pips | PF | Max DD |
|---|---|---|---|---|---|---|
| 15m setup 9, X3, TP20 | 1,150 | 304 / 846 | 26.4% | −1,880.2 | 0.72 | 1,918.3 |
| 15m setup 9, TDRISK, TP20 | 1,150 | 445 / 705 | 38.7% | −1,872.7 | 0.79 | 1,967.2 |
| 15m countdown 13, X3, TP20 | 308 | 85 / 222 | 27.6% | −690.8 | 0.67 | 692.8 |
| 15m countdown 13, TDRISK, TP20 | 308 | 132 / 174 | 42.9% | −478.9 | 0.82 | 643.6 |
| 1h setup 9, X3, TP20 | 280 | 103 / 177 | 36.8% | −184.8 | 0.90 | 238.3 |
| 1h setup 9, X3, EOD | 280 | 78 / 202 | 27.9% | −430.2 | 0.81 | 594.4 |
| 1h setup 9 perfected, X3, TP20 | 223 | 78 / 145 | 35.0% | −237.3 | 0.85 | 304.5 |
| 1h countdown 13, X3, TP20 | 108 | 46 / 62 | 42.6% | −76.9 | 0.91 | 208.9 |
| 1h countdown 13, X3, EOD | 108 | 39 / 69 | 36.1% | +254.8 | 1.27 | 242.1 |
| 4h setup 9, X3, TP20 | 79 | 32 / 47 | 40.5% | −47.7 | 0.91 | 153.7 |
| 4h setup 9 perfected, TDRISK, EOD | 69 | 36 / 33 | 52.2% | +200.6 | 1.45 | 108.3 |
| **4h countdown 13, X3, TP20** | **27** | **15 / 12** | **55.6%** | **+160.7** | **2.83** | **27.1** |
| 4h countdown 13, X3, EOD | 27 | 12 / 15 | 44.4% | +14.1 | 1.09 | 92.3 |
| 4h countdown 13, TDRISK, TP20 | 27 | 16 / 11 | 59.3% | +88.5 | 1.49 | 58.6 |
| 4h countdown 13, TDRISK, EOD | 27 | 13 / 14 | 48.1% | −114.5 | 0.61 | 188.0 |

All 36 rows are in `td_trades_output.txt`.

**The 15m and 1h counts lose heavily.** The positive 1h countdown 13 EOD row is a single year: +310.4 in 2024, then −50.4 in 2025 and −5.2 in 2026. All of its gain is on the SELL side (+370.0, against −115.2 for the BUYs).

The positive 4h TDRISK rows carry a median risk of about 60 pips. Their "edge" is the size of the stop, and the same signals lose or only break even with an X3 stop.

**The one row that holds in every year and in both directions is the 4h countdown 13 fade with an X3 stop and TP20:**
- by year: 2024 +34.7, 2025 +58.4, 2026 +67.6;
- by direction: SELLs +111.4, BUYs +49.3.

Identical fades on ordinary 4h bars, matched on direction and pullback band, average −1.30 pips per trade. Only 1.0% of 10,000 matched control draws reached +160.7 (`td_checks.py` C1).

Against that:
- It is 27 trades in three years, about 9 a year.
- It is one row out of roughly 84 trading rows tested. After allowing for that many tests, p ≈ 0.01 is not significant; a Bonferroni threshold would be about 0.0006.
- The same signals with the EOD exit make only +14.1, which is 27.5% of control draws and loses in 2026. With the TDRISK stop and EOD exit they lose 114.5. The result depends on taking 20 pips quickly.
- Its predictive accuracy is no different from ordinary bars at the same depth (+2.4 points, section 2a).

### 4b. Count, then the existing reversal confirmation (COUNT+CONF)

After the count, the trade waits for the analyser's first emerging trend the other way on the same UK day, before price goes more than 3 pips beyond X. Stop X3. "+TIRING" adds rule 3's hourly MACD test.

| Rule | Trades | W / L | Win rate | Net pips | PF | Max DD |
|---|---|---|---|---|---|---|
| 15m setup 9, TP20 | 404 | 156 / 248 | 38.6% | −798.9 | 0.74 | 819.6 |
| 15m setup 9, STATE | 404 | 124 / 277 | 30.7% | −448.0 | 0.75 | 465.1 |
| 15m countdown 13, TP20 | 96 | 44 / 52 | 45.8% | −45.0 | 0.94 | 198.5 |
| 15m countdown 13, STATE | 96 | 34 / 62 | 35.4% | +8.9 | 1.02 | 135.4 |
| 1h setup 9, TP20 | 124 | 60 / 63 | 48.4% | +144.9 | 1.16 | 90.9 |
| 1h setup 9, STATE | 124 | 39 / 84 | 31.5% | −180.8 | 0.67 | 219.8 |
| 1h countdown 13, TP20 | 38 | 22 / 16 | 57.9% | +92.5 | 1.38 | 68.5 |
| 1h countdown 13, STATE | 38 | 11 / 27 | 28.9% | −51.5 | 0.67 | 95.9 |
| 4h setup 9, TP20 | 38 | 19 / 19 | 50.0% | −12.7 | 0.96 | 137.9 |
| 4h setup 9, STATE | 38 | 15 / 23 | 39.5% | +31.0 | 1.20 | 63.5 |
| 4h countdown 13, TP20 | 11 | 9 / 2 | 81.8% | +97.1 | 2.71 | 55.4 |
| 4h countdown 13, STATE | 11 | 7 / 4 | 63.6% | +33.3 | 5.83 | 3.2 |

None of these is robust:
- **1h setup 9 TP20 (+144.9):** loses 57.9 in 2026. All of its gain is on the SELL side: SELLs +314.0, BUYs −169.1. The same entries with the STATE exit lose 180.8.
- **1h countdown 13 TP20 (+92.5):** loses 13.3 in 2025, and loses 51.5 with the STATE exit.
- **4h countdown 13 (11 trades):** these are the 4a signals again.
- **Adding rule 3's tiring test** does not help consistently: 1h countdown 13 goes from +92.5 to −29.6; 4h setup 9 STATE goes from +31.0 to +58.3.

### 4c. Research 6's confirmed reversals, with and without a count (CONF+COUNT)

| Count during the old trend | Trades | W / L | Win rate | Net pips | PF | Max DD |
|---|---|---|---|---|---|---|
| 15m countdown 13, TP20, with | 103 | 57 / 46 | 55.3% | +193.6 | 1.25 | 121.5 |
| … without | 953 | 445 / 507 | 46.7% | −1,817.9 | 0.80 | 2,137.9 |
| 15m countdown 13, STATE, with | 103 | 43 / 59 | 41.7% | +40.5 | 1.10 | 135.9 |
| 1h setup 9, TP20, with | 77 | 38 / 39 | 49.4% | −110.2 | 0.84 | 240.8 |
| 1h countdown 13, TP20, with | 39 | 20 / 19 | 51.3% | −93.5 | 0.74 | 236.2 |
| 4h setup 9, TP20, with | 14 | 7 / 7 | 50.0% | −20.0 | 0.87 | 101.5 |
| 4h countdown 13, TP20, with | 9 | 8 / 1 | 88.9% | +105.6 | 4.51 | 30.1 |
| 4h countdown 13, STATE, with | 9 | 4 / 5 | 44.4% | −5.8 | 0.78 | 21.7 |

- **15m countdown 13 with TP20 (+193.6):** loses 76.8 in 2024.
- **The same trades with the STATE exit:** lose 134.7 in 2024, and their SELLs lose 117.4.
- **1h counts and 4h setup 9:** make the confirmed trades worse.
- **4h countdown 13:** these are the same few signals as 4a.

### 4d. The bot's own reversal trades

These are the bot's reversal-type trades from three sources:
- live, 9 Nov to 3 Dec (76 trades);
- the 6e50e66 replay (24 trades);
- setups the 6e50e66 gates refused (170).

Each trade is marked by whether a count in the faded direction completed in the four bars before entry:
- **The counts almost never coincide with these trades.** With a 4h countdown 13 there are 0 live, 0 replay and 0 refused trades.
- **1h setup 9:** 5 live trades (+41.1) against 71 without (−132.1), and 20 refused setups (+3.8) against 150 (−312.7).
- **15m setup 9:** 5 live trades (−23.9) and 7 refused setups (−67.5).

These samples are too small to read in either direction. A count requirement would have removed nearly all of the bot's reversal trades, winners and losers alike.

## 5. Answers

1. **Nine-count setup:** It fires often: 1,762 times on 15m, 420 on 1h and 118 on 4h. It is no better than an ordinary bar at the same pullback depth (−6.6 to +1.2 points). As a stand-alone fade it loses on every timeframe and every stop and exit tested, except the 4h variants whose ~60-pip TD risk stop does the work.
2. **Thirteen-count countdown:** It is rarer (545 / 146 / 37) and no better on 15m or 1h (+0.2 / −0.2 points). On 4h it is +2.4 to +3.6 points over ordinary bars on 37 signals, which is not distinguishable from them.
3. **Advance warning:** None that is statistically meaningful. After a count, price still runs a median 26–30 pips beyond it, as it does after random bars, in both directions.
4. **Pullback or reversal:** No meaningful improvement on Research 6's end calls. The 15m and 1h counts change the split by −3 to +5 points. The 4h countdown's +7 to +23 points rest on 21–34 distinct events.
5. **Combined with the existing reversal confirmation:** No robust improvement. Every positive combination fails in a year, in one direction or with the other exit. The single all-years row, the 4h countdown 13 fade with TP20, has 27 trades (+160.7 pips) and is one of about 84 rows tested, so it is not significant once the number of tests is allowed for.

**Predictive accuracy and trading profitability are separate questions here.** No count predicts reversals better than ordinary bars at the same pullback depth. The only profitable rows depend on the stop and target structure, not on the count's accuracy.

## 6. The external analyst's BUY (4 Dec, 06:13 UK)

- **No standard TD count completed at or near 06:13 on 15m, 1h or 4h.** At 06:13 the running buy setup counts were 2 on 15m, 1 on 1h and 2 on 4h.
- **The nearest completed counts** were:
  - a 1h countdown 13 BUY, closed 3 Dec 14:00 UTC (extreme 12951.5);
  - a perfected 1h setup 9 BUY, closed 3 Dec 22:00 UTC (extreme 12960.3).
- **Price after 06:13:** from 12952.7, price had fallen to 12925.0 by 09:00 UTC and had risen no higher than 12955.1.
- **The external analyst's "exhaustion count" therefore cannot be standard TD Sequential on these timeframes.** It may be a different count, timeframe or method.
- **Further study would need the external analyst's own definition.** Without it, this study cannot test their call; it can only say that standard TD Sequential gives no evidence-based edge on GBPUSD.

## 7. Recommendation

- **Build nothing.** Do not add TD Sequential counts to entries, exits, gates or reversal confirmation. Keep the existing gates.
- **Owner decision (4 Dec):** the 4h countdown 13 results are kept for reference only; no indicator or monitoring is to be built.

## Files

All scripts are in `research/td_sequential_20261204/`. The outputs are reproducible; `td_events.json` is not committed.

- `td_core.py`: bars, TD Sequential rules, outcome rule.
- `selftest.py`: hand-checkable synthetic test of the rules.
- `td_study.py` → `td_study_output.txt`: sections 2 and 3.
- `td_trades.py` → `td_trades_output.txt`: section 4. `td_trades_sim.py` is its importable simulator.
- `td_checks.py` → `td_checks_output.txt`: control trades, bootstrap, clustering, warning against random bars.
- `td_today.py`: section 6. It reads the production 3–4 Dec 5-minute files read only.

All runs used `systemd-run --user -p CPUQuota=50% -p MemoryMax=1500M`, `nice 19`, and the `watch.sh` watchdog. The watchdog reported no kills. They are offline candle studies; no StateTracker replay was needed (the analyser states are Research 6's).
