# Recognition-layer validation — 10 December 2026

Per the `VALIDATION_PLAN.md § 5` discipline:

> Each layer must pass component acceptance before any dependent layer is
> started.

This document records the recognition-layer results. **One component
passed, two failed.** Implementation of the decision layer
(HypothesisArbiter, EntryTrigger, PositionManager, TerminationDetector,
ReentryManager) is **halted** pending a recognition-layer redesign.

## Status summary

| Component | Acceptance target | Measured | Verdict |
|---|---|---|---|
| TimescaleBus | Completeness audit, no NaNs | 57 595 ticks × 21 cols finite on test day | **PASS** |
| StructureMap | ≥ 50 % of oracle legs have a same-side level ≤ 10 p at leg start | **98.7 %** | **PASS** |
| ExhaustionDetector v1 | AUC ≥ 0.70 | 0.53 | **FAIL** |
| ExhaustionDetector v2 (prior-move features) | AUC ≥ 0.70 | 0.57 | **FAIL** |
| TransitionRecognizer | Early-detection ≥ 70 %, FP ≤ 15/day | 29.9 % detection, **1 114 FP/day** | **FAIL** |

## 1. TimescaleBus — PASS

Infrastructure component. Completeness unit test executed on 2024-06-20
(57 595 ticks). Every column finite, no NaN/Inf, no uninit values. No
performance metric is owed by this component beyond that.

## 2. StructureMap — PASS

Built 5-minute and 15-minute confirmed swing pivots (3-bar confirmation
on each side), plus session-so-far H/L, previous-day H/L/C, and
round-50-pip levels.

For each of 1 300 oracle legs, at the tick immediately before the leg's
true entry tick, we measured the nearest same-side level (support below
for long, resistance above for short) across the five categories.

| Category | Fraction of legs with level ≤ 10 pips |
|---|---:|
| 5-min pivot | 35.1 % |
| 15-min pivot | 19.8 % |
| Session-so-far | **91.2 %** |
| D-1 levels | 19.7 % |
| Round-50 | 19.4 % |
| **Any (nearest across categories)** | **98.7 %** |

Session extremes dominate — oracle leg starts happen at or near the
session's high or low. Target was ≥ 50 %; this massively exceeds it.

## 3. ExhaustionDetector — FAIL both iterations

### 3.1 v1 — original architecture features

Four features, combined via unweighted average:
- f1 rate-of-change decay (c10s / c60s normalised)
- f2 spread widening (current vs 60s-p75 spread)
- f3 time-at-extreme (frac of last 30s within 1p of 60s extreme)
- f4 structural proximity (via StructureMap)

Positives: tick at TRUE leg start (argmin ask / argmax bid in entry bar),
labelled with leg direction. Negatives: random ticks ≥ 5 min from any
leg. Window-max signed-score scoring over [-30s, +15s].

**Combined AUC 0.5289** (pre-correction 0.4144 when sampling at bar
start rather than true leg start). Required ≥ 0.70.

Individual-feature AUCs:
| Feature | AUC | Note |
|---|---:|---|
| f1 rate-of-change decay | 0.49 | Random |
| f2 spread widening | 0.42 | Inverted |
| f3 time-at-extreme | 0.39 | Inverted |
| f4 structural proximity | 0.26 | Strongly inverted |

The f4 inversion is explained by StructureMap §2: levels are present
within 10 pips of 98.7 % of oracle leg starts, **and also within 10
pips of most random ticks**, so f4 does not discriminate.

### 3.2 v2 — redefined features

Replaced with features derived from the 95%-reversal pattern (prior
move magnitude + deceleration):
- g1 prior-opposite-direction move pips in last 60 s
- g2 deceleration ratio (|move last 10s| / |move last 60s|)
- g3 recency of touch at the extreme being exhausted (seconds)
- g4 60-s range width

Combined score: `0.5·g1n + 0.2·g2 + 0.2·g3 + 0.1·g4` where `g1n = min(g1/20, 1)`.

**Combined AUC 0.5737.** Individual:
| Feature | AUC |
|---|---:|
| g1 prior drop/rise | 0.57 |
| g2 deceleration | 0.51 |
| g3 extreme recency | 0.50 |
| g4 range width | 0.56 |

Still fails. The strongest single feature (prior-opposite-move
magnitude) only achieves AUC 0.57.

### 3.3 What the failure means

The hand-engineered exhaustion score, at tick resolution, with the
tested features, is only mildly discriminative between leg-start ticks
and random ticks (AUC 0.53 – 0.57). Two iterations did not close the
gap to 0.70.

**Interpretation**: oracle leg starts are not distinguishable from
random ticks by any single-tick-feature combination we tested. The
"exhaustion signature" either (a) requires a multi-scale sequence of
observations that a per-tick score cannot encode, or (b) does not
exist as a universal, tick-local pattern.

Per `VALIDATION_PLAN.md § 4.4`, a supervised classifier is the
remaining experiment before the component is declared structurally
weak. That classifier was NOT trained in this session — the plan
requires it to be head-to-head against the hand-engineered rules,
which have been documented here and are available as a baseline.

## 4. TransitionRecognizer — FAIL

Three evidence tags:
- T1 micro-run of ≥ 5 consecutive same-direction bid changes
- T2 5-minute range break (bid clears 5m lo/hi)
- T3 structural clearance (bid clears a confirmed 5m pivot by ≥ 0.5 p)

Fires with direction and confidence ≥ 0.3 (any single tag triggers).

Evaluated across 667 days (every oracle leg tested against the day's
transition events).

| Metric | Target | Measured |
|---|---|---:|
| Early-detection rate (same-side event within 30 s of leg start) | ≥ 70 % | **29.9 %** |
| False positives per day (events not within 5 min of any leg) | ≤ 15 | **1 114** |

The FP budget is exceeded by two orders of magnitude. The trigger
fires on nearly every micro-move; the 0.3 confidence threshold
(single-tag) is too permissive.

### 4.1 Candidate design iterations (not executed)

1. Require ≥ 2 tags to fire simultaneously (confidence ≥ 0.6).
2. Lengthen T1 run to ≥ 10 ticks.
3. Make T3 structural clearance dominant — only fire when a confirmed
   pivot is cleared, use T1 / T2 as quality boosts.
4. Add a cooldown ≥ 60 s between events.

All of these would reduce FP but likely also push detection below the
already-failing 29.9 %. The acceptance pair of (≥ 70 % detection,
≤ 15 FP/day) may itself be unachievable at the chosen resolution.

## 5. Halting decision

Per `VALIDATION_PLAN.md § 5`:

> Each layer must pass component acceptance before any dependent layer
> is started.

**ExhaustionDetector and TransitionRecognizer both fail their
acceptance criteria.** Only TimescaleBus (infrastructure) and
StructureMap pass. The architecture's assumption that a
hand-engineered recognition layer would meet these AUC / detection
targets is not supported by the data.

Implementation of the decision layer is halted.

## 6. Recommended next steps (for operator review before any further work)

The failure is informative. Three paths forward, in order of
commitment required:

### 6.1 Loosen acceptance to measured reality

Re-calibrate per-component thresholds to achievable levels, then
validate the END-TO-END system rather than demanding each component
be strong in isolation. For example:
- ExhaustionDetector acceptance: AUC ≥ 0.57 (what v2 achieves) — a
  weak contributor by design.
- TransitionRecognizer acceptance: detection ≥ 25 % with FP ≤ 200/day
  — again weak but a real signal.
- All downstream components treat these as noisy evidence, not
  gates.

This matches `VALIDATION_PLAN.md § 4.4` ("weak contribution noted in
AttributionLoop") but requires a conscious weakening of the bar.

### 6.2 Train the §4.4 supervised classifier

Per `VALIDATION_PLAN.md § 4.4`, a gradient-boosted classifier is the
designated alternative when hand-engineered rules fail. Features are
already extracted in `exhaustion_features.csv` and
`exhaustion_v2_features.csv`. Expected lift: classifier typically
adds 0.02-0.05 AUC over a linear combination of the same features —
could bring ExhaustionDetector v2 to AUC 0.60-0.62, still below 0.70.

If the classifier also fails AUC 0.70, that is **definitive
evidence** that the architecture's recognition premise is wrong — no
tick-local feature combination can produce a 0.70-AUC exhaustion
signal in this corpus.

### 6.3 Re-decompose the architecture

The current decomposition hypothesises that recognition works
tick-locally. The empirical evidence (AUC 0.53 – 0.57 ceiling at tick
resolution; 98.7 % StructureMap coverage NOT translating to
discrimination) says recognition must integrate across longer horizons
and multiple orthogonal signals.

A redesigned architecture might:
- Drop per-tick scoring; output recognition at 5-minute bar closes.
- Drop single-signal detectors; operate on a bar-level feature vector
  that includes all tag counts, structure proximity, and prior-move
  shape.
- Elevate classifier from one-component-sub-option to the primary
  recognition machinery, with hand-engineered features feeding it.

This is the broadest redesign and should only be undertaken after
§6.1 / §6.2 have established that tick-local hand-engineered
recognition is insufficient.

## 7. Artefacts

```
v2/
  timescale_bus.py          PASS
  structure_map.py          PASS
  exhaustion_detector.py    FAIL v1
  exhaustion_v2.py          FAIL v2
  transition_recognizer.py  FAIL
  RECOGNITION_VALIDATION.md (this file)
results/
  structure_coverage.csv            per-leg nearest-level distances
  exhaustion_features.csv           v1 features + labels
  exhaustion_v2_features.csv        v2 features + labels
  transition_detection.csv          per-leg detection flag
  transition_fp_per_day.csv         per-day FP + event counts
```

No decision-layer code was written. No production changes.
