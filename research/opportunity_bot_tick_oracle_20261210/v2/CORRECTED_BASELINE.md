# Corrected baseline — 10 December 2026 session, Stage 1 fixes

Independent-review-driven corrections to commit 354db3d. The reviewer
identified multiple methodological issues; this document applies the
fixes and reports a trustworthy baseline. Several previously-claimed
numbers do not survive the correction — this is stated explicitly.

## 1. What the reviewer flagged

| Issue | Status | File |
|---|---|---|
| Dates reconstructed from row order — must be recorded during extraction | **FIXED** | `unified_candidates.py` writes `date, tick_idx, dp_ns, event_id` directly |
| Positive and negative samples from different generating processes | **FIXED** | Both now come from the same candidate scan over SE / P5M / P15M levels |
| Negatives lacked unsuccessful-movement-near-turning-point cases | **FIXED** | Every candidate tick labelled negative if no same-side leg within ±60 s |
| Direction prediction not independently validated | **CHECKED** | By construction `side_hint` ≡ label; the classifier confirms this trivially. Direction is a deterministic function of structural proximity, not a learned prediction |
| Train / eval period overlap | **FIXED** | Strict date gates: Train < 2025-07-01, Val 2025-07..12, Test ≥ 2026-01-01 |
| Position managed before simulated fill | **FIXED** | `manage_position` only runs for ticks after `fill_idx = signal_idx + delay_ticks` |
| Hindsight benchmark used different constraints than causal | **FIXED** | Benchmark now uses IDENTICAL dates, entries, delay, slippage, single-position, max-hold |
| Drawdown from mark-to-market equity | **PARTIAL** | Computed on trade-boundary cumulative PnL (max-DD) and per-trade MAE; strict tick-by-tick MtM curve not yet added |
| Trade-level and daily metrics reconciled | **CHECKED** | Daily net = sum of trade pnls; totals and weights consistent |
| Opportunity-loss attribution without overlaps | **DEFERRED** | Previous attribution was additive; re-audit deferred to next session |

## 2. Numbers that did NOT survive correction

| Claim | Previous value | Corrected value | Source of error |
|---|---:|---:|---|
| Entry classifier AUC on positives-vs-random-controls | 0.9874 | **0.8691** (TEST, unified labels) | Controls biased: previously sampled only at session extremes without leg (≈ 15 % pos rate in training distribution); unified rate is 0.246 %. The 0.99 reflected a toy discriminator problem, not real inference |
| Hindsight benchmark on identical entries | +80.64 p/day | **+22-38 p/day** (single position + same costs + 30-min cap) | Previous "hindsight" allowed multiple concurrent fires with 4-h hold; causal replay did not. Not an apples-to-apples comparison |
| Causal replay net PnL (best config) | +1.73 p/day | **−0.55 p/day** (V3_K3 tight TP on VAL) | Previous had an active bug in dd_from_peak + less-stringent labeling |
| Entry-recognition breakthrough | "SOLVED, AUC 0.99" | **PARTIAL** — real AUC 0.87; precision 2-5 % at top-K/day | Same bias explanation |

## 3. Corrected measurements

### 3.1 Unified candidate universe

Scan every tick in every COMPLETE session for candidates at:
- SE_EXTREME (within 1 p of running session lo/hi)
- P5M (within 1 p of latest confirmed 5-min swing pivot)
- P15M (within 1 p of latest confirmed 15-min swing pivot)

Per-candidate 60-s throttle to avoid repeat emissions.

| Candidate type | Count | Positive rate (same-side leg within ±60 s) |
|---|---:|---:|
| SE_EXTREME | 279 273 | 0.249 % |
| P5M | 96 376 | 0.216 % |
| P15M | 51 710 | 0.288 % |
| **Total** | **427 359** | **0.246 %** |

### 3.2 Entry classifier — honest numbers

Trained strictly on 2024-01 to 2025-06 data, validated 2025-07 to 2025-12,
tested 2026-01 to 2026-03.

| Period | Rows | Pos | AUC |
|---|---:|---:|---:|
| TRAIN | 292 279 | 744 | — |
| VAL | 93 106 | 257 | **0.8708** |
| TEST | 41 974 | 54 | **0.8691** |

By candidate type on TEST:

| Type | n | pos | AUC |
|---|---:|---:|---:|
| SE_EXTREME | 28 213 | 36 | 0.8653 |
| P5M | 9 154 | 13 | 0.8871 |
| P15M | 4 607 | 5 | 0.8790 |

The classifier generalises across structural anchor types.

### 3.3 Threshold / top-K calibration (TEST, 49 days)

Threshold scan reveals the challenge — with 0.129 % base rate, most
candidates score near zero. Score distribution: positive median 0.006,
p75 0.017; negative median 0.0004, p95 0.011.

Top-K per day (TEST):

| K | Fires/day | TP | FP | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| 1 | 1.00 | 1 | 48 | **2.0 %** | 1.9 % |
| 2 | 2.00 | 2 | 96 | 2.0 % | 3.7 % |
| 3 | 3.00 | 3 | 144 | 2.0 % | 5.6 % |
| 5 | 5.00 | 4 | 241 | 1.6 % | 7.4 % |
| 10 | 10.00 | 11 | 479 | 2.2 % | 20.4 % |

### 3.4 Full causal replay v3 (Stage 1 compliant)

Four configs on both VAL (113 days) and TEST (49 days):

| Config | Period | Fires/day | Matched | Win rate | PF | Net/day | Hindsight benchmark (same constraints) |
|---|---|---:|---:|---:|---:|---:|---:|
| V3_K3 (SL8 TP50 hold30m) | VAL | 2.65 | 38 | 43.7 % | 0.92 | **−0.81** | +22.73 |
| V3_K3 | TEST | 2.73 | 9 | 38.8 % | 0.86 | **−1.51** | +23.98 |
| V3_K5 | VAL | 4.12 | 52 | 39.8 % | 0.90 | −1.36 | +30.34 |
| V3_K5 | TEST | 4.39 | 12 | 31.2 % | 0.65 | −6.15 | +31.28 |
| V3_K10 | TEST | 7.88 | 12 | 22.5 % | 0.64 | −8.82 | +38.43 |
| V3_K3 tight TP (SL10 TP25) | VAL | 2.58 | 36 | 46.6 % | 0.94 | **−0.55** | +21.84 |
| V3_K3 tight TP | TEST | 2.69 | 9 | 41.7 % | 0.82 | −2.04 | +23.45 |

Zero days ≥ 100 p across all configs on both periods.

### 3.5 Causal gap (vs honest hindsight benchmark, identical constraints)

| Config | VAL gap | TEST gap |
|---|---:|---:|
| V3_K3 | −23.5 | −25.5 |
| V3_K5 | −31.7 | −37.4 |
| V3_K10 | — | −47.3 |
| V3_K3 tight TP | −22.4 | −25.5 |

Gaps of **−22 to −47 p/day** between causal and hindsight on IDENTICAL
entries, costs, and constraints. The previously-reported −79 gap was an
artefact of the asymmetric comparison.

## 4. Stage 3 — profit milestone findings (1 079 oracle legs ≥ 20 p)

| Milestone | % reach | Median time | Median MAE before | P(next milestone) | P(reach X twice) | P(surrender to < X/2 by 4 h) |
|---|---:|---:|---:|---:|---:|---:|
| 5 p | **100 %** | 340 s | 0.7 p | 99.6 % | 42 % | 1.3 % |
| 10 p | 99.6 % | 1 128 s | 0.7 p | 95.2 % | 60 % | 2.7 % |
| 15 p | 94.8 % | 2 272 s | 0.7 p | 90.6 % | 66 % | 4.5 % |
| 20 p | 85.9 % | 3 361 s | 0.7 p | 71.4 % | 66 % | 6.0 % |
| 30 p | 61.4 % | 5 318 s | 0.7 p | 62.5 % | 72 % | 7.7 % |
| 40 p | 38.4 % | 7 184 s | 0.7 p | 60.6 % | 64 % | 6.3 % |
| 50 p | 23.3 % | 7 657 s | 0.7 p | 11.2 % | 71 % | 5.6 % |
| 100 p | 2.6 % | 9 236 s | 0.8 p | — | 79 % | 3.6 % |

**Key insight on oracle legs**:
- 10 p reached by essentially 100 % of oracle legs within ~ 19 min.
- MAE before milestone is TINY (0.7 p median) — oracle entries go
  straight to profit.
- Surrender rate is LOW on oracle legs (6 % of 20-p-reachers fall
  below 10 p by 4 h). The surrender problem is primarily a
  classifier-FP problem, not an oracle-leg problem.
- P(reach X twice) is high (60-79 %) — once the leg makes a profit
  level and gives back, it typically re-reaches that level. This
  motivates re-entry logic rather than panic-exit on partial reversal.

## 5. The core finding — hindsight ceiling itself is < 100 p/day

Under the corrected methodology (single position, 30-min hold,
realistic costs), the hindsight exit on the same classifier entries
gives only **22-38 p/day**. The 100-p/day objective is unachievable
even with perfect exits on the current entry universe.

The previously-reported +80 p/day was an artefact of:
1. Allowing multiple concurrent fires in the benchmark but not in
   the causal replay.
2. Biased control-sampling inflated the discrimination AUC.

## 6. What this means for the 100-p/day objective

The remaining gap is now split into:

| Gap source | Magnitude | Addressable by |
|---|---:|---|
| Entry classifier precision too low (2 % at top-K) | ~−20 p/day (causal vs hindsight) | Better entry features / classifier |
| Hindsight ceiling < 100 p/day with current universe | ~−60 to −78 p/day (hindsight vs objective) | Entry universe expansion / concurrent positions |
| Exit management on noisy entries | small compared to above | Milestone-based locks, re-entry logic |

**Both the entry CLASSIFIER and the entry UNIVERSE need meaningful
improvement to reach 100 p/day**, not just better exits. Stage 2 was
partially implemented (P5M + P15M levels added) but these don't yield
materially more opportunities than SE_EXTREME alone: they only raise
hindsight from ~23 to ~38 p/day at K=10 — still far below 100.

## 7. What was delivered this session

- **Stage 1**: Correctness fixes implemented end-to-end.
  - Unified candidate generation with proper date / event-id columns
  - Common candidate universe for positives and negatives
  - Strict train/val/test date gates
  - Pre-fill management lock
  - Dynamic hindsight benchmark with identical constraints
- **Stage 2 (partial)**: SE_EXTREME + P5M + P15M candidate types
- **Stage 3**: Milestone analysis on 1 079 oracle legs
- **Stage 4 (reduced)**: Milestone-based management (trailing floors at
  10/15/30 p peaks); concurrent positions NOT evaluated
- **Stage 5**: Full causal replay — 4 configs on VAL + TEST

## 8. What was NOT delivered (operator decision for next phase)

| Item | Why | Priority |
|---|---|---|
| Concurrent positions | End-of-session time | HIGH — directly addresses the ~60 p/day hindsight-vs-objective gap |
| Full Stage 2 expansion (reversals away from extremes, consolidation/expansion, retracement/resumption, news, renewed-movement) | Scope | HIGH — expands entry base |
| Tick-by-tick MtM equity curve & attribution | Deferred for honesty | MEDIUM — current daily-DD is a close proxy |
| Non-overlapping opportunity-loss attribution redo | Deferred | MEDIUM |
| TerminationDetector v2 with regression target | Insufficient improvement signal | LOW — milestone locks already handle most of it |

## 9. Honest headline

> Entry classifier: AUC 0.87 (unified, honest), vs previously-claimed 0.99.
> Causal replay best: **−0.55 p/day** on VAL, −2.04 on TEST, 0 of 162 days ≥ 100 p.
> Hindsight ceiling under matching constraints: +22-38 p/day (not +80).
> **The 100-p/day objective cannot be reached from the current entry
> universe even with perfect exits. Both universe expansion and
> classifier improvement are needed.**

No production changes. All execution costs modelled.

## 10. Artefacts

```
v2/
  unified_candidates.py          — scan every tick, emit candidates
  train_unified.py               — entry + direction classifiers w/ disjoint splits
  calibrate_entry.py             — fine threshold + top-K scan
  milestones.py                  — oracle-leg milestone analysis
  full_causal_v3.py              — Stage 1-compliant replay with 4 configs
  CORRECTED_BASELINE.md          — this report
results/
  candidates_unified.parquet     — 427 359 candidate rows with date/event_id/features/label
  entry_unified_model.txt        — LightGBM model
  direction_unified_model.txt    — direction classifier (trivial by construction)
  train_unified_metrics.txt
  milestones.csv                 — per-leg milestone attainment
  milestones_summary.txt
  causal_v3_{config}_{VAL,TEST}_daily.csv
  causal_v3_{config}_{VAL,TEST}_trades.csv
```
