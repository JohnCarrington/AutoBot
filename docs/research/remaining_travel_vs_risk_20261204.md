# Research 3: remaining price travel at entry versus trade risk (4 December 2026)

Owner's brief, 4 December 2026. Evidence only. No rule, threshold, strategy, stop, management or production setting
was changed or proposed for implementation. Baseline: production `6e50e66` with its own switches (C1, C2, P1, P3,
Option A and STP Stage B on; P2 off).

**Status: CLOSED. The owner accepted the recommendation on 4 December 2026; see Decision at the end.**

## Summary

* **Almost every trade enters with a structural level closer than its own stop.** The bot's own level list is dense.
  At entry, the nearest important level zone was a median **2.9 pips** away on the baseline book (**0.25×** the stop).
  It was closer than the stop on **47 of 50** baseline trades, winners and losers alike.
* **Trades routinely go through those levels.** 35 of the 49 baseline trades with a recorded best excursion got beyond
  the far edge of the nearest important zone (20 of 25 continuation trades and 15 of 24 reversal trades).
* **No measurable relationship between travel/risk and profit.** Eight travel measures were tested on three samples:
  - the baseline book (50 trades);
  - the setups refused at the baseline (448);
  - live trades (161).

  No measure shows a consistent relationship. The few nominal p-values below 0.05 point in opposite directions
  between samples. Several groups with more room did *worse*.
* **No restriction improves the baseline book.** Every observed cut-off was swept on every measure; none improves net
  pips, except one cut-off that removes a single −6.0 trade and does not repeat out of sample.

  The reference restriction "travel less than the trade's own stop" (the ROOM_TO_LEVEL principle):
  - nearest important zone: refuses **47 of 50** trades, removing +400.2 of winners for −91.9 of losses;
  - nearest opposing STP zone (the D-7 measure): refuses **5 winners (+36.8) and no losers**.
* **The one real structural effect is already handled by C2.** Setups entered *at* an opposing STP zone lose:
  - 89 setups, −226.7;
  - 69 of them are already refused by C2;
  - only 1 is in the baseline book.
* **Conclusion: the evidence does not support any remaining-travel restriction.** This agrees with the earlier
  room-to-target work (10 Nov rule 1, Phase 1 room variants, Phase 3 D-7). **Recommendation: no change.**

## What was already decided (not repeated)

| Earlier work | Finding | Decision |
|---|---|---|
| 10 Nov replay, rule 1 (`report_rules_20261110.md`) | Refusing ideas with a strong level less than 8 pips ahead cut the replay from +1071.0 to +444.5. It refused winners such as +50.0 and +32.3 | Not adopted |
| 19 Nov ROOM_TO_LEVEL (branch `room-to-level`) | Breakouts only: refuse when the nearest pivot/R/S ahead is closer than the strategy's stop | Approved by the owner, never merged or deployed |
| Phase 1 (27 Nov) | Wider pivot, own-primary and candidate-zone room variants refuse the +£200 and +£614 winners | Not adopted |
| Phase 3 D-7 (28 Nov) | Room to the nearest live opposing STP zone below the stop: 2 winners (+20.0, +2.1) against 2 losers (−12.0, −6.4) | **I-1 "not now"**; WP-6 excluded; production complies |

This study does not re-run those rules on their old windows. What it adds:
* the current baseline;
* every level type and both edges of a zone;
* STP's intermediate and primary destinations;
* a continuous relationship test rather than one threshold;
* the refused setups and the live record as independent samples.

## Data and method

**Samples** (outcomes from each sample's own source; nothing about the future enters a travel measure):

| | Sample | Trades | W/L | Win rate | Net | PF | Max DD |
|---|---|---|---|---|---|---|---|
| A | **Baseline book**: the 6e50e66 replay with production switches, 23 Nov–2 Dec. This is the approved Option A replay, reproduced by the missed-opportunities audit | 50 | 35/14 (1 flat) | 70.0% | +354.2 | 4.41 | 26.4 |
| B | Setups refused at the baseline, simulated with the bot's exit code (missed-opportunities study) | 448 | 169/279 | 37.7% | −820.5 | 0.66 | 986.1 |
| C | Live bot trades 9 Nov–3 Dec (older code; owner closes excluded). The only trade on 6e50e66 so far, a slow grind sell opened 4 Dec 01:08, was still open at the snapshot and is not included | 161 | 56/104 | 34.8% | −277.5 | 0.75 | 406.4 |

**Travel measures, at the entry time only:**
* **Level zones.** Built with the bot's own `levels.current.build` (6e50e66 code), from candles finished before the
  entry. The level types are:
  - daily pivot, R1–R3 and S1–S3;
  - round numbers;
  - previous day high and low;
  - London and New York session highs and lows;
  - two-week hourly turning levels.

  Levels within 5 pips form one group, which is treated as a **zone** with a low and a high edge. An entry inside a
  zone has 0 travel to it.
* **Zone measures.** For the nearest *important* zone (the groups the level module marks as mattering most: pivot,
  R2, S2, round numbers, turning levels), travel is measured both to the **near edge** and to the **far edge**, so
  the zone width counts.
* **Continuation measures:**
  - the **next important zone wholly beyond the entry**;
  - the **second** such zone.

  These allow for continuation trades that trade through the first zone.
* **Nearest zone of any type** (near edge).
* **STP measures**, from STP's journal up to the entry. Zone and destination changes count only if they were
  journalled before the entry.
  - the **nearest live opposing zone** (WAITING/ACTIVE), as in D-7;
  - for the agreeing opportunity, the **intermediate and primary destinations**. The agreeing opportunity is the
    authorising one for STP-gated trades, otherwise the live same-direction opportunity nearest the entry. A
    negative value means the destination was already behind the entry.
* **Risk** is the trade's initial stop distance. **Ratio** = travel ÷ risk.

**No threshold is assumed:**
* Relationships are tested with the Spearman rank correlation and a permutation p-value, and shown by each sample's
  own thirds.
* "Travel below the stop" (ratio < 1) is shown only as a **reference**. It is the owner's earlier ROOM_TO_LEVEL / D-7
  principle, not a proposal.
* Restrictions are swept over **every observed ratio**. A chronological test selects a cut-off on 23–26 Nov and
  applies it to 27 Nov–2 Dec.

**Safeguards:**
* Read-only snapshot of the production data (taken 4 Dec 04:3x UTC) and a code archive of 6e50e66.
* The replay guard blocks network access and writes outside the research folder.
* Run at nice 19, about one minute of CPU.
* No new replay was needed: the baseline replay already exists (see Limits).

## Q1 and Q2. Travel at entry compared with the initial stop

| Measure (sample A, baseline book) | Applicable | Median travel (pips) | Median ratio | Travel below the stop |
|---|---|---|---|---|
| Nearest important zone, near edge | 50 | 2.9 | 0.25 | **47** |
| Nearest important zone, far edge | 50 | 5.3 | 0.42 | 44 |
| Next important zone wholly beyond the entry | 50 | 5.9 | 0.49 | 42 |
| Second important zone beyond the entry | 50 | 17.5 | 1.43 | 15 |
| Nearest zone of any type, near edge | 50 | 1.7 | 0.12 | 50 |
| Nearest live opposing STP zone (D-7) | 8 | 10.4 | 0.87 | 5 |
| STP intermediate destination | 29 | 6.0 | 0.50 | 22 |
| STP primary destination | 29 | 25.1 | 2.09 | 7 |

The other samples look the same:
* refused setups: median 1.8 pips to the nearest important zone, 403 of 448 below the stop;
* live trades: 2.9 pips, 139 of 161 below the stop.

A "next level" on the bot's own level map is almost always inside the stop distance. Most trades still reach beyond it:

| Reached beyond the nearest important zone's far edge (best excursion) | Baseline book | Live |
|---|---|---|
| Continuation strategies (EMA pullback, slow grind, breakout, Asian range breakout) | 20 of 25 | 36 of 77 |
| Reversal strategies (bounces, level reversal, range, sweep, NY open reversal) | 15 of 24 | 41 of 84 |

## Q3. Is there a relationship between travel/risk and profitability?

Spearman rank correlation of the ratio with pips (permutation p in brackets). A positive value means more room goes
with better results.

| Measure | A baseline (50) | B refused (448) | C live (161) | A+B every baseline setup (498) |
|---|---|---|---|---|
| Nearest important zone, near edge | +0.20 (0.15) | −0.04 (0.45) | +0.09 (0.26) | −0.01 (0.86) |
| Nearest important zone, far edge | +0.06 (0.68) | −0.04 (0.37) | +0.09 (0.26) | −0.03 (0.47) |
| Next important zone beyond the entry | −0.07 (0.65) | −0.03 (0.55) | +0.01 (0.93) | −0.03 (0.56) |
| Second important zone | −0.16 (0.26) | **−0.10 (0.04)** | −0.07 (0.43) | **−0.10 (0.02)** |
| Nearest zone of any type | +0.22 (0.11) | −0.05 (0.29) | +0.11 (0.17) | −0.03 (0.53) |
| Nearest opposing STP zone | n=8 | +0.11 (0.17) | +0.23 (0.39), n=16 | **+0.15 (0.04)** |
| STP intermediate destination | −0.12 (0.54) | +0.09 (0.14) | +0.03 (0.84) | +0.05 (0.38) |
| STP primary destination | −0.30 (0.10) | **+0.21 (0.002)** | +0.12 (0.47) | **+0.15 (0.01)** |

How to read the nominal p < 0.05 results (32 tests, so one or two are expected by chance):

* **Second important zone:** the sign is *negative*: more room went with worse results. That is the opposite of the
  hypothesis.
* **STP primary destination:**
  - positive among the refused setups;
  - but **negative on the baseline book**: the third with the least room to the primary destination was the best,
    8 winners and 1 loser for +108.4;
  - not significant live.

  It does not hold where it matters.
* **Opposing STP zone:**
  - The effect is the **zero-room group**: setups entered at or inside an opposing zone, 89 setups for −226.7.
  - **69 of the 89 were refused by C2**, and only 1 is in the baseline book.
  - Setups with any room to the zone (81) total −38.0.
  - This is the C2 alignment rule's territory, already in production.

Thirds of the baseline book, nearest important zone (near edge):

| Third | Trades | W/L | Win rate | Net | PF | Max DD |
|---|---|---|---|---|---|---|
| Ratio < 0.04 | 16 | 9/6 | 56.2% | +16.7 | 1.33 | 31.2 |
| 0.04–0.45 | 17 | 12/5 | 70.6% | +159.4 | 8.74 | 19.2 |
| ≥ 0.45 | 17 | 14/3 | 82.4% | +178.1 | 6.40 | 15.0 |

On the baseline book, more room to the nearest important zone looks better, but the correlation is not significant
(p 0.15). It does not repeat on the other samples:
* refused setups: thirds −185.4 / −346.9 / −288.2;
* every baseline setup: −184.0 / −185.3 / −97.0, rho −0.01.

In the refused and live samples, trades with the nearest important zone **beyond** the stop did *worse*:
* refused: 45 setups, 24.4% won, −240.4;
* live: 22 trades, 18.2% won, −93.8.

## Q4. By strategy, regime and direction

Main measure: nearest important zone, near edge. The full tables are in `analyse_output.txt`.

* **Strategy family (baseline book):** continuation rho +0.21 (26 trades), reversal +0.04 (24 trades).
  - Continuation trades with room below the stop made +191.3 over 24 trades; the 2 with more room made +57.9.
  - Reversal trades with room below the stop made +117.0 over 23; the 1 with more room lost −12.0.
  - In the refused sample, both families do *worse* with room beyond the stop (PF 0.27 and 0.39).
* **Strategy (baseline book):**
  - all 17 Bollinger bounce 5m trades had the zone inside the stop (+42.6);
  - all 4 EMA pullback trades did too (+70.6, 4 wins);
  - 13 of 14 slow grind trades did (+104.2).

  Each strategy's correlation is small or undefined: too few trades with room beyond the stop to compare.
* **Regime (baseline book):** trend rho +0.17 (36 trades), emerging trend −0.08 (13), one consolidation trade.
  Refused sample: trend −0.07, emerging −0.11, consolidation +0.11, none significant.
* **Direction (baseline book):** sell +0.26 (29), buy +0.25 (21), both p > 0.1. Refused: sell −0.02, buy −0.06.

No strategy, regime or direction shows a relationship that holds across samples.

## Q5. Would restricting entries on insufficient travel improve results?

Every observed ratio on every measure was swept as a cut-off on the baseline book: refuse when ratio < c.

| Measure | Cut-offs tested | Cut-offs that improve net | Best | Reference c = 1 (travel < own stop) | Chronological test |
|---|---|---|---|---|---|
| Nearest important zone, near edge | 36 | **0** | none | refuses 47: 33 winners +400.2, 13 losers −91.9 → +45.9 | nothing improves 23–26 Nov |
| Nearest important zone, far edge | 48 | **0** | none | refuses 44: 31W +392.1, 12L −85.9 → +48.0 | nothing improves |
| Next important zone beyond the entry | 49 | 2 | c=0.03: one −6.0 loser (+6.0) | refuses 42: 30W +379.4, 11L −67.5 → +42.3 | first-half best refuses 0 trades in the second half |
| Second important zone | 50 | **0** | none | refuses 15: 12W +170.9, 3L −20.4 → +203.7 | nothing improves |
| Nearest zone of any type | 35 | **0** | none | (all 50 below the stop) | nothing improves |
| Nearest opposing STP zone (D-7) | 9 | **0** | none | refuses 5: **5 winners +36.8, 0 losers** → +317.4 | nothing improves |
| STP intermediate destination | 28 | **0** | none | refuses 22: 15W +178.9, 7L −48.4 → +223.7 | first-half best loses −34.2 in the second half |
| STP primary destination | 30 | **0** | none | refuses 7: 6W +85.3, 1L −1.1 → +270.0 | nothing improves |

Baseline: +354.2, 50 trades, PF 4.41, max drawdown 26.4. No restriction lowers the drawdown without losing far more
net. Live trades do not support one either:
* the second-zone reference split went the wrong way (room below the stop +59.5 over 36, beyond it −337.0 over 125);
* the D-7 measure applied to only 16 live trades.

## Baseline book by strategy and by trading day

| Strategy | Trades | W/L | Win rate | Net | PF | Max DD | With room to the nearest important zone ≥ stop |
|---|---|---|---|---|---|---|---|
| Bollinger bounce 5m | 17 | 11/5 | 64.7% | +42.6 | 2.84 | 9.4 | 0 |
| Slow grind | 14 | 10/4 | 71.4% | +112.1 | 3.42 | 31.4 | 1 (+7.9) |
| Breakout | 5 | 2/3 | 40.0% | +42.0 | 3.33 | 12.0 | 1 (+50.0) |
| Bollinger bounce | 4 | 3/1 | 75.0% | +10.7 | 1.89 | 12.0 | 1 (−12.0) |
| EMA pullback | 4 | 4/0 | 100% | +70.6 | inf | 0.0 | 0 |
| Session sweep | 3 | 2/1 | 66.7% | +51.7 | 13.02 | 4.3 | 0 |
| Asian range breakout | 3 | 3/0 | 100% | +24.5 | inf | 0.0 | 0 |

| Day | Trades | W/L | Win rate | Net | PF | Max DD | With room ≥ stop |
|---|---|---|---|---|---|---|---|
| Mon 23 Nov | 9 | 7/1 | 77.8% | +95.5 | 7.37 | 15.0 | 1 (+7.9) |
| Tue 24 Nov | 8 | 8/0 | 100% | +137.5 | inf | 0.0 | 1 (+50.0) |
| Wed 25 Nov | 9 | 7/2 | 77.8% | +94.5 | 9.59 | 6.0 | 0 |
| Thu 26 Nov | 3 | 3/0 | 100% | +17.8 | inf | 0.0 | 0 |
| Fri 27 Nov | 6 | 2/4 | 33.3% | −7.3 | 0.53 | 14.2 | 0 |
| Mon 30 Nov | 6 | 3/3 | 50.0% | +2.3 | 1.08 | 15.6 | 0 |
| Tue 1 Dec | 4 | 2/2 | 50.0% | +1.2 | 1.06 | 21.4 | 1 (−12.0) |
| Wed 2 Dec | 5 | 3/2 | 60.0% | +12.7 | 2.23 | 6.0 | 0 |

Every trade, with each travel measure in pips and as a ratio to its stop, is listed at the end of `analyse_output.txt`.

## Conclusions

1. **Remaining travel to the next level is not a usable risk signal on the bot's own level map.** The levels are so
   dense that the nearest one is almost always inside the stop, and trades routinely pass through it. Using the
   zone's far edge, or the next or second zone for continuation trades, does not change this.
2. **No measurable, consistent relationship exists** between travel/risk and profitability, overall or by strategy,
   regime or direction. The few nominal effects reverse between samples.
3. **No restriction, at any cut-off, would have improved the baseline book.** Restrictions remove winners faster than
   losers, the D-7 measure most clearly (5 winners, no losers).
4. **The one structural-room effect with a real loss behind it is entering at an opposing STP zone**, and C2 already
   refuses it in production.
5. **Recommendation: no change.** Keep D-7 as decided ("not now"). Nothing to build. The live demo remains the judge.

## Limits

* **Small baseline book:** 50 trades over 8 trading days, one data snapshot. The refused and live samples are larger
  but come from setups that were refused or run under older code.
* **No full re-replay with restrictions:**
  - Removal is first-order: refusing a trade could free a slot for another trade (one trade per strategy, Option A).
  - Because no cut-off improved even the first-order result, no restriction was worth a confirmation replay.
* **Level coverage:** the bot's own level list. Weekly pivots are present only through STP's zones. STP's
  destinations count only where an agreeing opportunity existed.
  - For 4 of the 21 STP-authorised baseline trades, the authorising opportunity was not live in the journal
    reconstruction at the entry minute. Their destinations are not counted.
* **Simulated fills in candles** for samples A and B. Live pips in sample C.

## Files

`research/remaining_travel_20261204/`:
* `measure.py`: point-in-time travel measures; output `measures.json`, one row per trade or setup.
* `analyse.py`: relationships, groups, cut-off sweep, per-strategy and per-day tables; output `analyse_output.txt`
  and `analyse.json`.

Inputs read, not changed:
* the missed-opportunities replay output and refused setups (`research/missed_opportunities_20261203/` on its branch);
* the data snapshot `/home/autobot/research/remaining_travel_20261204/snap` (not committed).

## Decision (owner, 4 December 2026)

The owner accepted the recommendation:

* **The existing rules are kept.** No remaining-travel or room restriction is added.
* **D-7 stays deferred** ("not now").
* **The investigation is closed.** No implementation is authorised.
