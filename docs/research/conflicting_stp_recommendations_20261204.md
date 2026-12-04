# Research 4: conflicting STP recommendations (simultaneous BUY and SELL) (4 December 2026)

Owner's brief, 4 December 2026. Evidence only. Nothing was built, changed or proposed for implementation. Baseline:
production `6e50e66` with its own switches (C1, C2, P1, P3, Option A and STP Stage B on; P2 off).

**Status: CLOSED. The owner accepted the recommendation on 4 December 2026; see Decision at the end.**

## Summary

* **How often:** STP had a live BUY and a live SELL with overlapping or touching entry zones for **376 of 4,702
  five-minute steps (8.0%)**, from 17 Nov to 4 Dec.
  - That is 16.8 hours inside trading hours (9.6% of trading time).
  - It came as **15 episodes from 35 BUY/SELL pairs**, all on 26 Nov–3 Dec.
  - Every episode was at a **Major** zone.
* **Almost all are the same zone carried in both directions.** That is the case the owner approved on 24 Nov (OD-33):
  price inside a Major zone, near enough to it either way, so a rejection either way is valid, and the strategy's
  confirmation decides.
  - In 7 episodes the zones differ only by STP's own edge revisions (the same structure).
  - **One** short case is structurally inconsistent: 1 Dec 07:10–07:55, a BUY zone 2 pips *above* a SELL zone.
    No trade was taken in it.
* **Each pair was settled by price, not by contradiction:**
  - in 7 episodes one side reached its destination and the other was invalidated;
  - in 3 both reached their destinations in turn;
  - in 5 price stayed in the zone until both were invalidated.

  These are **valid alternative opportunities that depend on which way price leaves the zone**, not genuine
  structural conflicts.
* **Trades at contested zones:**
  - On the baseline: **3 trades, all Bollinger bounce 5m, all STP-authorised, all winners (+28.5)**.
  - Live under older code: 4 trades, −0.7. The two live losers (26 Nov 06:30 −7.3, 12:51 −6.4) **are both refused on
    the baseline**: Option A and P3 refuse both, and C2 also refuses 12:51.
* **The existing protections are adequate in this sample.** The 45 setups refused at contested zones would have made
  −21.8 in total.
  - The gates that refused them avoided losses: C2 −54.7, the analyser state including P3 −37.6, Option A −14.7.
  - The only profitable refusals were outside trading hours (sole reason, +40.4) or second trades on the same move
    (one trade per strategy, +23.7). Neither is caused by the conflict.
* **Resolving the conflict would not improve results.** Four resolution rules were tested. Each either changes nothing
  or removes winners only:
  - suspend both: −28.5;
  - newer recommendation wins: −23.7;
  - dominant direction wins: −5.0;
  - older recommendation wins: no change.

  None admits a profitable refused setup, because other gates also refuse those setups.
* **Conclusion:** under the current production configuration, simultaneous BUY and SELL recommendations cause **no
  measurable trading problem**. **Recommendation: no change.** Keep OD-33 as approved.

## What was already decided (not repeated)

| Earlier work | Finding | Decision |
|---|---|---|
| STP integration design rev 3.2 and readiness note (24 Nov), B-1 | Three of five BUY zones on 24 Nov were also the SELL zone, with price inside a Major zone and near it either way | **OD-33 approved:** simultaneous BUY and SELL at one zone is allowed; the strategy's confirmation decides; no extra directional filter |
| Phase 3 (27–28 Nov), D-5 and S5 | Contested-zone reversals: suspending both directions (C-2) would refuse 35 ideas and 3 trades (26 Nov 06:01 +5.0, 06:30 −7.3, 27 Nov 15:11 owner +9.0). Judging per opportunity changed 8 ideas and no trades | C-1 approved (the strategy's own rejection decides at a contested pair); not deployed; C2 now covers the deployed part |
| C2 (deployed 2 Dec) | Refuses an entry into a live opposing zone unless Stage B authorised it at a live opportunity in its own direction | Live |
| Phase 2 (27–28 Nov) | Duplicate same-direction opportunities are bound to the oldest lineage; one trade per signal | Live (rule 11; STP binds to the oldest lineage) |

New here: the current baseline; every live BUY/SELL pair from STP's journal; each pair's outcome; the trades and the
refused setups at contested zones; and resolution rules tested against both.

## Data and method

* **STP's journal**, production copy taken 4 Dec 04:3x UTC: `issued.jsonl` plus `recommendations.jsonl`, 17 Nov
  20:24 to 4 Dec 04:00.
  - Live opportunities were rebuilt every 5 minutes as Stage B and C2 see them: status WAITING or ACTIVE.
  - Zone edge changes count only from the moment they were journalled.
* **Pair relation:**
  - *overlap*: the zones share price;
  - *touch*: within STP's own 3-pip touch allowance (`[rejection] near_level_within_pips`), so an entry at one has
    reached the other by C2's rule;
  - *apart*: further apart, context only.
* **An entry is "at a contested zone"** when, in the STP state the engine saw, a live overlapping or touching
  BUY/SELL pair existed and the entry was within 3 pips of either zone.
* **Trade samples** (the same as Research 3):
  - A, the baseline book: 50 trades, 6e50e66 replay, 23 Nov–2 Dec;
  - B, refused setups: 448, with every refusing gate from the read-only audit, simulated with the bot's exit code;
  - C, live bot trades from 18 Nov: 89, older code, owner closes excluded.
* **Resolution rules** (Q5), applied first-order:
  - trades the rule would refuse are removed from the book;
  - refused setups are added only if every gate that refused them would be lifted by the rule.
* **Safeguards:**
  - read-only;
  - the data snapshot from Research 3;
  - no new replay (the baseline replay and its audit already exist);
  - nice 19, seconds of CPU.

## Q1. How often STP issues simultaneous BUY and SELL with overlapping zones

| Day | 5-minute steps with BUY and SELL both live | Overlapping or touching zones |
|---|---|---|
| 25 Nov | 62 | 0 (zones apart) |
| 26 Nov | 127 | 94 |
| 27 Nov | 17 | 17 |
| 29 Nov (Sunday evening) | 23 | 23 |
| 30 Nov | 145 | 145 |
| 1 Dec | 77 | 59 (10 touching) |
| 2 Dec | 37 | 37 |
| 3 Dec | 1 | 1 |
| **17 Nov–4 Dec** | **489 of 4,702 (10.4%)** | **376 (8.0%)** |

* Inside trading hours (06:00–20:30 UK, weekdays): 201 of 2,090 steps (9.6%, 16.8 h).
* Outside trading hours: 175 of 1,508 (11.6%, 14.6 h).
* Every pair is at a Major zone. Before 25 Nov, STP did not issue both directions together. Two-direction forecasting
  went live on 24 Nov.

## Q2. Why both stay live, and whether both are structurally valid

**Why both stay live.** STP builds each direction on its own (OD-06, OD-16). Where price sits inside a Major zone,
near enough to it either way, the zone is both resistance for a SELL ("up into resistance, then down") and support
for a BUY ("down into support, then up").
* Each recommendation has its own invalidation, an hourly close 3 pips beyond its own far edge, and its own
  destinations.
* Neither invalidates the other until price leaves the zone. So both remain WAITING or Watch & Wait until price
  decides. That is the behaviour OD-33 approved.

**The 15 episodes and how each ended:**

| Episode (UTC) | Zone | Zones | BUY / SELL recommendations | Outcome |
|---|---|---|---|---|
| 26 Nov 04:05–12:55 | 13093.0–103.0 | same | 4 BUY / 2 SELL | Neither reached its destination; price ranged in the zone; all invalidated |
| 26 Nov 23:05–23:55 | 13093.0–103.0 | same | 6 BUY / 1 SELL | All invalidated |
| 27 Nov 01:05–01:30 | 13093.0–103.0 | same | 1 / 1 | BUY completed; SELL invalidated |
| 27 Nov 02:05 | 13108.5–119.1 | same | 1 / 1 | Both invalidated |
| 27 Nov 03:05–03:20 | 13121.3–130.9 | same | 1 / 1 | **Both completed in turn** (SELL 03:25, BUY 11:05) |
| 27 Nov 15:05–15:10 | 13108.5–119.1 | same | 1 / 1 | SELL completed; BUY invalidated |
| 27 Nov 17:05–17:20 | 13093.0–103.0 | same | 1 / 1 | BUY completed; SELL invalidated |
| 29 Nov 22:05–30 Nov 12:00 | 13084.1–093.3 | same | 1 / 1 | Both invalidated |
| 1 Dec 04:05–07:55 | 13037.3–055.7 | same, then **inverted** from 07:10 | 1 / 2 | BUY completed; SELLs invalidated |
| 1 Dec 10:05–11:55 | 13077.0–086.7 | edge revision (85.0 vs 86.7) | 2 / 2 | SELLs completed; BUYs invalidated |
| 2 Dec 05:05–06:00 | 13009.7–019.6 | edge revision | 2 / 1 | **Both completed in turn** (SELL 06:05, BUY 09:20) |
| 2 Dec 08:05 | 13009.7–024.0 | edge revision | 2 / 1 | BUY completed; SELL invalidated |
| 2 Dec 09:05–10:10 | 13009.7–024.7 | edge revision | 2 / 1 | **Both completed in turn** (BUY 09:20, SELL 10:15) |
| 2 Dec 12:05–12:50 | 13027.1–037.4 | same | 1 / 1 | SELL completed; BUY invalidated |
| 3 Dec 00:05 | 13009.7–019.6 | edge revision | 2 / 1 | Both invalidated |

* **Valid alternatives: 14 of 15 episodes.** The two recommendations describe opposite outcomes of the same structure.
  Which one materialised depended on which way price left the zone: 7 one side, 3 both in turn, 5 neither.
* **Genuine structural inconsistency: 1 case, 50 minutes.** On 1 Dec 07:10–07:55, SELL 0705-76 (zone 13037.3–047.3)
  was issued below a live BUY 0400-75 (zone 13049.3–055.7): support above resistance.
  - It ended when the BUY completed at 08:05.
  - No baseline trade, and no live trade, was taken at it.
* **Same-direction duplicates:** on 26 Nov STP held up to six BUY recommendations on one zone at once (0000-37,
  1000-39, 1100-41, 1200-43, 1500-45, 2100-48).
  - This is duplication, not a conflict.
  - Rule 11 (one trade per signal, keyed to the oldest lineage) already stops it causing repeated trades. It is
    noted, not investigated further.

## Q3. Trades opened in these circumstances, and their results

| Sample | At a contested zone | Both directions live elsewhere | One direction live | No STP recommendation |
|---|---|---|---|---|
| A baseline book (50) | **3: 3W/0L, 100%, +28.5, PF inf, DD 0.0** | 4: 2/2, −8.9, PF 0.43 | 26: 19/7, +170.4, PF 4.75 | 17: 11/5, +164.2, PF 4.84 |
| B refused setups (448) | 45: 23/22, 51.1%, −21.8, PF 0.88, DD 40.0 | 33: 17/16, −72.9 | 275: 91/184, −658.5 | 95: 38/57, −67.4 |
| C live trades (89) | 4: 2/2, 50.0%, −0.7, PF 0.95, DD 9.2 | 2: 1/1, −9.9 | 42: 15/26, −51.5 | 41: 16/25, −4.7 |

Every trade at a contested zone was a **Bollinger bounce 5m**:

| Opened | Sample | Dir | Entry | Pips | Authorised by | Under the baseline |
|---|---|---|---|---|---|---|
| 26 Nov 06:00 | baseline | buy | 13102.2 | +5.0 | BUY 0000-37 | taken |
| 27 Nov 15:10 | baseline | sell | 13106.5 | +4.8 | SELL 1500-59 | taken |
| 30 Nov 09:25 | baseline | sell | 13083.6 | +18.7 | SELL 1430-64 | taken |
| 26 Nov 06:01 | live | buy | 13102.2 | +4.5 | BUY 0000-37 | the same trade as 06:00 above |
| 26 Nov 06:30 | live | sell | 13100.3 | **−7.3** | SELL 0400-38 | **refused:** Option A (a buy open) and the analyser state, consolidation (P3) |
| 26 Nov 12:51 | live | sell | 13104.6 | **−6.4** | (no live SELL zone reached) | **refused:** P3, C2 (into BUY zone 13093–103) and Option A |
| 2 Dec 12:10 | live | sell | 13028.4 | +8.5 | SELL 1200-90 | the same signal traded by the hourly bounce at 12:00 (+11.1) |

The refused setups at contested zones came from:
* Bollinger bounce 5m: 23, +39.3;
* level reversal: 7, −34.5;
* range trade: 7, +6.4;
* slow grind: 5, −25.0;
* EMA pullback: 2, −2.0;
* breakout: 1, −6.0.

## Q4. Do C2, P1, P3 and Option A already protect against losses from conflicting recommendations?

**Yes, in this sample.**

* **On the baseline book, conflict costs nothing.** The 3 trades at contested zones all won. The only live losers at
  contested zones (−13.7 together) are refused on the baseline by Option A, P3 and C2.
* **Refused setups at contested zones, by gate.** "Inclusive" counts every setup the gate refused; "sole" counts
  setups where it was the only reason.

  | Gate | Inclusive | Sole |
  |---|---|---|
  | C2 STP alignment | 21: 10/11, **−54.7**, PF 0.54 | — |
  | Analyser state (includes P3 consolidation) | 21: 10/11, **−37.6**, PF 0.64 | 2: +3.7 |
  | Option A | 3: 1/2, **−14.7**, PF 0.04 | — |
  | STP Stage B (no authorisation) | 8: 4/4, −14.8 | — |
  | RSI stretch | 7: 3/4, −23.1 | — |
  | One trade per signal | 8: 3/5, −6.3 | 3: −11.5 |
  | Trading hours | 27: 14/13, −2.1 | 9: **+40.4** |
  | One trade per strategy and direction | 2: 2/0, +23.7 | — |

  The protective gates refused net losers. The only profitable sole refusals are outside trading hours, or a second
  trade on a move already traded. Neither has anything to do with the two-direction recommendation.
* **P1 and P3 matter here.** Contested zones are where price sits inside a Major zone. The analyser often reads that
  as consolidation, and P3 then refuses the STP-gated bounce in either direction. That is how 26 Nov 06:30 and 12:51
  were refused.

## Q5. Would resolving conflicting recommendations improve profitability?

Each rule decides a contested pair. It is applied to the baseline book (removals) and to the refused setups
(additions, only if every refusing gate is lifted by it).

| Resolution rule | Trades removed | Refused setups admitted | Result | Change |
|---|---|---|---|---|
| None (baseline) | — | — | 50 trades, 35W/14L, 70.0%, +354.2, PF 4.41, DD 26.4 | — |
| Suspend both directions at a contested zone | 3 winners (+28.5), 0 losers | 0 | 47, 68.1%, +325.7, PF 4.13, DD 49.9 | **−28.5** |
| STP's dominant direction wins (NEUTRAL unresolved) | 1 winner (26 Nov 06:00 +5.0) | 0 | 49, 69.4%, +349.2, PF 4.36, DD 26.4 | **−5.0** |
| The older recommendation wins | 0 | 0 | unchanged | 0.0 |
| The newer recommendation wins | 2 winners (+23.7) | 0 | 48, 68.8%, +330.5, PF 4.18, DD 45.1 | **−23.7** |

* **No rule improves results.** Each one prevents only legitimate reversal trades.
* No refused setup is admitted under any rule. Every setup C2 refused at a contested zone was also refused by another
  gate: analyser state or P3, trading hours, Stage B, RSI stretch, or Option A.
* Most of these episodes have a NEUTRAL dominant direction, so a direction-based tie-break has little to work with.

## Conclusions

1. **Simultaneous BUY and SELL recommendations at the same zone are frequent but not a fault.** They are 8% of the
   time, almost all the same Major zone in both directions. They are valid alternatives that price settles, as OD-33
   intended.
2. **There was only one genuine structural inconsistency,** the 50-minute inverted pair on 1 Dec. It had no trades.
3. **Under the current configuration they cause no measurable trading problem.**
   - Baseline trades at contested zones: 3 winners, +28.5.
   - The live losers from such zones are now refused by Option A, P3 and C2.
4. **C2, P1, P3 and Option A protect adequately in this sample.** Resolving the conflict by any of the four rules
   would prevent winners and admit nothing.
5. **Recommendation: no change.** Keep OD-33.
   - Optionally, record on the live demo any trade opened at a contested zone, and any repeat of an inverted BUY/SELL
     pair.
   - The live demo remains the judge.

## Limits

* **Small baseline:** 3 baseline trades at contested zones, over 8 trading days. Two-direction forecasting has been
  live only since 24 Nov.
* **First-order resolution:** removing a trade could free a slot for another trade, for example under Option A or one
  trade per strategy. No rule improved even the first-order result, so no confirmation replay was run.
* **STP state is rebuilt from the journal at 5-minute resolution.** Lineage marking and intra-candle timing follow
  the method of the earlier studies.
* **Refused setups are simulated in 5-minute candles,** without ticks.

## Files

`research/conflicting_stp_20261204/`:
* `conflicts.py`: STP state every 5 minutes, BUY/SELL pairs, relations and outcomes; output `pairs.json`,
  `timeline.json` and `live_index.json` (the last not committed; `conflicts.py` rebuilds it).
* `trades.py`: trade and setup context, results and resolution rules; output `trades_output.txt` and
  `trades_ctx.json`.
* `extra.py`: episodes and outcomes, trading-hours share, gate attribution, and the baseline audit of the live
  contested trades; output `extra_output.txt`.

## Decision (owner, 4 December 2026)

The owner accepted the recommendation:

* **No change.** OD-33 stands as approved: simultaneous BUY and SELL recommendations at one zone are allowed, and the
  strategy's confirmation decides.
* **No resolution rule is added.** C2, P1, P3 and Option A stay as deployed.
* **The investigation is closed.** No implementation is authorised.
