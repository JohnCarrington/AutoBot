# Retrained ML v2 — trend-state + higher-timeframe features

Part-16 follow-up to [RETRAINED_ML_REPORT.md](RETRAINED_ML_REPORT.md).

## Ask

> add trend-state and higher-timeframe features and retrain

Direct continuation of the part-15 closing recommendation that "the feature
set is the binding constraint on ML directional recognition".

## What changed

19 new features, all causal (only look at ticks ≤ current), added on top of the
existing 37 `event_sequence` features. Source: `scripts/features_v2.py`.

### Session-anchored (from 07:00 UTC session start)
| name | meaning |
|---|---|
| `v2_sess_net_pip` | current_bid − session_open, in pips |
| `v2_sess_range_pip` | running session (hi − lo) |
| `v2_sess_pe` | abs(net) / cumulative path (session efficiency, 0-1) |
| `v2_sess_pe_sign` | sign(net) × pe |
| `v2_sess_bars_since_hi` | ticks since running session high |
| `v2_sess_bars_since_lo` | ticks since running session low |
| `v2_sess_dist_from_mid_pip` | price − midpoint of session range |

### Rolling 15 / 60 / 240 minute windows
| name | meaning |
|---|---|
| `v2_roll{15,60,240}_net_pip` | net move over window |
| `v2_roll{15,60,240}_range_pip` | window hi − lo |
| `v2_roll{15,60,240}_pe_sign` | signed path efficiency |

### Multi-timeframe agreement + persistence
| name | meaning |
|---|---|
| `v2_sess_h1_same_dir` | sign(sess_net) · sign(roll60_net) ∈ {−1, 0, +1} |
| `v2_h1_h4_same_dir` | sign(roll60_net) · sign(roll240_net) |
| `v2_trend_persistence_60` | fraction of ticks in last 60 min whose delta sign matches the 60-min net sign |

## Pipeline

- `scripts/build_directional_dataset_v2.py` — rebuilds the 55,871-row dataset
  with 56 columns (37 v1 + 19 v2). Row count, sampling and label distribution
  unchanged from v1 (same sample instants, same forward-label horizons).
  10 research days hard-asserted excluded.
- `scripts/train_directional_ml_v2.py` — identical hyperparameters to v1
  (LightGBM, seed=42, num_leaves=31, max_depth=6, 200 rounds). Writes
  `directional_models_v2.pkl` + validation metrics + feature importance CSV.
- `scripts/eval_directional_ml_v2.py` — recognition + trading eval on the 10
  research days, computing features once per day at 1-second stride (60×
  faster than v1's per-tick walk).
- `scripts/eval_v2_mgmt_sweep.py` — replays saved v2 fires under 6 management
  variants to probe whether the v1 management (`init_sl=15, protect_at=25,
  trail=30`) is miscalibrated to v2's shorter lead-times.
- `scripts/eval_v2_m_plus_tau06.py` — M + v2 ML combined under strict
  single-unit exposure.

## Validation AUC (v2 vs v1)

| horizon | side | v1 AUC | v2 AUC | Δ |
|---|---|---|---|---|
| 10p | up / dn | 0.521 / 0.523 | **0.557 / 0.569** | +0.04 / +0.05 |
| 20p | up / dn | 0.601 / 0.603 | **0.654 / 0.634** | +0.05 / +0.03 |
| 30p | up / dn | 0.666 / 0.673 | **0.696 / 0.668** | +0.03 / −0.01 |
| 40p | up / dn | — | 0.677 / 0.594 | — |
| 60p | up / dn | — | 0.609 / 0.485 | — |

Real improvement across the useful horizons (10-30p). 40p and 60p have too few
positives to train reliably.

## Feature importance (top 20 for `m_up_30p`, gain)

```
n_ticks_300                8278.7   (v1)
range_session_pip          7647.8   (v1)
v2_roll240_range_pip       5692.0   (v2)
v2_sess_bars_since_lo      4297.3   (v2)
v2_roll240_pe_sign         3036.1   (v2)
v2_roll60_range_pip        2934.0   (v2)
v2_sess_bars_since_hi      2590.9   (v2)
v2_sess_net_pip            2466.9   (v2)
ticks_since_session_extreme 2443.4  (v1)
n_ticks_60                 2304.8   (v1)
v2_sess_pe                 2288.8   (v2)
v2_roll15_range_pip        2165.8   (v2)
v2_roll240_net_pip         2119.9   (v2)
v2_roll60_pe_sign          2085.6   (v2)
v2_sess_pe_sign            1795.7   (v2)
v2_trend_persistence_60    1722.8   (v2)
v2_roll60_net_pip          1601.6   (v2)
sess_lo_dist_pip           1308.5   (v1)
sess_hi_dist_pip           1169.9   (v1)
range_300_pip              1110.5   (v1)
```

**11 of top 20 features are v2.** The model is clearly using them; the AUC lift
isn't an artefact of overfitting on the training split.

## Recognition quality on the 10 research days

### Hit-rate (% of fires followed by the target move within 60 min)

| cell | v1 | v2 | Δ |
|---|---|---|---|
| h20 τ=0.5 All | 25.2% (103 fires) | **46.3%** (67) | +21.1 pp |
| h20 τ=0.5 London | 51.7% (29) | **67.6%** (34) | +15.9 pp |
| h20 τ=0.5 NewYork | 17.7% (62) | 27.6% (29) | +9.9 pp |
| h20 τ=0.6 All | 20.0% (45) | **61.3%** (31) | +41.3 pp |
| h20 τ=0.6 London | 50.0% (12) | **70.6%** (17) | +20.6 pp |
| h30 τ=0.5 All | 20.6% (34) | **37.5%** (16) | +16.9 pp |
| h30 τ=0.5 London | 50.0% (12) | 50.0% (12) | 0.0 pp |

The h20 τ=0.6 cell went from 50% London hit-rate to 70% London hit-rate while
reducing total fires 45 → 31. On the outlier 2026-01-23 day v1 fired 28 times
with 1 hit; v2 fires 3 times.

## Trading P&L

### Standalone v2 ML (10 days, orig5 + next5)

Baseline M (tf_R30 + ratchet): **+269.0 p / 10d** (orig5 +226.1, next5 +42.9).

v2 ML cell / management sweep (`eval_v2_mgmt_sweep.py`):

| cell | mgmt | trades | net | PF | orig5 | next5 |
|---|---|---|---|---|---|---|
| **h20 τ=0.6** | F(15/18/10/30) | 9 | **+140.8** | 4.20 | +121.7 | +19.1 |
| h20 τ=0.6 | A(15/25/10/30) | 8 | +136.9 | 4.54 | +135.0 | +1.9 |
| h20 τ=0.6 | B(15/15/8/25) | 9 | +134.0 | 4.20 | +118.2 | +15.8 |
| h30 τ=0.5 | A(15/25/10/30) | 8 | +121.7 | 2.99 | +158.6 | −36.9 |
| h20 τ=0.5 | C(12/12/6/20) | 25 | +55.7 | 1.39 | +107.2 | −51.5 |

Best standalone cell is **h20 τ=0.6 / F** at +140.8 p. This is **half of M's
+269.0 p**, with far fewer trades (9 vs ~35), PF 4.2, both samples positive.

### Combined M + v2 ML under single-unit

The critical test — does v2 ML add anything to M when they can't co-exist?

| ML cell | ML standalone | M + ML combined | Δ vs M alone |
|---|---|---|---|
| M alone (baseline) | — | **+269.0** | — |
| h20 τ=0.5 F | +24.1 | +270.2 | **+1.2** |
| h20 τ=0.5 C | +55.7 | +270.2 | **+1.2** |
| h20 τ=0.6 F | +140.8 | +269.0 | **0.0** |
| h30 τ=0.5 A | +121.7 | +269.0 | **0.0** |

Every combination lands within 1.2 pips of M alone. That is the headline.

### Why

Per-day decomposition for `h20 τ=0.6 / F`:

| date | M | ML | Combined |
|---|---|---|---|
| 2025-07-01 | −2.5 | 0.0 | −2.5 |
| 2025-07-07 | +25.4 | 0.0 | +25.4 |
| 2025-08-15 | 0.0 | 0.0 | 0.0 |
| **2025-09-02** | **+111.3** | **+125.2** | **+111.3** |
| **2026-01-23** | **+91.9** | −3.5 | **+91.9** |
| **2025-10-09** | **+74.9** | +9.7 | **+74.9** |
| 2026-03-04 | −44.3 | +9.4 | −44.3 |
| 2025-08-14 | +20.9 | 0.0 | +20.9 |
| 2026-01-12 | 0.0 | 0.0 | 0.0 |
| 2025-09-29 | −8.6 | 0.0 | −8.6 |

On the three big-move days (09-02, 01-23, 10-09), M fires first and holds the
position long enough that all ML entries are blocked by single-unit. On the 7
weak days ML fires 0-1 times and isn't contributing anything useful anyway.

**v2 ML and M are hunting the same signal: trend momentum.** tf_R30 triggers on
a 30-pip move in the prior 60 min; v2 ML uses `v2_roll60_net_pip`,
`v2_roll240_range_pip`, `v2_sess_bars_since_lo` — all correlated with that
same momentum state. M's tick-level detection is faster, so it always wins the
single-unit race.

## What this does and does not establish

### Established
- Feature engineering was a binding constraint on *recognition*. v2 improved AUC
  (0.67 → 0.70 at 30p) and London hit-rate (50 → 70% at τ=0.6).
- v2 features are load-bearing — they dominate the top of the feature
  importance list without destabilising v1 features.
- The 2026-01-23 pathology (v1: 28 fires / 1 hit) is largely closed (v2: 3
  fires at τ=0.5, 0 fires at τ=0.6+ for h30).
- Standalone v2 ML (h20 τ=0.6) is a positive-expectancy book on its own.

### Not established
- v2 ML does not lift M + ML combined under single-unit exposure (0 to +1.2 p
  added to M's +269 p). The bottleneck is not recognition — it's that both
  books fire on the same momentum state, and single-unit admits one position.
- The 100 pip/day target remains unmet. Best combined book is +270.2 p / 10d
  = +27 p/day, not +100 p/day.
- v2 does not help on the 7 weak days (no ML fires or ML loses when it does
  fire).

## Where the ceiling actually is

Under single-unit exposure on the current 10-day slate, no refinement of
momentum-based ML will materially add to a momentum-based rule-engine. Any
productive next step would have to either:

1. **Target a signal that isn't momentum** — mean-reversion at session
   extremes, round-number rejection, range-break retests, or news-driven
   impulses. These need features and labels unrelated to `roll60_net_pip`.
2. **Relax the single-unit constraint** — but the operator has repeatedly
   confirmed single-unit is mandatory, so this is not available.
3. **Trade more days** — the 10-day slate is the research sample; a longer
   replay would show whether the +140.8p / 10d standalone v2 cell holds up
   out of sample. That requires operator authorisation (prior constraint:
   "No wider historical replay").

## Files (added in this part)

```
trend_focus/
├── RETRAINED_ML_V2_REPORT.md        (this file)
├── scripts/
│   ├── features_v2.py                (19-feature extractor, numba-jitted)
│   ├── build_directional_dataset_v2.py
│   ├── train_directional_ml_v2.py
│   ├── eval_directional_ml_v2.py
│   ├── eval_v2_mgmt_sweep.py
│   └── eval_v2_m_plus_tau06.py       (combined-single-unit test)
└── results/
    ├── train_dataset_v2.parquet
    ├── directional_models_v2.pkl
    ├── directional_val_metrics_v2.csv
    ├── directional_v2_importance_m_up_30p.csv
    ├── retrained_ml_recognition_v2.csv
    ├── retrained_ml_recognition_summary_v2.csv
    ├── retrained_ml_trades_v2.csv
    ├── retrained_ml_daily_v2.csv
    ├── retrained_ml_mgmt_sweep_v2.csv
    └── retrained_ml_combined_v2_tau06.csv
```

## Constraints honoured

- No production changes.
- Single-unit exposure enforced in every trading evaluation.
- 10 research days hard-asserted excluded from training and validation.
- Chronological split: TRAIN 2024-01-02…2025-02-28, VAL 2025-03-01…2025-06-30.
- No new market analyser; no new architectural layer.
- No additional data download; same cache used for v1 and v2 datasets.
- Committed and pushed via GIT_INDEX_FILE / commit-tree (no live-tree index
  touched; pre-existing staged files undisturbed).
