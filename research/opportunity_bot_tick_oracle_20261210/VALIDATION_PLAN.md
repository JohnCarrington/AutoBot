# Opportunity Bot v2 — validation plan

Pre-implementation plan for how we will decide whether each component in
`ARCHITECTURE.md` is working, before any of them are built.

## 1. Data splits

The 2026-Q1 slice can no longer be treated as an out-of-sample holdout
(prior-session decisions used it for machinery-tuning disclosures). All
three splits (2024 / 2025 / 2026-Q1) are now **jointly informed** and
must be used for component tuning and sanity. A **new unseen holdout**
must come from fresh data not yet in the archive — this is not
available in-session.

| Split | Role | Days (COMPLETE only) |
|---|---|---:|
| 2024 full year | component tuning + model fitting | 213 |
| 2025 full year | parameter cross-validation | 240 |
| 2026-01-01 .. 2026-03-31 | informed sanity (NOT holdout) | 49 |
| TBD — any post 2026-03-31 ticks | **true holdout** when available | 0 |

All training/tuning must leave the true holdout untouched until final
end-to-end evaluation.

### 1.1 Session class gating

All component-level metrics and all end-to-end metrics are computed
**on COMPLETE sessions only** (≥ 60 k ticks, ≥ 20 hour-span).
Fragment and partial sessions are measured separately for information
but do not count toward the 100 p/day target.

### 1.2 Oracle-leg labels

The 1 300 oracle legs in `results/selected_legs.csv` are the positive
labels for recognition components. Each leg has `(date, entry_bar,
exit_bar, side, pnl_pip)`. Leg entry tick = argmin(ask) in entry_bar
(long) / argmax(bid) in entry_bar (short).

### 1.3 Negative labels

For precision/recall of recognition components we need non-leg ticks.
Strategy: at every tick where NO oracle leg is active (not within any
leg's `[entry_ns, exit_ns]` span), sample at random with probability
calibrated to match the leg base rate (so classifier-style metrics are
comparable).

## 2. Per-component acceptance criteria

Each component in `ARCHITECTURE.md § 2` is accepted only if ALL of its
acceptance tests pass. Failing a test does not retire the component —
it triggers a design iteration before moving on.

### 2.1 `TimescaleBus`

| Test | Pass condition |
|---|---|
| Completeness | Every statistic requested at every leg start is computable with no look-ahead (no future ticks used). Formal check: unit test. |
| Latency budget | Tick-to-published-state ≤ 10 ms on a 5-year replay. |

No quantitative "edge" tests — the bus is infrastructure.

### 2.2 `StructureMap`

| Test | Pass condition |
|---|---|
| Level coverage | ≥ 50 % of missed legs have a same-side `StructureMap` level within 10 pips at leg start. (Probe-C-style evaluation, using swing-pivot + session + D-1 refs). |
| Level persistence | Average level age before being invalidated ≥ 30 min. (Sanity: levels don't churn every tick.) |

### 2.3 `ExhaustionDetector`

| Test | Pass condition |
|---|---|
| ROC AUC | AUC of `exhaustion_score` labelling matched = leg_start ± 15 s window vs 10× random-tick baseline ≥ 0.70. |
| Component ablation | Each of the 4 components (rate-of-change decay, spread widening, time-at-extreme, structural proximity) must contribute ≥ +0.02 AUC when added to an ablated baseline. |
| Precision at operating point | Precision ≥ 25 % at a recall ≥ 60 %. |

### 2.4 `TransitionRecognizer`

| Test | Pass condition |
|---|---|
| Early-detection rate | ≥ 70 % of tight-matched legs detected within 30 s of leg_start. |
| False-positive per day | ≤ 15 false fires per COMPLETE session on the random-tick baseline. |
| Component ablation | Each evidence tag (run-of-same-direction-micros, 5-min range break, structural-level clearance) must contribute ≥ +5 % early-detection rate at the same FP budget. |

### 2.5 `MagnitudeEstimator`

| Test | Pass condition |
|---|---|
| Quantile calibration | For each predicted quantile (p25, p50, p75) of leg magnitude: observed empirical frequency within ± 10 % of nominal. |
| MAE calibration | p75 predicted MAE within ± 2 pips of observed p75 MAE on held-out legs. |

### 2.6 `HypothesisArbiter`

| Test | Pass condition |
|---|---|
| Directional agreement | On matched legs, arbiter's leading hypothesis = leg direction at leg_start − 30 s on ≥ 80 % of them. |
| Latency to flip | Median time from directional-signal onset to arbiter flip ≤ 60 s. |

### 2.7 `EntryTrigger`

| Test | Pass condition |
|---|---|
| Match rate | ≥ 40 % of oracle legs matched by tight rule (lag ≤ 30 min, same side) — up from V1's measured ~5 %. |
| Lag reduction | Median lag of matched entries ≤ 60 s — down from V1's ~ 741 s. |
| False-positive overhead | False-positive loss (−D_pnl on unmatched entries) ≤ 10 pips/day in attribution rerun. |

### 2.8 `PositionManager`

| Test | Pass condition |
|---|---|
| Capture ratio | On matched entries (via simulated replay), median `D_pnl / leg_A_pnl` ≥ 0.50 — up from 0.16. |
| Stop placement sanity | Average initial-stop distance within ± 3 pips of the nearest structural level behind entry. |

### 2.9 `TerminationDetector`

| Test | Pass condition |
|---|---|
| Timing | On oracle legs replayed, median termination-signal fires within ± 15 s of leg_end. |
| Giveback | Median post-termination adverse move ≤ 5 pips vs leg's peak (i.e., exit near the peak). |

### 2.10 `ReentryManager`

| Test | Pass condition |
|---|---|
| Rescue rate | Of stopped-out matched trades where the move continued profitably ≥ 20 pips, the reentry rule would have fired on ≥ 50 % of them. |
| False re-entry | ≤ 20 % of re-entries that were themselves losers. |

### 2.11 `AttributionLoop`

| Test | Pass condition |
|---|---|
| Residual check | Replicate the `attribution_breakdown.py` identity check: residual `|A − D − (MISSED + LATE + EXIT + FP)|` ≤ 1 p/day on every day. |

## 3. End-to-end acceptance criteria

After all component acceptance tests pass, the full stack is run
end-to-end over DEV (2024), VAL (2025), and sanity-TEST (2026-Q1).
Separate COMPLETE / PARTIAL / FRAGMENT reporting.

### 3.1 Objective

Mean net pips per day, **COMPLETE sessions**, DEV and VAL:

| Verdict | DEV_2024 | VAL_2025 |
|---|---:|---:|
| **Objective met** | ≥ 100 | ≥ 100 |
| Significant improvement | ≥ 40 | ≥ 40 |
| Incremental improvement | > 0 | > 0 |
| No improvement | ≤ V1 best | ≤ V1 best |

Objective = 100 net pips/day on both DEV AND VAL. Partial-credit tiers
are declared explicitly if 100 is not met.

### 3.2 Independence of splits

Under all tiers, **no parameter may be tuned on VAL**. A change to any
component after VAL metrics are read requires the previous VAL run to
be discarded and a new VAL run repeated.

### 3.3 Session class decomposition

| Session class | n (DEV) | target net p/day |
|---|---:|---:|
| COMPLETE | 213 | ≥ 100 |
| PARTIAL | 47 | ≥ 0 (no loss) |
| FRAGMENT | 54 | ≥ −5 (small acceptable loss) |

### 3.4 Attribution regression

After end-to-end run, rerun `attribution_breakdown.py` on v2 output.
Required reductions vs v1 baseline on 704 days:

| Component | v1 | v2 target |
|---|---:|---:|
| MISSED | 60 | ≤ 30 |
| LATE_ENTRY (tight-match) | 11 | ≤ 5 |
| EXIT_SHORTFALL | 14 | ≤ 10 |
| FALSE_POS_COST | 5 | ≤ 10 |

Sum of v2 losses ≤ 55 p/day (vs v1 ~ 90 p/day), consistent with an
A − D ≤ 55 p/day result and A ≈ 123 p/day on COMPLETE sessions.

## 4. Supervised classifier as a hypothesis — NOT a top-level assumption

The architecture may use a supervised classifier inside
`ExhaustionDetector`, `TransitionRecognizer`, or `MagnitudeEstimator`.
It may NOT be assumed as the backbone decision machinery.

### 4.1 Where a classifier could live

- **`ExhaustionDetector`**: input = 60-s feature vector (rate-of-change
  decay, spread widening, time-at-extreme, structural proximity).
  Target = within-15 s-of-leg-start positives vs random-tick negatives.
- **`TransitionRecognizer`**: input = recent tick signature. Target =
  same.
- **`MagnitudeEstimator`**: input = conditions at trigger.
  Target = future leg amplitude (quantile regression).

### 4.2 Head-to-head evaluation

For each named component, two implementations are prepared:

1. **Hand-engineered**: a small set of rule combinations derived from
   the pattern analysis (e.g., `pre_range ≥ 4 p AND tick_density > μ`).
2. **Supervised classifier**: gradient boosting on the same feature
   set.

Both are validated with CV on DEV and measured on VAL. The classifier
is retained ONLY if its VAL AUC > hand-engineered AUC + 0.05 (i.e., a
meaningful lift), and only if its feature importances are
interpretable.

**No neural networks.** Interpretability is required because
`AttributionLoop` must explain each component's decisions.

### 4.3 No look-ahead features

The classifier cannot use any feature computed from ticks at or
after the decision timestamp. This includes:
- No forward-looking windowed stats.
- No "leg-end" labels leaking into training ticks.
- No same-day summary stats (e.g., "today's range so far" is fine;
  "today's high − today's low" is not).

Feature audits are mandatory before training.

### 4.4 Classifier null-hypothesis section

If both implementations fail to meet component acceptance (§ 2), that
is informative — it means the component's signal is weak to begin with
and the machinery needs to rely on other components. In that case the
classifier is **discarded** and a simpler probabilistic score is used,
leaving the component with a known-weak contribution noted in the
`AttributionLoop`.

## 5. Order of implementation

1. `TimescaleBus` (plumbing).
2. `StructureMap`, `ExhaustionDetector`, `TransitionRecognizer`,
   `MagnitudeEstimator` (recognition layer — each can be validated
   independently).
3. `HypothesisArbiter` (layer 2).
4. `EntryTrigger`, `PositionManager`, `TerminationDetector`,
   `ReentryManager` (layer 3 — decisions).
5. `AttributionLoop` (last; measures the stack).

Each layer must pass component acceptance before any dependent layer
is started.

## 6. No production changes

All code stays in `research/` or a sibling path. Any live deployment
is a separate operator decision outside this plan.
