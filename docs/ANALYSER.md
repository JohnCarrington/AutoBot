# Market analyser

Stage 7 is built in parts. **Part 1 (built):** the indicators, the direction rule, and whether the data is ready, warming up or out of date. **Part 2 (built):** the five market states, checked against Johnny's chart for 5 and 6 November and fixed into functional tests (`tests/functional/test_market_states_real_candles.py`). Known shortfall: the S2 flat spell from 11:30 to 12:45 on 6 November is not yet called consolidation (design section 12).

The analyser reads the candle store and the levels only. It never contacts IG (a test checks that `analyser/` never imports the IG connection). Everything uses the chart price, the **sell (bid) price**, with daily candles midnight to midnight UK, as on Johnny's IG chart. Only candles that had **finished** at the time asked about are used, so the answer for a past time never changes.

## Indicators (design section 2.8)

Worked out on the 5-minute and hourly candles (`indicators.timeframes`), from the last 2000 stored candles up to the time asked about (`indicators.history_candles`). The code is in `prices/indicators.py`; `analyser/indicators.py` gathers them for each timeframe.

| Indicator | Settings | How it is worked out |
| --- | --- | --- |
| EMAs | 7, 13, 21, 100, 200 | Starts as the simple average of the first closes; then each value = previous + (close - previous) x 2 / (periods + 1). |
| Bollinger bands | 20, 2 | Middle = average of the last 20 closes; upper and lower = middle ± 2 standard deviations (population). As in Stage 6. |
| MACD | 35, 45, 30 | MACD line = EMA 35 - EMA 45; signal = EMA 30 of the MACD line; histogram = MACD line - signal. |
| RSI | 3, lines 70 and 30 | Wilder's smoothing (the usual RSI), from close-to-close changes. 100 with no losses, 50 when flat. |

IG does not publish exactly how its chart starts an EMA or smooths the RSI. These are the usual ways. Once warmed up (below), how an EMA was started makes no visible difference, so the values should match the chart. **The RSI smoothing is still to be checked against Johnny's chart.**

## Ready, warming up, out of date (design section 2.1)

- **Warming up:** an EMA, the MACD or the RSI starts from a guess, and every later candle shrinks the guess's share of the value. An indicator counts as ready once the guess counts for no more than 2% (`indicators.warm_up_seed_weight_percent`). That takes: EMA 7: 21 candles; 13: 39; 21: 63; 100: 296; 200: 592; MACD 35/45/30: 134; RSI 3: 14; Bollinger 20: 20.
- **Out of date:** while the market is open, the newest stored candle on the 5-minute or hourly timeframe is more than 10 minutes (`analyser.out_of_date_after_minutes`) behind the newest one that should have finished. While the market is shut (the weekend), the data is judged against the last candle before the close, so a weekend is not out of date. Out of date is checked first.
- **Ready:** neither. Only then may new trades be allowed (open trades are always managed).

**Now:** since the long history fill on 7 November 2026 the store holds IG's hourly candles from 7 August 2026, so every indicator on both timeframes is ready and the analyser reports **ready** (for example at 16:00 on Friday 6 November: 1,587 hourly candles). Before that fill the hourly 100 and 200 EMAs were warming up.

## Direction rule (design section 2.3)

- **Buy side:** price above the daily pivot **and** above the 5-minute 100 EMA.
- **Sell side:** price below the daily pivot **and** below the 5-minute 100 EMA.
- **No clear direction:** otherwise (they disagree, price is exactly on one, or there is no pivot or EMA yet).

Price is the live sell price when there is one. With stored candles (a replay or a test), it is the close of the latest finished 5-minute candle: at 13:00, the 12:55 candle's close. The EMA is the one at that candle. The pivot is today's daily pivot from the levels part (`docs/LEVELS.md`). It applies to every strategy, including bounces in a possible reversal.

## Checking a time against the chart

```
.venv/bin/python -m analyser 2026-11-06T13:00:00Z [more UTC times ...] [--pair GBPUSD]
```

Prints the direction and why, the data status, and every indicator on the 5-minute and hourly candles (`*` marks one still warming up). Contacts nobody.

## Functional tests (`tests/functional/test_analyser_real_candles.py`)

- **a.** At 13:00 on Friday 6 November the direction is sell side (no buy at 13:00).
- **b.** The 5-minute 100 EMA, the pivot and the direction at 06:00, 09:00, 13:00 and 16:00 on Friday 6 November, printed for checking against the chart:

| UK time | Price | 5m 100 EMA | Daily pivot | Direction |
| --- | --- | --- | --- | --- |
| 06:00 | 13424.9 (05:55 close) | 13441.4 | 13463.8 | sell side |
| 09:00 | 13392.9 (08:55 close) | 13423.4 | 13463.8 | sell side |
| 13:00 | 13388.2 (12:55 close) | 13405.2 | 13463.8 | sell side |
| 16:00 | 13358.4 (15:55 close) | 13385.4 | 13463.8 | sell side |

The pivot is 13463.8 from the stored candles; Johnny's chart shows 13463.4 for this day (the difference is still to be explained, `docs/LEVELS.md`). It does not change any direction here.

## The five market states (Stage 7, part 2)

Code: `analyser/features.py` (what each state looks at, per 5-minute candle), `analyser/states.py` (the state machine), `analyser/market_state.py` (the start-up replay, the live steps and the records). Sell price, 5-minute candles. **Every number is a setting** (`[market_states]`, listed in `docs/SETTINGS.md` with where each came from: AutoBot 161's NMS, the design, or a new starting value).

Each result gives the state, the direction (up, down or none), the type of trend (slow grind or strong push, for a trend), when the state started, and the evidence, plus the strategies it allows (design section 2.2).

| State | How the analyser recognises it |
| --- | --- |
| **Consolidation** | Bands narrow: **14 pips or less, or narrowing for 6 candles in a row** (owner's rule, 7 November 2026), and flat (middle band under 0.5 pips a candle over 6); **no candle closed outside the bands for 6 candles** (owner's rule); average body at most 3 pips; green and red bodies within 2 times of each other. Also the state at each week's open ("watch and wait"), and where a trend ends with no range. |
| **Ranging** | Design 2.2 exactly (owner's values, 7 November 2026): bands 6 to 18 pips apart (close together), the upper and the lower band each moving less than 0.2 pips a candle over 6 candles (flat), both bands reached within 24 candles (price bounces between them), the 7/13/21 EMAs changing order within 12 (weaving), the 100 EMA moving under 3 pips over 12 (flat). |
| **Emerging trend** | Started at once by: a level rejection (the shared rejection part confirms a bounce rejection at a **strong level**: the pivot, R1 to R3, S1 to S3, a round number 00 or 50, the previous day's high or low, or a turning level that lines up with one of those; `market_states.strong_level_types`, owner's rule, 7 November 2026; a turning level on its own does not), a close beyond a band out of consolidation, or 2 closes beyond the same band out of a range, or a possible reversal being confirmed. |
| **Trend** | An emerging trend becomes a trend at the moment of the proof in section 2.5: a bounce failed at or under the 21 EMA and middle band, then price makes a new extreme on the outer band, with the 7/13/21 EMAs stacked for 3 candles, price beyond them and the 100 EMA, and the outer band sloping. **Strong push** when, over 6 candles, 70% of the total candle body size is in the trend's colour (by size, not by count: owner's rule, 7 November 2026), the bands are at least 1.5 times as wide as 12 candles before, the 7 and 21 EMAs are at least 6 pips apart and at least 3 closes are on the band; otherwise **slow grind**. |
| **Possible reversal** | In an emerging trend or trend that has moved at least 30 pips since it started, **and** the shared rejection part confirms a rejection at a level against it (a single opposite candle, or a rejection at the band only, is not enough; owner's rule, 7 November 2026). Section 2.6's signs (MACD still showing the move, RSI, the time of day, a level) are recorded as evidence; none is waited for. When that rejection triggers, it becomes an emerging trend the new way. |

**How it moves on** (sections 2.5 to 2.7). What price *did* on a candle acts at once: a level rejection, a breakout, the trend proof, a confirmed level rejection after a 30-pip move (possible reversal), the old trend making a new extreme or the reversal setup being cancelled or expiring (back to the trend), the reversal triggering (emerging trend the new way).

**An emerging trend is replaced** by an emerging trend the other way when the shared rejection part confirms a rejection at a **strong level** (as above) in the opposite direction (owner's rule, 7 November 2026). A rejection at the band only, at a turning level on its own, or at another level (such as a session high or low) does not replace it. Turning levels still count everywhere else: in the rejection part, and for a possible reversal (which needs a confirmed rejection at any level after a 30-pip move).

**An emerging trend is cancelled only** (owner's rule, 7 November 2026; it replaced 161's 3-pip cancel): if it started from a **rejection at a level**, by **2 closes in a row back beyond that level** (the important level nearest the piercing candle's edge); if it started from a **breakout**, by **2 closes in a row back inside the Bollinger bands** (while `ANALYSER_TREND_HOLDS_TO_100EMA` is on, owner, 25 November 2026: instead by **one close back past the 5-minute 100 EMA**, above it for a down trend, below it for an up trend; the level cancel unchanged). The 100 EMA and ranging do not end an emerging trend. Besides its cancel rule it ends only by becoming a trend, a possible reversal, being replaced by an opposite rejection at an important level, settling into **consolidation** (its checks held for 2 candles in a row; owner's rule, 7 November 2026), or fading.

**A trend ends only in consolidation** (switch `TREND_ENDS_IN_CONSOLIDATION`, on if left out; owner, 24 November 2026: "once the analyser has called a trend, it should stay in trend and be done with it. Even when a trend does reverse after a move like that, it goes into consolidation first, not a sharp bounce"). While the analyser is in `trend` (slow grind or strong push) it does not go to `possible reversal`, so it cannot flip to an emerging trend the other way. Every way out of a trend goes to consolidation (the owner's answers): the existing consolidation reading; 2 closes back past the 100 EMA (always consolidation, never ranging); the 24-candle fade (always consolidation); and the ranging reading, which counts as consolidation. A break out of consolidation then decides the next state, as before. An emerging trend, and a possible reversal reached from an emerging trend, are unchanged. Off: as before.

**Consolidation first** (switch `ANALYSER_CONSOLIDATION_FIRST`, off if left out; owner, 3 December 2026, P1): bands 6 to 14 pips wide can pass both the consolidation reading and the ranging reading. With the switch on, consolidation wins wherever both pass: consolidation does not move to ranging, and every answer that picks "ranging or consolidation" (a fade, the 100 EMA exit) gives consolidation. Ranging still moves to consolidation as before. Off: ranging is checked first, as before.

**Slow trends** (switch `ANALYSER_SLOW_TREND`, off if left out; owner, 9 December 2026, ST-1/ST-2; design slow_trend_recognition_design_20261209.md in the reports): the proof's band test and the consolidation and ranging readings measure speed over 6 candles, so a trend of 2-3 pips an hour fails the proof and reads as consolidation. With the switch on: **ST-1**, the proof's "outer band sloping" may instead be persistence, each of the last `ema100_flat_candles` (12) candles closed beyond the 100 EMA on the trend's side (a close beyond the 100 EMA is exactly a candle on which it moved that way; feature `ema100_side_for`); every other proof condition is unchanged, and the reason ends "held above (below) the 100 EMA for N candles". **ST-2**, in an emerging trend or a trend the consolidation and ranging readings do not end it while the close is at or beyond the far end of its last pullback (the failed bounce before the latest new extreme: its low in an up trend, its high in a down trend); the state's evidence notes it once per pullback; once a close breaks it both readings apply as before. The 100 EMA exit, fading, the cancel rules, the possible reversal and a replacing rejection are unchanged. Tests: `tests/technical/test_slow_trend.py`, `tests/functional/test_slow_trend_real_candles.py`.

**One-way trend proof** (switch `ANALYSER_TREND_PROOF_ONE_WAY`, off if left out; Johnny, 11 December 2026, fix 6; built with `ANALYSER_PIVOT_TREND`, which stays off): the trend proof's failed bounce may instead be a **one-way run**, every completed 5-minute candle from the one that started the emerging trend up to and including the new-extreme candle in the trend's colour (green up, red down). The run must be at least `market_states.one_way_min_candles` candles long, the starting candle included (3; owner, 16 December 2026; 1 = as first built). Every other proof condition is still needed; the reason then begins "every candle since the emerging trend started was green (red)". **Option B** (switch `ANALYSER_TREND_PROOF_ONE_WAY_PROVISIONAL`, off if left out; owner, 16 December 2026; matters only with the one-way proof on): a trend proved by the one-way route is **provisional**. It stays subject to the emerging trend's own cancel rule (`persistence_candles` closes in a row back beyond the rejected level, or back inside the bands after a breakout), which ends it as it would end the emerging trend. If the cancel completes on the very candle the one-way proof passes, the cancel wins. The provisional status ends when a later new extreme passes the normal proof (a failed bounce before it), or when the state leaves trend. A trend proved the normal way is never provisional. No new number. Tests: `tests/technical/test_pivot_trend.py`, `tests/technical/test_one_way_min_provisional_20261216.py`.

**Slow trend: failed extension** (switch `ANALYSER_SLOW_TREND_FAILED_EXTENSION`, off if left out; owner, 15 December 2026, P-2; matters only with `ANALYSER_SLOW_TREND` on): ST-2 keeps only a **proved trend** through the consolidation and ranging readings. In an emerging trend the last pullback is always followed by an extension that failed the trend proof (a new extreme after the failed bounce, tested by the proof on that candle; had it passed, the state would be trend): that is the failed extension, and the readings apply as they would without ST-2. The evidence notes it once per pullback. No new number: it reuses the trend proof. ST-1, and ST-2 in a trend, are unchanged; exhaustion never becomes a reversal by this rule (the readings give consolidation or ranging only). Tests: `tests/technical/test_exhaustion_p2_20261215.py`, `tests/functional/test_exhaustion_p2_real_candles_20261215.py`.

**Post-exhaustion consolidation** (switch `ANALYSER_POST_EXHAUSTION_CONSOLIDATION`, off if left out; owner, 15 December 2026, PEC; design `exhaustion_post_exhaustion_consolidation_design_20261215.md` in the reports): **begins** when an emerging trend settles into consolidation (the consolidation reading, held for persistence) while it carries a failed extension (a recorded pullback: a new extreme after a failed bounce that failed the trend proof). The analyser keeps the **exhausted direction** and the **extreme** of that extension. **Persists** while the state is consolidation or ranging. **Ends** when the state leaves consolidation or ranging by any route, or at the weekly reset. Meanwhile a confirmed level rejection in the exhausted direction restarts an emerging trend only if its confirming close is beyond the extreme (renewed progress; otherwise the evidence notes it and the consolidation holds). A breakout restarts as before, and a rejection or breakout the other way keeps every existing rule: exhaustion authorises no reversal. Ordinary consolidation (a proved trend's pause, a cancelled or faded emerging trend, an emerging trend that never extended, the week's start) is unchanged. No new number. Tests: `tests/technical/test_pec_20261215.py`, `tests/functional/test_pec_real_candles_20261215.py`.

**Only a breakout ends consolidation** (switch `ANALYSER_CONSOLIDATION_ENDS_ON_BREAKOUT`, off if left out; owner, 3 December 2026, P2): with the switch on, a confirmed rejection at a strong level no longer moves consolidation to an emerging trend; consolidation ends only with a breakout (a close beyond a Bollinger band) or the ranging reading. From ranging, a level rejection still starts an emerging trend, and an emerging trend is still replaced by an opposite rejection. Off: as before.

Anything that depends on a **condition** needs it for **2 candles in a row** (flip-flop protection): ranging, consolidation, a trend ending with 2 closes back past the 100 EMA, a change of trend type. **Evidence fades:** an emerging trend, trend or possible reversal with nothing new for 24 candles (2 hours) ends (design section 2.7).

**Start-up replay.** The machine starts fresh at each week's open (Sunday 21:00 UK), and its indicators always start 2,000 candles before that open. So on start-up it replays the week from the open and reaches exactly the state, and the same list of changes, as a run that never stopped. A technical test checks this three ways (replayed, never stopped, stopped part-way and started again).

**Records.** Each change is recorded with its time (the 5-minute candle it was decided on), state, direction, type of trend, one-line reason and evidence, in `data/analyser/<PAIR>/state_changes.jsonl`, once each even after a restart; the current state is in `current.json`. **Provenance** (owner's investigation, 19 November 2026): each line written from then on also has `provenance`, `recorded_utc` (when it was written; `time_utc` stays the candle it was decided on) and `run_started_utc`. `LIVE_DECISION`: made by the running analyser from a newly finished candle. `HISTORICAL_REPLAY`: made by a start-up replay for a time the last run was covering live (or when that cannot be shown otherwise), possibly under newer rules: the live bot never acted on it (on 18 November 2026 the 13:35 restart's replay added 7 such changes, 09:30 to 13:15, with nothing to mark them). `RECONSTRUCTED`: made by a start-up replay for a time after the last run's last live candle (`current.json` `live_through_utc`), while the service was stopped. Lines written before then have no `provenance` and read as `UNKNOWN_LEGACY` (`analyser.market_state.provenance_of`), never as live; they are never rewritten or relabelled. The price service runs the market states for each pair switched on (`StatesUpdater`): at start-up it replays the week from its open, then it takes each new 5-minute candle; each change is recorded and written to the price service's log (`[GBPUSD] Market state: ...`). A problem with the states is warned about and never stops the price service.

**Timeline.** `.venv/bin/python -m analyser.states_timeline <from UTC> <to UTC> [--pair GBPUSD]` replays the week and prints every change in between. With `--measure`, it shows instead, for every 5-minute candle, the consolidation checks (band width, how long the bands have narrowed, middle-band slope, average body, green and red counts, when a candle last closed outside the bands) and which failed by how much; `--push` the strong-push checks with each candle's rejection events and the move since the trend started; `--events` every rejection event in full. Contacts nobody; writes nothing.

**This week (2 to 6 November) with the strong-level rule:** 220 state changes (130 inside trading hours, 90 outside); median length 20 minutes; 70 lasted under 15 minutes, 116 from 15 to 60 minutes, 34 over an hour. Many short consolidation and emerging-trend spells: a known issue to check in the no-trading run (design section 12).


## The Market Context (Phase 1 of the market intelligence roadmap)

**Owner's approval, 8 December 2026** (reports repository: `phase1_market_context_timeframes_20261208.md`, decisions
P1-D1 to P1-D6). Code: `analyser/context.py` (the layers, the engine, live publication, records),
`analyser/context_hourly.py` (the hourly layer), `analyser/context_report.py` (command line, daily review). Switch
`MARKET_CONTEXT` (off if left out) while it is built and tested.

It is the foundation the later phases use in trading, not an observer. The price service works it out after the five
market states on every new 5-minute candle, **before** the trading engine takes the candle, and publishes it.
Trading code reads it with `analyser.context.current(settings, now)` live, or `context_at(settings, store, t)` in a
replay; both give the same answer for the same moment. `current()` gives `None` when the context is out of date
(the analyser's own 10-minute rule) or failed, and the caller must treat `None` as "no context". In Phase 1 no
trading decision reads it yet: strategy admission (Phase 4) and trade management (Phase 5) will.

| Layer | Question | From (existing code, reused) | Changes |
| --- | --- | --- | --- |
| Daily | Where are we? | Daily swings (110 pips), previous day's and week's high and low, ADR, today's range, the day's exception directions | At each finished hourly candle (the daily candle is in it) |
| 4-hour | Which way is the journey going, and how far along? | STP's direction and condition (`planner/assess.py`), read as context only; the current move and its size in ADR; the structural invalidation | At each finished hourly candle |
| Hourly | Trending or ranging, between which boundaries? | The recorder's classifier on the planner's hourly swings, with H-1 to H-3 below | On 5-minute closes, by its own confirmation rule (2 closes) |
| 5-minute | What is price doing now? | The analyser's five states, copied | As the analyser |
| Barriers | What stands in the way? | The planner's zone map: the Major and Moderate zones, the nearest above and below price, distance in pips and ADR | Zones at each finished hourly candle; distances every 5 minutes |

**Hourly corrections.**
- **H-1.** A correction inside an established hourly trend starts and ends on finished hourly closes against the hourly
  Bollinger middle band (STP's own correction rule). It does not follow the analyser's 5-minute calls.
- **H-2.** Two swing highs (or lows) within `planner.break_beyond_pips` (3) of each other are equal. They make a
  range, not a trend.
- **H-3.** A false breakout's extreme is the range's outer limit, not a higher high (or lower low). It counts as a
  real swing only after 2 five-minute closes beyond it.

**Persistence.** The hourly layer is worked out from the open of the previous trading week, one candle at a time, so
a restart, a replay and an unbroken run agree, and the weekly open does not reset it. The daily, 4-hour and barrier
layers come from the stored candles at their time. The five market states keep their own weekly start, unchanged.

**What later phases can ask it:** `room("buy"/"sell")` (pips to the nearest barrier in the trade's way, 0 inside
one), `nearest_barrier()`, `h4_relation()` ("with", "against" or "none"), `hourly_position()` (0–100 in the hourly
range) and `today_adr_share()`, plus every layer's fields.

**Records:** `data/market_context/<PAIR>/current.json`, `context_changes.jsonl` (append-only, with LIVE or
RECONSTRUCTED provenance), `daily/<UK date>.md`.

**Command line:** `.venv/bin/python -m analyser.context_report show --at 2026-12-07T09:25:00Z`,
`... timeline FROM TO [--markdown FILE]`, `... review --date 2026-12-07`.

**Tests:** `tests/technical/test_market_context.py` and `tests/functional/test_market_context_real_candles.py`
(acceptance criteria FAC-1 to FAC-14 on 4–8 December 2026).

## The price journey (Phase 2 of the market intelligence roadmap)

**Owner's approval, 8 December 2026** (reports repository: `phase2_price_journey_design_20261208.md`, decisions
P2-D1 to P2-D6). Code: `analyser/journey.py`, stepped by the Market Context engine on every 5-minute candle after the
hourly layer. It is part of the Market Context: no switch, file or process of its own (`MARKET_CONTEXT`).

**The active journey** (`ctx.journey`) is the move price is making now:
- the hourly layer starts it with a confirmed move;
- a confirmation in the same direction resumes it (a continuation that keeps its origin);
- a confirmation in the opposite direction reverses it.

**The 4-hour journey** (`ctx.h4_journey`) is the move it sits inside: STP's 4-hour calculations, read as context.

| Rule | What it says | Existing rule reused |
| --- | --- | --- |
| J-2 origin | The most extreme price against the journey since the hourly layer last confirmed a move the other way; known at once | finished 5-minute candles |
| J-3 distance | Origin to extreme, in pips and ADR; retracement since | the planner's ADR |
| J-4 destination | Primary = the first Major zone not yet behind price; intermediate = the nearest Moderate or Major; extended = the next Major; structural limit = the 4-hour invalidation for a journey against the 4-hour direction. The destination keeps its identity while a redrawn zone overlaps it | the planner's destination rule and zone map |
| J-5 remaining | Pips to the destination's near and far edges and to the limit | — |
| J-6 arrival | A candle within 3 pips of the destination, from the journey's side; each arrival is a test, re-armed by a candle wholly clear of it | `planner/zones.py` `interacts`, `wholly_clear` |
| J-7 continuation | 2 closes beyond the far edge: the zone is passed and the next Major becomes the destination | `[market_states] persistence_candles` |
| J-8 rejection | After arrival, 2 closes back beyond the near edge, outside the 3-pip arrival distance | the same |
| J-9 | Hourly stall: PAUSED. Hourly false breakout: REJECTED. Opposite confirmation: REVERSED. Hourly close 3 pips beyond the origin: INVALIDATED | the hourly layer; `[planner] break_beyond_pips` |

**What later phases ask:** `journey_for("buy"/"sell")`, `remaining(...)`, `at_destination()`, `rejected_at()`,
`passed_destinations()`.

**Replays and restarts.** Arrival, continuation and rejection need the zone map as it stood at each hourly re-plan.
They are tracked from the creation of the journey that is live now, so a live run, a restart and a replay agree. The
re-plans are memoised in memory. A restart during a long journey re-plans each of its hours once, at about 1.5 s
each.

Changes go to `context_changes.jsonl` (layer `journey`) and the daily review. Tests: `tests/technical/test_journey.py`
and `tests/functional/test_market_context_real_candles.py` (P2-FAC-1 to P2-FAC-8).

## The market regime (Phase 3 of the market intelligence roadmap)

Owner's approval, 8 December 2026: P3-D1 to P3-D5, including P3-FAC-9 to P3-FAC-12, and the ranging-market
requirements PD-09. Code: `analyser/regime.py`, stepped by the Market Context engine after the journey on every
5-minute candle. It is part of `MARKET_CONTEXT`, with no switch, file or process of its own. **No trading decision
reads it yet**: strategy admission (Phase 4) is designed next, with approval.

| Regime | From |
|---|---|
| TREND / EMERGING (up, down) | the hourly layer's established / emerging trend |
| AT BARRIER | the journey ARRIVED at its destination, in the hourly direction |
| REVERSAL RISK | the journey REJECTED at its destination since its latest start or resumption; or a developing hourly reversal (the direction at risk) |
| CORRECTION | a temporary hourly correction (the trend's direction) |
| RANGING | the hourly range; carries its boundaries, price's position (0 bottom, 100 top), each edge's zone and the latest test or rejection at an edge |
| UNKNOWN | not enough hourly structure |

- **It changes only by the existing confirmations** (the hourly 2-close breakout and false breakout, the 24-candle
  stall; the journey's 3-pip arrival and 2-close continuation and rejection). No number is new.
- **The analyser's 5-minute state is timing only** (`ctx.regime.timing_state`). It never changes the regime. A
  5-minute trend call inside RANGING is flagged as "a move within the range, not a new trend".
- **Every change carries its cause**, for example breakout, false breakout, stall, arrival, rejection or destination
  re-planned. Changes go to `context_changes.jsonl` (layer `regime`), the daily review and the timeline.
- **Range edges.** An edge's zone is the Major (else Moderate) zone holding the boundary, otherwise the boundary
  itself. A **test** is a candle within 3 pips of that zone from inside the range (`planner/zones.py interacts`). A
  **rejection** is 2 closes in a row more than 3 pips back inside after a test. A new test needs a candle wholly clear
  of the zone. A boundary that moves inside its zone keeps the edge's count.
- **The 4-hour journey qualifies a directional regime** (with / against) and its condition is carried. It never
  decides.
- **`five_state` / `five_direction`** give the analyser's five-state equivalent (R-7), a proposal for Phase 4:
  - TREND and CORRECTION read as trend;
  - EMERGING reads as emerging trend;
  - AT BARRIER and REVERSAL RISK read as possible reversal;
  - RANGING reads as ranging, or as consolidation under compression.
- **Acceptance tests:** `tests/functional/test_market_context_real_candles.py` (P3-FAC-2 to P3-FAC-12, 4–8 December).
  Technical tests are in `tests/technical/test_regime.py`.

## Strategy admission by the market regime (Phase 4 of the market intelligence roadmap)

Owner's approval, 8 December 2026: P4-D1 to P4-D7. Switch `REGIME_ADMISSION` (off if left out; needs
`MARKET_CONTEXT`). Code: `analyser/regime.py` `admission`, read by `strategies/common.py` `allowed()` for **every**
strategy except STP structural, the strategies exempt from the state check included. It only adds refusal reasons,
and the existing checks stay as they are.

**STP structural is independent of the Market Intelligence programme** (owner, 8 December 2026, superseding P4-Q1;
`strategies/common.py` `INDEPENDENT_OF_MARKET_INTELLIGENCE`). It gets no regime admission (Phases 4 and 6), no premise
and so no structural trade management (Phases 5 and 6), and no range trading correction. Its idea records "market
regime at entry: not applied ...". It keeps its own recommendation, rejection confirmation, entry zone,
invalidation, stop, target and trade management, and the account-wide risk, news and trading-hours controls. It has
no directional authority over other strategies.

- **Context:** the one for the candles finished before the idea (`analyser.context.ContextBefore`).
  - Live, that is the context the price service published (`published_before`; the last 12 are kept).
  - A replay steps its own engine on the stored candles.
  - With no context, an out-of-date one, or a failure, the regime gives no reason and the idea records
    "no regime".
- **Strategy groups:**
  - **continuation:** slow grind, EMA pullback, breakout, Asian range breakout;
  - **rejection:** range trade, level reversal, both bounces, session sweep, New York open reversal.
- **A-1 (RANGING):** continuation is refused until the hourly layer confirms a breakout.
- **A-2 (RANGING):** a rejection strategy needs the range's latest edge event at its own boundary (a sell at the
  top, a buy at the bottom; testing or rejected). Its entry must also lie inside the **band** between that edge zone
  and the first Major or Moderate zone inside the range.
  - If there is no inner zone, the band ends at the close that confirmed the rejection, or at the rejection line
    during a test.
  - Past the band is chasing.
- **A-3 (AT BARRIER, REVERSAL RISK):**
  - continuation into the journey's destination is refused until the journey continues through it;
  - a rejection strategy against the journey follows A-2, with the destination or rejected zone as the edge.
- **A-4:** no reason in TREND, EMERGING, CORRECTION or UNKNOWN.
- **Records:** every idea records "market regime at entry: ..." in its steps; a refusal is in `blocked_by`.
- **Tests:**
  - `tests/functional/test_regime_admission_real_candles.py`: all 23 entries of 4–8 December, breakouts, and the
    switch off changing nothing;
  - `tests/technical/test_regime_admission.py`.

## Trade management by structure (Phase 5 of the market intelligence roadmap)

Behind `REGIME_MANAGEMENT` (off if left out; needs `MARKET_CONTEXT`). Owner's approval, 8 December 2026: P5-D1 to
P5-D6 (reports repository `phase5_trade_management_design_20261208.md`).

- **M-1, the premise** (`analyser/regime.py` `premise`, through `strategies/common.py` `trade_premise`). When a trade
  opens, the engine records its premise from the context of the candles finished before it, the same context its
  admission read:
  - an **edge trade**: RANGING, a rejection strategy's sell from the top or buy from the bottom. Its destination is the
    opposite edge's zone; it is invalidated by a confirmed breakout through the edge it traded from;
  - a **journey trade**: EMERGING, TREND or AT BARRIER, with the journey. Its destination is the journey's; it is
    invalidated when the journey's breakout fails or stalls (RANGING), or it reverses or is invalidated;
  - a **turn trade**: AT BARRIER or REVERSAL RISK, against the journey. Its destination is the first inner Major or
    Moderate zone; it is invalidated when the journey continues through the zone it turned from;
  - otherwise **none**, and the trade keeps only its existing exits. STP structural never gets a premise (M-7).

  The premise is saved with the trade in the trade manager's `open_trades.json`. Its text goes into the opened record
  (`premise`).
- **M-2 to M-5, the events** (`management_event`). After each finished candle, once the trade's own exits have run,
  the engine (`_structure`) hands the context of that candle to the trade manager (`on_structure`):
  - **arrival** at the destination: half close (never twice) and stop to break-even if tighter than the stop IG holds;
  - **rejection** there, or the premise **invalidated**: the bot closes the trade (or the rest);
  - **continuation** through the destination: recorded, no action. A journey trade takes the journey's next
    destination.

  Only the confirmed events of Phases 2–3 count (the journey's arrival, continuation and rejection; the range's edge
  tests and rejections; the regime's changes). A turn trade's arrival is the 3-pip touch of its inner zone by the
  finished candle. No number is new.
- **M-6, the paths.** Only the existing paths are used: `close_now`, the order sender's half close and `_move_stop`.
  Each counts only once IG confirms it, with the existing retries; a half close IG does not confirm is tried again
  after the next candle. Nothing widens a stop, moves a take profit or reopens. Every decision is recorded with
  `structure: <event>: <cause>`.
- **Tests:**
  - `tests/technical/test_regime_management.py`;
  - `tests/functional/test_regime_management_real_candles.py`, the 4–8 December examples and the engine replay with
    the switch off and on.

## Exhaustion and reversal by confirmed structure (Phase 6 of the market intelligence roadmap)

Behind `REGIME_EXHAUSTION` (off if left out; needs `MARKET_CONTEXT`). Owner's approval, 8 December 2026: P6-D1 to
P6-D6 (reports repository `phase6_exhaustion_reversal_design_20261208.md`).

**No predictive exhaustion (P6-D3).** There is no travel, ADR, count, divergence or projection threshold. The 4–6
December research found none that did better than its controls. Phase 6 acts only on structure that has confirmed it.

- **X-1, the 4-hour journey's confirmations** (`analyser/journey.py` `H4JourneyTracker`). The 4-hour journey gets the
  hourly journey's own rules, on the same code path:
  - arrival: the 3-pip touch, each a test, re-armed by a candle wholly clear of the zone;
  - continuation: 2 closes beyond the far edge, and the next Major zone becomes the destination;
  - rejection: 2 closes back beyond the near edge.

  It is stepped on every candle from the context's anchor. Its destination map is re-planned at each 4-hour close
  (the 4-hour layer's own cadence; about 45 s more start-up over a full week). Its direction and origin come from the
  4-hour layer; its condition class is not read. With the switch off, the 4-hour journey layer is the per-candle
  reading as before. Its events go to the change journal as layer "4-hour journey", and to the daily review when there
  are any.
  - **Admission** (`exhaustion_admission`, after A-1 to A-4, outside RANGING). While the 4-hour journey is at its
    destination (arrived, or rejected while the rejected zone is not yet behind price):
    - continuation in its direction waits until it continues through;
    - a rejection strategy against it is positioned by the Phase 4 band against that zone.
  - **Management** (`exhaustion_event`). A journey trade whose hourly journey has no destination takes the 4-hour
    journey's: arrival there gives M-2, and its rejection after entry gives M-3.
- **X-2, developing reversal** (`exhaustion_event`). When the hourly layer's developing reversal comes against an open
  journey trade after entry, the trade manager moves its stop to break-even once, only if the trade is in profit and
  the move is tighter. The confirmed reversal still closes the trade (M-4).
- **Tests:**
  - `tests/technical/test_regime_exhaustion.py`;
  - `tests/functional/test_regime_exhaustion_real_candles.py`, Friday 4 December and the 23 entries of 4–8 December,
    the same with Phase 6 on and off.

## The trend strategies independent of the market regime (P-TREND-IND)

Behind `TREND_STRATEGIES_INDEPENDENT` (off if left out). Owner's approval, 9 December 2026: C-1, with S-0 (the
5-minute state table unchanged).

- **Who:** slow grind, EMA pullback, breakout and Asian range breakout (`CONTINUATION_STRATEGIES` in
  `strategies/common.py`).
- **Admission:** `regime_admission()` returns "not applied" for them before any rule, so Phase 4's A-1 (RANGING) and
  A-3 (at a journey's destination) and Phase 6's X-1 (the 4-hour destination) never refuse them. The range trading
  corrections already apply only to the rejection strategies.
- **Management:** `trade_premise()` gives them no premise, so Phases 5 and 6 never half close, move to break-even or
  close them; their own exits are unchanged, and their saved state is as for any trade without a premise.
- **Unchanged:** `analyser/regime.py`, the Market Context, the range and rejection strategies' admission and
  management, RT-1 to RT-3, STP structural, the 5-minute state table, the direction rule, the order sender, and the
  account-wide risk, news and trading-hours controls. Off: exactly as before.
- **Tests:** `tests/technical/test_trend_strategies_independent.py`;
  `tests/functional/test_trend_strategies_independent_real_candles.py` (the 8 December ideas the regime refused).
