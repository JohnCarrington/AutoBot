# 100 pips: reverse engineering every complete trading day

10 December 2026. User's exam question: find 100 pips worth of historical
movements each day, identify what strategy/strategies and machinery could
exploit those movements, independent of AutoBot's existing rules.
Research only. No production changes.

## Daily opportunity census

Source: same two archived candle directories documented in
MOVEMENT_ENGINES_20261210.md, 637 exact 06:00–20:30 UK 5m sessions,
modelled 0.9-pip round trip cost. No existing filters or fixed daily
trade quota. One position at a time to avoid counting overlapping
exposure as distinct price movement. Opposite-direction swings allowed.
For each day, increment exact hindsight optimization until the first
trade count at which at least 100 pips is available (maximum possible
pips at that count). Separately calculate the maximum with unlimited
nonoverlapping trades. This is an oracle label, not achievable evidence.

Every session contained 100 net pips. Lowest unlimited ceiling 147.6
pips (27 May 2024), average 393.1. Selected sequence mean 118.09; 1,807
individual moves, 75,226.0 total net hindsight pips.

| Minimum number of positions for 100 pips | Sessions |
|---|---:|
| 1 | 94 |
| 2 | 241 |
| 3 | 144 |
| 4 | 88 |
| 5 | 29 |
| 6 | 17 |
| 7 | 9 |
| 8 | 6 |
| 9 | 6 |
| 10 | 1 |
| 12 | 1 |
| 13 | 1 |

479/637 (75.2%) at most three, 567/637 (89.0%) at most four, 70/637
(11.0%) need five or more. Trade count is an output, not a constraint.

### Concrete historical days (UK time, hindsight only)

- 2 Jan 2024: SELL 08:15–16:40, 142.6 net pips, 19.8-pip internal
  pullback. One sustained move after an opposing drive.
- 3 Apr 2025: BUY 06:00–11:20, 137.0 net, 11.4-pip pullback.
- 16 Feb 2026: thirteen moves, 100.45 net. Alternating range rotations
  and extensions, 4.2–18.85 pips each. Twelve of the starts were in a
  compressed 60-minute context. A single large-move strategy cannot
  extract this historical sequence.
- 23 Mar 2026: BUY 11:00–14:35, 211.3 net, 59-pip peak retracement;
  first start was in a compressed 60-minute context.
The complete dated selection and per-leg timestamps are in the CSVs.
Start/end indices are from 06:00, measured in 5-minute completed quotes.

## What was observable at each selected start?

Use the prior 60 minutes of completed prices at the exact hindsight
entry, including pre-session quotes. In order: opposing drive = prior
net change >=10 pips against the next direction and price <=5 pips from
the adverse 60m extreme; direct continuation = prior net change >=5
pips in next direction; compressed = 60m closing range <=15; residual
turn/retracement or mixed. Classes are descriptive, depend on hindsight
direction, not entry instructions. Compression does not imply a breakout.

| Prior context | Legs | Net opportunity | Share | Median duration |
|---|---:|---:|---:|---:|
| Turn after opposing drive | 981 | 44,243.5 | 58.8% | 200 min |
| Compressed range | 716 | 26,266.9 | 34.9% | 150 min |
| Mixed/rotation | 83 | 3,238.5 | 4.3% | 165 min |
| Direct continuation after earlier progress | 27 | 1,476.9 | 2.0% | 210 min |

Together opposing drive and compression account for 93.7% of the
selected opportunity (by pips); this dominance partly reflects
selection of optimal turning points. It does not prove every turn or
compression profitable. 936/1807 (51.8%) progress <3 pips in first 5m;
436/1807 (24.1%) progress >=10 in first 15m; 998/1807 (55.2%) suffer at
least 8 pips of internal retreat, 654 (36.2%) >=12. 435 moves <20 pips,
of which 275 begin in compressed context. They contribute 5,824.75 net
pips; low-volatility days depend disproportionately on smaller swings.

### How much is sacrificed if recognition is late?

Keep the prescribed hindsight direction and endpoint; delay entry.
5/15/30 minutes retain 90.8/81.8/73.1% of selected pips. 379/230/151
of the original 637 selected daily sequences respectively still achieve
100; this does NOT exclude alternative movements that day. Waiting for
2/5/10 pips of favourable progress from the known extreme retains
88.2/81.2/69.5%, respectively. Timing matters; forced late confirmation
may require capturing additional movements. Hindsight-only diagnostic.

## Causal recognition tests derived FROM the selected legs

A "watch" is armed on both sides using the above observable prior
conditions. Rebound from an actual recently armed adverse extreme
triggers once at a threshold crossing. No future extrema or original
AutoBot strategy. Choose threshold {1,2,3,5} and watch horizon
{15,30m} on 2024 for F1 against selected target starts (+0 to 15m).
Turn selects 5 pips / 15m; compression selects 2 pips / 30m.
Combined priority turn over compression. Recognition means correctly
directed observation during the first 15 minutes of a selected move.

| Combined watches | 2024 | 2025 | 2026 |
|---|---:|---:|---:|
| Selected legs detected | 631/748 | 510/612 | 380/447 |
| Signals | 8,639 | 8,343 | 4,515 |
| Signals matched to selected start | 708 | 582 | 436 |
| Reached +20 before -8, next 3h (close observed) | 16.4% | 18.4% | 13.3% |
| Hindsight ceiling, no cap (pips/day) | 171.73 | 196.88 | 155.49 |
| Hindsight days >=100, no cap | 239/254 | 252/255 | 114/128 |
| Hindsight days >=100, same count as original selected sequence | 100/254 | 139/255 | 40/128 |
| Actual trail 8 benchmark net | -1,662.5 | -2,069.7 | -1,259.9 |
| Actual trail 16 benchmark net | -1,069.3 | -330.7 | -31.0 |

605/637 days have >=100 available with these causal candidate entries
and **hindsight** rejection of false entries and perfect exit selection.
No fixed quota applied. 1521/1807 legs recognized in 15m. Most signals
do not match *the selected sequence*; not all unmatched signals are
unprofitable (other profitable moves exist). A separate first-passage
label exposes the actual selectivity problem. Both executable-close
benchmarks fail. No evidence that the candidate engine trades 100/day.

Candidate-specific gradient boosting on prior-only 5m path variables,
trained Jan–Jun 2024 to identify target-leg starts and selected threshold
on Jul–Dec 2024: in 2025 target match precision rises from 7.0% to 19.9%,
recall falls from 83.3% to 53.1%, and perfect hindsight unrestricted
exit ceiling achieves 100 on only 126/255 days; 2026 detects 212/447,
30/128 potential days. Trail-16 diagnostic +235.2 in 2025 but -368.8
in 2026. Candidate screen does not demonstrate consistent profitability.
Selection of targets and watches used all 2024, so the 2024 halves
are not fully independent. 2025/26 are chronological comparisons;
their broad opportunity distributions were known before this experiment.

## Recommendation: build around three opportunity types, not existing strategies

These are **research hypotheses**, not approved trade admission rules;
the actual price-only variants above failed.

1. **Opposing-drive reversal / transition.** This is the first research
   priority (58.8% selected pips). Maintain both potential directions,
   track the previous drive and the evolving extreme, arm before the
   reversal is obvious. Need a discriminator between genuine exhaustion,
   failed extensions and ordinary continuation, using tick-level
   directional response, retest behaviour, realized volatility, actual
   spread and point-in-time contextual evidence. Price-close rebound
   alone is insufficient; do not blindly fade a trend. Hold for
   subsequent directional legs, with exit on invalidated premise rather
   than every ordinary counter-move.
2. **Compression expansion.** Arm while movement is still contained,
   identify whether an initial displacement is sustained or a false
   break. Need continuously updated range boundaries, directional
   acceptance/rejection at edges, volatility transition detection,
   and rapid actual quote reaction. Slow and fast expansion share
   directional intent but need different entry timing and management.
3. **Range rotation / short swing harvesting.** For quiet sessions where
   large movements are insufficient, the census identifies repeated
   4–20-pip movements. Track evolving boundaries and genuine rejection
   on both sides, avoid forcing a breakout trade, and explicitly
   account for spread relative to small swing sizes. This requires
   sub-5m/tick execution and much stronger cost/false-signal controls;
   no evidence yet that those smaller movements are practically capturable.
   Direct continuation is handled by persistence/re-entry rather than
   requiring a separate universal state classification.

Common machinery (hypotheses derived from the above, no AutoBot
constraints): continuous bid/ask observer with variable horizons; rolling
range/extreme tracker; independent directional hypotheses (not mutually
exclusive universal regimes); candidate scoring/ranking with uncertainty,
competition for execution and actual spread/slippage; stateful management
that distinguishes normal pullback vs premise failure; opportunity
ledger to record why every significant movement was missed, along with
all false entries. Reversal/rotation/expansion may occur within the
same session; no fixed count, no forced reversal just to enter again,
no forced trade to hit a daily quota. Close by session end in these tests.

Evaluate each day against 100-pip reference and unrestricted ceiling,
report trade P&L separately. Record recognition latency, selection errors,
adverse excursions and exit giveback. Use chronological validation and
adversarial lookalikes, not maximum retrospectively chosen P&L.

The missing raw 713-day bid/ask tick archive and synchronized contextual
data are still material blockers for testing absorption, fast rejection,
intrabar protection and news executions. Order flow is not available
from these OHLC files; FX dealer quotes are not a market-wide order book.
Do not claim such features tested. Modelled 0.9 spread and close-only fills
are optimistic. No deployment or live changes, no evidence of a
guaranteed daily target.

## Reproduce

From research/opportunity_first, NumPy and scikit-learn:
    python target_100_census.py --archive "$ARCHIVE" --live "$LIVE" --output target100
    python target_100_recognition.py --archive "$ARCHIVE" --live "$LIVE" --census target100 --output target100/recognition.json
    python target_100_discriminator.py --archive "$ARCHIVE" --live "$LIVE" --census target100 --output target100/discriminator.json
    python test_target_100.py

Results in results_20261210_target100; per-leg CSV gzip-compressed
(losslessly) for storage. Three direct tests passed: DP equality and
minimal count, prefix invariance, and restricted unlimited ceiling.
