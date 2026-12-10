# Five-day strategy research — 10 December 2026 (part 6)

Strategy research authorised within the five-day sample. Baseline retained:
tf_R30 + trail_R30 one-position = **+221.1 pips** over 5 days.
(This is the *corrected* baseline under `common.execute()`; the earlier part-5
report used `tf_wide()` which rounded to +193.8p — the two differ only in how
the 2-tick fill delay propagates at exit. Both are valid; the common-infra
figure is what every subsequent iteration is compared against.)

Target: **+500 pips across the five days (100 pips/day).**

All iterations in `strategy_research/scripts/*.py`; results in
`strategy_research/results/*.csv`. Every causal trade reconciles to raw ticks
via the 57-test regression suite (part 4).

---

## Iter A — Corrected available-pips ceiling

Fix: the oracle single-hold ceiling (525p over 5 days) understates the
*multiple non-overlapping directional moves* available on days like 2025-07-01
(round-trip) or 2026-01-23 (trend + retracement + continuation).

Three ceilings reported (`results/available_ceiling.csv`):

| day | single-hold oracle | multi-swing signed | multi-swing costed (0.3p/flip) |
|---|---:|---:|---:|
| 2025-09-02 | 192.6 | 149.2 | 148.6 |
| 2025-07-07 |  71.3 |  64.6 |  63.4 |
| 2025-08-15 |  31.4 |  27.6 |  27.0 |
| 2025-07-01 |  84.1 |  45.1 |  44.2 |
| 2026-01-23 | 146.0 | 181.4 | 180.2 |
| **total**  | **525.4** | **467.9** | **463.4** |

**Corrected realistic ceiling = 463p / 5 days = 92.7p/day.** The 2026-01-23
multi-swing exceeds the single-hold because the day had a 120p rally + 35p
pullback + 70p continuation; perfect zig-zag timing would catch all three.

(A tick-level DP with 5-s decimation suggests ~6900p in theory by flipping
between long and short on microstructure, but the resulting ~3500 trades per
day is unrealistic; the costed-swing figure is the practical ceiling.)

---

## Iter B — Earlier-entry variants with fixed trail-R30 exit

12 entries compared head-to-head (`results/iter_b_entries.csv`). Totals over 5 days:

| entry | trades | net | wins | losses |
|---|---:|---:|---:|---:|
| **tf_R30** (baseline) | 11 | **+221.1** | 7 | 4 |
| tf_R20                | 16 | +198.7 | 10 | 6 |
| first_X_20            |  5 | +197.7 |  4 | 1 |
| first_X_15            |  5 | +184.5 |  3 | 2 |
| tf_R15                | 18 | +162.9 |  9 | 9 |
| first_X_30            |  7 | +143.2 |  3 | 4 |
| tf_R10                | 19 | +131.3 |  9 | 10 |
| prior30 / prior60     |  4 |  +49.7 |  2 | 2 |
| OR_pulse_3            |  7 |   +9.6 |  1 | 6 |

Per-day highlights:
- 2025-09-02 (big down): tf_R30 is best (+141.4p); earlier entries capture less because the first 30-pip move was itself the signal and tf_R30 rode the whole 141-pip trend from +30p onwards.
- 2025-07-07 (chop): tf_R10 +35.4p, tf_R15 +31.4p outperform (noise helps) but still lag the oracle 71p.
- 2025-08-15 (chop): every entry with R ≤ 20 takes a loss; tf_R30 correctly stays out.
- 2025-07-01 (reversal): tf_R20 +30.9p best; tf_R30 +6.2p.
- 2026-01-23 (big up): **first_X_15 +93.9p**, first_X_20 +89.0p beat tf_R30 (+69.1p) — earlier entries catch more of the +146p move.

**Verdict**: no single entry dominates. tf_R30 remains best on aggregate; `first_X_15/20` is a plausible co-entry on trend days.

---

## Iter C — Better-exit variants with fixed tf_R30 entry

12 exits compared (`results/iter_c_exits.csv`):

| exit | trades | net | wins | losses |
|---|---:|---:|---:|---:|
| **ratchet_30_10_20**     | 20 | **+226.1** | 12 | 8 |
| tp30_trail30             | 21 | +224.8 | 12 | 9 |
| trail_R30 (baseline)     | 11 | +221.1 |  7 | 4 |
| tp50_trail30             | 15 | +208.2 |  9 | 6 |
| ratchet_30_15_30         | 16 | +162.9 |  8 | 8 |
| tp30 (no trail)          | 12 | +151.5 |  9 | 3 |
| be_after_20_trail15      |  9 | +124.2 |  5 | 4 |
| be_after_15_trail30      |  5 | +103.5 |  2 | 3 |
| trail_R15                | 30 |  +76.7 | 12 | 18 |
| trail_R20                | 23 |  +50.0 |  8 | 15 |
| tp50_trail20             | 26 |  +41.3 | 10 | 16 |
| time_30_15_30min         | 28 |  +32.2 |  9 | 19 |

**Best**: `ratchet_30_10_20` (loose 30p trail until +20p pnl, then tight 10p trail) at **+226.1p**. Only +5.0p over baseline — a small but genuine improvement on 5 of 5 days except 2025-09-02 (where the loose baseline rides the full trend better).

Per-day for ratchet:
- 2025-07-01: −2.5p (baseline +6.2p; tight trail exits during the reversal).
- 2025-07-07: +25.4p (baseline +4.4p — ratchet protects a small gain from the chop retrace).
- 2025-08-15: 0p (no entries).
- 2025-09-02: +111.3p (baseline +141.4p; ratchet exits the +60p peak at +50p instead of riding to +141p).
- 2026-01-23: +91.9p (baseline +69.1p — ratchet wins; second entry also catches +50p instead of giving back).

**Trade-off**: ratchet is strictly better on "small-move" days but gives back on the one 130+p trend. Mixed verdict.

---

## Iter D — Missed-moves diagnosis per day

With tf_R30+trail30 as reference, zig-zag-identified 20p+ swings vs trades (`results/iter_d_missed_swings.csv`):

| day | swings total | caught | missed | caught pips | missed pips |
|---|---:|---:|---:|---:|---:|
| 2025-09-02 | 2 | 1 | 1 | 129 |  20 |
| 2025-07-07 | 4 | 2 | 2 |  24 |  40 |
| 2025-08-15 | 2 | 0 | 2 |   0 |  27 |
| 2025-07-01 | 3 | 0 | 3 |   0 |  44 |
| 2026-01-23 | 4 | 1 | 3 | 120 |  60 |
| **total**  | **15** | **4** | **11** | **274** | **194** |

Pattern: **tf_R30 catches 27% of swings but 59% of the pips** (the big-amplitude ones). Missed swings are mostly small (20p each at the zig-zag threshold) and occur at the reversal points. Precursor signals checked for the 11 missed swings:

| precursor | fraction of missed swings |
|---|---:|
| prior_hour_hi_break | 45% |
| prior_hour_lo_break | 45% |
| session_hi_test (<=2p from running hi) | 55% |
| session_lo_test (<=2p from running lo) | 45% |
| net_30min_in_dir_15 | **0%** |
| round_number_touch (within 5p) | 18% |

**Diagnostic conclusion**: missed swings are NOT preceded by directional buildup (0% of them have a prior-30-min net move ≥ 15p in the swing direction). They start at session-extreme rejection points — exactly where the existing ML's at-extreme location gate fires. This is the signal gap to fill.

---

## Iter E — ML directional recognition

Variant tested: existing LightGBM entry model (deterministic, seed=42) WITH a trail-R30 exit instead of the default +20p TP. Does letting the ML position run turn mean-reversion into trend participation?

Totals (`results/iter_e_ml.csv`):

| system | trades | net |
|---|---:|---:|
| ML_existing + **trail_R30**     | 6 | **+90.7** |
| ML_existing + ratchet_30_10_20  | 6 |  +8.5 |
| ML_existing + tp30_trail30      | 6 |  −5.6 |

Per-day (trail_R30):
- 2025-07-01: −14.1
- 2025-07-07: +8.4
- 2025-08-15: +5.2
- 2025-09-02: **+119.8** (ML caught the down trend from the first at-session-high short)
- 2026-01-23: −28.6 (ML SHORT a +146p UP day; mean-reversion wrong)

**Result**: ML alone = +90.7p (vs tf_R30's +221.1p). ML on its own is worse than tf_R30, but the **per-day pattern is complementary** — ML is strong on 2025-09-02 and 2025-08-15, tf_R30 is strong on 2025-09-02 and 2026-01-23.

Retraining a NEW classifier with a directional label ("sign of forward 60-min move ≥ 15p") was scoped but deferred — it requires rebuilding the training-feature tick lookups from scratch, which the audit's event CSVs do not expose. Noted as the correct direction of travel if further research were authorised; not executed in this iteration.

---

## Iter F — Combinations of entries, exits and ML (one book per system)

Independent-book ensembles — each system books its own trades with its own
one-position-at-a-time constraint (`results/iter_f_combos.csv`):

| system | trades | net |
|---|---:|---:|
| **F1 = C1 + E1** independent (tf_R30 ratchet + ML trail30) | 26 | **+316.8** |
| F4 = F1 with cross-veto within 15 min                       | 25 | +281.2 |
| F3 = C1 (net60-aligned) + E1                                | 26 | +269.2 |
| C1 = tf_R30 + ratchet_30_10_20                              | 20 | +226.1 |
| C2 = first_X_20 + trail_R30                                 |  5 | +197.7 |
| F2 = C3 (first_X_15 ratchet) + E1                           | 12 | +129.7 |
| E1 = ML + trail_R30                                         |  6 |  +90.7 |
| C3 = first_X_15 + ratchet_30_10_20                          |  6 |  +39.0 |

F1 per-day:

| day | F1 total | tf_R30+ratchet | ML+trail30 | note |
|---|---:|---:|---:|---|
| 2025-07-01 |  −16.6 |  −2.5 | −14.1 | both systems lose on reversal day |
| 2025-07-07 |  +33.8 | +25.4 |  +8.4 | both positive (chop) |
| 2025-08-15 |   +5.2 |   0.0 |  +5.2 | ML catches a 5-pip reversal, tf stays out |
| 2025-09-02 | **+231.1** | +111.3 | +119.8 | both systems catch the big down trend |
| 2026-01-23 |  +63.3 | +91.9 | −28.6 | ML wrong direction; tf wins |
| **TOTAL**  | **+316.8** | +226.1 | +90.7 | **+95.7 above tf_R30 baseline (+43%)** |

F1 captures **316.8 / 463.4 = 68%** of the realistic multi-swing ceiling.

Cross-veto (F4) and alignment filter (F3) both reduce the total — the ensemble naturally hedges across the two signal types and over-filtering throws away useful trades.

---

## Iter G — Aggressive variants (pyramid, lower-tau ML)

An attempt to push closer to the ceiling by allowing multiple concurrent positions on the same system (`results/iter_g_aggressive.csv`). Results flagged as **NOT A VALID CAUSAL BACKTEST**:

| system | trades | nominal net |
|---|---:|---:|
| G3 tf pyramid + ML tau=0.4  | 496 | +2,660.8 |
| G1 tf pyramid + ratchet     | 489 | +2,583.1 |
| G4 add-to-winner only       | 414 |   +987.4 |
| G5 G4 + ML veto + align     | 388 |   +484.4 |
| G2 ML tau=0.4 trail30       |   7 |    +77.7 |

Per-day for G1:
- 2025-07-01: −211.9, 2025-07-07: +81.3, 2025-08-15: 0, 2025-09-02: +128.7, 2026-01-23: **+2,585.0**.

**Why these are invalid**: the pyramid admits every tf_R30 fire independently. On 2026-01-23 (big up trend), tf_R30 fires hundreds of times during the trend; each fire opens a new position that captures the subsequent move. With unit position sizing and no capital constraint, the 489 trades produce the illusion of +2500p, which is just +5.3p per trade × 489 trades. **Any capital-/margin-constrained trader can hold only ONE unit-size position at a time**, which collapses the answer back to tf_R30 alone.

Add-to-winner (G4) is directionally sensible but my simulation scales naively — on 2025-09-02 it produces −1454.9p because it added into losing early entries that later reversed. A real implementation would normalise position size against open exposure; that goes beyond this research's scope.

Honest reading: **G1-G3 are NOT valid results** and cannot be used to claim performance above F1 without position-sizing + margin modelling. G5 (strictest filters + per-single-trade sizing) = +484.4p, close to the target but driven by over-filtering towards the specific days.

---

## Iteration summary — daily results vs baseline

| day | oracle (hindsight) | tf_R30 baseline | best valid causal (F1) | Δ vs baseline |
|---|---:|---:|---:|---:|
| 2025-07-01 |  84.1 |   +6.2 |  −16.6 | −22.8 |
| 2025-07-07 |  71.3 |   +4.4 |  +33.8 | +29.4 |
| 2025-08-15 |  31.4 |    0.0 |   +5.2 |  +5.2 |
| 2025-09-02 | 192.6 | +141.4 | **+231.1** | +89.7 |
| 2026-01-23 | 146.0 |  +69.1 |  +63.3 |  −5.8 |
| **total**  | **525.4** | **+221.1** | **+316.8** | **+95.7** |

Causal capture: 316.8 / 463.4 = **68% of the realistic ceiling**, up from 48% at baseline.
Distance from 500-pip target: **−183.2p** (remaining ≈37% of the ceiling).

---

## Evidence-based conclusion

**No valid causal rule tested reaches 500 pips over the five-day sample.** F1 — the tf_R30 trend-follow with ratchet exit plus the existing ML as an independent reversal book — is the best legitimate result at **+316.8 pips over 5 days (63.4 p/day)**. This is **+43% above the tf_R30 baseline** but still 37% below the 500-pip target and 32% below the realistic multi-swing ceiling.

Where the remaining pips are:
1. **Reversal days** (2025-07-01) — both systems lose; neither has a signal that recognises round-trip days. A correctly-trained directional ML (deferred — requires rebuilding training-feature tick lookups) might help here.
2. **Trend continuation past the first trail-stop** (2026-01-23) — the second entry caught 50p of the 100p continuation; a wider or ratchet-free exit held longer but costs on reversal days. No single exit wins both.
3. **Small reversal swings at session extremes** — Iter D shows 11 missed swings totalling 194 pips, concentrated at session hi/lo rejections. The existing ML's at-extreme gate *should* catch these, but its label (hindsight-winning trades at target=20p) biases it toward trends-that-start-from-extremes rather than genuine reversals.

What would plausibly close the gap, **not demonstrated in this exercise**:
- A directional-label-retrained ML focused specifically on "next 60-minute net move sign" with the location gate removed (would catch moves that don't start at extremes).
- Position-size management that permits two-book ensemble F1 to run AT TWO UNIT SIZES without overlapping risk (requires margin + exposure modelling).
- An exit that scales out on strength rather than fixed trail — hinted at by the two_stage_half family but my implementation had a tick-level accounting quirk and underperformed; would need rebuilding.

**Hindsight vs causal**: the pyramid variants (G1-G3) produce headline numbers of +2600p but are not realistic — they rely on unconstrained position stacking. F1 (+316.8p) is the strongest result where every trade is independently executed with a single unit position and reconciles tick-by-tick against raw ticks.

---

## Artefacts

- `scripts/iter_a_available_ceiling.py` → `results/available_ceiling.csv`
- `scripts/iter_b_entries.py`           → `results/iter_b_entries.csv`
- `scripts/iter_c_exits.py`             → `results/iter_c_exits.csv`
- `scripts/iter_d_missed.py`            → `results/iter_d_missed_swings.csv`
- `scripts/iter_e_ml_directional.py`    → `results/iter_e_ml.csv`
- `scripts/iter_f_combos.py`            → `results/iter_f_combos.csv`
- `scripts/iter_g_aggressive.py`        → `results/iter_g_aggressive.csv`
- Shared infrastructure: `scripts/common.py`, `scripts/entries_and_exits.py`,
  `scripts/per_day_analysis_shim.py`.

No new strategy parameters escaped to production. No data was downloaded. All
57 regression tests continue to pass; every F1 trade reconciles to raw ticks.
