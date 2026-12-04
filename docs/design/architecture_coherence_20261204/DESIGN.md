# Architecture coherence: remediation design (for approval)

Owner's brief, 4 December 2026. This is a design only: nothing is implemented, deployed or switched.

- Baseline: production 6e50e66.
- The research queue stays suspended.
- The PIA First methodology work continues separately and is waiting for the owner's forecast library.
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
1. **A trend phase:** HEALTHY → APPROACHING EXHAUSTION → EXHAUSTED → CORRECTING → REVERSED. It is built from STP's existing condition recipes (CONTINUATION, EXHAUSTION, CORRECTION_LIKELY, CORRECTION_ACTIVE, REVERSAL_RISK). These are applied to the hourly chart as well as the 4-hour, and combined with where price is against the projected destination.
2. **A projected destination,** owned by the planner and held for the life of the impulse. The forecaster stops using "today's low so far" as a target.
3. **Turning areas:** counter-trend candidate zones found up to the trend's own destination, not only before the last 4-hour swing. This lets STP see support beyond the H4 extreme.

**The phase is read only where checks already happen:**
- **The STP alignment check (C2):** stop with-trend entries once the trend is approaching exhaustion.
- **The slow-grind trend day:** its exemption from the RSI stretch check holds only while the phase is HEALTHY.
- **Stage B:** unchanged. It can now authorise counter-trend entries at turning areas.

No new strategy, no new gate and no new numerical threshold. The one new comparison, room to the destination against the strategy's own stop, uses each strategy's existing stop (decision D-3).

**What it would have done today** (section 6):
- refused the 09:29 sell at 12925.4 (−15.0);
- authorised the two 10:30 bounce BUYs in the 12912.6–12922.5 turning area;
- refused the overnight 01:08 sell (+8.7, a winner);
- **not** prevented the 07:40, 07:45 and 08:50 sells (−39.0). Those came in a leg that every existing measure showed as healthy, 24–28 pips above STP's destination.

The quality of the destination is the main limit: the result depends on D-1 (with a Moderate minimum the 09:29 sell would also have been allowed). That is where the PIA First work may help (D-6).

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
| **Trade manager** (`trade_manager/manager.py`) | exits: scheduled close, IG stop, profit lock, trails, emerging ladder, take profit, range-trade level close | trade record, candles, analyser rejection part | order sender. Reads no STP |

**The inconsistencies today exposed:**
- **I-1. Destination unused.** STP's destination is never read by trading. Trend-following entries can open at or beyond STP's own target. The 09:29 sell at 12925.4 had 0.3 pips to the forecaster's 12925.1.
- **I-2. Two STP views of the destination.** The planner found no Major destination, so it made no SELL plan. The forecaster used Minor zones, including "today low (so far)". The 1.29251 "destination" was today's low, the target for a sell the forecaster would have entered 27 pips higher (12952.8–12964.4).
- **I-3. The reachability horizon looks backwards in extension.** For a counter-trend plan the horizon is the last 4-hour swing (`assess.py:294`). In a selloff, price is already below it, so no BUY zone can exist. The same gap disables C2 for sells: C2 has no BUY zone to refuse sells into.
- **I-4. Exhaustion is judged on 4h only and controls nothing.** The planner's condition class is a label. CONTINUATION was kept all morning because the 4-hour impulse was young.
- **I-5. The trend day lasts all day.** The slow-grind trend day starts once (06:00, from a 5.2-pip profit on a trade opened at 01:08). Its 2b exemption then lasts to 20:30, whatever happens.
- **I-6. No shared phase.** The analyser's trend end (the 100 EMA reclaim, consolidation) and STP's condition are never reconciled. Trend termination came at 11:35 from the analyser and at 13:00 from STP, both after the turn.

## 2. STP's structural assessment, read by every strategy

STP publishes one **structural assessment** in its existing `current.json`, written on every planner run and caught up on each 5-minute close by the tracker's existing catch-up. It holds:

| Field | Content | Source (existing) |
|---|---|---|
| `direction` | BEARISH / BULLISH / INDETERMINATE | `direction()` |
| `impulse` | start swing, extreme so far, time | `condition()` facts |
| `destination` | the projected zone for the current impulse, its class and levels, and whether it has been reached (STP's 3-pip touch rule) | the forecaster's existing target choice (the nearest zone beyond the impulse, any class), with "so far" levels excluded (D-1) |
| `phase` | HEALTHY / APPROACHING_EXHAUSTION / EXHAUSTED / CORRECTING / REVERSED, with its evidence | section 5 |
| `turning_areas` | counter-trend candidate zones (section 3) | `zones()`, `choose_zone()` |

**How it is read: no new gate.** It is read at the existing C2 call in `Trading._place`, which becomes the structural admission check. The rules are:
- **A with-trend idea, from any strategy:**
  - refused when the phase is APPROACHING_EXHAUSTION or EXHAUSTED;
  - refused when its own room to the destination (entry to the near edge of the destination zone) is smaller than its own stop (D-3).
  - Reason recorded, for example: "STP destination 12912.6 is 12.8 pips away, less than the slow grind's own 15-pip stop: the move is approaching exhaustion".
- **A counter-trend idea:** unchanged. Stage B decides for the gated strategies; the analyser state, rule 1 and rule 3 decide for the others.
- **The existing C2 rule** (no entry into an unresolved opposing zone) stays as it is. It now has turning areas to work with.
- **Fail-open stays.** Stale STP refuses nothing here, as now.

**The destination is held, not re-derived (D-2).**
- Projected when an impulse is confirmed (a new extreme with CONTINUATION).
- Kept until it is reached (touch rule), the impulse is invalidated, or a new impulse begins: a new extreme beyond the destination with CONTINUATION, giving a new projection.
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
- New level families, such as pivot midpoints or measured legs. They wait for the PIA First research (D-6).
- A change to the 40-pip swing threshold. The 39.0-pip miss on 12951.5 no longer matters once the horizon is the destination.

## 4. Trend classifications reassessed continuously

**The slow-grind trend day keeps its start rule unchanged.** What changes is when it applies: its 2b exemption is checked on every idea, against the current phase:
- **Exemption applies:** the trend day is on, the idea is in its direction, and the phase is HEALTHY in that direction.
- **Exemption lapses:** the phase is anything else. Rule 2b then applies again.
- **Exemption returns:** if a new impulse makes the phase HEALTHY again.
- Each lapse and return is recorded in `decisions.jsonl` and shown on the dashboard.

The same principle covers the analyser:
- **The analyser keeps its states unchanged.** A "trend, slow grind" state still allows the slow grind and the EMA pullback (DESIGN 2.2). C2 refuses their entries while the phase says the trend is approaching exhaustion or exhausted.
- **The analyser decides which strategy family may trade. STP decides whether the move still has room.**
- No analyser rule changes.

## 5. Healthy, approaching exhaustion, exhaustion and confirmed reversal

**All of these are existing definitions.** "1h recipe" means STP's existing 4h recipe run on finished hourly candles with the same settings (`planner.macd_weakening_candles` 3, `indicators.rsi_lower_line` 30, `planner.no_new_extreme_hourly_candles` 3).

| Phase | Enters when (any) | Leaves when | With-trend entries | Counter-trend entries |
|---|---|---|---|---|
| **HEALTHY** | a new impulse extreme with CONTINUATION (4h), and the destination is ahead | any condition below | allowed (room ≥ own stop) | as now (Stage B / rule 3) |
| **APPROACHING EXHAUSTION** | the room to the destination is smaller than the strategy's own stop (D-3); or the hourly rule 3 "tiring" test is true while new extremes still print | a new impulse beyond the destination with CONTINUATION (back to HEALTHY), or a condition below | **refused** | Stage B at turning areas |
| **EXHAUSTED** | the destination is reached (touch rule); or the EXHAUSTION or CORRECTION_LIKELY recipe holds on 1h or 4h | a new impulse (HEALTHY), or a condition below | **refused** | Stage B at turning areas |
| **CORRECTING** | CORRECTION_ACTIVE (4h planner); or the analyser has ended the trend (100 EMA reclaim / consolidation) | the impulse resumes with a new extreme and CONTINUATION (HEALTHY), or REVERSED | as the analyser allows; C2 as now | STP corrective-reversal opportunities (existing) |
| **REVERSED** | REVERSAL_RISK (4h MACD crossing, or a daily break); or STP's 4h structure break of the last opposite swing (existing D-20 break) | a new structure in the other direction | the old direction refused; the new direction starts at HEALTHY once STP confirms | |

**Why both location and momentum are needed** (`hourly_phase.py`):
- The 1h exhaustion recipe fired overnight, 3 Dec 22:00 to 4 Dec 04:00, near 12955–12960.
- Hourly momentum then rebuilt from 05:00 to 09:00: the histogram went −0.28 → −0.94 and RSI 3 fell to 3.7. So momentum alone showed the morning leg as healthy.
- The first hourly "tiring" bar came only at 11:00, after the low.
- The warning in that leg was location: the move reaching STP's destination. That is also how PIA First placed its 06:13 buy, as a limit order at a level calculated in advance.

## 6. Today under the proposal, using only what was known at each point

The destination and the phase are as STP would hold them. The phase is worked out from the recorded planner and forecaster output and `hourly_phase.py`.

| Time | Known then | Phase / destination | Effect |
|---|---|---|---|
| 3 Dec 22:00–23:00 | 1h recipe EXHAUSTION at a new low of 12958.6; planner: "primary destination 12960.3 already reached" | **EXHAUSTED** (3 Dec leg) | |
| 01:08 slow grind SELL 12955.8 | forecaster destination 12950 (Moderate zone 12938.7–12950); room 5.8 < stop 15; planner CORRECTION_ACTIVE | CORRECTING (after EXHAUSTED) | **refused** (actual +8.7, a winner lost) |
| 05:35–06:00 | broke 12951.5 (previous day low, 2026 low); 06:00 planner CONTINUATION; forecaster destination 12912.6 (daily S2); hourly momentum rebuilding | **HEALTHY**, destination 12912.6 (Minor zone; D-1) | the trend day starts at 06:00; its 2b exemption applies (HEALTHY) |
| 07:10 Asian range breakout 12944.9 | room 32.3 ≥ 12 | HEALTHY | allowed (actual +5.0) |
| 07:40 EMA pullback 12936.8 | room 24.2 ≥ 12; 1h histogram falling (not tiring) | HEALTHY | allowed (actual −12.0) |
| 07:45 slow grind 12936.3 | room 23.7 ≥ 15 | HEALTHY | allowed (actual −15.0) |
| 08:50 EMA pullback 12940.9 | destination held at 12912.6 (D-2); room 28.3 ≥ 12; still HEALTHY, so the 2b exemption still applies (RSI 3 23.6) | HEALTHY | allowed (actual −12.0). Under the forecaster's moving target (12931.8), room 9.1 < 12 would have refused it (D-2) |
| 09:15 Bollinger bounce BUY 12932.9 | rejection candle 09:00 (low 12922.5); the turning area at 09:00 holds only Minor levels near 12925 (below the minimum Moderate class) and the Moderate 12912.6 zone (7 pips away) | HEALTHY | still refused by Stage B |
| **09:29 slow grind SELL 12925.4** | room to 12912.6 = 12.8 < own stop 15 | **APPROACHING EXHAUSTION** (for this strategy) | **refused** (actual −15.0) |
| 10:00 | 1h low 12917.3, within 4.7 of the destination (touch rule 3: not reached); turning area: Moderate zone 12912.6–12922.5 eligible (section 3); counter-trend Major destination 12989.9–13000 exists | APPROACHING; STP publishes a counter-trend BUY opportunity, WAITING | |
| 10:30 Bollinger bounce BUY 12930.2 / bounce 5m 12931.2 | rejection candles 10:20 (low 12918.1) and 10:05 (low 12917.7) inside the zone | | **authorised by Stage B** (rule 3 bypassed, as approved in OD-05) |
| 11:00 (closes 12:00) | first hourly "tiring" bar; 11:35 analyser trend ended | **CORRECTING** | with-trend sells as the analyser allows |
| 13:00–14:17 | planner CORRECTION_ACTIVE; Non-Farm Payrolls rally to 13006.9; STP SELL 12989.9–13000 live | CORRECTING | the 14:17 STP-authorised bounce 5m SELL is **unchanged** (actual −12.0) |

**Today's trades under the proposal:**
- refused: 09:29 (−15.0) and 01:08 (+8.7);
- added: the 10:30 bounce BUYs, outcome not evaluated (no profitability test was requested);
- unchanged: 07:10, 07:40, 07:45, 08:50 and 14:17.

**The four losing morning sells and the 14:17 sell are not explained by exhaustion on any existing measure.** No numerical threshold was added to catch them.

**How much depends on the destination.** With PIA's 12925 as the destination (pivot midpoints are not in our level map; D-6), the room would have been 11.2 (07:40) and 10.7 (07:45), both under their own stops. That illustrates the dependence; it is not a proposal.

## Required changes (each behind its own switch, off if left out)

| # | File(s) | Change | Switch |
|---|---|---|---|
| C-1 | `planner/assess.py` | `condition()` takes the timeframe; run on 1h and 4h; combine into `phase` (section 5) with its evidence | `STP_TREND_PHASE` |
| C-2 | `planner/assess.py`, `planner/keeper.py` | held destination per impulse (`destination`, `reached`), published in `current.json`; the tracker catch-up marks reached on 5m closes (touch rule) | `STP_TREND_PHASE` |
| C-3 | `planner/assess.py` `choose_zone` | the counter-trend reachability horizon becomes the with-trend destination (section 3); turning areas published | `STP_TURNING_AREAS` |
| C-4 | `planner/technical.py` | targets taken from the planner's destination; "so far" levels never a target (observe-only kept) | `STP_TREND_PHASE` |
| C-5 | `stp/alignment.py` | with-trend refusal on phase / room (section 2); exemptions and fail-open unchanged | `STP_PHASE_ADMISSION` |
| C-6 | `strategies/entry_filters.py` | the trend-day 2b exemption applies only while phase = HEALTHY in its direction; lapse and return recorded | `TREND_DAY_FOLLOWS_PHASE` |
| C-7 | `trading/engine.py`, `records`, `dashboard` | every idea's decision record carries the phase, destination and room; dashboard shows the phase | reporting, no switch |

**Unchanged:**
- the analyser rules;
- the strategies;
- the Trade Manager. Phase-aware exits are a possible later step, not proposed (D-7).
- Stage B, the opposite-position rule, safety rules and execution integrity.

## Functional acceptance criteria

**On the 4 December recorded data, decision records only, no profitability.**

| ID | Expected result |
|---|---|
| FA-01 | At 06:00 the assessment shows BEARISH, phase HEALTHY, destination 12912.6 (daily S2, Minor zone), not reached |
| FA-02 | 3 Dec 22:00 and 23:00: phase EXHAUSTED, evidence "1h EXHAUSTION recipe" and "primary destination reached" |
| FA-03 | 01:08 slow grind SELL refused: "room 5.8 < own stop 15" |
| FA-04 | 07:10, 07:40, 07:45 and 08:50 sells allowed, with the room recorded (32.3, 24.2, 23.7, 28.3) |
| FA-05 | **09:29 slow grind SELL refused: "STP destination 12912.6 is 12.8 pips away, less than its own 15-pip stop"** |
| FA-06 | 10:00: STP publishes a counter-trend BUY WAITING at 12912.6–12922.5, with destination 12989.9–13000 |
| FA-07 | 10:30 Bollinger bounce BUY and bounce 5m BUY authorised by Stage B; 09:15 still refused (zone not reached) |
| FA-08 | Trend day: the 2b exemption applies 06:00–09:29 (HEALTHY), lapses when the phase leaves HEALTHY, and each change is recorded |
| FA-09 | The forecaster's 08:00 and 09:00 targets are the held destination 12912.6, not "today low (so far)" |
| FA-10 | The 14:17 STP-authorised SELL is unchanged |

**General criteria:**

| ID | Expected result |
|---|---|
| FA-11 | Mirror cases: BULLISH, a buy with too little room to the destination is refused; a sell at a turning area above the high is authorised |
| FA-12 | A new impulse beyond a reached destination with CONTINUATION returns the phase to HEALTHY, with a new destination |
| FA-13 | STP stale or missing: nothing refused by C-5, recorded "not checked" (fail-open, as C2) |
| FA-14 | No look-ahead: unfinished hourly or 4h candles never used; the destination is fixed at projection time |
| FA-15 | All switches off: the engine replay of 23 Nov–4 Dec is byte-identical to 6e50e66 |
| FA-16 | The full test suite passes; failing-first tests for FA-03, FA-05, FA-06, FA-08 and FA-09 fail on 6e50e66 |

## Decisions for the owner

Each decision is set out with its options, recommendation and implications in `DECISIONS.md` (4 Dec, later). There, D-1's recommendation is refined to option D: an intermediate destination of any class, plus a Moderate-or-better termination candidate.

| ID | Question | Recommendation |
|---|---|---|
| D-1 | Who owns the destination, and what minimum class does it need? Options: the planner (Major only: none existed today); the forecaster's rule (any class: daily S2 12912.6, Minor, at 06:00); Moderate or better (12869.9–12873.6 at 06:00) | One projection computed in the planner with the forecaster's existing any-class rule, excluding "so far" levels. **With a Moderate minimum, 09:29 would not have been refused** (room 51.8) |
| D-2 | Is the destination held per impulse, or re-derived every hour? | Held (re-derivation re-anchored it to today's low) |
| D-3 | What counts as "approaching": room smaller than the strategy's own stop, or only the destination touched? | Room smaller than own stop (touch-only would not have refused 09:29) |
| D-4 | Minimum class for a turning area | The existing Moderate |
| D-5 | Does the phase also lift the trend day's 2b exemption (C-6)? | Yes |
| D-6 | Add level families (pivot midpoints, measured legs) to the map? | Not now; decide after the PIA First research |
| D-7 | Phase-aware exits in the Trade Manager | Out of scope now |

After approval, implementation would follow the established practice:
1. an isolated branch from 6e50e66;
2. failing-first tests;
3. switches off;
4. independent review;
5. separate deployment approval.
