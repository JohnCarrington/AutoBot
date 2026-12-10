# Retrained directional ML — 10 December 2026 (part 15)

Retrained the entry classifier with **directional labels** (forward 20/30p
first-hit direction over 60 min) using the existing 37 features and
chronologically clean splits. Evaluated recognition BEFORE applying trade
management, then applied the revised management (cut 15p, protect +10, trail
30, successive trades, single-unit) and compared against M alone.

**Headline: the retrained ML does NOT beat M alone.** Best ML-only variant
+125.2 pips / 10 days (horizon 30p, tau 0.5) vs M alone +269.0. Combined
M+ML = +235.8, still below M alone. Correcting the label does NOT produce a
profitable directional recognizer from these 37 features.

All 57 regression tests still pass. No production changes.

---

## 1. Training methodology

Dataset (`scripts/build_directional_dataset.py`):
- Features: existing 37 (unchanged from part 14; `event_sequence.extract_features_at`).
- Sampling: every 5 minutes inside the UK session window (07:00-19:00 UTC).
- Labels per horizon X ∈ {10, 20, 30, 40, 60} pips, forward window 60 min:
  - +1 if forward max up reaches +X before forward max down reaches -X
  - -1 symmetric
  - 0 if neither threshold is reached (consolidation/false-start)
- Chronological partitions (no overlap with the 10 research days):
  - TRAIN: 2024-01-02 → 2025-02-28 (302 days, 43,487 samples)
  - VAL: 2025-03-01 → 2025-06-30 (86 days, 12,384 samples)
  - TEST: 10 research days

Train-set label distribution:

| horizon | y=-1 | y=0 | y=+1 | pos frac (either dir) |
|---|---:|---:|---:|---:|
| 10p | 14,740 | 13,749 | 14,998 | 68.3% |
| 20p |  4,965 | 33,901 |  4,621 | 22.0% |
| **30p** |  **1,797** | **40,118** |  **1,572** | **7.7%** |
| 40p |    758 | 42,065 |    664 |  3.3% |
| 60p |    201 | 43,112 |    174 |  0.9% |

Model: two binary LightGBM classifiers per horizon (m_up_X, m_dn_X), same
hyperparameters as the original (seed=42, num_leaves=31, max_depth=6, 200 rounds).

Validation AUCs:

| horizon | m_up AUC | m_dn AUC |
|---|---:|---:|
| 10p | 0.558 | 0.554 |
| 20p | 0.631 | 0.629 |
| **30p** | **0.666** | **0.673** |
| 40p | 0.644 | 0.665 |
| 60p | 0.619 | 0.557 |

**Best raw AUCs at 30-pip horizon** (0.66-0.67). Not strong — recall: random
would be 0.50, perfect 1.0. The model learns *some* directional signal but
not strong enough to be highly actionable alone.

---

## 2. Recognition evaluation (10 test days)

Signal cadence: ML called every tick with 5-min cooldown after each fire. Fire
when `p_up ≥ tau AND p_up > p_dn` (long) or `p_dn ≥ tau AND p_dn > p_up` (short).

For each fire, measure:
- **Hit**: a +X pip move in the predicted direction completes within 60 min before an opposite -X move.
- **Lead time**: seconds between fire and the first-hit tick.
- **Remaining pip** after first hit: how much more the move continued.
- **Adverse excursion**: max pips against the trade between fire and first hit.

### Session-split recognition (10 days)

| horizon | tau | sess | fires | hits | **hit rate** | avg lead | avg remaining | avg adverse |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| 20p | 0.3 | London  | 117 | 39 | **33.3%** | 24 min | +18.5 | 16.1 |
| 20p | 0.3 | NewYork | 202 | 39 | 19.3% | 31 min | +13.4 | 12.8 |
| 20p | 0.3 | All     | 365 | 79 | 21.6% | 28 min | +15.8 | 13.0 |
| **20p** | **0.5** | **London**  |  **29** | **15** | **51.7%** | 27 min | +19.0 | **22.8** |
| 20p | 0.5 | NewYork |  62 | 11 | 17.7% | 27 min | +13.3 | 12.4 |
| 20p | 0.5 | All     | 103 | 26 | 25.2% | 27 min | +16.6 | 14.7 |
| 20p | 0.6 | London  |  12 |  6 | 50.0% | 22 min | +15.8 | 27.2 |
| 20p | 0.6 | NewYork |  26 |  3 | 11.5% | 24 min | +14.9 | 13.9 |
| 30p | 0.3 | London  |  45 | 14 | 31.1% | 26 min | +26.7 | 15.0 |
| 30p | 0.5 | London  |  12 |  6 | 50.0% | 26 min | +40.6 | 17.2 |
| **30p** | **0.6** | **London**  |   **6** |  **5** | **83.3%** | 32 min | +26.1 | 14.4 |

Critical observations:

1. **London sessions show a real directional edge.** At tau=0.5/h20, London
   hit-rate 51.7% vs 17.7% in NewYork. At tau=0.6/h30, London 83.3% (5/6) —
   the model is useful AT HIGH thresholds in London.
2. **New York sessions remain near-random.** At tau=0.5/h20 NY = 17.7%; at
   h30 tau=0.5 NY = 7.7%; at h30 tau=0.6 NY = 0%. The event-sequence features
   do not capture NY-session structure.
3. **Avg lead time is 24-30 min** — the model fires EARLY before the move
   completes. This is the right direction but much of the move happens while
   the trade is open.
4. **Avg adverse excursion is 13-27 pips**. At tau=0.5/h20 London the avg
   adverse is **22.8 pips** — meaning the typical "winning" trade first goes
   22 pips in the WRONG direction before reaching the +20p target. **A 15-pip
   initial stop cuts most of these eventual winners before they complete.**

### Per-day recognition on the 10 days (h20 tau=0.5)

| date | sample | fires | hits | London hits | NY hits |
|---|---|---:|---:|---:|---:|
| 2025-07-01 | weak orig5 |  1 |  0 | 0/0 | 0/1 |
| 2025-07-07 | weak orig5 |  3 |  0 | 0/0 | 0/3 |
| 2025-08-15 | weak orig5 |  0 |  0 | 0/0 | 0/0 |
| **2025-09-02** | **strong orig5** | 31 | **15** | **12/22** | 3/8 |
| 2026-01-23 | strong orig5 | 28 |  1 | 0/1 | 1/16 |
| **2025-10-09** | **strong next5** | 14 |  6 | 2/2 | 4/12 |
| 2026-03-04 | weak next5 | 22 |  4 | 1/4 | 3/18 |
| 2025-08-14 | weak next5 |  4 |  0 | 0/0 | 0/4 |
| 2026-01-12 | weak next5 |  0 |  0 | 0/0 | 0/0 |
| 2025-09-29 | weak next5 |  0 |  0 | 0/0 | 0/0 |

The model fires meaningfully only on **4 of 10 days**: the 3 strong trend days
plus 2026-03-04 (choppy up). On 3 weak days (2025-08-15, 2026-01-12,
2025-09-29) it fires zero times. The recognition is correlated with
opportunity existence: no-opportunity days produce no signals (good).

### 2026-01-23 anomaly

28 fires, 1 hit. The big +146p UP day. The retrained model fires 27 times
WITHOUT the 20p UP move happening in the predicted direction within 60 min
each time. The model is still mis-signaling on prolonged momentum days —
the same pathology as part 14's native ML. **The 37 features do not encode
"we are in a strong one-sided trend" well**; the retraining with directional
labels didn't fix this.

---

## 3. Trading evaluation

Management applied to every ML fire:
- Initial SL 15p.
- Protect: pnl ≥ 25 → stop moves to entry + 10. Never backward.
- Trail 30p.
- Successive directional trades allowed.
- Single-unit across the entire system.

### 10-day trading totals

| configuration | orig5 | next5 | **10-day total** |
|---|---:|---:|---:|
| **M alone (ratchet) — benchmark** | +226.10 | +42.90 | **+269.00** |
| ML h20 tau 0.3 | +25.30 | −37.60 | **−12.30** |
| ML h20 tau 0.5 | +71.20 | +14.90 | **+86.10** |
| **ML h30 tau 0.5** | **+172.10** | −46.90 | **+125.20** |
| **M + ML h20 tau 0.5 (combined, single-unit)** | +163.90 | **+71.90** | **+235.80** |

**Every ML-only variant under-performs M alone.** The best ML-only (h30
tau=0.5 at +125) is 144 pips below M alone.

**M + ML combined (+235.80) is BELOW M alone (+269.00) by 33 pips.** The ML
adds trades that dilute M's higher per-trade edge. On the 2026-01-23 big-up
day, the ML forces M to skip some signals (busy_until blocks M after an ML
entry), losing some of M's +91.9.

### Per-day trading breakdown

| date | sample | M alone | ML h20 τ03 | ML h20 τ05 | ML h30 τ05 | M+ML h20 τ05 |
|---|---|---:|---:|---:|---:|---:|
| 2025-07-01 | weak |   −2.5 | **−37.0** | +18.7 |    0.0 |   −2.5 |
| 2025-07-07 | weak |  +25.4 | −99.2 | −38.2 |    0.0 | −23.0 |
| 2025-08-15 | weak |    0.0 | −31.4 |   0.0 |    0.0 |   0.0 |
| **2025-09-02** | strong | +111.3 | +118.9 | **+130.4** | **+168.3** | +111.3 |
| 2026-01-23 | strong | **+91.9** | +74.0 | **−39.7** |   +3.8 | +78.1 |
| **2025-10-09** | strong | +74.9 | +63.5 | +90.3 | −24.8 | **+103.9** |
| 2026-03-04 | weak | −44.3 | −57.5 | **−62.6** | −30.9 | −44.3 |
| 2025-08-14 | weak |  +20.9 | −13.4 | −12.8 |   +8.8 | +20.9 |
| 2026-01-12 | weak |    0.0 | +16.7 |   0.0 |    0.0 |   0.0 |
| 2025-09-29 | weak |   −8.6 | −46.9 |   0.0 |    0.0 |  −8.6 |

Observations:

1. **2025-09-02 big-down**: ML h30 tau=0.5 captures **+168.3p** — the single
   best trade among all configurations tested so far on any day. This is
   where the retrain pays off.
2. **2026-01-23 big-up**: ML h20 tau=0.5 LOSES −39.7 vs M's +91.9. The
   persistent-momentum pathology still present.
3. **2026-01-12 (weak, up)**: ML h20 tau=0.3 captures +16.7 on a day M misses.
4. **Combined M+ML next5 +71.9 vs M alone next5 +42.9**: adding ML on next5
   improves by +29. But orig5 loses 62 (+226 → +164), net -33 across 10 days.

### Weak-7-days focus

| day | M alone | ML h20 τ05 | ML h20 τ03 | ML h30 τ05 | M+ML h20 τ05 |
|---|---:|---:|---:|---:|---:|
| 2025-07-01 |  −2.5 | **+18.7** | −37.0 |    0.0 |  −2.5 |
| 2025-07-07 | +25.4 | −38.2 | −99.2 |    0.0 | −23.0 |
| 2025-08-15 |   0.0 |   0.0 | −31.4 |    0.0 |   0.0 |
| 2026-03-04 | −44.3 | −62.6 | −57.5 | −30.9 | −44.3 |
| 2025-08-14 | +20.9 | −12.8 | −13.4 | **+8.8** | +20.9 |
| 2026-01-12 |   0.0 |   0.0 | **+16.7** |    0.0 |   0.0 |
| 2025-09-29 |  −8.6 |   0.0 | −46.9 |    0.0 |  −8.6 |
| **TOTAL 7 weak** | **−9.1** | **−94.9** | **−268.7** | **−22.1** | **−57.5** |

**The retrained ML LOSES on the weak days** more than M alone did (-95 vs
-9). It identifies 1-2 trades correctly (2025-07-01 +18.7; 2026-01-12 +16.7)
but these are offset by many more losers (2025-07-07 -38, 2026-03-04 -63,
2025-08-14 -13, etc.).

The 15-pip initial SL is the primary cause: given that avg adverse excursion
is 22p in London and 12p in NY, the 15p SL stops about half of the eventual
winners. A wider SL would help in London but would also admit larger losers.

---

## 4. Why retraining with directional labels did not work

1. **The 37 features don't encode trend-state** well enough. They capture
   60s/300s micro-patterns (counts of extremes, retraces, dominance flips,
   session-extreme distances). Those features describe local structure but
   NOT the ambient trend regime. So on a big-UP day like 2026-01-23, the
   model sees local-retrace patterns as "up events dominate → short-term
   pullback likely → fire SHORT" and gets stopped.
2. **Lead time ~27 min means the fire is EARLY** in the development of a
   leg. During those 27 minutes, adverse excursion of 13-22p is common. The
   15p initial SL cuts most of these would-be winners.
3. **NY session has structurally weaker signal** (hit rate 8-18%). The
   features apparently don't discriminate trend from chop in NY. London
   shows a clearer edge (51-83% at high tau) but fires are rare.
4. **AUC 0.63-0.67 is the ceiling with these features.** AUC gain over
   random (0.50) is modest. Precision at useful thresholds is 25-40%, which
   isn't enough to overcome spread+slippage with tight stops.

---

## 5. Honest conclusions

1. **The retrained directional model does NOT identify 20-60 pip legs well
   enough to exceed M alone's +269 under revised management.** Best ML-only
   is +125.2; combined M+ML is +235.8.
2. **London recognition is meaningfully better than NewYork recognition.**
   At tau=0.5/h20: London 51.7% hit vs NY 17.7%. At tau=0.6/h30: London
   83.3% vs NY 0%. Session-aware signal usage could help but is fundamentally
   limited by (a) few London fires and (b) model's structural failure on
   prolonged NY trends.
3. **The 15-pip initial SL is too tight for the model's 22-pip average
   adverse excursion.** A wider stop would improve the recognition→trade
   translation but would violate the "cut losers early" directive.
4. **Prolonged-momentum pathology persists**. 2026-01-23 produced 28 ML
   fires, 1 hit — the retrained labels did NOT fix the mis-signaling on
   persistent trend days.
5. **M alone (+269) remains the best single-unit configuration.** Adding
   the retrained ML reduces the 10-day total by 33 pips.

### Where the retrain DID help

- **2025-09-02 big down**: ML h30 tau=0.5 captured +168.3, an 50% increase
  over M alone's +111.3. On genuine London trends the retrain helps.
- **2026-01-12 (weak up where M didn't fire)**: ML h20 tau=0.3 captured
  +16.7. On a day with no M signal, the retrained ML provides something.
- **2025-07-01 reversal (ML h20 tau=0.5 +18.7 vs M -2.5)**: ML captures a
  reversal M misses.

These are 3 days of improvement vs 7 days of underperformance. Net negative
in this 10-day sample.

### Recommended next step (if research continues)

- The feature set is the limit. The 37 features emphasise local
  microstructure; they don't encode trend state, round-number distance,
  session-structure, or higher-timeframe context. Adding features (not
  retraining with the same 37) is the only path forward for the ML approach.
- Alternatively: ACCEPT the retrained model's selective London signals
  (tau=0.6/h30 = 83% hit rate) and only trade those. That would be a tiny
  number of trades (~6 in 10 days) but higher precision — though still
  far from 100 p/day.

---

## 6. Constraints respected

- **Labels corrected** (forward 20/30/40/60p first-hit direction over 60 min).
- Chronological splits with no overlap with 10 research days.
- **37 features unchanged** (per operator directive).
- No new market analyser.
- No pyramiding (single-unit across the whole system).
- No wider historical replay beyond the training window.
- No production changes.

## 7. Artefacts

- `scripts/build_directional_dataset.py` → `results/train_dataset.parquet`
- `scripts/train_directional_ml.py` → `results/directional_models.pkl`,
  `results/directional_val_metrics.csv`
- `scripts/eval_directional_ml.py` → `results/retrained_ml_recognition.csv`,
  `results/retrained_ml_recognition_summary.csv`, `results/retrained_ml_trades.csv`,
  `results/retrained_ml_daily.csv`

57/57 regression tests pass. Branch `research/backtest-integrity-audit-20261210`
updated below.
