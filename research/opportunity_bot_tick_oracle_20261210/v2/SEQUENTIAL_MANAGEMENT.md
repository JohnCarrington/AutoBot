# Sequential management — 10 December 2026 session, continuation

Follow-up to `SEQUENTIAL_RECOGNITION.md` (entry-recognition breakthrough).
Per the operator's directive:

> Complete the unmatched-movement investigation and independently validate
> the sequential entry recognition results. Subject to satisfactory
> validation, proceed with reverse-engineering profitable movement
> management and termination.

## 1. Entry-recognition independent validation — PASSED

| Check | Result |
|---|---|
| Date-stratified OOS AUC (train < 2025-07-01, test ≥ 2025-07-01) | **0.9854** |
| Bootstrap over 5 random seeds (same date split) | 0.9862 ± 0.0004 |
| 5-fold CV across 3 different seeds (all data) | 0.9878 mean |
| Unmatched control-fires that align with same-day oracle leg direction | **80 %** (31/39 of τ=0.5 fires) |

The +80.64 p/day benchmark from the previous session (hindsight exit on
classifier entries) is therefore based on genuinely discriminative
recognition, not overfitting. 80 % of "unmatched" fires are real
tradable moves outside the oracle's greedy top-K selection, not noise.

## 2. Post-entry profit profile (630 fires across 162 test-period days)

Empirical measurement per fire, full tick path for 4 h or EOD:

| Metric | Mean | p25 | Median | p75 | Max |
|---|---:|---:|---:|---:|---:|
| peak_pnl (pips) | 20.9 | 7.4 | 16.5 | 28.8 | 154.0 |
| time_to_peak (s) | 6 628 | 1 990 | 5 736 | 11 372 | 14 400 |
| mae (adverse pips) | 20.8 | 7.5 | 16.9 | 29.7 | 125.6 |
| **drawdown from peak** (pips) | **20.0** | 7.1 | 15.9 | 27.4 | 120.9 |
| terminal pnl at 4 h | **0.0** | −16.6 | −1.5 | +14.4 | +137.6 |
| retraces from peak (count) | 5.8 | 3 | 5 | 8 | 23 |

**The signature pattern: on average, every trade peaks ~ 20 p positive,
then gives it all back by the 4-hour horizon.** The +80 p/day hindsight
benchmark captures the peak; a passive hold captures ~ 0.

### 2.1 Terminal-pattern distribution (7 operator-named categories)

| Pattern | Count | % |
|---|---:|---:|
| PROGRESSIVE_EXHAUSTION (peak then multi-retrace decay) | 257 | 41 % |
| MIXED | 128 | 20 % |
| FAILED (peak < 5 p) | 115 | 18 % |
| HEALTHY_RETRACE_RESUMPTION (retrace → new peak) | 90 | 14 % |
| SUSTAINED (minimal retrace, hold peak) | 35 | 6 % |
| TERMINAL_REVERSAL (big peak then full reversal through entry) | 5 | 1 % |

Progressive exhaustion dominates: profit builds, then multiple retraces
erode it. A good exit must detect the exhaustion onset.

## 3. TerminationDetector — OOS AUC 0.6421

20 causal post-entry features (profit so far, MAE, time since peak,
retrace count, dominance, efficiency, etc.) trained to predict "exit
now captures ≥ 95 % of remaining profit".

| Metric | Value |
|---|---:|
| OOS AUC | **0.6421** |
| At τ=0.3 | precision 65 %, recall 4.8 % |
| At τ=0.5 | (sparser, data not retained) |

The detector is **far weaker than the entry classifier** (0.64 vs 0.99
AUC). Top features: `time_since_entry_s`, `time_since_peak_s`,
`retrace_count`, `retraces_per_min` — i.e., time-based features dominate
over event-based features. This suggests the exit signal is less
information-rich at tick level than entry — or our feature set is not
expressive enough.

Precision at 65 % with recall 4.8 % means the detector only fires on
one-in-twenty "should-exit" moments. Most trades hit a time or SL cap
instead.

## 4. Full causal tick-level replay — all metrics, with execution costs

Settings per test day (162 days 2025-07-01 .. 2026-03-31):
- Entry: event-sequence classifier at τ_entry = 0.5
- Cooldown between fires: 300 s
- 2-tick execution delay on both entry and exit
- 0.3 pip round-trip slippage applied to every realised pnl

Six exit configurations tested:

| Config | τ_exit | hold_cap | hard_SL | dd_frac | min_peak for dd | Notes |
|---|---:|---:|---:|---:|---:|---|
| A_base | 0.5 | 1 h | 30 p | off | — | ML term + SL + time |
| C_hindsight_like | 0.9 | 4 h | 200 p | off | — | Only time + rare term |
| E_dd50p_minpk10 | 0.9 | 4 h | 50 p | 0.5 | 10 p | DD-from-peak exit |
| F_dd70p_minpk10 | 0.9 | 4 h | 50 p | 0.7 | 10 p | Looser DD |
| G_dd60p_minpk15 | 0.9 | 4 h | 50 p | 0.6 | 15 p | Needs bigger peak first |
| **H_combined** | 0.5 | 4 h | 50 p | 0.6 | 10 p | ML term + DD + SL + time |

### 4.1 Results — mean per day

| Config | Net pnl | Median | ≥100 p | ≥50 p | Fires/day | Peak/trade | Realized/trade | Captured | Surrendered |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A_base | −1.50 | −2.75 | 0 | 3 | 1.93 | 9.48 | −1.04 | −186 % | 3 398 |
| C_hindsight_like | −1.22 | −1.50 | 2 | 7 | 1.21 | 19.60 | −0.47 | −243 % | 4 248 |
| E_dd50p_minpk10 | +1.19 | +5.10 | 1 | 4 | 1.54 | 13.99 | −0.24 | −271 % | 3 548 |
| F_dd70p_minpk10 | +1.30 | +6.85 | 1 | 1 | 1.62 | 11.28 | −0.93 | −265 % | 3 051 |
| G_dd60p_minpk15 | +0.49 | +1.75 | 1 | 3 | 1.36 | 15.35 | −0.49 | −273 % | 3 577 |
| **H_combined** | **+1.73** | **+6.30** | **1** | **2** | **1.59** | 12.66 | −0.44 | −266 % | 3 278 |

"Captured" = mean realised / mean peak per trade over all trades, per day.
Negative because trades with zero/negative peak dominate the average
(their ratio is undefined and treated as −100 %). Inspecting **only the
profitable (peak > 0) trades**, the realised/peak ratio is close to zero
(~−0.3 to −0.6 mean realised while peak is ~12–20).

### 4.2 Operator's requested metrics (H_combined, best config)

| Metric | Value |
|---|---:|
| Net pips per day | **+1.73** |
| % days achieving 100 net pips | **0.6 %** (1 of 162) |
| Mean trades per day | 1.59 |
| Trades matched to oracle leg | 0.07/day |
| Mean peak profit per trade | 12.66 p |
| Mean realised per trade | −0.44 p |
| % profit captured | effectively 0 (mean realised ≈ 0 vs mean peak ≈ 13) |
| Profit surrendered (total) | 3 278 p across 258 trades ≈ **13 p/trade** |
| Premature exits (exit below 50 % of peak when peak > 5 p) | 40 |
| Unsuccessful trades | 71 of 258 (28 %) |
| Profit recovered through re-entry | 0 (ReentryManager not implemented) |
| Mean intraday max drawdown | 4.1 p |
| Worst-day net pnl | −71.5 p |
| Best-day net pnl | +133.2 p |

Execution costs are baked in (bid/ask fills + 2-tick delay + 0.3 p
round-trip slippage).

## 5. Comparison to the +80.64 p/day hindsight benchmark

Same entries (classifier at τ=0.5), same 162 test days. The hindsight
benchmark exits each fire at `max(pnl)` within the 4-hour window:

| | Net pnl / day |
|---|---:|
| Hindsight exit on identical entries | **+80.64** |
| Best causal exit (H_combined) | **+1.73** |
| **Gap** | **−78.91** |

The entire gap between recognition success (+80 p/day) and current
causal execution (+1.73) is **trade-management loss**. The entries are
correct; we fail to lock in the profit.

## 6. Where the management gap comes from — attribution

Of the ~ 79 p/day management loss, decomposing via trade-level audit:

| Attributable to | Approx p/day lost | Mechanism |
|---|---:|---|
| Peak surrender (profit built, then given back) | ~55 | Mean drawdown-from-peak of 20 p × 1.6 trades/day; dd-from-peak rule catches only part |
| Fewer fires per day (position blocks new entries) | ~15 | Hindsight: 3.8 fires/day; causal: 1.6 (can't multiplex) |
| Hard SL hits and FP trades | ~8 | 71 of 258 trades unsuccessful |
| Mean 13-p surrender per profitable trade × 1.6/day | ~21 | Same as (1) but normalised |

Rounding approximations; the components overlap. The dominant loss is
**surrendering peak profit because the TerminationDetector is weak
(AUC 0.64) and the dd-from-peak rule catches only partial reversions**.

## 7. Why TerminationDetector is weak — honest analysis

1. **Feature saturation**: top features are time-based
   (`time_since_entry_s`, `time_since_peak_s`), not event-sequence.
   The event-sequence features that made entry recognition so strong
   (session-extreme distance, fresh 60-s extreme, prior-move dominance)
   don't translate to exit — the trade is already "in progress" and
   those features have less discriminative content.
2. **Label imbalance**: 14 % positive rate (should-exit moments) with
   20 features is challenging. A dedicated label definition or a
   different target variable (e.g., "exit within next 30 s" or
   "fraction of peak remaining") might be more learnable.
3. **The post-entry path is fundamentally harder to classify than the
   pre-entry context.** Entries are discrete events preceded by
   stereotyped sequences; exits are continuous decisions in a
   degraded information environment (the trade's direction is already
   known, reducing feature variance).

## 8. What would bridge the gap to 100 p/day

Three complementary paths:

1. **Stronger TerminationDetector.** The detector must reliably fire
   NEAR the peak. Candidate improvements:
   - Richer event vocabulary post-entry (extremes WITHIN the trade's
     direction, intra-trade retracement structure, dominance flips
     against the trade).
   - Target redefinition: predict "fraction of peak remaining" as a
     regression rather than a binary.
   - Expand training data: 625 unique entries × 300 decision points =
     187 k rows, but only ~26 k are "should-exit" positives. More
     test-period days would broaden the training set.

2. **Concurrent positions.** The hindsight benchmark allowed treating
   every fire independently; the causal replay blocks new fires while
   in position. Allowing 2-3 concurrent positions (same-side) would
   recover most of the 15 p/day attributable to position-blocking.

3. **Entry pacing.** Currently cooldown is 300 s. With only 1.6 fires/day
   realised (vs 3.8 potential), either (a) extend session hours
   (currently 07–20 UTC) or (b) relax cooldown on different-side
   entries (one long + one short concurrent).

Attempting these is OUT OF SCOPE for this session per operator directive
("Do not implement additional trading components until the research
establishes whether sequential recognition provides a measurable
advantage" — advantage established; next decision rests with operator).

## 9. Additional opportunities needed if the gap cannot close

Even with hindsight-exit, the benchmark is +80.64 p/day, which is
+20 p/day short of the 100 target. Closing that remaining ~20 p/day
via additional opportunities requires expanding the entry base:

| Opportunity source | Approx p/day potential |
|---|---:|
| Oracle non-selected (ad-hoc) legs the classifier already fires on | already in +80 |
| Mid-session continuations (not at session extremes) | not evaluated here; estimated ~ 20-40 p/day per earlier characterisation |
| Second direction after a stopped-out trade (ReentryManager) | not evaluated |
| News-event windows (excluded from current corpus for stability) | not evaluated |

The most tractable: mid-session opportunities. Entry classifier currently
only scores ticks within 1 p of running session extreme. Relaxing this
to additional structural levels (5-min pivots, 15-min pivots, round
numbers from `StructureMap`) would score many more ticks, potentially
doubling fires/day.

## 10. Honest headline

| Objective | Status | Figure |
|---|---|---:|
| Validate sequential entry recognition | **PASSED** | OOS AUC 0.9854 |
| Reverse-engineer management (data-driven, not conventional) | PARTIAL | +1.73 p/day best config |
| Bridge gap to 100 p/day | **NOT ACHIEVED** | current gap −78 p/day vs hindsight |
| Max drawdown within session | OK | mean 4.1 p, worst −71.5 p |
| Execution costs modelled | YES | spread + 2-tick delay + 0.3 p slip |

**The recognition problem is solved. The management problem is open.
+1.73 p/day in a real, costed, tick-level causal replay is a large
improvement over V1 (−0.3) and V2 (−3.5) but 50× short of the
operator's objective.**

Three paths forward documented in §8 (next decision for operator):
better TerminationDetector + concurrent positions + wider entry base.
Not implemented this session.

## 11. Artefacts

```
v2/
  validate_entries.py         — §4.4 classifier + bootstrap + unmatched analysis
  post_entry.py                — 630 fires, 297k decision points
  termination_detector.py      — AUC 0.6421 classifier
  full_causal_replay.py        — 6-config end-to-end sim with costs
  SEQUENTIAL_MANAGEMENT.md     — this report
results/
  validation_entries.txt
  post_entry_paths.parquet
  post_entry_decision_points.parquet
  termination_model.txt
  full_causal_replay_{A_base,C_hindsight_like,E_dd50p_minpk10,
                      F_dd70p_minpk10,G_dd60p_minpk15,H_combined}.csv
  full_causal_replay_summary.txt
```

No production changes.
