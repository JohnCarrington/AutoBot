# Research 5: daily pivot continuation strategy (4 December 2026)

Owner's brief, 4 December 2026. Evidence only. No strategy, setting or production change was made or proposed for
implementation. Overlap with existing strategies is judged against production `6e50e66` with its own switches.

**Status: CLOSED. The owner closed the investigation without implementation on 4 December 2026; see Decision at the end.**

## Summary

The owner's hypothesis:
* when the day opens **above** the daily pivot, BUY after a pullback to **S1 or S2**, targeting **R2**, then **R3**;
* when it opens **below**, SELL after a rally to **R1 or R2**, targeting **S2**, then **S3**.

* **Setups are common.** On Tuesday–Friday, 2024 to 2026 (588 days):
  - price pulled back to S1 on 40% of above-pivot days, and to S2 on 16%;
  - mirror: R1 on 39% of below-pivot days, R2 on 12%;
  - about 2 setups a week.
* **The intended destinations are rarely reached the same day.** From a touch of S1 on an above-pivot day:

  | Destination | Median distance | Reached by 20:30 UK |
  |---|---|---|
  | P | 27 pips | 50% |
  | R1 | 63 pips | 14% |
  | R2 | 90 pips | **7%** |
  | R3 | 125 pips | **3%** |

  The SELL side is the same: from R1, S2 7% and S3 3%.
* **The open's side of the pivot adds little.** On days that opened on the *other* side, the same touches reached
  similar destinations. P is reached more often on aligned days only because it is nearer: the open is between P and
  R1.
* **Typical excursions** after the touch (median):
  - price went **27 pips past S1** during the rest of the day;
  - **76% of touches had an hourly close beyond the level**;
  - 37% went on to the next level (S2);
  - the favourable excursion to 20:30 was 27 pips from the level.

  Pivots behave as zones that price overshoots, not barriers.
* **No executable rule makes money.** Entry was taken after the close back inside the zone, with IG's real spread
  and the 20:30 close.
  - **Combined hypothesis book, owner's targets (half R2/S2, half R3/S3):**
    - stop 3 pips beyond the low or high of the move into the zone ("swing"): 294 trades, 19.0% won, **−143.0, PF 0.92**, max drawdown 347.5;
    - stop beyond the next pivot level ("next"): **−386.8, PF 0.90**, drawdown 1,133.5.
  - Every target choice (P, R1, R2, R3, or the pair) loses on the combined book.
  - The only positive leg, BUY at S2 (42 trades, +141.7), is not matched by its mirror, SELL at R2 (−53.0). It loses
    in 2026.
* **No entry-zone behaviour separates success from failure.** Overshoot depth, approach speed, time of day, the
  open's distance from P, ranges, stop size and an hourly close beyond the level give no consistent ordering. The best
  third is usually the *middle* one, which is noise.
* **Existing strategies already cover what is worth having.** In the 6e50e66 replay window (23 Nov–2 Dec) there were
  7 hypothesis entries.
  - The only winner (25 Nov 14:45, +71.3 in this simulation) was taken by the session sweep (+47.8 replay, +61.4 live).
  - The other 6 lost in this simulation. Existing strategies produced ideas at all of them, and the 6e50e66 gates
    refused them all.
* **Conclusion:** the evidence does not support a separate daily pivot continuation strategy. **Recommendation: do
  not build it.**

## What was already done (reviewed, not repeated)

| Earlier work | What it found | Used here |
|---|---|---|
| External analyst forecast reconstruction, 17 Nov 07:32 (session transcript; the script was in a scratchpad that no longer exists) | The external analyst's corrective-rally call matched an oversold, fading 4-hour downtrend. Its 1.3245 resistance sat in a cluster: daily R2 1.32437, H1 swing highs, H1 EMA100, round 1.3250 | The external analyst's levels are analyst-chosen clusters, not single pivots. Hence pivots are treated as zones here |
| The external analyst weekly pivot, 11 Nov (`owner_rules_20261111.md`) | The external analyst's 13295 was not the formula weekly pivot (13397.1); it is the analyst's own turning level | No external analyst levels are used; IG gives no API access to them |
| STP vs the external analyst's 23 Nov 09:11 buy (branch `research/stp-monday-20261123`) | The day fell; the external analyst's buy was stopped at −52 | Context only |
| Trend-day conditions, 8 Nov (`trend_day_conditions_20261108.md`, 504 days) | With classic pivots the day **always opens between S1 and R1** (median gap 0.2 pips). Moves back towards the pivot: median 33 pips | So "opens above P" means P ≤ open < R1. A pullback to S1 or S2 first crosses P |
| Early day type, 11 Nov (`early_day_type_20261111.md`) | The open's side of the pivot did not tell a trend day's direction (50% and 41% of trend days went back towards it) | Consistent with the findings here |
| Level reversal pivot rules (13 Nov) and production `6e50e66` | The level reversal trades rejections at S2, R2 and 00 on any day: 20-pip target, 12-pip allowance, stop 6 pips beyond the furthest point | Overlap (Q6) |
| Monday pivots (OR-4/D-5, 1 Dec) | Monday's pivots come from the short Sunday candle; whether IG's chart does the same is unchecked | Mondays are reported separately |

"Historical pivot progression statistics" were not found on the server as a separate study. The nearest are the 8 Nov
and 11 Nov reports above. If they exist elsewhere, for example in a chat outside this server, they were not
available to this study. Part 1 provides them for this hypothesis.

## Data and method

* **Candles:** GBPUSD 5-minute candles with buy and sell prices, about 2.8 years (730 weekdays with complete data).
  - 1 Jan 2024–17 Nov 2026: the STP validation store. 2024–2025 come from the vendor ticks of the 161 history;
    March 2026 is mostly missing.
  - 18 Nov–3 Dec 2026: the production store, a read-only copy.
* **Pivots:** the bot's own formula (`levels/rules.py` classic floor pivots) on the previous daily candle, sell price,
  midnight to midnight UK.
  - Mondays use the short Sunday candle, as production does. That makes Monday's levels very tight (S1 to R3 is about
    40 pips), so **Mondays are reported separately**. The main figures are Tuesday–Friday (588 days).
* **Day side:** the 00:00 UK open (the first 5-minute sell open) at or above P is an "above" day (BUY); below is a
  "below" day (SELL).
* **Zones:** a level is touched when the chart price comes within 3 pips of it. That is the bot's own touch allowance
  (`[rejection] near_level_within_pips`), not a new threshold.
  - Overshoots beyond the level, hourly closes beyond it, and moves on to the next level are all measured.
  - Near misses (3–10 pips short) are counted.
* **Controls:** the same touches on days that opened on the other side of P. They show whether the open's side adds
  anything.
* **Part 1, progression:** chart price after the first touch from 00:00 to 20:30 UK, until 20:30 and until the day's
  end. No trading assumptions.
* **Part 2, trading:**
  1. First touch from 06:00 UK.
  2. Confirmation: the first 5-minute candle that closes back inside, provided price did not reach the next level
     first.
  3. Entry at the next candle's open, at the buy price for a BUY (sell price for a SELL).
  4. Stops: "swing" (3 pips beyond the extreme since the touch) or "next" (3 pips beyond the next pivot level).
  5. Limit targets: P, R1, R2 or R3 (mirror for SELL), and the owner's pair (half R2/S2, half R3/S3).
  6. Close at 20:30 UK. A candle reaching both stop and target counts as the stop.
  7. One trade per level per day.

  Every rule input is known at entry. The 3-pip buffer is the same touch allowance; the "swing" and "next" stops are
  the two natural structural readings, tested side by side.
* **Safeguards:** read-only; production candles copied first; no replay engine was needed; nice 19, about 10 seconds
  of CPU in total.

## Q1. How often the opportunities occur (Tuesday–Friday)

| Setup | Days of that side | Touched | Near miss (3–10 pips short) | Control (other side) touched |
|---|---|---|---|---|
| BUY at S1, opened above P | 300 | **121 (40%)** | 19 | 146 of 288 (51%) |
| BUY at S2, opened above P | 300 | **47 (16%)** | 13 | 66 of 288 (23%) |
| SELL at R1, opened below P | 288 | **113 (39%)** | 22 | 153 of 300 (51%) |
| SELL at R2, opened below P | 288 | **36 (12%)** | 6 | 72 of 300 (24%) |

From 06:00 UK with a confirmation there were 294 executable trades in 2.8 years, about 2 a week. Mondays, with the
tight Sunday-based levels, add many more touches: BUY at S1 on 73% of above Mondays.

## Q2. How often price reaches each destination

Tuesday–Friday, from the first touch:

| Setup | → P | → R1 / S1 | → R2 / S2 | → R3 / S3 |
|---|---|---|---|---|
| **BUY from S1 (above days)** | 50% (27 pips) | 14% (63) | **7%** (90) | **3%** (125) |
| BUY from S1, control (below days) | 41% (41) | 18% (69) | 3% (111) | 1% (138) |
| **BUY from S2 (above days)**; also back to S1 49% | 19% (50) | 11% (81) | **4%** (99) | **4%** (130) |
| BUY from S2, control; back to S1 58% | 11% (60) | 5% (85) | 2% (120) | 0% (146) |
| **SELL from R1 (below days)** | 44% (28) | 14% (68) | **7%** (96) | **3%** (136) |
| SELL from R1, control | 34% (40) | 17% (68) | 8% (109) | 5% (135) |
| **SELL from R2 (below days)**; also back to R1 44% | 14% (54) | 8% (84) | **6%** (108) | **3%** (138) |
| SELL from R2, control; back to R1 57% | 21% (61) | 11% (86) | 7% (122) | 4% (145) |

Percentages are by 20:30 UK (to the day's end is almost identical); median distance from the level in brackets.

* Aligned days reach P more often because P is nearer: on an above day, P lies between the open and S1.
* For the owner's destinations (R2/R3, S2/S3) the aligned days are no better than the controls.
* On Mondays the rates look high (BUY from S1: R2 48%, R3 39%) only because the Sunday-based levels are 3 to 4 times
  closer together. The Monday trades still lose (Q7).

## Q3. Adverse excursion before continuation

Tuesday–Friday, BUY from S1 on above days:
* **After the touch, price went a median 27 pips beyond S1** (interquartile 9–48).
* 76% of touches had an hourly close below S1, and 37% reached S2.
* Among touches that did reach a destination, the adverse move before it was small: median 2–6 pips. The successful
  ones mostly turned at once. The failures kept going.

The other three setups are alike: median overshoot 18–27 pips; an hourly close beyond the level 64–76%.

## Q4. Favourable excursion and time to each destination

* **Favourable excursion** from the level to 20:30: median 27 pips (interquartile 16–44) for BUY at S1, and 23–28
  pips for the others. That is enough for P, rarely for R1, almost never for R2/R3.
* **Median time** to reach the destination, among touches that reached it (BUY from S1):

  | Destination | Median time |
  |---|---|
  | P | 130 min |
  | R1 | 180 min |
  | R2 | 265 min |
  | R3 | 405 min |

  SELL from R1: P 168 min, S1 345, S2 388, S3 475. Far destinations need most of the remaining session.

## Q5. Does behaviour at the entry zone distinguish success from failure?

Owner's version (half R2/S2, half R3/S3), swing stop, all four setups on aligned days, Tuesday–Friday: 294 trades,
−143.0. Split into thirds by each feature known at entry:

| Feature | Lowest third | Middle third | Highest third |
|---|---|---|---|
| Overshoot beyond the level before confirming | −232.0 | **+210.0** | −121.0 |
| Pips moved towards the level in the hour before the touch | −172.3 | +39.4 | −10.1 |
| Touch time (UK) | −189.7 (before 10:20) | +80.5 | −33.8 (after 14:25) |
| Open's distance from P in the trade's favour | −34.7 | −153.2 | +44.9 |
| Previous day's range | +15.0 | −177.1 | +19.1 |
| Day's range before the entry | −34.9 | −181.2 | +73.1 |
| Stop distance | +2.7 | +2.1 | −147.8 |
| Hourly close beyond the level before confirming | yes: 20 trades, −79.5 | no: 274, −63.5 | |

No feature orders the results consistently. The best third is the middle one as often as an end. Win rates rise with
some features (for example 13% → 28% for the day's range), but net pips do not follow. Almost every confirmation came
on the touch candle itself, so "time to confirm" has no spread. **No identifiable behaviour at the zone separates
continuations from failures** in this data.

## Q6. Do existing AutoBot strategies already capture these opportunities?

**By rule:**
* The level reversal is the closest existing strategy. It trades rejections at S2, R2 and 00 on any day, with a
  20-pip target.
* The Bollinger bounce and the 5m bounce take level pierces, including pivots, under STP authorisation.
* The session sweep trades session-level sweeps.
* None conditions on the open's side of P, enters at S1/R1 as such, or targets R2/R3.

**By trade:**
* Baseline replay window (23 Nov–2 Dec), 7 hypothesis entries:
  - **1 winner** (25 Nov 14:45 BUY at S1, +71.3). The **session sweep** took the same move at 15:05: +47.8 in the
    replay, +61.4 live.
  - **6 losers** (−51.6 in this simulation). Existing strategies produced ideas at every one: Bollinger bounce 5m,
    level reversal, range trade, session sweep, NY open reversal. The **6e50e66 gates refused all six.**
* Live window (9 Nov–3 Dec), 14 entries: 13 lost (−95.3 together) and 1 won, the same 25 Nov winner the session
  sweep took.

So in the window where 6e50e66's behaviour is known, the existing book already took the one profitable setup and
refused the losing ones. A longer-history comparison with 6e50e66 is not possible: its STP-gated decisions need STP's
journal, which starts on 17 Nov.

## Q7. Could a distinct daily pivot continuation strategy add profitable trades?

**Tuesday–Friday, aligned days, owner's targets (half R2/S2, half R3/S3):**

| Setup | Stop | Trades | W/L | Win rate | Net pips | PF | Max DD | Median risk |
|---|---|---|---|---|---|---|---|---|
| BUY at S1 | swing | 113 | 22/91 | 19.5% | −79.9 | 0.91 | 223.7 | 7.3 |
| BUY at S1 | next | 113 | 52/61 | 46.0% | −286.4 | 0.83 | 514.2 | 45.7 |
| BUY at S2 | swing | 42 | 11/30 | 26.2% | +141.7 | 1.65 | 61.4 | 6.7 |
| BUY at S2 | next | 42 | 23/18 | 54.8% | +107.3 | 1.23 | 99.5 | 28.6 |
| SELL at R1 | swing | 107 | 16/90 | 15.0% | −151.8 | 0.73 | 244.3 | 5.3 |
| SELL at R1 | next | 107 | 47/59 | 43.9% | −122.8 | 0.92 | 493.7 | 46.5 |
| SELL at R2 | swing | 32 | 7/25 | 21.9% | −53.0 | 0.77 | 137.6 | 6.3 |
| SELL at R2 | next | 32 | 13/19 | 40.6% | −84.9 | 0.81 | 247.3 | 32.2 |
| **All four** | **swing** | **294** | **56/236** | **19.0%** | **−143.0** | **0.92** | **347.5** | |
| **All four** | **next** | **294** | **135/157** | **45.9%** | **−386.8** | **0.90** | **1,133.5** | |

**Combined book by year (swing stop):** 2024 −55.9, 2025 +65.3, 2026 −152.4. With the next-level stop: +232.5,
−32.4, −586.9.

**Other targets on the combined book** (swing / next stop):

| Target | Swing stop | Next-level stop |
|---|---|---|
| P | −276.3 | −475.8 |
| R1/S1 | −132.8 | −366.5 |
| R2/S2 | −136.8 | −357.9 |
| R3/S3 | −149.0 | −415.6 |

**BUY at S2, the only positive leg:**
* by year (swing stop): 2024 +99.4, 2025 +93.0, **2026 −50.7**;
* its mirror, SELL at R2, loses;
* the same S2 BUY on below-pivot days (control) also loses (−35.7 to −487.7 across targets and stops);
* most of its winners close at 20:30, not at R2.

Nothing marks it as a real edge rather than a chance subset.

**Mondays** (production's Sunday-based levels) lose in 7 of the 8 setup and stop combinations (SELL at R2 with the next-level stop: +41.7 on 22 trades), for example BUY at S1 −47.6 and SELL at R1
−99.2 with the swing stop.

**Statistical progression versus achievable profit.** The progression figures (Q2) are the most a strategy could
capture. The trading figures include entry after confirmation, the spread, stops inside the typical 20–27-pip
overshoot (swing) or very wide stops (next), and the 20:30 close. The gap between them is the overshoot: tight stops
are taken out by it, and stops wide enough to survive it cost more than the rare R2/R3 days return.

## Conclusions

1. **The setups occur often** (about 2 a week, Tuesday–Friday), **but the intended destinations are rarely reached
   the same day.** From the first pullback level: R2/S2 6–7%, R3/S3 3–4%.
2. **The open's side of the pivot gives no measurable continuation edge** for those destinations. The control days do
   about as well.
3. **Pivot levels act as zones that price overshoots** (median 18–27 pips; an hourly close beyond in about 3 of 4
   touches). That defeats tight stops, and wide stops cost more than the rare far targets repay.
4. **No behaviour at the zone separates successes from failures.**
5. **The existing strategies already took the one profitable setup** in the 6e50e66 window (session sweep), and the
   6e50e66 gates refused the losing ones.
6. **Recommendation: do not build a separate daily pivot continuation strategy.** Nothing to implement. The live demo
   remains the judge.

## Limits

* **About 2.8 years of 5-minute data.** 2024–2025 come from vendor ticks, not IG; March 2026 is missing.
* **Simulated fills in 5-minute candles.** A candle reaching both stop and target counts as the stop (pessimistic).
* **The confirmation rule is one reasonable reading** (close back inside the zone). Other confirmations, such as the
  bot's pierce, reversal, confirmation and break sequence, were not tested. The progression results (Q2/Q3) do not
  depend on it.
* **Overlap with 6e50e66 can be checked only over 23 Nov–2 Dec,** where its replay and audit exist (7 entries).
* **Monday pivots follow production** (the Sunday candle). IG's own chart convention for Mondays is unverified.

## Files

`research/pivot_continuation_20261204/`:
* `data.py`: candle sources and pivots;
* `progression.py`: Part 1, output `progression.json`;
* `trade_sim.py`: Part 2, output `trades.json` (5 MB, not committed; `trade_sim.py` rebuilds it in seconds);
* `analyse.py`: tables, output `analyse_output.txt`;
* `overlap.py`: Q6, output `overlap_output.txt`.

## Decision (owner, 4 December 2026)

The owner closed the investigation without implementation:

* **No daily pivot continuation strategy is built.**
* **No setting, strategy or production change is made.**
* **The investigation is closed.**
