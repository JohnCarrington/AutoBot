# Continuation re-entry: why AutoBot did or did not rejoin the original direction (3 December 2026)

**Status: CLOSED. Owner accepted the recommendation (build nothing), 3 December 2026; see Decision at the end.**

Owner's brief, 3 December 2026. Evidence only: nothing was built or changed. Production baseline `6e50e66`: C1, C2,
P1, P3 and Option A (`OPPOSITE_POSITION_RULE=all`) on, P2 off.

## Summary

* **Most "missed" continuations were not continuations.** In 5 of the 10 episodes where AutoBot did not rejoin, price
  went against the original direction afterwards (21–29 pips adverse, or A's own stop was later traded). In the other
  5, price reached +10 before −12, but **never +20 before −12**.
* **The re-entries that did happen came from the existing trend strategies**, once the analyser called trend or
  emerging trend in the original direction (54–226 min later). They were on strong trend days (11, 23 and 24 Nov). The
  existing book already contains the continuation route; it waits for the analyser.
* **Under the current baseline, the pattern has largely gone.** In the production-code replay (23 Nov–2 Dec), Option A
  plus C2/P1/P3 leave **no losing opposite entries against a profitable trade** (6, −53.1, with P1+P3 alone; 22,
  −233.6, live 9 Nov–3 Dec). After the 19 profitable mechanical exits, price went ≥10 beyond the best in 8 cases, and
  existing strategies rejoined in 7 of those 8.
* **No repeatable re-entry mechanism was found.** Three rules × four filters were tested on every trigger, winners
  and losers, with the bot's own exit code. On trades the bot did **not** already have on (additional trades), every
  variant **lost** on the live sample (−15 to −85 pips). On the baseline replay, the one positive variant rests on a
  single +100 trade.
* **Recommendation: build nothing for continuation re-entry now.** Keep the existing gates. Observe on the live demo
  under the new baseline and revisit if a clear missed-continuation case recurs.

## Data and method

* **Live records 9 Nov–3 Dec 2026** (`records/GBPUSD/trades.jsonl`, `decisions.jsonl`, analyser state changes, STP
  `recommendations.jsonl` from 17 Nov). Bot trades only; owner closes excluded from the bot's exits. These ran under the
  code live at the time, not the current baseline.
* **Current baseline:** the Option A replay (`827977d` with `all` = production `6e50e66` code; 23 Nov–2 Dec; same data
  snapshot and switches as the approved replays) and its decision record.
* **Episodes:** the 22 from the case study (section 5.3): a bot entry B opposite a profitable trade A (A won or reached
  +10; A open or closed within 60 min) that lost. "Rejoined" = a trade in A's direction opened within 4 h of B's close.
* **Achievable profit** was not taken from favourable movement. Every candidate re-entry was **simulated** with the
  bot's own trade management (`trade_manager` plan/step, emerging ladder, level-rejection triggers rebuilt for 9 Nov–3 Dec
  by `rejection/replay.py`), the original strategy's own stop distance and take-profit, and the fill on the correct
  side of the spread.
* The rejection-trigger rebuild ran under the replay safeguards: capped user scope (MemoryMax 600M, no swap, CPU/IO
  weight 1, nice 19) and the memory/candle watchdog. It took 9.4 minutes, and the watchdog never acted.

## 1. Why AutoBot did not rejoin in the ten episodes

| Episode (B) | A | After B closed (4 h, A's direction) | Structure | What refused original-direction setups |
|---|---|---|---|---|
| 11 Nov 17:37 | bounce buy +0.1 | MFE +2.6 / MAE −26.3 | A's stop traded 21:55 | no setup formed |
| 16 Nov 09:50 | level reversal buy −16.4 (best 14.1) | +0.9 / −25.2 | A stopped out; stop traded | one trade per strategy (4), analyser state (3) |
| 17 Nov 16:22 | level reversal sell −20.8 (best 15.2) | +12.6 / −5.7 | A stopped out; stop traded | analyser state (5), hours (1) |
| 23 Nov 16:10 | EMA pullback sell +6.7 (owner) | +4.9 / −21.4 | intact | a slow grind sell opened at 16:15 (owner closed −6.1); the rest one trade per strategy |
| 26 Nov 06:30 | bounce 5m buy +4.5 (best 13.4, STP) | +10.3 / −11.3 | intact; STP BUY live | one per strategy (7), signal consumption (5), analyser (7), STP (2) |
| 26 Nov 11:45, 11:55, 12:51 | bounce 5m buy +14.0 (best 20.7, STP) | +11 to +18 / −7 to −12 | intact; STP BUY live | signal consumption (8–12), one per strategy (2–7), STP (3), analyser (2) |
| 1 Dec 16:41 | EMA pullback sell +1.8 (best 10.4) | +8.3 / −2.7 | intact | analyser state (15), STP no SELL (6) |
| 3 Dec 10:45 | session sweep buy +11.9 (best 20.0) | +1.0 / −29.2 | intact | STP no BUY (6), analyser state (5) |

* **Five episodes offered nothing to rejoin:** 11 Nov, 16 Nov, 23 Nov 16:10, 1 Dec and 3 Dec. Today's 3 Dec case was a
  temporary recovery: after the sell was stopped at 11:07, price rose only 1 pip more, then fell 29.
* **The other five** (17 Nov and the four 26 Nov episodes, which are two A trades) reached +10 before −12, but none
  reached +20 before −12.
* **The refusals were the existing gates working as approved:** the analyser state, one trade per strategy, one trade
  per signal, and STP having no opportunity in that direction. No gate refused a setup that went on to a large move.
* **Context versus the 12 rejoined episodes:**

  | | Rejoined | No re-entry |
  |---|---|---|
  | How A closed | take profit 11 of 12 | mechanical exit or stop |
  | Median move in A's direction (4 h) | +23.2 | +10.3 |
  | Median adverse move | −6.3 | −11.3 |

  The rejoined episodes are the strong trend days.

## 2. What enabled the seven re-entry trades

| Opened | Strategy | Pips | Analyser state at entry | After B |
|---|---|---|---|---|
| 11 Nov 10:51 | EMA pullback sell | +30.0 | trend down | 81 min |
| 11 Nov 13:10 | breakout sell | +50.0 | emerging trend down | 219 min |
| 11 Nov 13:40 | level reversal sell (round 13300) | +20.0 | trend down | 100 min |
| 11 Nov 14:45 | slow grind sell | −15.0 | trend down | 165 min |
| 23 Nov 14:39 | EMA pullback sell | +30.0 | emerging trend down | 215 min |
| 23 Nov 14:50 | level reversal sell (S2) | +20.0 | emerging trend down | 226 min |
| 24 Nov 15:30 | level reversal buy | +1.4 | emerging trend up | 54 min |

* **Every one opened on the analyser's trend or emerging-trend call in the original direction, through an existing
  trend-following strategy or a with-trend level reversal.** None was STP-authorised. None needed a special
  re-entry rule.
* **Rules since changed:**
  * EMA pullback now needs *trend* (`EMA_PULLBACK_TREND_ONLY`), so the 23 Nov 14:39 entry would be refused today.
  * The level reversals now need STP Stage B authorisation (case study, section 4).
* **The current baseline still catches those days by other routes.** The production-code replay sells 23 Nov with slow
  grind 10:55 +20, slow grind 13:05 +20 and EMA pullback 14:20 +30. It buys 24 Nov with EMA pullback 12:10 +30 and slow
  grind 12:35 +20.

## 3. Can existing strategies capture continuation, or is something missing?

* **The existing strategies capture the strong continuations:** the trend days of 11, 23, 24 and 30 Nov, live and in
  the baseline replay. They do it once the analyser confirms the trend.
* **What is missing is only an *early* re-entry**, before the analyser confirms. No strategy enters on "a reversal at a
  level failed and the prior move resumed" (case study, section 4).
* **Section 7 tests that missing piece directly; it does not add value on this evidence.** The early moves are mostly
  temporary recoveries (+10 at most before −12), and the strong ones are caught later by the trend strategies.

## 4. Did the original structural opportunity remain valid after A closed?

| | No re-entry (10) | Rejoined (12) |
|---|---|---|
| A's original stop (its invalidation) traded within the window | 3 | 0 |
| STP's direction agreed with A at B's close | 2 | 7 |
| Price reached +10 before −12 after B | 5 | 11 |
| Price reached +20 before −12 after B | 0 | 8 |

* **Invalid in 3 of the 10.** In 11, 16 and 17 Nov, A's own stop was later traded; in 16 and 17 Nov, A itself was
  stopped out.
* **Valid but weak on 26 Nov.**
  * STP's BUY opportunities stayed live and the stop was not traded, yet the move after each exit gave +10 to +18 and
    no more.
  * In the baseline replay, the 26 Nov exits are followed by −3.9 / −21.7 beyond the best.
* **On 3 Dec, STP had no BUY all morning:** the planner's support zones were ruled out below the 4-hour swing low. Price
  then fell 29.

A valid structure did not reliably mean a continuation.

## 5. Did admission rules, STP restrictions or signal consumption prevent legitimate continuation entries?

* **Live episodes.** Original-direction setups in the 10 no-re-entry windows (95 distinct setups), counted by main
  gate:

  | Main gate | Setups |
  |---|---:|
  | Analyser state | 35 |
  | Signal consumption | 31 |
  | One trade per strategy | 21 |
  | STP no opportunity this way | 17 |

  These windows held five non-continuations and five +10-only moves. None held a large move that a gate blocked.
* **Current baseline** (production-code replay, 4 h after each of the 19 profitable mechanical exits; 330 setups,
  windows overlap):

  | Main gate | Setups |
  |---|---:|
  | STP no opportunity this way | 110 |
  | Analyser state | 62 |
  | One trade per strategy | 35 |
  | Signal consumption | 32 |
  | Entry filter (RSI stretch) | 28 |
  | C2 alignment | 21 |
  | Option A | 3 |
  | Opened | 22 |

  * The heaviest refusals sit on the 23–24 Nov trend days, where continuation trades opened anyway (2–4 per window).
  * C2's 8 refusals on 25 Nov 17:35 (two exits share that window) came in a window that went +9.9 / −10.2.
  * Signal consumption's 11–12 refusals on 26 Nov 14:20 and 2 Dec 11:55 came in windows that went −21.7 and −24.8.
    Those refusals protected the account.
* **Conclusion:** no evidence that the current gates block legitimate continuation entries. Relaxing them for
  re-entries is not supported (consistent with the owner's 3 Dec decision to retain one trade per STP signal).

## 6. How Option A affects these findings

* **Of the 22 losing opposite entries, 16 (−163.1) opened while A was still open, so Option A now refuses them.**
  The other 6 (−70.5) opened after A had closed, which Option A does not cover.
* **In the production-code replay there are no losing opposite entries against a profitable trade at all**, against 6
  (−53.1) with P1+P3 alone.
* **Re-entries:** Option A refuses an entry only while an opposite trade is open.
  * 3 of the 10 live re-entries opened beside an opposite trade (19 Nov −7.9 and 23 Nov 16:15 −6.1, both owner-closed;
    23 Nov 14:39 +30.0).
  * Under Option A, the opposite trades in those cases would mostly not exist. The baseline replay still takes the
    23 Nov EMA pullback (14:20, +30).
  * In the baseline, Option A refused 3 original-direction setups after the 19 exits (25 Nov 08:00).
* **Net effect:** Option A removes most of the losing side of the pattern (the failed reversals) and costs almost
  nothing on the continuation side.

## 7. Is there a repeatable mechanism that separates genuine continuation from temporary recovery?

**Rules tested.** Each takes the first qualifying 5-minute close within 4 h, one trade per trigger, and is void once
A's original stop trades:
* **R1:** re-enter at B's stop-out (failed-reversal triggers only).
* **R2:** a close back beyond A's exit price.
* **R3:** a close beyond A's best price.

**Filters (existing information only):**
* **F0:** none.
* **F1:** analyser trend or emerging trend in A's direction.
* **F2:** STP's last analysis not against A.
* **F3:** F1 and F2.

**Triggers:**
* **E1:** 27 live profitable mechanical exits.
* **E2:** the 22 failed opposite entries.
* **Current baseline:** the 19 exits in the production-code replay.

Identical entries from overlapping triggers count once.

**How to read the columns.**
* "Additional" means no bot trade in the same direction was open, so the re-entry would be a new trade, not a
  duplicate.
* "All" includes entries made while the bot already held a same-direction trade. That profit was mostly already being
  made by the existing strategies (one trade per strategy would often refuse the entry anyway).

**Live, E1 + E2** (9 Nov–3 Dec):

| Rule / filter | All: n, W/L, net, PF, DD | Option A allows | Additional only |
|---|---|---|---|
| R1 at B's stop, F0 (E2) | 15, 4/11, −95.4, 0.29, 104.5 | 13, −74.8 | 10, 3/7, **−59.9** |
| R1, F1 (E2) | 10, 2/8, −84.3 | 9, −75.7 | 6, 1/5, **−60.8** |
| R2 reclaim, F0 | 36, 16/20, +61.4, 1.26, 92.4 | 25, −11.2 | 16, 5/11, **−80.5** |
| R2, F1 | 21, 8/13, +52.8, 1.35, 79.8 | 17, −15.5 | 8, 1/7, **−84.8** |
| R2, F3 | 13, 5/8, +39.2 | 10, −41.1 | 5, 1/4, **−39.8** |
| R3 new extreme, F0 | 30, 14/16, +58.3, 1.31, 106.0 | 23, +54.3 | 14, 4/10, **−77.5** |
| R3, F1 | 23, 12/11, +84.8, 1.65, 74.1 | 18, +56.8 | 9, 2/7, **−75.0** |
| R3, F3 | 17, 9/8, +63.1, 1.74, 62.1 | 12, +35.1 | 6, 2/4, **−30.0** |

**Current baseline, E1** (production-code replay, 23 Nov–2 Dec):

| Rule / filter | All: n, W/L, net, PF, DD | Additional only |
|---|---|---|
| R2, F0 | 18, 8/10, +89.0, 2.03, 47.5 | 11, 5/6, −17.3 |
| R2, F1 | 12, 6/6, +116.0, 3.62, 19.2 | 6, 3/3, −2.3 |
| R2, F3 | 7, 2/5, −12.2 | 4, 2/2, +1.0 |
| R3, F0 | 12, 8/4, +228.3, 7.71, 15.0 | 6, 4/2, +115.9 |
| R3, F1 | 9, 8/1, +247.3 | 4, 4/0, +133.8 |
| R3, F3 | 5, 4/1, +119.8 | 3, 3/0, +131.0 |

**Reading:**

* **Re-entering at the failed reversal's stop (R1) loses in every form** (−60 to −95). The stop-out of B is not a
  continuation signal.
* **R2 and R3 look positive in "all" only because they overlap trades the bot already had on.** Restricted to
  additional trades, every live variant loses, from −30.0 to −84.8 pips, with 1–4 winners each.
* **The baseline R3 result is one trade.** R3 additional: of +133.8, **+100.0 is one trade**, 23 Nov 10:00. It is
  managed as an hourly Bollinger bounce, whose take-profit is 100 pips, on the strongest trend day in the sample. The
  other three make +33.8 (+26.7, +4.3, +2.8).
* **The two samples contradict each other** (live R3/F1 additional −75.0; baseline +133.8), and both are small.
* **No filter separates genuine continuation from temporary recovery consistently.** The analyser filter (F1) helps
  in the baseline and not in the live sample. The STP filter (F2/F3) does not help consistently.
* **Conclusion:** no repeatable continuation re-entry mechanism is supported by this evidence.

## Recommendations

1. **Do not build a continuation re-entry mechanism now.**
   * The additional trades it would make lose on the live sample.
   * The one positive baseline result rests on a single 100-pip trade.
   * The strong continuations are already taken by the existing trend strategies once the analyser confirms.
2. **Keep the existing gates** (analyser state, one trade per strategy, one trade per STP signal, STP admission, C2).
   In these windows they mostly refused setups in moves that did not continue.
3. **Let Option A run.** It removes most of the losing side of the pattern at almost no cost to continuation.
4. **Observe on the live demo:** record each profitable mechanical exit, what price did in the next 4 h, and whether
   an existing strategy rejoined.
   * Revisit only if missed continuations of +20 or more without a rejoin recur under the new baseline.
   * Any later study should use a larger sample, and judge on additional trades only.

## Limits

* Small samples: 22 episodes and 27 live triggers; 19 baseline triggers over 8 trading days.
* Live episodes ran under older code; only the replay reflects the current baseline exactly.
* Simulated fills inside 5-minute candles; level-rejection triggers are rebuilt from candles, without ticks.
* Re-entries are managed as A's own strategy (stop and take-profit), so results depend on that strategy's
  take-profit (for example the hourly bounce's 100 pips).
* STP state comes from its journal at 5-minute resolution; C2 was not re-modelled for simulated re-entries (they
  were not refused by C2 in the simulation), so the simulated results are if anything optimistic.
* The live demo remains the judge.

## Files

`research/continuation_reentry_20261203/`:
* `analyse.py` and its output: episodes, gates, structure, Option A.
* `replay_episodes.py` and its output: the same on the current-baseline replays.
* `sim_reentry.py` with `sim_live.txt`, `sim_replayA.txt` and the row JSONs: section 7.
* `q5_baseline.py` and its output.
* `rej.py`'s output is not committed; it can be rebuilt with
  `research/stp_stop_study_20261203/rej.py 2026-11-08T22:00:00Z 2026-12-03T20:30:00Z <out>` under the safeguards.

## Decision (owner, 3 December 2026)

The owner accepted the findings and recommendations: **no continuation re-entry mechanism is built**, the existing
admission gates are kept, and Option A continues as deployed. The investigation is **closed**. It is revisited only
if new live evidence shows missed continuations of +20 pips or more, without an existing strategy rejoining,
recurring under the current baseline.
