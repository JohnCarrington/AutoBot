# OR-4: what the analyser and the ten strategies depend on, and how the bot should decide it has recovered after a price gap

Read-only investigation of production `/opt/autobot` at **695cfed** (1 Dec 2026). Nothing was run in /opt/autobot, nothing was written there, and no IG session was opened. One standalone script in the scratchpad read the stored candle CSVs to measure how far the indicators were off on 30 Nov (section 5).

Convention: `file:line` refers to 695cfed. "5m", "1h" and "1d" mean the store's candle sizes (`config/settings.toml [prices] candle_timeframes`). Every indicator uses the sell (bid) price (`[chart] price = "sell"`). For GBPUSD 1 point = 1 pip (`pip_size 0.0001 × price_scale 10000`), so stored prices such as 13090.3 are 1.30903.

---

## 0. Key findings in brief

1. **No indicator in the analyser or the strategies knows a gap exists, with one exception.** `prices/indicators.py` (`ema` :84, `bollinger`, `macd`, `rsi`) and `analyser/indicators.py:last_candles` join whatever stored candles they find, one after another. A 13-hour hole is treated like a weekend: the indicators carry straight across it. The one exception is the hourly-pierce Bollinger bounce's own hourly chart (`prices/hourly_chart.py:72 closes_before`). It returns no band unless the 19 hours before are all there with no market-hours hour missing.
2. **The analyser and the strategies count candles, not time.** On 29 Nov at 21:55 the analyser moved to "emerging trend down". Its 24-candle evidence fade (`analyser/states.py:307,351`) only counts candles it has actually stepped. Only a few candles arrived during the 13-hour silence, so that Sunday-night state was still in force when prices came back at 11:55 Monday. At 12:00 the state machine's "trend proof" passed. It used a new low 26 pips below Friday's close and an EMA stack worked out across the hole. That gave "trend down, strong push" at 12:00 and "slow grind" at 12:25. Strategy setups also carry over the gap: the slow grind setup has no time limit (`strategies/slow_grind/strategy.py` doc rule 4), and the breakout and bounce confirmation windows are counted in candles.
3. **Measured contamination on 30 Nov** (the store as it was live, minus the store after the 18:42–19:08 recovery, in pips; section 5). The 5m EMA21 was off by **+23.3** at 12:00 and +2.4 at 14:00. The 5m EMA100 was off by **+22.9** at 12:00, +14.2 at 14:00, +3.4 at 20:00 and +0.5 at 04:00 Tuesday. The 1h EMA50 was still **+4.2** off at 08:00 Tuesday. The analytical wash-out counts below (2% residual) predict these figures.
4. **Monday's daily pivots were built from a 3-of-36-part Sunday candle.** The live Sunday daily candle was H 13090.4, L 13087.4, C 13087.8 (`archive_rebuilt/1d/2026-11-29.csv`, parts 3/36). So S3 = 13087.4 − 2·(13090.4 − 13088.53) = **13083.7**. That matches the 12:53 "EMA pullback R3/S3 … S3 13083.7" refusal exactly. The levels code only writes a warning when the previous day is incomplete (`levels/current.py:96-99`). After the fill (28/36 parts), S3 is about 13073.3.
5. **The session strategies cannot tell a partial session from a full one.** On 30 Nov the London range (07:00–12:00) held only the 11:55 candle when it was fixed at 12:00. The New York open reversal's "move from 07:00" took its open from the first candle at or after 07:00, which was the 11:55 candle (`new_york_open_reversal/strategy.py _measure`).
6. **The replay over the recovered store disagrees with the live record.** `data/analyser/GBPUSD/replay_differences_2026-11-30.jsonl` shows the live 12:00 and 12:25 trend changes as "in the live record, not replayed". On the recovered store the analyser instead reads consolidation at 12:40, emerging down at 13:00, trend down (strong push) at 13:30 and slow grind at 14:05. Live and replay still differed at 18:50–19:00, about 7 hours after the gap. **The state machine depends on its whole path, so indicator wash-out alone does not prove the state has recovered.**
7. **Hazard: never insert candles under a running tracker.** `StateTracker.advance` (`analyser/market_state.py:138`) and `StrategyRunner.step` (`strategies/replay.py:209`) work through the week by index (`week[self.done:]`). If a gap fill inserts candles inside the week while the process is running, the indices shift. The machine then steps some candles twice and misses others. The 30 Nov recovery was followed by a restart at 18:45 (`gaps.csv` "since the last candle, at start-up" 18:45:40), which avoided this. Criterion (a) below must therefore require a fresh start-up replay.

---

## 1. The ten strategies: how they are registered, and what each depends on

### 1.1 Registration and switching on

- The names, switches and allowed states are in `strategies/common.py:43-89`. `SWITCH` maps each of the ten to a `STRATEGY_*` switch in `.env`. `ALLOWED_IN` holds the analyser states each needs. `WITHOUT_HINDRANCE = (Bollinger bounce, Asian range breakout, session sweep, New York open reversal)` are not checked against the analyser state. `NO_DIRECTION_RULE` lists every strategy except the EMA pullback.
- They are built once a week in `StrategyRunner._new_week` (`strategies/replay.py:121-137`) and run on every finished 5m candle (`step` :209) and, live, on the forming candle (`peek` :161). Both feed `check()` (`common.py:451`), which applies the switch, the state rule and the direction rule.
- The ten are: slow grind, EMA pullback, breakout, Bollinger bounce (hourly pierce), Bollinger bounce 5m, range trade, level reversal, Asian range breakout, session sweep and New York open reversal. **All ten switches are `on` in `.env`.** Other relevant switches that are on: `PULLBACK_ENTRY`, `EMA_PULLBACK_TREND_ONLY`, `EMA_PULLBACK_RECHECK_AT_OPEN`, `EMA_PULLBACK_SLOPE_DIRECTION`, `EMA_PULLBACK_ENTRY_PULLBACK_CANDLE`, `EMA_PULLBACK_NO_HOURLY_GAP_MIN`, `EMA_PULLBACK_NO_R3_S3`, `EMA_PULLBACK_TRADING_HOURS`, `HOURLY_CONTEXT`, `TREND_DAY_RSI_OFF`, `TREND_ENDS_IN_CONSOLIDATION`, `ANALYSER_TREND_HOLDS_TO_100EMA` and `EMERGING_LADDER`. `STP_AUTHORISES_ENTRIES=off`, so STP zones are not added to the levels (`replay.py:103-111`). `RSI_STRETCH` and the `COUNTER_TREND_*` switches are not in `.env` and default to on (`strategies/entry_filters.py` doc). `ENTRY_NEAR_EMA8=off`.
- **Every idea goes through one place:** `trading/engine.py:321 Trading._place`. It is reached from the candle-close step (:301) and from live entries on the forming candle (:672). It runs STP authorisation (off), then the entry filters (:349), then the order sender's safety rules (:363). **The admission gate belongs here.**

### 1.2 Shared inputs (feeding several strategies)

| Input | Where | Timeframe and look-back |
|---|---|---|
| Analyser state, direction, trend type, `since` | `StrategyRunner.state_after` (replay.py:142) ← `StateTracker` | 5m; see section 2 |
| Direction rule: daily pivot and 5m EMA100 at the last finished candle | `common.py:allowed` → `analyser/direction.py`; `replay.py:224` | 5m EMA100; previous day's 1d candle |
| The strategies' rejection watcher (design_only): 5m Bollinger 20/2 band (the analyser's band, `f.upper/f.lower`) and levels | `rejection/watch.py`; `replay.py:229-232` | 5m BB20; levels as below; reversal within 3 candles, confirmation within 3 |
| Levels (`levels/current.py:72 build`) | | Pivots, R1–R3, S1–S3, PDH/PDL from the **previous trading day's 1d** candle (:86-100; Monday's is IG's short Sunday candle). Round numbers around the latest 5m close (:104). London and New York session highs and lows, today's and the previous day's, from 5m candles up to 10 days back (:112-123). Hourly turning levels: 3 candles each side, a 20-pip move within 6 candles, a 2-week look-back (:127-133; `levels/rules.py:124`) |
| Entry filters (`strategies/entry_filters.py`) | at `_place` | **Rule 1, hourly context:** 1h EMA50, its slope over 6 hours, the last two 1h swing highs or lows (2 candles each side) over up to 2000 hourly candles, and the daily pivot (:141, :174). Exempt: breakout and Asian range breakout (:96). **Rule 2b, RSI stretch:** 5m RSI3 (:191). Exempt: slow grind, breakout, Asian range breakout and session sweep (:100). **Rule 3, counter-trend tiring:** applies only when the analyser says trend or emerging trend, to the bounce, bounce 5m, level reversal, session sweep and New York open reversal (:102). It uses the 1h MACD 35/45/30 at the last two hourly bars (:199), the 1h MACD since the state began (:215) and the 5m MACD 35/45/30 (:237). **EMA pullback R3/S3:** the day's R3/S3 from the previous day's 1d candle |
| Safety rule 9, the day's directions | `analyser/day_direction.py`, `analyser/trend_day.py` | Daily RSI14 (up to 1000 daily candles), the previous month's pivots, the Friday 1d move. These only refuse reversals |

### 1.3 Each strategy

**1. Slow grind** (`strategies/slow_grind/strategy.py`). 5m only. The 21 EMA (`[slow_grind] ema_periods`; replay.py:222) and a pause of at least 2 candles below or above it. The reference candle and the pause have **no time limit**, so a setup can carry over a gap. Analyser state: **trend**, in its direction (`ALLOWED_IN`). No direction rule. Entry filters: rule 1 (1h) applies; RSI exempt; rule 3 does not apply. Hours: any time except 20:30–24:00 UK, the first 15 minutes after the week opens and 21:55–22:15 UK (`common.py:may_open`).

**2. EMA pullback** (`strategies/ema_pullback/strategy.py`). 5m 8 EMA (touch) and 21 EMA (cancel); 5m `entry_lookback_candles` 5 (with ENTRY_PULLBACK_CANDLE on, the touch candle instead); a 20-minute **clock** expiry (good). Hourly step 0 (`HourlyTrendReader` :66-79): 1h EMAs 8/13/20 over up to 600 hourly candles, the previous bar and a slope over 3 bars (`hourly_slope_candles`). It is re-run at the entry (RECHECK_AT_OPEN). Analyser: **trend only** (`EMA_PULLBACK_TREND_ONLY`). The direction rule applies: 5m EMA100 and the daily pivot. Entry filters: rule 1, rule 2b (RSI3) and R3/S3 (previous day's 1d).

**3. Breakout** (`strategies/breakout/strategy.py`). Fires only on the analyser's change from consolidation or ranging into an emerging trend by a breakout (:120-125), so its source is the analyser's 5m Bollinger band. Rule 4: the day's 00:00 UK 5m candle must have been **seen**, otherwise no trade that day (:78, :99). This is built-in protection when the gap covers midnight. With PULLBACK_ENTRY: 5m EMA8/EMA21, wait 6 candles (`strategies/pullback.py`). Analyser: emerging trend or trend, in its direction. Entry filters: rule 1 exempt, RSI exempt.

**4. Bollinger bounce, hourly pierce** (`strategies/bollinger_bounce/strategy.py`). Its own hourly chart from 5m candles (`prices/hourly_chart.py`): the 1h BB20/2 with the forming hour's price as its close. **It already has a gap guard** (`closes_before` :72): no band unless 19 contiguous finished hours. Rejection candle, then confirmation within 3 5m candles. Spread-spike rule. Analyser: none (without hindrance). Entry filters: rule 1, rule 2b, and rule 3 (1h and 5m MACD) when the state is trend or emerging.

**5. Bollinger bounce 5m** (`bollinger_bounce_5m/strategy.py`). The rejection watcher's "bounce" version: a pierce of the 5m BB20 or of a level, reversal within 3, confirmation within 3. Analyser: **trend (against it) or possible reversal**. Levels: everything in `build()`. Entry filters: rule 1, 2b and 3.

**6. Range trade** (`range_trade/strategy.py`). The watcher's "range" version: a 5m BB20 pierce, a rejection on the next candle, a trigger on the one after. Analyser: **ranging**, which depends on EMA100 drift, so 208 candles (section 2). Entry filters: rule 1 and 2b.

**7. Level reversal** (`level_reversal/strategy.py`). Triggers from the watcher at **S2, R2** (previous day's 1d) or 100-pip round numbers. Allowances 12/12/5 pips. The furthest point is taken from up to 300 kept candles (`KEEP_CANDLES`), within the setup only. Analyser: any state except consolidation. Entry filters: rule 1, 2b and 3.

**8. Asian range breakout** (`asian_range_breakout/strategy.py`). The day's 5m candles from 00:00 to 07:00 UK (84 slots); a close beyond the range from 07:00 to 10:00. With PULLBACK_ENTRY: 5m EMA8/21, wait 6. No analyser, no direction rule. Entry filters: rule 1 exempt, RSI exempt. **It does not check that the range is complete.** With no candles at all the range is `None` and nothing fires (that happened on 30 Nov). A partly missing Asian session would give a range that is too small.

**9. Session sweep** (`session_sweep/strategy.py`). The Asian range (00:00–07:00, 84 slots, used from 07:00) and the London range (07:00–12:00, 60 slots, used from 12:00). A sweep of at least 3 pips, then confirmation within 3 candles. **It does not check completeness.** On 30 Nov the London range was the 11:55 candle alone. No analyser except through rule 3. Entry filters: rule 1, rule 3; RSI exempt.

**10. New York open reversal** (`new_york_open_reversal/strategy.py`). The move from the **first candle at or after 07:00** (its open) to the last candle before 13:30 (its close), at least 30 pips. Then a rejection in the 13:30–15:00 window and confirmation within 3 candles. **It does not check completeness.** A missing 07:00 candle silently moves the start (to 11:55 on 30 Nov). It needs no big news at 13:30. Entry filters: rule 1, 2b and 3.

### 1.4 Wash-out convention and per-indicator minimums

**Convention.** An EMA is "gap-free" once the weight left on values from before the gap is at most **2%**. That is the code's own `[indicators] warm_up_seed_weight_percent = 2`, used by `needs_ema` (`prices/indicators.py:143`) for start-up warm-up. A jump across a gap affects an EMA exactly as a bad starting value does, so the same rule applies.

- For an EMA of period p: N = ⌈ln 0.02 / ln(1 − 2/(p+1))⌉ ≈ 1.96·(p+1).
- For Wilder's RSI of period p: N = ⌈ln 0.02 / ln(1 − 1/p)⌉.
- Windows of fixed length (Bollinger, swings, ranges) are exact: the window must contain no missing slot.
- MACD 35/45/30 is a chain: the slow EMA45 must clear (89 candles), then the signal EMA30 of the MACD line (59 more). Conservatively 148. A tighter figure is possible but not needed here.
- For comparison: 1% residual gives about 2.3·(p+1), and the "3×period" rule of thumb gives about 0.25% residual.
- An optional jump-scaled variant: N = ⌈ln(tolerance / |jump|) / ln(1−α)⌉, where the jump is the close-to-open move across the gap and the tolerance is the smallest pip threshold that indicator feeds. Small gaps then clear sooner. It is not recommended as the default before the gap-injection study in section 4.4.

| Indicator | N (2%) | N (1%) | 3×p |
|---|---|---|---|
| EMA7 | 14 | 17 | 21 |
| EMA8 | 16 | 19 | 24 |
| EMA13 | 26 | 30 | 39 |
| EMA20 | 40 | 47 | 60 |
| EMA21 | 42 | 49 | 63 |
| EMA50 | 98 | 116 | 150 |
| EMA100 | 196 | 231 | 300 |
| RSI3 (Wilder) | 10 | — | — |
| RSI14 (Wilder) | 53 | — | — |
| MACD 35/45/30 | 148 | — | — |
| BB20 | 20 (exact) | | |

**Why these numbers are evidence and not guesses:** they match the 30 Nov measurements in section 5. The 5m EMA100 residual after about 196 post-gap candles (Tuesday around 04:15) was measured at 0.5 pip, against a predicted 2% × ~23 = 0.46 pip.

### 1.5 THE TABLE: continuous complete candles needed for each strategy's inputs to be free of the gap

"Analyser" means the analyser's features are clean (section 2: **208 5m**) **and** its state has recovered (section 4.3). 1h figures count complete hourly candles; for a gap inside an hour, the hourly candle is complete only when all its 5m slots are stored or confirmed by IG to have no candle.

| Strategy | Timeframes | Longest look-back (the strategy's own code) | Levels used | Analyser state | Minimum continuous candles to be gap-free: own logic → **including the analyser and entry filters that apply** |
|---|---|---|---|---|---|
| Slow grind | 5m (filter: 1h) | 5m EMA21 → 42; the setup has no time limit | none (filter rule 1: daily pivot) | trend | 5m 42 → **5m 208 (analyser); 1h 104 (rule 1: EMA50 98 + slope 6); previous day's 1d complete** |
| EMA pullback | 5m, 1h | 1h EMA20 + slope 3 → **1h 43**; 5m EMA21 → 42; 5m EMA100 (direction rule) → 196 | daily pivot (direction rule), R3/S3 | trend | 5m 196 / 1h 43 → **5m 208; 1h 104 (rule 1); previous day's 1d complete; RSI3 10** |
| Breakout | 5m | the analyser's breakout event (BB20); EMA21 → 42 (pullback entry); the day's 00:00 UK candle seen | none | emerging or trend (the change event) | 5m 42 → **5m 208 (analyser)**; filters exempt |
| Bollinger bounce (hourly) | 1h (own chart), 5m | 1h BB20: **19 contiguous hours, already guarded**; confirmation 3 | none | none | 1h 20 (built in) → **1h 104 (rule 1); 1h 149 + 5m 148 (rule 3, only in trend or emerging); 5m 10 (RSI3); 5m 208 only through rule 3's state** |
| Bollinger bounce 5m | 5m | 5m BB20 → 20; setup 3+3 candles | all levels: pivots, R/S, PDH/PDL, sessions, round numbers, turning levels | trend (against) or possible reversal | 5m 20 → **5m 208; 1h 104; rule 3 1h 149 / 5m 148; previous day's 1d complete** |
| Range trade | 5m | 5m BB20 → 20; 3 candles | levels (watcher) | ranging (EMA100 drift) | 5m 20 → **5m 208; 1h 104; previous day's 1d complete** |
| Level reversal | 5m | 5m BB20 → 20; furthest point inside the setup | **S2, R2** (previous day's 1d), 100-pip round numbers | any except consolidation | 5m 20 → **5m 208 (only to exclude consolidation); 1h 104; rule 3; previous day's 1d complete** |
| Asian range breakout | 5m | **the whole 00:00–07:00 UK session (84 slots)**; EMA21 → 42 (pullback entry) | its own Asian high and low | none | **today's Asian session complete + 5m 42**; filters exempt |
| Session sweep | 5m | **Asian 00:00–07:00 (84) and London 07:00–12:00 (60) sessions complete**; 3 candles | its own session levels | none | **sessions complete; 1h 104 (rule 1); rule 3 1h 149 / 5m 148 (in trend or emerging)** |
| New York open reversal | 5m | **the 07:00 candle and every candle to 13:25 (the move's endpoints)**; 13:30–15:00 window | none | none | **07:00–13:30 session complete (78 slots); 1h 104; 5m 10; rule 3** |

In clock time, from the end of a gap during market hours: 5m 42 ≈ 3.5 h, 5m 208 ≈ 17.3 h, 1h 43 ≈ 1.8 trading days, 1h 104 ≈ 4.3 trading days, 1h 149 ≈ 6.2 trading days. **The hourly dependencies (EMA pullback step 0, entry-filter rules 1 and 3) make relying on fresh data alone impractical for any strategy except the breakout and the Asian range breakout. Rebuilding from IG history (criterion a) is the practical way back; enough fresh data (criterion b) is the fallback.**

---

## 2. The analyser (`analyser/`)

### 2.1 States and how they are decided

There are five states (`analyser/states.py:66-70`): **ranging, emerging trend, trend** (slow grind or strong push), **possible reversal, consolidation**. The machine starts at each weekly open in consolidation (`states.py:132-140`) and steps once per finished 5m candle. Its features come from `analyser/features.py:88 compute` over `warm + week`. `warm` is the `indicator_warm_up_candles` (2000) 5m candles before the week's open (`market_state.py:106-109`). The weekend is skipped by design, as on IG's chart.

| Feature (5m) | Definition | Clean after (5m candles) |
|---|---|---|
| BB20/2: upper, middle, lower, width | features.py:94 | 20 |
| Band slopes over `flat_slope_candles` 6 | `slope()` | 26 |
| `narrowing_for` (an unbounded run; consolidation needs ≥ 6) | | 26 for the threshold |
| `no_close_outside` over 6 | | 25 |
| `both_bands_recently` over `ranging_both_bands_candles` 24 | :127 | 43 |
| EMA7/13/21 stack, `stacked_for` ≥ 3 | :95 | 42 (44) |
| `weave` over `weave_candles` 12 | :162 | 54 |
| EMA100 (trend proof, the 100-EMA exit, ANALYSER_TREND_HOLDS_TO_100EMA cancel) | :95; states.py:223, :365, :465 | 196 |
| `ema100_move` over `ema100_flat_candles` 12 (ranging) | :161-170 | **208** |
| `widening` over `band_widening_candles` 12 (strong push) | :153 | 32 |
| `spike` (average of 20 ranges) | :143 | 21 |
| push: colour share and closes on the band over 6 | | 25 |
| `fan` EMA7–21 | | 42 |
| MACD 35/45/30 histogram, RSI3 | :96-97 | evidence text only (148, 10) |

How each state is decided:

- **Consolidation** (`states.py:177`): narrow or narrowing bands, a flat middle band, no close outside the bands, small bodies, balanced colours.
- **Ranging** (:190): band width 6–18 pips, both bands flat, both bands reached within 24 candles, EMAs weaving, EMA100 moved less than 3 pips over 12 candles.
- **Emerging trend:** a confirmed rejection at a strong level (the watcher plus levels), or a breakout (a close beyond the band from consolidation; 2 closes from ranging).
- **Trend** (proof :215): a failed bounce, a new extreme on the outer band, the stack held for 3 or more candles, the close beyond EMA7/13/21 and EMA100, and the band sloping.
- **Trend type:** push (:94) or slow grind.
- **Possible reversal:** at least 30 pips moved and a confirmed rejection against the trend.
- Condition-based changes must hold for `persistence_candles` 2.

**The analyser's features are clean after 208 5m candles.** The state itself is **path-dependent and counted in candles**:

- the evidence fade (24 candles), persistence (2), the origin of an emerging trend (a level or a breakout), and the trend's `extreme` and `start_price` all carry over a gap;
- levels come from `levels.current.build` on every candle (`market_state.py:174`). Strong levels include the pivots, R/S, round numbers and PDH/PDL, so a degenerate previous-day candle changes which rejections can start an emerging trend.

### 2.2 The start-up replay

- `StateTracker.replay(as_of)` (`market_state.py:113`) resets and calls `advance`. That rebuilds the whole week from the store: `compute(warm + week)`, then `_step` for each candle.
- A fresh `MemoStore` is taken on every call (:125), so a restart after a fill sees the filled store.
- The engine runs its own tracker (`trading/engine.py:122`), replays at start-up (`start` :175-177), and steps the runner through the week without sending anything for the past.
- The price service's `StatesUpdater` (`market_state.py:268`) is the recording tracker (`record=True`).

### 2.3 The journal and the "live record differs from replay" file

- `state_changes.jsonl`: only changes newer than the last line are appended (`_write` :186). Each line carries a provenance:
  - `LIVE_DECISION`;
  - `HISTORICAL_REPLAY`: the time was covered live before and is re-derived now;
  - `RECONSTRUCTED`: after the previous run's `live_through_utc`, while the service was down (:156-162).
- `replay_differences_<date>.jsonl` (`_differences` :216-243): changes the restart's replay makes at or before the journal's last line that the record lacks (`"replayed, not in the live record"`), and recorded changes the replay no longer makes (`"in the live record, not replayed"`). Each is written once. A warning is logged.
- `current.json` → `live_through_utc` (:213): the end of the last candle taken **live** in this run. A new start-up uses it to tell historical replay from reconstruction.

**On 30 Nov the stream was up but silent. The service was not down, so `live_through_utc` advanced normally and nothing was labelled RECONSTRUCTED.** The gap is invisible in provenance; it appears only in `gaps.csv`.

---

## 3. How missing data is represented, and who notices

- **The store** (`prices/store.py`): one CSV per day per size. Candles from 1h up carry `parts` and `expected_parts` (`COLUMNS` :42). A 5m candle is IG's own (1/1). A bigger candle built from incomplete 5m data has parts < expected. IG's own historical bigger candle is 0/0 (`prices/long_history.py:28,219`).
- **`gaps.csv`** (`store.py:276-322`). Columns: `timeframe, from_utc, to_utc, missing_candles, found_utc, how_found, note`. Rows are never removed; `note_gap` (:299) appends notes. Gaps are found by `check_new_candle` → `missing_between` (`prices/checks.py:87,145`) **when the next candle arrives** ("store check after a new candle"), or at start-up (`prices/feed.py:133-137`). So a gap still open has no row until prices return. Only market-hours slots count (`MarketHours.open_slots`).
- **Filling** (`prices/history_fill.py`) is **only manual, with the owner's go-ahead** (`gap-go`). It fills recorded 5m gaps only and never overwrites (`apply_fill` :145). Bigger candles are rebuilt from the fuller set and the old ones archived (`rebuild_incomplete`; `archive_rebuilt/`). On 30 Nov: fills at 18:42:44, plus an owner-approved replacement with IG's historical 1h/1d candles at 19:08:03, then a restart at 18:45.
- **Slots IG has no candle for.** After the fill, **22 market-hours 5m slots between 29 Nov 21:00 and 30 Nov 15:00 are still missing**: 21:00–21:10, 21:30–21:50, 05:45–05:55, 07:00–07:10, 08:15–08:25, 10:30–10:40 and 11:45–11:50. The 1h candles there show 9/12 parts and similar. **Nothing in the store records that IG was asked and returned nothing.** A slot IG has no candle for looks the same as a slot never filled. The planner's `missing_fives` (`planner/gaps.py:32`) and `filled()` (:49) would treat them as unfilled for ever, so PD-5 would keep the affected STP opportunities ineligible.
- **How indicators handle a gap: they ignore it.** Missing candles are neither interpolated nor skipped explicitly. Every indicator and every strategy window runs over the stored candles in order, so a hole simply joins two candles that may be hours and many pips apart.
- **Gap awareness that exists today:**
  - `HourlyChart.closes_before` (the hourly bounce only);
  - the breakout's "day's 00:00 candle not seen";
  - `StrategyRunner.waiting_for_finished_candle` (`replay.py:197`), which pauses the live check for one missing candle only;
  - the levels' warning for an incomplete previous day;
  - STP's PD-5 (`planner/gaps.py`, `stp/authorise.py`), which refuses STP authorisations across missing candles but does not apply to the strategies while `STP_AUTHORISES_ENTRIES=off`.
- **Nothing checks whether an indicator's window spans a gap.**

---

## 4. Proposed evidence-driven recovery criteria (an entry-admission gate only)

### 4.1 Scope and where the gate goes

- **One gate at `Trading._place` (`trading/engine.py:321`)**, before STP and the entry filters. It records `"data recovery refused"` with the dependency report in `decisions.jsonl` and on the dashboard. Strategy code, the analyser, the entry filters, the safety rules and the trade manager do not change.
- **Open trades are untouched.** The gate is never consulted by the trade manager: its stops, trails, closes, ladder, profit lock and the reconcile with IG. Trades already open, recovered or taken over keep their management. The trails' last-3-candle rule reads the same candles as today.
- The gate's answer is a pure function of the store, the gap record and the reconstruction record, all as they were at `idea.time`. **Replays reproduce it exactly.**

### 4.2 What counts as a gap and what resolves a slot

- A gap is an expected market-hours 5m slot (`MarketHours.open_slots`, as `planner/gaps.py:missing_fives` uses) with no stored candle. Weekends and closures are not gaps, by design.
- A slot is **resolved** if (i) it is stored, or (ii) it is recorded as **IG has no candle**.
- Proposal for (ii): `history_fill` writes, through `store.note_gap` (`store.py:299`), the exact slots a covering IG history request returned no row for, with the request's time. This uses existing machinery and needs no new store format. A resolved slot is what IG's own chart shows, so it counts as continuous: the indicators then match the owner's IG chart, which is the reference the design uses everywhere.
- A long run of IG-has-none slots could itself mean bad data at IG. Proposal: a run longer than K slots (K = 3, i.e. 15 minutes, chosen because 18 of the 24 gaps recorded so far were 1–4 candles) still counts as a break for criterion (b), unless the owner accepts it.
- A slot that is **not resolved** always breaks continuity.

### 4.3 Criterion (a): reconstructed

A gap G counts as reconstructed when all of these hold:

1. **Filled:** every slot of G is resolved (stored from IG history through `gap-go`, or IG-has-none recorded).
2. **Rebuilt:** every 1h, 4h and 1d candle containing a slot of G has `parts == expected_parts − (IG-has-none slots in it)`, or is IG's own (0/0). This is the `rebuild_incomplete` / owner-approved replacement result.
3. **Replayed after the fill:** the process now running started after the fill finished. Its `StateTracker.run_started` and the engine's `start` are later than the last fill or rebuild time for G (from the `archive_rebuilt` `archived_utc` and the fill log). So the analyser state and the strategies' setups in use are the replay over the filled store, not the live state that crossed the gap.
   - This is the "was rebuilt" form. It is required because of the index hazard in finding 7: an in-place fill under a running tracker is never accepted.
   - "Agrees with" is not required, and is not wanted. The replay differences for G's window are evidence of what the gap changed (30 Nov: 12:00 and 12:25 not reproduced). They must be written, which `_differences` already does. They are not a failure condition.

While G is not reconstructed, criterion (b) decides. Once G is reconstructed it no longer counts for **any** dependency, hourly and daily included. **This is how the hourly look-backs of 43, 104 and 149 become satisfiable the same day.**

### 4.4 Criterion (b): enough continuous fresh data

For each idea, the gate works out which dependencies apply, from the strategy, the switches, and which filters apply to it. Section 1.5 is the source. For each dependency D (5m clean window, 1h clean window, previous day's 1d, session completeness, analyser):

> D passes if no unreconstructed gap lies within D's window before `idea.time`. Equivalently, the newest unreconstructed gap ended at least N_D continuous resolved candles of D's timeframe ago.

Proposed values of N_D: section 1.4 at 2%, with the strictest applicable filter included (section 1.5):

- **5m analyser:** 208.
- **5m own logic:** 42 for EMA21 users (slow grind, EMA pullback entry and cancel, breakout and Asian range breakout pullback entries); 20 for band and watcher users; 10 when rule 2b applies; 148 when rule 3's 5m MACD applies. Rule 3 only bites in trend or emerging trend, and then the analyser's 208 already dominates.
- **1h:** 43 for EMA pullback step 0; 104 for rule 1; 149 for rule 3's hourly MACD; 20 for the hourly bounce (already enforced by `HourlyChart`).
- **Previous day's 1d:** complete in the sense of (a)2, since pivots, R/S, PDH/PDL, S2/R2 and R3/S3 all come from one candle. A daily candle can never be cleaned by fresh data on the day it is used. The only ways through are reconstruction or the next day.
- **Session completeness:** the Asian (00:00–07:00 UK), London (07:00–12:00) and 07:00–13:30 move windows must have every slot resolved for the Asian range breakout, the session sweep and the New York open reversal respectively. Otherwise that strategy is refused for the rest of the UK day.
- **Analyser recovered:** 208 clean 5m candles, **and** the state in force was decided on clean data. That is, the `since` of the current state (passed on the idea as `state_since`) is at or after the time the 208-candle window cleared. This closes the path-dependence hole: a state decided before recovery that is still in force (Sunday 21:55's emerging trend lasting until Monday 12:00 is the example) does not admit an idea.
- An optional early pass to evaluate, not adopt yet: a shadow `StateTracker` started at the gap's end, in consolidation, with only post-gap candles (no analyser change; read-only). The gate would pass early once live and shadow agree on state, direction and type for M consecutive candles. This is direct evidence that history before the gap no longer matters.

**How N is validated by evidence (gap injection).** Take clean stored weeks: Oct–Nov live candles and the vendor history of 2024 to Feb 2026, NY-time ticks, per memory. Delete blocks of 1, 3, 13 and 24 hours at various times of day. Replay the analyser and strategies with and without each block. Measure for each strategy the number of post-gap candles until its states, setups and ideas agree with the truth. **Adopt N_D at least the 99th percentile observed, and no lower than the analytical value.** The analytical values are a floor justified by the indicators' mathematics and confirmed on 30 Nov. The injection study confirms the path-dependent part, which only an empirical test can measure. It is an offline research job: it reads the store and changes no strategy logic.

### 4.5 Per-strategy or global gate

**Recommendation: per idea, by dependency, with each strategy's dependency set fixed in code and listed on the dashboard.**

- A global gate is simpler, but it would block the Asian range breakout and the breakout (which need only 5m data and the day's open) for days because of rule 1's 104-hour EMA50, which those two are exempt from.
- Equally, a global "2 hours" would have admitted the 30 Nov 12:15 and 12:59 slow grind trades. They came 4 and 13 candles after the gap.
- Per-dependency gating reuses one helper (a "clean since" per timeframe, from `missing_fives` plus the IG-has-none notes) and a small table of strategy → {5m N, 1h N, 1d, session, analyser}.
- The dashboard shows each strategy as "admitted / refused until …", with the dependency that binds.

Notes:

- (i) When the analyser is not recovered, the strategies needing an analyser state are refused regardless of their own windows. Only the hourly bounce, the Asian range breakout, the session sweep and the New York open reversal can then pass, and only when rule 3 is not triggered (state not trend or emerging) and their own windows pass.
- (ii) Setups formed before the gap: the per-strategy windows above are at least as long as any setup window (3–6 candles, or 20 minutes), except the slow grind's reference, which has no time limit. With N = 208 a pre-gap reference cannot survive in practice. As a belt-and-braces check, the gate can also refuse an idea whose setup started before the gap's end: `context["rejection_candle"]`, `breakout_candle`, the touch or reference times in `steps`.

### 4.6 Acceptance tests

Fixtures are built from production copies. No IG is involved.

- **AT-1, replay of 30 Nov as recorded (11:55–14:00).**
  - Fixture: today's store **minus** the 5m slots inside the three gap rows (29 Nov 21:00–21:55, 22:05–23:05, 23:10 – 30 Nov 11:55), **plus** the archived 1h/4h/1d versions from `archive_rebuilt` (`archived_utc` 18:42:44 and 19:08:03, i.e. Sunday 1d at 3/36 and the 1h at 1/12), with `gaps.csv` as it stood at 12:05.
  - Fidelity checks: (1) gate off: the engine replay in paper mode (`trading/replay_check.py`) must reproduce the live journal's 12:00 "trend down strong push" and 12:25 "slow grind", and the decisions of 12:15 (slow grind sell 13058.7), 12:53 (EMA pullback refused at S3 13083.7) and 12:59 (slow grind sell 13056.3). (2) Gate on: **every** idea from 11:55 to 14:00 is refused with "data recovery". The slow grind at 12:15 shows "5m: 4 of 208; 1h: 0 of 104; previous day's 1d 3/36; analyser state since 29 Nov 21:55, before recovery". The trade manager's actions on any open trade are identical, gate on or off.
- **AT-2, the recovered store (current files) with the reconstruction recorded at 18:42–19:08 and the restart at 18:45.**
  - Over 11:55–18:45 the gate still refuses (the reconstruction happened later), so this is a time-faithful replay.
  - From the post-restart replay the gate passes (criterion a). The replayed analyser equals `replay_differences_2026-11-30.jsonl` (consolidation 12:40, emerging 13:00, trend 13:30, slow grind 14:05).
  - A counterfactual run with the reconstruction time set to 12:05 shows the ideas the recovered store would have admitted. That run is a check on the code, not a verdict on results (memory: "live demo is the judge").
- **AT-3, the gate is invisible when nothing is missing.** On a week with no gap (or only resolved gaps), gate on and off give byte-identical decisions. Also run the 27 Nov 12:00–12:15 3-candle gap, to exercise the small-gap policy.
- **AT-4, IG-has-none.** With the 22 slots of 30 Nov recorded as IG-has-none, (a) passes for that gap. With the note removed, (a) fails and the gate refuses. A run of more than K IG-has-none slots breaks (b).
- **AT-5, sessions.** On 30 Nov as recorded, the session sweep is refused all day because the London range was incomplete, the Asian range breakout because the Asian session was incomplete, and the New York open reversal because the move window was incomplete. On the recovered store with IG-has-none recorded, they pass.
- **AT-6, the hazard.** A test showing that a fill inserted under a running `StateTracker` misaligns `week[self.done:]`, and that the gate keeps refusing until a restart replay (criterion a3) has happened.
- **AT-7, gap injection.** The section 4.4 study, with its percentile table committed as evidence for each N_D.
- **AT-8, the existing guard.** The hourly bounce's `closes_before` returns None for 30 Nov until 19 contiguous hours; check this against the hourly bounce's notes.

---

## 5. What was measured: 30 Nov, the store as live minus the recovered store

Script: `/tmp/claude-1000/-opt-autobot/9a7ec581-2ca7-4763-aaf1-720b1a9822ad/scratchpad/ema_gap.py`. It reads the CSVs only. The as-live store is today's 5m store minus the slots inside the three gap rows. The hourly candles were rebuilt from 5m closes. Friday's last close was 13090.3 (27 Nov 21:55); the first candle after the gap opened at 13064.2 (30 Nov 11:55): a **26.1-pip** jump. Values in pips.

| | 30 Nov 12:00 | 12:15 | 12:55 | 14:00 | 16:00 | 20:00 | 1 Dec 00:00 | 04:00 | 08:00 |
|---|---|---|---|---|---|---|---|---|---|
| 5m EMA8 | +18.6 | +8.7 | +1.2 | 0.0 | 0.0 | | | | |
| 5m EMA21 | +23.3 | +17.5 | +8.2 | +2.4 | +0.2 | 0.0 | | | |
| 5m EMA100 | +22.9 | +21.6 | +18.4 | +14.2 | +8.8 | +3.4 | +1.3 | +0.5 | +0.2 |

| | 30 Nov 12h | 14h | 18h | 1 Dec 00h | 08h |
|---|---|---|---|---|---|
| 1h EMA8 | +13.9 | +8.4 | +3.1 | +0.7 | +0.1 |
| 1h EMA20 | +15.5 | +12.7 | +8.5 | +4.7 | +2.1 |
| 1h EMA50 | +9.4 | +8.6 | +7.4 | +5.8 | +4.2 |

Reading: the slow grind at 12:15 (4 post-gap candles) used a 21 EMA 17.5 pips off. The one at 12:59 used a 21 EMA about 8 pips off. The analyser's trend proof at 12:00 used an EMA100 about 23 pips off. These figures match the 2% wash-out counts (EMA21 at 42 candles ≈ 15:25; EMA100 at 196 ≈ Tuesday 04:15; 1h EMA50 needs 98 hours).

## 6. Open questions for the owner

1. The IG-has-none policy: confirm that a recorded empty IG reply counts as continuous, and that runs longer than K = 3 slots still break.
2. Should the gate also apply when the price service itself was down? Today's `RECONSTRUCTED` provenance covers that case. The same gap rows appear, so the answer is probably yes and nothing extra is needed.
3. Criterion (a) needs the owner's `gap-go` and a restart. Should the gate itself raise a Telegram alert ("entries paused for data recovery: gap X, run gap-go") when (a) is pending?
4. Adopt N_D at the analytical values now and tighten after the gap-injection study, or run the study first?
5. The STP PD-5 rule refuses for ever on IG-has-none slots (`planner/gaps.py:filled`). Should the same IG-has-none record resolve those slots there too?
