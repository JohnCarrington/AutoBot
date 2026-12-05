# Architecture coherence: remediation design (rev 2, decisions approved)

**Status, 5 December 2026: implementation preserved, not activated.** The owner recorded the decisions in `IMPLEMENTATION_REPORT.md` section 7. All four switches stay off, further architectural implementation and testing are suspended, and production remains on 6e50e66. No deployment is authorised.

**Rev 2, 4 December 2026.**
- The owner approved D-1 to D-7 as recommended, with two clarifications, CL-1 and CL-2 (`DECISION_REGISTER.md`).
- This revision builds them in.
- Implementation is not yet started: the plan is in `IMPLEMENTATION_PLAN.md`.

Owner's brief, 4 December 2026. This is a design only: nothing is implemented, deployed or switched.

- Baseline: production 6e50e66.
- The research queue stays suspended.
- The trend termination price projection and exhaustion measurement investigation continues separately.
- Evidence scripts are in this folder:
  - `hourly_phase.py`: hourly MACD, RSI 3 and Bollinger, using the bot's own `prices/indicators.py`;
  - `sells.py`: the evidence at each entry.
- Prices are on the sell price. 12925 means 1.2925. UK time is UTC.

## Summary

**The problem.** AutoBot has three analytical components and none of them owns the question "has this move run its course?":
- **The analyser** says which regime, on the 5-minute chart.
- **The STP planner** says where the structure is, on the 4-hour chart, and authorises 3 of the 10 strategies.
- **The STP forecaster** projects a destination, but its output is observe-only.

So the trend strategies sold at the forecaster's own target, while the planner's reachability rule stopped the bounce strategies from buying there.

**The proposal: one structural assessment, published by STP and read at the existing decision points.** It adds:
1. **One market phase, the same for every strategy:** HEALTHY, APPROACHING_EXHAUSTION, DESTINATION_REACHED, EXHAUSTED, CORRECTING, REVERSED.
   - It is built from STP's existing condition recipes (CONTINUATION, EXHAUSTION, CORRECTION_LIKELY, CORRECTION_ACTIVE, REVERSAL_RISK), applied on the hourly chart as well as the 4-hour, together with whether the projected destination has been reached.
   - **Reaching a destination suspends with-trend entries while continuation is assessed. It does not mean the trend is exhausted (CL-1).**
2. **A projected destination,** owned by the planner and held for the life of the impulse. The forecaster stops using "today's low so far" as a target.
3. **Turning areas:** counter-trend candidate zones found up to the trend's own destination, not only before the last 4-hour swing. This lets STP see support beyond the H4 extreme.

**The phase is read only where checks already happen:**
- **The STP alignment check (C2):** suspends with-trend entries in the phases listed in section 2. Separately, it checks each trade's own room to the destination against its own stop. That check is per trade and never sets the market phase (CL-2).
- **The slow-grind trend day:** its exemption from the RSI stretch check holds only while the phase is HEALTHY.
- **Stage B:** unchanged. It can now authorise counter-trend entries at turning areas.

No new strategy, no new gate and no new numerical threshold. The per-trade room comparison uses each strategy's existing stop (D-3, CL-2).

**What it would have done today** (section 6):
- refused the 09:29 sell at 12925.4 (−15.0);
- authorised the two 10:30 bounce BUYs in the 12912.6–12922.5 turning area;
- refused the overnight 01:08 sell (+8.7, a winner);
- **not** prevented the 07:40, 07:45 and 08:50 sells (−39.0). Those came in a leg that every existing measure showed as healthy, 24–28 pips above STP's destination.

The quality of the destination is the main limit: the result depends on D-1 (with a Moderate minimum the 09:29 sell would also have been allowed). That is where the separate investigation into trend termination price projection and exhaustion measurement may help (D-6).

## 1. Who decides what today (6e50e66)

| Component | Decides | Reads | Read by |
|---|---|---|---|
| **Market analyser** (`analyser/states.py`, `market_state.py`) | regime on 5m candles (ranging, emerging trend, trend, possible reversal, consolidation), its direction and trend type; which strategies may run (DESIGN 2.2) | 5m candles, levels, hourly context switches | strategies (`strategies/common.py allowed`), entry filters (rule 3 uses the state), trade manager (emerging ladder uses the state at open). Not read by STP |
| **STP planner** (`planner/assess.py`, `keeper.py`) | hourly: 4h direction (BEARISH/BULLISH), condition class, entry zone, Major destination, lifecycle of opportunities (WAITING / ACTIVE / BROKEN / completed) | 5m, 1h, 4h, 1d, 1w candles; level map (`levels/current.py`); 5m direction rule | Stage B (`stp/authorise.py`) and C2 (`stp/alignment.py`) through `current.json` opportunities |
| **STP forecaster** (`planner/technical.py`) | hourly: best opportunity (pullback / reversal), entry zone, stop, intermediate and extended targets, conditional alternatives | the planner's plan, H1 indicators, level map | dashboard only (observe only) |
| **Stage B** (`stp/authorise.py`) | Bollinger bounce, Bollinger bounce 5m and level reversal trade only at a live STP opportunity in their direction that their rejection candle reached. These trades bypass the analyser state, rules 1, 2b and 3, and safety rule 9 | STP opportunities | `Trading._place` |
| **C2 alignment** (`stp/alignment.py`) | every strategy: refused if the entry reaches or passes a live opposing STP zone not yet ended. Stage B-authorised trades exempt. Fails open when STP is stale | STP opportunities | `Trading._place` |
| **Entry filters** (`strategies/entry_filters.py`) | rule 1 hourly context; rule 2b RSI stretch (slow grind and breakouts exempt; off in the trend-day direction); rule 3 counter-trend tiring; EMA pullback S3/R3 | 5m and 1h indicators, analyser state, the slow-grind trend day | `Trading._place` |
| **Strategies** | the trigger: when, the entry price, the stop and the target | analyser state, candles, levels | engine |
| **Trade manager** (`trade_manager/manager.py`) | exits: scheduled close, broker stop, profit lock, trails, emerging ladder, take profit, range-trade level close | trade record, candles, analyser rejection part | order sender. Reads no STP |

**The inconsistencies today exposed:**
- **I-1. Destination unused.** STP's destination is never read by trading. Trend-following entries can open at or beyond STP's own target. The 09:29 sell at 12925.4 had 0.3 pips to the forecaster's 12925.1.
- **I-2. Two STP views of the destination.** The planner found no Major destination, so it made no SELL plan. The forecaster used Minor zones, including "today low (so far)". The 1.29251 "destination" was today's low, the target for a sell the forecaster would have entered 27 pips higher (12952.8–12964.4).
- **I-3. The reachability horizon looks backwards in extension.** For a counter-trend plan the horizon is the last 4-hour swing (`assess.py:294`). In a selloff, price is already below it, so no BUY zone can exist. The same gap disables C2 for sells: C2 has no BUY zone to refuse sells into.
- **I-4. Exhaustion is judged on 4h only and controls nothing.** The planner's condition class is a label. CONTINUATION was kept all morning because the 4-hour impulse was young.
- **I-5. The trend day lasts all day.** The slow-grind trend day starts once (06:00, from a 5.2-pip profit on a trade opened at 01:08). Its 2b exemption then lasts to 20:30, whatever happens.
- **I-6. No shared phase.** The analyser's trend end (the 100 EMA reclaim, consolidation) and STP's condition are never reconciled. Trend termination came at 11:35 from the analyser and at 13:00 from STP, both after the turn.

## 2. STP's structural assessment, read by every strategy

STP publishes one **market assessment** per run, identified by its time, in its existing `current.json`.
- It is written on every planner run and caught up on each 5-minute close by the tracker's existing catch-up.
- Every strategy reads the same assessment (CL-2).
- Decision records cite its time, so two ideas at the same moment are judged against the same assessment.

| Field | Content | Source (existing) |
|---|---|---|
| `direction` | BEARISH / BULLISH / INDETERMINATE | `direction()` |
| `impulse` | start swing, extreme so far, time | `condition()` facts |
| `destination` | the intermediate destination: the nearest zone of any class beyond the impulse, "so far" levels excluded (D-1); held for the impulse (D-2), with its projection time and status (pending / reached / replaced / invalidated) | the forecaster's existing target choice, moved into the planner |
| `termination_candidate` | the first zone in the chain that meets STP's counter-trend criteria: Moderate or better (D-4), reachable, with a Major counter-trend destination | the planner's existing counter-trend plan |
| `next_destination` | the next zone in the chain beyond the destination | as `destination` |
| `phase` | section 5, with its evidence | section 5 |
| `turning_areas` | counter-trend candidate zones (section 3) | `zones()`, `choose_zone()` |

**How it is read: no new gate.** It is read at the existing C2 call in `Trading._place`. Two separate things are checked there, in this order:
1. **Market phase (global, the same for every strategy).** A with-trend idea is suspended when the phase is APPROACHING_EXHAUSTION, DESTINATION_REACHED or EXHAUSTED, or (in the old direction) REVERSED.
   - Reason recorded, for example: "STP phase DESTINATION_REACHED (12912.6 reached 10:15): with-trend entries suspended pending the continuation assessment".
2. **Trade admission (per trade, CL-2).** In HEALTHY, CORRECTING and INDETERMINATE, a with-trend idea is refused when its own room is smaller than its own stop.
   - Room is measured from the entry to the near edge of the room reference: the destination while pending, else `next_destination`.
   - Reason recorded, for example: "room to STP destination 12912.6 is 12.8 pips, less than the slow grind's own 15-pip stop".
   - The same market can admit one strategy and refuse another: on 4 Dec at 09:29, a 12-pip-stop EMA pullback with 12.8 pips of room would have been admitted.
   - The result never changes the phase.

**Unchanged:**
- A counter-trend idea: Stage B decides for the gated strategies; the analyser state, rule 1 and rule 3 decide for the others.
- The existing C2 rule (no entry into an unresolved opposing zone). It now has turning areas to work with.
- Fail-open: stale STP refuses nothing here, as now.

**The destination is held, not re-derived (D-2):**
- Projected when an impulse is confirmed: a new extreme with CONTINUATION.
- Reached by STP's existing 3-pip touch rule. It then waits for the continuation assessment (section 5).
- Replaced by `next_destination` only when continuation is confirmed.
- Invalidated when the impulse ends (CORRECTING beyond the impulse start, or REVERSED).
- Today's high or low "so far" stays a level in the map. It is never a destination.

## 3. Turning areas beyond the H4 extremes

**The change is one parameter of `choose_zone`, the reachability horizon,** for a plan against the 4-hour direction (`relation_to_h4 = "against"`):

| | Now | Proposed |
|---|---|---|
| Counter-trend BUY in a BEARISH structure | zones above the last 4h swing low only (UNLIKELY below it) | zones from price down to and including the with-trend **destination** zone (and the extended destination when the first is reached) are eligible |
| With-trend plan | unchanged | unchanged |

**Everything else in the planner is unchanged:**
- Moderate or better class (D-4);
- the Major destination for the counter-trend plan (12989.9–13000 today);
- NEAR, PLAUSIBLE and EXTENDED;
- invalidation and lifecycle.

**STP can then publish a WAITING counter-trend opportunity at the turning area.** Stage B authorises a bounce only when the strategy's own rejection candle reaches it, as now.

**Not proposed now:**
- New level families, such as pivot midpoints or measured legs. They wait for the separate investigation into trend termination price projection and exhaustion measurement (D-6).
- A change to the 40-pip swing threshold. The 39.0-pip miss on 12951.5 no longer matters once the horizon is the destination.

## 4. Trend classifications reassessed continuously

**The slow-grind trend day keeps its start rule unchanged.** What changes is when it applies: its 2b exemption is checked on every idea, against the current phase:
- **Exemption applies:** the trend day is on, the idea is in its direction, and the phase is HEALTHY in that direction.
- **Exemption lapses:** the phase is anything else. Rule 2b then applies again.
- **Exemption returns:** if a new impulse makes the phase HEALTHY again.
- Each lapse and return is recorded in `decisions.jsonl` and shown on the dashboard.

The same principle covers the analyser:
- **The analyser keeps its states unchanged.** A "trend, slow grind" state still allows the slow grind and the EMA pullback (DESIGN 2.2). C2 suspends their entries while the phase is APPROACHING_EXHAUSTION, DESTINATION_REACHED or EXHAUSTED, and refuses an individual entry whose own room is smaller than its own stop.
- **The analyser decides which strategy family may trade. STP decides whether the move still has room.**
- No analyser rule changes.

## 5. One market phase: healthy, approaching exhaustion, destination reached, exhausted, correcting, reversed

**All of these are existing definitions.** "1h recipe" means STP's existing 4h recipe run on finished hourly candles, using the existing hourly swings and the same settings (`planner.macd_weakening_candles` 3, `indicators.rsi_lower_line` 30, `planner.no_new_extreme_hourly_candles` 3). "Tiring" is rule 3's existing hourly MACD definition.

**The phase is global.** It never depends on a strategy's stop or any other per-trade quantity (CL-2). It is worked out in this order of precedence, and the first that holds is the phase:

| # | Phase | Holds when | With-trend entries | Counter-trend entries |
|---|---|---|---|---|
| 1 | **REVERSED** | REVERSAL_RISK (4h MACD crossing or a daily break), or STP's 4h structure break of the last opposite swing (existing D-20 break) | old direction suspended; the new direction starts once STP confirms it | |
| 2 | **CORRECTING** | 4h CORRECTION_ACTIVE, or the analyser has ended the trend (trend to consolidation / 100 EMA reclaim) | as the analyser allows, with the per-trade room check | STP corrective-reversal opportunities (existing) |
| 3 | **EXHAUSTED** | the EXHAUSTION or CORRECTION_LIKELY recipe on 4h or 1h | **suspended** | as now; turning areas eligible |
| 4 | **DESTINATION_REACHED** | the held destination reached (touch rule) and continuation not yet confirmed | **suspended** (CL-1: not exhaustion) | as now; turning areas eligible |
| 5 | **APPROACHING_EXHAUSTION** | the hourly tiring test while the impulse is still making new extremes | **suspended** | as now |
| 6 | **HEALTHY** | 4h CONTINUATION with the held destination pending | allowed, with the per-trade room check | as now |
| 7 | INDETERMINATE | none of the above, or data not ready | per-trade room check only, if a destination exists | as now |

**Turning areas** (section 3) are published by the planner's existing two-way plan in every phase. The phase does not gate them.

**The continuation assessment after a destination is reached (CL-1)**

| What happens next | Evidence (existing rules) | Phase becomes | Destination |
|---|---|---|---|
| Momentum confirms through the zone | a confirmed close beyond the zone (existing zone-break rule, D-20) **and** the 1h CONTINUATION recipe | HEALTHY | `next_destination` becomes the destination |
| Momentum fails at the zone | the 1h or 4h EXHAUSTION / CORRECTION_LIKELY recipe | EXHAUSTED | held |
| Pause: neither | no confirmed break, no recipe | stays DESTINATION_REACHED | held |
| Price moves back away | CORRECTION_ACTIVE, or the analyser ends the trend | CORRECTING | held |

**Temporary correction or genuine exhaustion?** This is not predicted. Both suspend or limit with-trend entries until one of two things happens:
- the impulse resumes (a new extreme with CONTINUATION), which shows a correction: HEALTHY, with a new destination;
- the structure breaks, which shows a reversal: REVERSED.

**Why both location and momentum are needed** (`hourly_phase.py`):
- The 1h exhaustion recipe fired overnight, 3 Dec 22:00 to 4 Dec 04:00, near 12955–12960.
- Hourly momentum then rebuilt from 05:00 to 09:00: the histogram went −0.28 → −0.94 and RSI 3 fell to 3.7.
- The first hourly "tiring" bar came only at 11:00, after the low.
- In the morning leg, the per-trade room was the only warning before the losing sells.

## 6. Today under the proposal, using only what was known at each point

The destination and phase are as STP would hold them. They are worked out from the recorded planner and forecaster output and `hourly_phase.py`.

| Time | Known then | Phase (global) | Effect |
|---|---|---|---|
| 3 Dec 22:00–23:00 | held destination 12964.5 (daily S3, Minor; projected 3 Dec 04:00) reached by the 04:15 candle; continuation not confirmed; planner CORRECTION_ACTIVE since 18:00; hourly tiring (no 1h exhaustion) | **CORRECTING** (precedence 2 over 4) | *(corrected during implementation: FA_RESOLUTION.md)* |
| 01:08 slow grind SELL 12955.8 | destination 12964.5 reached, so the room reference is the next destination 12950 (zone 12938.7–12950 after the 00:00 rollover); room 5.8 < own stop 15 | CORRECTING | **refused per trade** (actual +8.7, a winner lost) |
| 05:35–06:00 | broke 12951.5 (previous day low, 2026 low); 06:00 planner CONTINUATION, a new impulse; destination 12912.6 (daily S2, Minor; D-1), next 12900; termination candidate 12869.9–12873.6 (Moderate) | **HEALTHY** | |
| trend day | the 01:08 trade does not exist, so no trend day at 06:00. The 07:45 slow grind is briefly +0.3 at 07:50 (buy low 12936.0), so the trend day starts about 07:50 | HEALTHY | 2b exemption applies (HEALTHY) |
| 07:10 Asian range breakout 12944.9 | room 32.3 ≥ 12 | HEALTHY | allowed (actual +5.0) |
| 07:40 EMA pullback 12936.8 | room 24.2 ≥ 12 (no trend day yet; RSI 3 61.3, so 2b passes anyway) | HEALTHY | allowed (actual −12.0) |
| 07:45 slow grind 12936.3 | room 23.7 ≥ 15 | HEALTHY | allowed (actual −15.0) |
| 08:50 EMA pullback 12940.9 | room 28.3 ≥ 12; trend day on and HEALTHY, so the 2b exemption applies (RSI 3 23.6) | HEALTHY | allowed (actual −12.0) |
| 09:15 Bollinger bounce BUY 12932.9 | rejection candle low 12922.5; the Moderate zone 12912.6 is not reached (the Minor 12925.1 is below the minimum class) | HEALTHY | still refused by Stage B |
| **09:29 slow grind SELL 12925.4** | room 12.8 < own stop 15. The global phase is unaffected: a 12-pip-stop strategy would have been admitted (CL-2) | HEALTHY | **refused per trade** (actual −15.0) |
| 10:00 | low 12917.3, 4.7 from 12912.6 (touch rule 3: still pending); the Moderate zone 12912.6–12922.5 becomes the termination candidate and a turning area; STP publishes a counter-trend BUY, WAITING, destination 12989.9–13000 | HEALTHY | |
| 10:30 Bollinger bounce BUY 12930.2 / bounce 5m 12931.2 | rejection candles 10:20 (low 12918.1) and 10:05 (low 12917.7) inside the zone | HEALTHY | **authorised by Stage B** |
| 11:35 | the analyser ends the trend (100 EMA reclaim) | **CORRECTING** | trend-day exemption lapses (recorded) |
| 12:00 | first hourly tiring bar (11:00) | CORRECTING (precedence) | |
| 13:00–14:17 | planner CORRECTION_ACTIVE; Non-Farm Payrolls rally; STP SELL 12989.9–13000 live | CORRECTING | the 14:17 STP-authorised bounce 5m SELL **unchanged** (actual −12.0) |

**DESTINATION_REACHED did not occur on 4 Dec.** The destination 12912.6 was missed by 4.7 pips. It is covered by synthetic acceptance tests.

**Today's trades under the proposal:**
- refused per trade: 09:29 (−15.0) and 01:08 (+8.7);
- added: the 10:30 bounce BUYs, outcome not evaluated;
- unchanged: 07:10, 07:40, 07:45, 08:50 and 14:17.

**The four morning losses and the 14:17 loss are not explained by exhaustion on any existing measure.** No threshold was added to catch them.

**How much depends on the destination.** With an external forecast's 12925 as the destination (pivot midpoints are not in the map; D-6), the room would have been 11.2 (07:40) and 10.7 (07:45), both under their own stops. That illustrates the dependence; it is not a proposal.

## Required changes (each behind its own switch, off if left out)

| # | File(s) | Change | Switch |
|---|---|---|---|
| C-1 | `planner/assess.py` | `condition()` takes the timeframe; run on 1h and 4h; combine into `phase` (section 5) with its evidence | `STP_TREND_PHASE` |
| C-2 | `planner/assess.py`, `planner/keeper.py` | held destination per impulse (`destination`, `reached`), published in `current.json`; the tracker catch-up marks reached on 5m closes (touch rule) | `STP_TREND_PHASE` |
| C-3 | `planner/assess.py` `choose_zone` | the counter-trend reachability horizon becomes the with-trend destination (section 3); turning areas published | `STP_TURNING_AREAS` |
| C-4 | `planner/technical.py` | targets taken from the planner's destination; "so far" levels never a target (observe-only kept) | `STP_TREND_PHASE` |
| C-5 | `stp/alignment.py` | with-trend suspension by the global phase, then the per-trade room check (section 2; CL-2); exemptions and fail-open unchanged | `STP_PHASE_ADMISSION` |
| C-6 | `strategies/entry_filters.py` | the trend-day 2b exemption applies only while phase = HEALTHY in its direction; lapse and return recorded | `TREND_DAY_FOLLOWS_PHASE` |
| C-7 | `trading/engine.py`, `records`, `dashboard` | every idea's decision record carries the phase, destination and room; dashboard shows the phase | reporting, no switch |

**Unchanged:**
- the analyser rules;
- the strategies;
- the Trade Manager. Phase-aware exits are a possible later step, not proposed (D-7).
- Stage B, the opposite-position rule, safety rules and execution integrity.

## Functional acceptance criteria and implementation plan

Superseded by `IMPLEMENTATION_PLAN.md` (rev 2), which keeps FA-01..FA-16 updated for CL-1 and CL-2 and adds the tests for them.

## Decisions

All approved by the owner on 4 December 2026, as recommended, with clarifications CL-1 and CL-2. See `DECISION_REGISTER.md`. Options and implications are in `DECISIONS.md`.
