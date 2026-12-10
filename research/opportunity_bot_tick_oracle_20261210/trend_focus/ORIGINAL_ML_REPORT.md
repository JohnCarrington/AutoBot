# Original ML event-sequence recognition — 10 December 2026 (part 14)

Revisit of the original entry classifier (`post_entry.train_entry_model`)
without the at-session-extreme location gate used in the V book. Evaluated
on all 10 days and in particular on the 7 weaker days. Recognition
performance separated from trade-management performance.

No model retraining, no recognition-logic changes. Revised management
(cut losers at 15p, protect +10, trail 30p, successive directional trades,
single-unit exposure) applied for the trading comparison.

Artefacts: `scripts/exp_F_original_ml.py`, `results/exp_F_{recognition,trades,daily}.csv`.

---

## 1. What "original ML research" turned out to be

The ML pipeline consists of:
- **`event_sequence.extract_features_at`** — 37 numeric features computed causally
  from the tick history: extreme counts, retraces, dominance flips, efficiency,
  session-extreme distances, dir_predicted (±1/0).
- **`post_entry.train_entry_model`** — LightGBM binary trained on:
    + positive examples: features at `events_pos_offset{30}.csv` sampled
      from `selected_legs.csv` filtered to pnl_pip ≥ 20 (hindsight-winning trades).
    + negative examples: features at `events_controls.csv` (random non-event
      control times).
- **V (the production wrapper)**: at each tick inside the UK session, call
  the model at tau=0.5 ONLY IF price is within 1 pip of the running session
  high or low (the "at-extreme" location gate).

**Key observation**: the positive training examples come from trades that
happen to BE at session extremes (because `selected_legs` were from an
earlier research that fired at extremes). The model was therefore trained
on at-extreme winners vs random non-events. It has never been tested as a
tick-by-tick recognizer outside its at-extreme context.

The operator's directive is to evaluate the model outside that context.

---

## 2. Native recognition (no location gate)

Fire at every tick (cooldown 300 s) where `model.predict >= 0.5` AND
`dir_predicted != 0`.

### Score distribution (all 10 days)

| sample | total fires | score ≥ 0.5 | score ≥ 0.7 | score ≥ 0.9 |
|---|---:|---:|---:|---:|
| orig5 | 955 | 955 | 907 | 751 |
| next5 | 1000 | 1000 | 947 | 775 |

The model's score is NOT selective. 100% of its fires score ≥ 0.5, 94%
score ≥ 0.7, 78% score ≥ 0.9. The score threshold alone does not filter.

### Directional recognition accuracy

For each ML fire, scan the next 60 minutes of bid prices and compute
whether a 20-pip move completes in the predicted direction before a 20-pip
move in the opposite direction. The alignment rate measures whether the
model's direction prediction is useful:

| sample | signals with a 20p move in ≤60 min | aligned | **alignment %** |
|---|---:|---:|---:|
| orig5 | 254 | 108 | **42.5%** |
| next5 | 209 | 115 | **55.0%** |
| **combined** | **463** | **223** | **48.2%** |

**The native-recognition direction alignment is 48% — coin-flip.** The
dir_predicted feature (which the model uses to pick side) predicts the next
20-pip move no better than chance.

### Per-day recognition on the 7 weak days

| date | sample | fires | aligned | zig-zag legs ≥20p | total leg pips |
|---|---|---:|---:|---:|---:|
| 2025-07-01 | orig5 | 200 | 19 | 2 | 40.6 |
| 2025-07-07 | orig5 | 200 | 27 | 3 | 60.4 |
| 2025-08-15 | orig5 | 176 | 0 | 1 | 20.2 |
| 2025-08-14 | next5 | 199 | 19 | 4 | 81.4 |
| 2026-01-12 | next5 | 200 | 7 | 1 | 20.1 |
| 2026-03-04 | next5 | 202 | 47 | 1 | 20.1 |
| 2025-09-29 | next5 | 199 | 10 | 4 | 80.5 |

On days with 1-4 directional legs of 20+ pips, the model fires ≈ 200 times
and correctly aligns on 0-47 fires. On 2025-08-15 it aligns ZERO times
despite a directional leg present. The signal density (200 fires/day) is
orders of magnitude higher than the actual leg count, yet the alignment
rate is coin-flip.

### What the recognition result means

The event-sequence features do NOT constitute a directional-leg
recognizer by themselves. The at-extreme location gate in V was not a
decorator — it was THE critical filter. Removing it reveals the underlying
classifier has no structural direction edge on arbitrary ticks.

This is consistent with part 9's OOS diagnosis: V (which uses the gate)
has 50% alignment on in-sample and 40% on next5. Here, WITHOUT the gate,
the alignment is similarly ≈ 48%. The gate restricted the model to the
moments where its training signal applies (at-extreme).

---

## 3. Trading performance under revised management

Management rules on every ML entry:
- Initial SL: 15 pips (cut losers).
- Protect at pnl ≥ 25 → stop moves to entry + 10 pips. Never backward.
  Broker min stop 4 pips.
- Trail at 30 pips (keep runners).
- Successive directional trades: after one exits, next ML signal fires
  regardless of direction.
- Single-unit: one open position at a time.

### Daily results (ML native with revised management vs M alone)

| date | sample | ML trades | ML wins | ML losses | **ML net** | ML DD | M alone net |
|---|---|---:|---:|---:|---:|---:|---:|
| 2025-07-01 | orig5 | 6 | 1 | 5 | **−45.2** | 59.4 |  −2.5 |
| 2025-07-07 | orig5 | 6 | 2 | 4 |  −19.4 | 47.1 | +25.4 |
| 2025-08-15 | orig5 | 1 | 1 | 0 |   +4.3 |  0.0 |   0.0 |
| 2025-09-02 | orig5 | 7 | 3 | 4 | **+132.9** | 47.4 | +111.3 |
| 2026-01-23 | orig5 | 9 | 1 | 8 | **−92.6** | 98.2 | +91.9 |
| 2025-10-09 | next5 | 7 | 2 | 5 |  +18.3 | 63.8 | +74.9 |
| 2026-03-04 | next5 | 10 | 4 | 6 |  −34.4 | 49.4 | −44.3 |
| 2025-08-14 | next5 | 2 | 1 | 1 |  +44.6 | 10.2 | +20.9 |
| 2026-01-12 | next5 | 2 | 2 | 0 |  +28.2 |  0.0 |   0.0 |
| 2025-09-29 | next5 | 2 | 0 | 2 |  −13.9 | 13.9 |  −8.6 |

### 10-day aggregates

| metric | ML native + rev mgmt | M alone (ratchet) | Trend lifecycle 1U (part 13) |
|---|---:|---:|---:|
| Trades | 52 | 35 | 51 |
| Wins | 17 | 19 | 24 |
| Losses | 35 | 16 | 25 |
| Win rate | 32.7% | 54.3% | 47.1% |
| Net pips | **+22.8** | **+269.0** | **+174.8** |
| Profit factor | 1.048 | 2.208 | 1.65 |
| Max MTM DD | **142.0** | 71.7 | 73.1 |

**ML native with revised management under-performs M alone by 246 pips
over 10 days.** Win rate 33% is below coin-flip. Max drawdown 142p is
nearly 2× M's.

### orig5 vs next5

- **orig5**: ML native = **−20.0p** (29 trades). The −92.6p disaster on
  2026-01-23 (1W/8L — fired SHORT 8 times during a +146p UP day) dominates.
- **next5**: ML native = **+42.8p** (23 trades). Marginally positive.
  Matches M alone (+42.9p) by coincidence of magnitude.

### 2026-01-23 case study — why ML native fails on trending days

The model fired 9 times during the +146p uptrend. One LONG won
(+ something); eight SHORTs lost. The dir_predicted feature
interprets persistent up-events as "up events dominate → expect SHORT"
(mean-reversion logic), which flips the classifier's direction call
EXACTLY against the trend on prolonged momentum days.

This is the same pathology V exhibited in the OOS part 9 (SHORT on a
+146p UP day under the at-extreme gate). Removing the gate makes it
worse: V only fired once wrong, native fires 9 times wrong.

---

## 4. 7 weak days focus

For the 7 weak days specifically:

| day | sample | avail single-hold | ML native net | M alone net |
|---|---|---:|---:|---:|
| 2025-07-01 | orig5 |  84.1 |  **−45.2** |   −2.5 |
| 2025-07-07 | orig5 |  71.3 |  −19.4 |  +25.4 |
| 2025-08-15 | orig5 |  31.4 |   +4.3 |    0.0 |
| 2025-08-14 | next5 |  73.0 |  +44.6 |  +20.9 |
| 2026-01-12 | next5 |  55.6 |  +28.2 |    0.0 |
| 2026-03-04 | next5 |  96.7 |  −34.4 |  −44.3 |
| 2025-09-29 | next5 |  39.9 |  −13.9 |   −8.6 |
| **7-day total** | | **451.9** | **−35.8** | **−9.1** |

The ML native captures LESS on the weak days than M alone (−35.8 vs
−9.1). On three days it improves on M (2025-08-15 +4.3 vs 0; 2025-08-14
+44.6 vs +20.9; 2026-01-12 +28.2 vs 0). On four it's worse.

The "individual directional legs" that the operator hoped the model
could recognize do exist (2-4 legs per day on these days, 20-80 pips
each) but the model's 48% alignment rate on 20-pip moves is too low to
consistently book them.

### Where ML native helped on the weak days

- **2025-08-14**: 2 ML trades, 1 win, +44.6p (M alone +20.9). ML caught a
  leg M missed.
- **2026-01-12**: 2 ML trades, 2 wins, +28.2p (M didn't fire). On a day
  where M's 30-pip trigger never fired, ML caught a smaller move.
- **2025-08-15**: 1 ML win +4.3p (M didn't fire). Small catch.

### Where ML native hurt on the weak days

- **2025-07-01** (round-trip): ML 1/5 wins, −45.2p. Model fired both
  directions during the reversal and mostly lost.
- **2025-07-07**: ML 2/4 wins, −19.4p; M +25.4. M caught the right
  direction; ML's extra fires added losses.
- **2026-03-04**: ML 4/6 wins, −34.4p. Slightly less bad than M's −44.3
  but still a losing day.
- **2025-09-29**: ML 0/2, −13.9p; M −8.6p.

---

## 5. Honest findings

1. **The original ML recognition, WITHOUT the at-extreme location gate,
   does not identify directional legs reliably.** Direction alignment on
   20-pip forward moves is **48.2%** — effectively coin-flip.
2. **The at-extreme gate in V was not a decoration; it was the structural
   filter** that restricted inference to the regime for which the model
   was trained. Removing it exposes the underlying classifier's lack of
   independent directional edge.
3. **No trade-management rule rescues random recognition.** Under the
   revised management (cut 15p, protect +10, trail 30p, successive
   directional trades, single-unit), ML native produces +22.8p / 10 days
   vs M alone's +269.0p.
4. **On individual weak days the native ML occasionally catches a leg**
   that M misses (2025-08-14 +44.6, 2026-01-12 +28.2, 2025-08-15 +4.3).
   But on others it fires in wrong direction during trends (2026-01-23
   −92.6 on a +146p UP day, 9 fires 8 SHORT).
5. **The 48% alignment rate is informative**: it means the model has
   never learned a usable direction prior from these features in these
   markets. Any further use would require either new features (operator
   has forbidden retraining) or returning to the at-extreme context
   where V's results are already known.

### Recommended next step (if research continues)

- Accept that the existing event-sequence model does not provide a
  tick-by-tick directional signal. It worked within the at-extreme gate
  only because that gate selected moments where "price is at an extreme"
  — a condition that correlates with reversal/consolidation, not with
  trend continuation.
- M alone (+269p / +27 p/day, 73-75% directional alignment, PF 2.21)
  remains the only configuration in this research sample with a stable
  per-trade edge under single-unit exposure.
- The 100 p/day target is unachievable with single-unit exposure on
  these 10 days using any existing signal source tested so far.

### What has NOT been done (per the operator's constraints)

- No ML retraining.
- No change to the model's recognition logic.
- No new analyser.
- No wider historical sample.

All 57 regression tests still pass. No production changes.
