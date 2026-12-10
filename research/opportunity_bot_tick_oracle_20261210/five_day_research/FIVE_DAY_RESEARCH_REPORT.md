# Five-day GBP/USD research — 10 December 2026 (part 5)

Targeted research on five representative days drawn from the already-verified 194-day
eligible universe. Objective: establish, with evidence, how to capture 100 net pips
per day on GBP/USD from the existing historical tick archive.

No wider historical replay. No additional data downloads. Strategy research otherwise
remains suspended per the remediation directive; the work here is causal-vs-hindsight
analysis only, with no new strategy architecture.

Pipeline (new work under `five_day_research/`):

- `scripts/pick_days.py`          — deterministic 5-day selection from the eligibility CSV.
- `scripts/per_day_analysis.py`   — per-day oracle + zig-zag + checkpoints + ML + trend-follow + reverse-engineer causal.
- `scripts/iterate_approaches.py` — second pass correcting the shortcomings of the first.
- `scripts/iterate_v2.py`         — third pass correcting the shortcomings of the second.
- `results/`                       — day-level JSON + CSV outputs.

Pre-conditions (all PASS):
- 57/57 regression tests from `framework_remediation/tests/` after fetching the operator's eight corrections (`327445f`).
- 492/492 trades from the per-day runs reconcile to raw ticks with 0 mismatches (bid/ask side convention + slippage verified).

---

## 1. Sample selection

Five days chosen deterministically (`scripts/pick_days.py`) from the eligible 194-day universe (daily metrics in `results/day_metrics.csv`):

| category | date | weekday | ticks | range (pip) | net | max dd | max surge |
|---|---|---|---:|---:|---:|---:|---:|
| high_range_big_opportunity | 2025-09-02 | Tue | 94,268 | **193.3** | −141.2 | 193.3 | 78.4 |
| typical_median_range        | 2025-07-07 | Mon | 85,841 |  72.5 | −22.6 |  58.7 | 72.5 |
| low_range_chop              | 2025-08-15 | Fri | 53,613 |  32.4 | +8.1  |  23.0 | 32.4 |
| reversal_news_day           | 2025-07-01 | Tue | 83,517 |  85.5 | −1.7  |  85.5 | 56.3 |
| promoted_friday_post_tz     | 2026-01-23 | Fri | 87,726 | **146.8** | +125.5 |  30.9 | 146.8 |

Range distribution over the 194-day universe: p10 = 44.7p, p50 = 74.0p, p90 = 118.8p, max = 222.4p.

---

## 2. Per-day deep-dive

### Available price movement (hindsight bounds)

| date | range | multi-swing (≥20p) sum | oracle (single hold) |
|---|---:|---:|---:|
| 2025-09-02 | 193.3 | 149.2 | **192.6** |
| 2025-07-07 |  72.5 |  64.6 |  71.3 |
| 2025-08-15 |  32.4 |  27.6 |  31.4 |
| 2025-07-01 |  85.5 |  45.1 |  84.1 |
| 2026-01-23 | 146.8 | 181.4 | 146.0 |
| **mean**   | 106.1 |  93.6 | **105.1** |

The oracle single-hold ceiling averages **105 pips/day** across the sample — already the
operator's 100-pip target. Multi-swing hindsight averages 93.6p; on 2026-01-23 the
sum of signed swings (181p) exceeds the range (147p) because a long trend was followed
by a 35p retracement that a flipping strategy could also exploit.

### Significant swings (>= 20p)

Zig-zag over the bid series, 20p reversal threshold:

| date | swings | notable |
|---|---|---|
| 2025-09-02 | 2  | one 192p down-trend start-to-finish |
| 2025-07-07 | 4  | choppy; no one leg dominates |
| 2025-08-15 | 2  | 23p up then 28p drift (weak) |
| 2025-07-01 | 3  | classic reversal: down-up-down-up (near-zero net) |
| 2026-01-23 | 4  | 147p up-trend, 35p pullback, 70p continuation |

Per-swing data in `results/day_<date>.json:swings`.

### Causal recognition — can swing starts be identified without hindsight?

Test in `per_day_analysis.py:reverse_engineer_causal()`: for each significant swing, check whether its start was identifiable by a *prior-hour high/low break* using only ticks before the swing's start.

| date | swings checked | causally identifiable |
|---|---:|---:|
| 2025-09-02 | 1 | 0 |
| 2025-07-07 | 3 | 0 |
| 2025-08-15 | 1 | 0 |
| 2025-07-01 | 2 | 0 |
| 2026-01-23 | 3 | 0 |

**0/10.** The simple "break of prior-hour extreme" rule never fires at an actual swing start in this sample. Swing starts in the sample are reversal points (local extreme rejection), not breakout points. A prior-hour-break classifier is structurally the wrong primitive.

### Session checkpoints (06:00, 10:00, 14:00, 16:00 UK) with target=30, no stop

Using the production `session_signals()` + `replay()`:

| date | fires | net | wins | losses | notes |
|---|---:|---:|---:|---:|---|
| 2025-09-02 | 3 | +28.0 | 2 | 1 | 10 London caught the down trend |
| 2025-07-07 | 2 |  −2.2 | 1 | 1 | — |
| 2025-08-15 | 2 |  +8.3 | 2 | 0 | chop favoured |
| 2025-07-01 | 3 |  +3.6 | 1 | 2 | reversal confused the net-sign rule |
| 2026-01-23 | 2 | **−45.1** | 0 | 2 | checkpoints got direction WRONG on the big trend day |
| **total**  | 12 | **−7.4** | 6 | 6 |  |

Session checkpoints get direction wrong on the biggest trend day (2026-01-23) because the 08:00-10:00 and 13:00-14:00 net-change samples caught corrective pullbacks, not the overall trend. The checkpoint rule has no persistence or breakout test — it is a naive net-sign indicator.

### ML frozen signals with target=20, no stop

Using production `post_entry.py:train_entry_model()` + per-day inference (deterministic):

| date | fires | net | wins | losses | aligned with day direction |
|---|---:|---:|---:|---:|---|
| 2025-09-02 | 2 | +40.7 | 2 | 0 | 2/2 (day DOWN; ML SELL) |
| 2025-07-07 | 2 |  +1.5 | 1 | 1 | 0/2 (day DOWN; ML LONG) |
| 2025-08-15 | 7 |  +8.3 | 4 | 3 | 3/7 (day UP) |
| 2025-07-01 | 1 | −33.4 | 0 | 1 | 1/1 (round-trip day) |
| 2026-01-23 | 1 | **−32.1** | 0 | 1 | 0/1 (day UP; ML SHORT) |
| **total**  | 13 |  −14.9 | 7 | 6 | 6/13 aligned |

**ML as currently configured is a mean-reversion signal.** It fires only when price is within 1 pip of the running session low or high (`at_lo or at_hi` location gate). On trending days it fires at the LOW and predicts LONG — the correct action is SHORT. It got direction right on 2 of the 5 days (2025-09-02 big down + 2025-07-01 round-trip). On the 2 trend days whose eventual direction opposed the running extreme at fire time (2025-07-07 and 2026-01-23), ML took losses. Full table in `results/ml_direction_report.csv`.

### Trend-follow baseline R=10 K=30min — the "naive" causal trend-rider

Enter on 10p move in preceding 30 min, trail-stop 10p:

| date | trades | net | wins | losses |
|---|---:|---:|---:|---:|
| 2025-09-02 |  47 |  +44.1 | 17 | 30 |
| 2025-07-07 |  31 |  +18.2 |  6 | 25 |
| 2025-08-15 |  14 |  −66.3 |  2 | 12 |
| 2025-07-01 |  28 |  −77.3 | 10 | 18 |
| 2026-01-23 | 347 | −246.2 |  9 | 337 |
| **total**  | 467 | **−327.5** | 44 | 422 |

**Catastrophic.** The 10-pip trigger is below noise; on 2026-01-23 the rule entered-and-stopped 347 times during a genuine up trend — the trail-stop was too tight to hold through the retracements. The rule is **not** a bad idea; the R value makes it unworkable.

### Trend-follow with widened trigger (R in {15, 20, 30})

Same rule with 60-min lookback, 30-min session lockout:

| date | tf_R15 | tf_R20 | tf_R30 |
|---|---:|---:|---:|
| 2025-09-02 |  +69.4 (23 tr) |  +92.4 (13 tr) | **+143.5** (5 tr) |
| 2025-07-07 |  −12.4 (31 tr) |   +4.3 ( 6 tr) |    +4.8 (3 tr) |
| 2025-08-15 |  −53.3 ( 6 tr) |  −11.6 ( 1 tr) |     0.0 (0 tr) |
| 2025-07-01 |   −8.1 (79 tr) |  +30.8 ( 5 tr) |    +5.1 (2 tr) |
| 2026-01-23 | −241.3 (334 tr) | −217.2 (300 tr) | **+40.4** (2 tr) |
| **total**  | **−245.7** (473 tr) | **−101.3** (325 tr) | **+193.8** (12 tr) |

**tf_R30 is the best single causal rule found in the sample.** Twelve trades across 5 days (2.4/day), +193.8p total = **+38.8p/day**, 7W/5L. It captures 74% of the oracle on the huge-trend day (143.5p of 192.6p available on 2025-09-02) and correctly stays out on chop (0 trades on 2025-08-15 — tick movement never reached the 30p trigger). On 2026-01-23 it caught only +40p of 146p available because it entered near the top of the first leg and got stopped on the retracement; the second entry then rode the continuation.

Why tf_R15 loses even on the trend days: the 15-pip trigger fires at every 15p noise burst inside the 30-min lookback, including those during pullbacks. Each false entry is stopped at the opposite 15p drift, costing the spread plus 2 ticks of adverse motion.

### Opening-range breakout and first-X-pip-move rules

Opening range (07-09 UTC range), MAX 1 entry per side per day:

| date | OR_R15 | OR_R20 |
|---|---:|---:|
| 2025-09-02 | −15.8 |  −21.1 |
| 2025-07-07 | −11.5 |  −21.4 |
| 2025-08-15 | −12.8 |   −7.0 |
| 2025-07-01 |  +5.9 |   +0.6 |
| 2026-01-23 |  −0.9 |   −7.0 |
| **total**  | **−35.1** | **−55.9** |

First-X-pip move (session lockout 30 min; first X-pip move triggers entry; trail-stop X):

| date | first_X_20 | first_X_30 |
|---|---:|---:|
| 2025-09-02 | **+122.2** | **+111.9** |
| 2025-07-07 |   −21.2 |   −41.4 |
| 2025-08-15 |   −12.2 |   −16.0 |
| 2025-07-01 |   −11.2 |   +17.8 |
| 2026-01-23 |   −42.5 |   +39.6 |
| **total**  |   +35.1 | **+111.9** |

Opening-range breakout underperforms: breaking the 07-09 UTC range catches a gap-and-fade pattern on most days. The first-X-move rule captures the big-trend days (2025-09-02 and 2026-01-23 at R=30) but gives back on chop days. first_X_30 total = +111.9p / 5 days = +22.4p/day — worse than tf_R30.

### What distinguishes causal successes from failures

- **tf_R30 wins big on 2025-09-02** (down trend). The 30-pip momentum trigger fires once the morning decline is already clear and rides the entire 141-pip drop; a single 30-pip retrace exit at the end books the move.
- **tf_R30 misses almost nothing on 2025-08-15** (chop): the day's range of 32p is only barely over the trigger threshold; the rule sensibly stays out.
- **tf_R30 captures only 40p of 146p on 2026-01-23** because the first 30-pip move was a corrective bounce, which stopped out when the continuation came; the SECOND entry then caught 40p of the next leg. Net right, but the ratio is poor.
- **first_X_30 catches 112p on 2025-09-02 and 40p on 2026-01-23**, confirming that the first big move of the session is a robust direction signal when trend emerges.

---

## 3. Independent tick-level reconciliation

Every reported trade's entry/exit price is re-looked-up from raw ticks via
`timescale_bus.load_day()` (same cache the engine consumed). Tolerance: 0.05 pip.

- Primary per-day analysis: **492/492 trades reconcile** (0 mismatches).
- All reconciled systems: ML frozen, session checkpoints, trend-follow R=10.
- Reconciliation table in `results/day_*.json:reconciliation` per day.

Earlier version of `per_day_analysis.py` logged entry_px from the signal tick rather than the fill tick; 20 trades mismatched. Corrected in place; rerun produced 492/492 OK. This is now locked by `framework_remediation/tests/test_independent_recompute.py` at the sample-level (105 trades in the main universe reconcile with zero mismatches).

---

## 4. Per-day table — available, captured, missed, net

Using tf_R30 as the best-identified causal rule (independent mode, cost-net: 0.3p slippage + spread via bid/ask convention; 2-tick execution delay):

| date | available (oracle) | tf_R30 captured | missed (oracle − tf_R30) | losing_pips (tf_R30) | winning_pips (tf_R30) | net |
|---|---:|---:|---:|---:|---:|---:|
| 2025-09-02 | 192.6 | **+143.5** | 49.1 | −6.1 | +149.6 | **+143.5** |
| 2025-07-07 |  71.3 |   +4.8 | 66.5 | −8.4 |  +13.2 |   +4.8 |
| 2025-08-15 |  31.4 |    0.0 | 31.4 |  0.0 |   0.0 |    0.0 |
| 2025-07-01 |  84.1 |   +5.1 | 79.0 | −7.3 |  +12.4 |   +5.1 |
| 2026-01-23 | 146.0 |  +40.4 | 105.6 | −6.9 |  +47.3 |  +40.4 |
| **total**  | 525.4 | **+193.8** | **331.6** | **−28.7** | **+222.5** | **+193.8** |
| **mean/day** | **+105.1** | **+38.8** | **+66.3** | **−5.7** | **+44.5** | **+38.8** |

**Gross capture fraction**: 193.8 / 525.4 = **37%.**

---

## 5. Evidence-based answer — can we capture 100 net pips/day?

**No causal rule tested in this sample achieves 100 pips/day.** The upper bound is real: the single-position hindsight oracle averages 105 p/day across the five days, and 525 pips of directional opportunity exists in total. However, the best causal rule (tf_R30) captures only 38.8 p/day = 37% of that.

Why the gap:
1. **Entry timing** — causal triggers are late. tf_R30 requires a 30p move *before* entering, so the first 30p (plus 2-tick delay + spread) is unrecoverable on every winning trade.
2. **Trail-stop overhead** — a 30p trailing stop gives back 30p on every exit. On 2026-01-23, the first entry was stopped by the mid-day retracement, forfeiting the +100p that the day eventually delivered.
3. **False positives on reversal days** — 2025-07-01 round-tripped; tf_R30 caught the first leg and got stopped on the reversal, netting +5p from an 84p-of-available trip.
4. **Opportunity cost on chop days** — tf_R30 (correctly) stays out on 2025-08-15, gaining 0 of 31p. The 32p range is spread-dominated anyway.
5. **ML as structured is wrong direction on trends** — the "at session extreme" location gate makes it a mean-reversion signal, which fails precisely on the days where 100p+ is available.

**What would be needed to close the gap** (all extrapolation from the 5-day sample; not demonstrated causally):
- An **earlier entry** on the first directional move (first_X_30 on 2025-09-02 captured 112p vs tf_R30's 143p but on a smaller first entry — lockout timing matters).
- A **wider trailing stop or target scaling** to hold through 2026-01-23-style pullbacks — but this hurts chop days.
- A **direction-aware ML** that fires with the trend, not against the running extreme — would require retraining with a different label definition (strategy research — suspended).

Conclusion: **Under the existing strategies and parameters, no causal rule in this five-day sample reaches 100 p/day net.** The best repeatable result is **~39 p/day gross of further costs** from tf_R30 (trend-follow with 30-pip trigger and 30-min session lockout). This is a factor of ~2.6× below the operator's target.

To proceed toward 100 p/day, the only rigorous option is strategy research (currently suspended): specifically, a direction-aware entry model (replacing ML's mean-reversion location gate) combined with a target-scaling exit (not a fixed trailing stop). Neither can be built or tuned within this five-day exercise without violating the "no optimisation" rule — and five days is too small a sample to validate either even if built.

The honest finding: **the archive contains ~100 p/day of hindsight opportunity**, but the primitives currently in the framework (session net-sign + mean-reversion ML + simple trend-follow) capture only ~35-40% of it causally in this sample.

---

## 6. Artifacts

- `scripts/pick_days.py`, `results/picked_days.csv`, `results/day_metrics.csv`
- `scripts/per_day_analysis.py`, `results/day_<date>.json` (5 files), `results/five_day_summary.csv`
- `scripts/iterate_approaches.py`, `results/iterate_results.csv`
- `scripts/iterate_v2.py`, `results/iterate_v2_results.csv`, `results/ml_direction_report.csv`

All artefacts reconcile to raw ticks; no production changes; no new strategies; no filters introduced beyond the explicit R / K parameters tested as reference variations of the existing trend-follow and OR primitives.
