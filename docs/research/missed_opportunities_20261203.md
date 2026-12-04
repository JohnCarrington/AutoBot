# Missed opportunities across existing strategies: what the admission rules refused, and what it cost or saved (3 December 2026)

Owner's brief, 3 December 2026. Evidence only: no rule, strategy, stop, management or production setting was changed.
Baseline: production `6e50e66` with production's own switches. That means C1, C2, P1, P3 and Option A on, and P2 off.

**Status: CLOSED. The owner recorded a decision on 4 December 2026; see Decision at the end.**

## Summary

* **The admission rules refused 1,824 of the 1,878 ideas the strategies produced** (23 Nov–2 Dec). After
  deduplication and overlap handling there are 448 executable refused setups. Simulated with each strategy's own entry,
  stop and trade management, they make **169 winners, 279 losers, −820.5 pips, profit factor 0.66**. Taken together,
  the rules avoided far more loss than profit.
* **Rules that clearly protect, when they are the only refusing rule:**

  | Rule | Trades | W/L | Net pips | PF |
  |---|---:|---:|---:|---:|
  | C2 alignment | 15 | 3/12 | **−129.7** | 0.11 |
  | Analyser state | 67 | 29/38 | **−95.0** | 0.72 |
  | Option A | 12 | 0/12 | **−89.5** | 0.00 |
  | Trading hours | 30 | 10/20 | **−48.3** | 0.65 |

  Counter-trend tiring, counted with the other rules it shares, refused 48 setups worth −380.8 (8 winners).
* **Three rules show small positive figures when they are the only refusing rule, but none is a missed
  opportunity:**
  * **One trade per strategy (+77.5, 11 trades):** every winner is a second trade by the same strategy on the same move,
    while its first trade was already open and winning (mainly 23–24 Nov). That is double size on one move, not a
    separate opportunity.
  * **STP Stage B (+38.3, 26 trades, PF 1.44):** mostly 5m bounces during trends that trend strategies were already
    trading.
  * **One trade per signal (+39.5, 41 trades, PF 1.23, drawdown 101.7):** close to flat, with a deep drawdown.
* **No admission rule is shown to be unnecessarily restrictive.** One point is worth a focused look: the **level
  reversal never traded** in the period. When it shares a signal with the 5m bounce, the bounce takes the signal first.
  On the 8 signals both strategies took, the level reversal would have made +80.9 against the bounce's +37.4. That is
  a question of which strategy gets the signal, not of relaxing a rule, and 8 signals is far too few to act on.
* **Recommendation: keep every admission rule.**
  * Optionally, observe the bounce/level-reversal signal priority on a longer sample.
  * Nothing to implement.

## Method

1. **Source:** the approved replay setup (23 Nov–2 Dec 2026, same data snapshot, STP rebuilt from its journal).
   * The sandbox was built from production's own `.env` switches: the Option A replay's switches plus an explicit
     `ANALYSER_CONSOLIDATION_ENDS_ON_BREAKOUT=off`, which is its default.
   * The safeguards applied: capped user scope (MemoryMax 600M, no swap, CPU and IO weight 1, nice 19), the
     memory/candle watchdog, and the network and write guard.
   * It ran 20:51–21:31 UTC, and the watchdog never acted.
2. **Shadow audit.** The harness wraps the replay with a read-only hook. Every time the engine records an idea, the
   hook evaluates every admission gate for that idea against the replay's real book at that moment:
   * the strategy's own checks (`blocked_by`);
   * STP Stage B (`authorise`);
   * C2 (`alignment.check`);
   * the entry filters;
   * the safety rules (`decide`, with the real open trades, used signals and funds).

   It also records the order stop and the candle's spread. The audited replay reproduced the approved Option A replay
   exactly (50 of 50 trades, +354.2), so the hook changed nothing.
3. **Executable setups.** A strategy records an idea only when its entry is reached on a candle under its own rules. So
   every idea is an executable trade under the strategy's rules, not a favourable move picked afterwards.
4. **Simulation.** Each refused setup is run through the bot's own exit code from its entry candle:
   * trade-manager plan and step, the candle trail, the emerging ladder and level-rejection triggers;
   * its own order stop (the level reversal's structural stop where it applies) and the strategy's take-profit;
   * filled as the replay fills: sells at the entry, buys at the entry plus the candle's spread.

   **Check:** re-simulating the replay's own 50 trades matches 49 within 1 pip (net +364.3 against +354.2). The one
   difference is an Asian range breakout (+15.1 against +5.0).
5. **Deduplication and overlap.**
   * Per strategy and direction, ideas are taken in time order. While a simulated trade is open, later ideas of the
     same strategy and direction count as the same opportunity and are skipped (the per-strategy limit would refuse
     them anyway).
   * Overlap with the real book is built in, because the gates were judged against the replay's real open trades.
6. **Attribution.**
   * **"Sole":** the only gate refusing the setup, so removing that one rule alone would have opened it. This is each
     rule's own net impact.
   * **"Inclusive":** setups the rule refused alone or with others. Inclusive figures are not additive.
   * **Signs:** a negative net means the rule avoided that loss. A positive net means it prevented that profit.

## 1–2. Which setups were refused, and by which rules

1,878 ideas: 1,824 refused by at least one gate, 54 passed every gate. 49 of those 54 opened; the other 5 were second
tries on the same candle. Most refused ideas met more than one gate. The most common combinations, deduplicated:

| Gates | Trades | W/L | Net |
|---|---:|---:|---:|
| analyser state only | 67 | 29/38 | −95.0 |
| one trade per signal only | 41 | 17/24 | +39.5 |
| Option A + analyser state | 38 | 10/28 | −197.6 |
| trading hours only | 30 | 10/20 | −48.3 |
| trading hours + analyser state | 28 | 8/20 | −106.6 |
| STP Stage B only | 26 | 16/9/1 | +38.3 |
| C2 + analyser state | 25 | 12/13 | −35.3 |
| STP Stage B + RSI stretch | 23 | 11/12 | +127.1 |
| STP Stage B + counter-trend tiring + Option A | 16 | 1/15 | −166.9 |
| C2 only | 15 | 3/12 | −129.7 |

## 3–4. Net trading impact of each admission rule

**Sole blocker.** Each row is the setups that rule alone refused, simulated.

| Admission rule | Trades | W / L / BE | Win % | Net pips | PF | Max DD | Winners prevented | Losses avoided |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| C2 STP alignment | 15 | 3 / 12 / 0 | 20.0 | **−129.7** | 0.11 | 129.7 | 15.5 | 145.2 |
| Analyser state (strategy) | 67 | 29 / 38 / 0 | 43.3 | **−95.0** | 0.72 | 162.7 | 246.0 | 340.9 |
| Option A (opposite open position) | 12 | 0 / 12 / 0 | 0.0 | **−89.5** | 0.00 | 89.5 | 0.0 | 89.5 |
| Trading hours 06:00–20:30 UK | 30 | 10 / 20 / 0 | 33.3 | **−48.3** | 0.65 | 55.7 | 90.8 | 139.1 |
| Entry filter: RSI stretch | 1 | 0 / 1 / 0 | 0.0 | −12.0 | 0.00 | 12.0 | 0.0 | 12.0 |
| Entry filter: counter-trend tiring | 4 | 2 / 2 / 0 | 50.0 | −9.2 | 0.66 | 21.3 | 17.5 | 26.7 |
| Strategy trend-direction rule | 1 | 1 / 0 / 0 | 100 | +3.1 | – | 0.0 | 3.1 | 0.0 |
| Entry filter: EMA pullback R3/S3 | 3 | 1 / 2 / 0 | 33.3 | +6.0 | 1.25 | 24.0 | 30.0 | 24.0 |
| STP Stage B (no authorisation) | 26 | 16 / 9 / 1 | 61.5 | +38.3 | 1.44 | 35.4 | 125.8 | 87.5 |
| One trade per signal | 41 | 17 / 24 / 0 | 41.5 | +39.5 | 1.23 | 101.7 | 214.3 | 174.8 |
| One trade per strategy / direction | 11 | 8 / 3 / 0 | 72.7 | +77.5 | 2.85 | 15.0 | 119.5 | 42.0 |

**Inclusive.** Setups the rule refused, alone or with other rules. Not additive.

| Admission rule | Trades | W / L | Net pips | PF | Max DD |
|---|---:|---|---:|---:|---:|
| Option A | 109 | 22 / 87 | −699.2 | 0.14 | 699.2 |
| Analyser state | 253 | 92 / 161 | −606.5 | 0.55 | 665.5 |
| Counter-trend tiring | 48 | 8 / 40 | −380.8 | 0.08 | 397.0 |
| C2 alignment | 158 | 57 / 101 | −377.9 | 0.57 | 464.3 |
| RSI stretch | 132 | 48 / 84 | −278.5 | 0.61 | 423.9 |
| Trading hours | 123 | 42 / 81 | −277.7 | 0.55 | 331.8 |
| STP Stage B | 160 | 62 / 98 | −257.9 | 0.70 | 325.1 |
| EMA pullback R3/S3 | 10 | 2 / 8 | −56.0 | 0.42 | 86.0 |
| One trade per signal | 71 | 30 / 41 | +5.4 | 1.02 | 139.2 |
| Strategy trend-direction rule | 3 | 3 / 0 | +33.1 | – | 0.0 |
| One trade per strategy | 37 | 23 / 14 | +160.8 | 2.40 | 34.4 |
| Hourly context filter | 21 | 16 / 5 | +195.1 | 5.61 | 20.8 |

**The hourly context filter is never the sole blocker.** Every idea it refused was also refused by another gate, mostly STP
Stage B and/or C2, otherwise the strategy's own check, trading hours or one trade per strategy. So removing it alone
opens none of them. The small session-specific time rules
(slow-grind and EMA-pullback rollover/evening/Friday windows, once a day) refused 1–11 setups each, and none of them
on their own.

### What the positive figures really are

* **One trade per strategy (+77.5).** All 11 sole setups opened while a real trade of the same strategy and direction
  was already open on the same move:
  * 23 Nov: slow grind ×3, EMA pullback;
  * 24 Nov: EMA pullback ×3;
  * 25 Nov, 30 Nov and 1 Dec: slow grind;
  * 1 Dec: EMA pullback.

  The result is a second unit of exposure on moves the bot was already trading, concentrated on two trend days. It is
  not an opportunity the bot missed, and it doubles the risk when the move fails (23 Nov 16:15 and 30 Nov 16:30, −15
  each).
* **STP Stage B (+38.3).** 21 of the 26 are 5m bounces (+19.8) and 5 are level reversals (+18.5).
  * Most opened during trends that slow grind, EMA pullback or breakout were already trading.
  * The largest winners were +15.4 and +12.9.
  * It is small and within chance for 26 trades. Its inclusive figure (−257.9 over 160) shows STP Stage B is
    protective overall.
* **One trade per signal (+39.5, drawdown 101.7).** For the 5m bounce, the rule is flat (−3.2 over 25). The positive
  part is the level reversal (+44.2 over 14): see section 5. This is consistent with the owner's 3 December decision
  to retain one trade per signal.

## Results by strategy

| Strategy | Actual trades (replay) | Refused setups, any gate | Refused by one gate only | Notes |
|---|---|---|---|---|
| Slow grind | 14, +112.1 | 57, 28/29, −50.6 | 34, −14.6 | analyser state −16.2; C2 −29.5; one per strategy +18.1 (same-move second trades) |
| EMA pullback | 4, +70.6 | 38, 11/27, −126.4 | 23, −54.4 | analyser state (trend only) −67.2; C2 −28.6; Option A −24.0; one per strategy +59.4 (same-move second trades) |
| Bollinger bounce 5m | 17, +42.6 | 174, 63/111, −238.5 | 72, −75.0 | trading hours −45.4; Option A −36.0; signal −3.2; STP +19.8 |
| Breakout | 5, +42.0 | 9, 0/9, −54.0 | 6, −36.0 | every refused setup lost |
| Session sweep | 3, +51.7 | 12, 4/8, −56.3 | 8, −72.0 | C2 −35.6; counter-trend tiring −9.2 |
| Asian range breakout | 3, +24.5 | 2, 0/2, −24.0 | 2, −24.0 | C2 |
| Bollinger bounce (hourly) | 4, +10.7 | 13, 2/11, −109.5 | 4, −25.5 | |
| Level reversal | **0** | 45, 18/27, −42.1 | 22, +45.1 | signal +44.2 (shared with the 5m bounce); trading hours +45.1 (5 night trades); STP +18.5 |
| Range trade | **0** | 96, 43/53, −95.1 | 31, +19.5 (PF 1.20) | all refused by analyser state outside *ranging* |
| New York open reversal | 0 | 2, 0/2, −24.0 | 0 | |

## 5. Is any admission rule unnecessarily restrictive, or stopping a strategy from trading what it was designed for?

* **Strongly protective; keep:**
  * C2 alignment, Option A and the analyser state;
  * counter-trend tiring, which shares its refusals with STP Stage B and Option A (−380.8 inclusive);
  * trading hours, overall.
* **Range trade (no trades): restrictive by design, not unnecessarily.**
  * The analyser was *ranging* 18 times in the period, but the range trade's ideas all fell in trend, emerging-trend or
    consolidation states, where by design it does not trade.
  * Letting it trade in those states would make +19.5 over 31 trades (PF 1.20, drawdown 36.9). That is against its
    design and too thin to argue for.
* **Level reversal (no trades): the one point worth watching.**
  * The level reversal and the 5m bounce trade the same level rejection. The bounce is tried first on the candle and
    takes the signal, and one trade per signal then refuses the level reversal (44 ideas refused for that reason
    alone).
  * On the **8 signals where both had a setup**, the level reversal (take-profit 20, structural stop) would have made
    **+80.9** against the 5m bounce's **+37.4**: 23 Nov 12:40, 25 Nov 06:05, 26 Nov 06:00/07:10, 26 Nov 11:40,
    30 Nov 06:25, 30 Nov 09:25, 2 Dec 06:20.
  * On 6 more refused level-reversal signals with no 5m bounce trade to compare against, it loses −36.7.
  * This does not argue for relaxing one trade per signal. It raises which strategy should take a shared signal, and
    8 signals in 8 days is far too few.
* **Trading hours and the level reversal:** 5 night setups refused only by the hours rule made +45.1. The same rule
  avoided −45.4 on 5m bounces and −24.0 on breakouts. Overall the rule protects (−48.3 sole).
* **Conclusion:** no admission rule is shown to stop a strategy from capturing the opportunity it was designed for in
  a way that costs the account.

## Recommendations

1. **Keep every admission rule as it is.** Taken together, the refused setups lose −820.5 pips (PF 0.66). The rules
   that refuse most (C2, Option A, analyser state, trading hours, counter-trend tiring) avoid clear losses.
2. **Do not treat one trade per strategy, STP Stage B or one trade per signal as missed profit.**
   * Their positive sole figures are same-move second trades, or small and within chance.
   * They come with deeper drawdowns than they earn (one trade per signal: drawdown 101.7 for +39.5).
3. **Optional follow-up, evidence only: signal priority between the 5m bounce and the level reversal.**
   * Gather a longer sample (live records and replays) before anything is proposed.
   * Judge it as a substitution on the same signals, with one trade per signal kept.
4. **No change for the range trade.**

## Limits

* **Short window:** 8 trading days (23 Nov–2 Dec 2026), one data snapshot.
* **Sole attribution changes one rule at a time against the real book.** Second-order effects are not modelled: a
  trade admitted by removing a rule could make later trades meet Option A, a limit or one trade per signal. Inclusive
  figures overlap and are not additive.
* **The strategy's own check (`blocked_by`) records only its first reason.** Ideas a strategy never produced, for
  example in states where it does not look for setups, are not counted.
* **Simulated fills:** at the entry, on 5-minute candles, without ticks. The check matched 49 of 50 replay trades
  within 1 pip.
* **The live demo remains the judge.**

## Files

* `research/missed_opportunities_20261203/`:
  * `run_shadow.py`: the harness with the read-only gate audit.
  * `analyse_missed.py` and its output.
  * `refused_simulated.json`: every deduplicated refused setup with its gates and simulated result.
  * `audit.jsonl`: one row per idea.
  * `out.json`: the audited replay's trades (identical to the Option A replay).
  * `chain.log` and `watch_shadow.txt`.
* Sandbox and data snapshot: `/home/autobot/research/missed_opportunities_20261203/` (not committed).

## Decision (owner, 4 December 2026)

The owner recorded a decision on these findings and closed the investigation:

* **Every admission rule is kept.** No rule, strategy, stop, management or production setting changes.
* **Nothing is implemented.** Production stays at `6e50e66`.
* **The investigation is closed.**
* **Observe the bounce/level-reversal signal priority during live DEMO trading.** When the 5m bounce and the level
  reversal share an STP signal, the bounce takes it first. Record the cases on the live demo. No implementation is
  authorised.

*Correction, 4 December 2026:* the first version of this decision said the signal-priority follow-up had not been
commissioned. The owner's decision includes observing it on the live demo, as above.
