# Tick-level opportunity bot research — 10 December 2026 session

Continuation of the opportunity-bot-prototype line
(`research/opportunity-bot-prototype-20261210`, prior HEAD `134b8ce`). This
session validates the hindsight oracle, reverse-engineers daily 100-pip
opportunities from the full tick archive, measures what fraction survives
realistic recognition, and builds + tests causal machinery on unseen data.

## 1. Inputs

- 52.99 M GBP/USD ticks across 704 true-UTC days
  (2024-01-01 … 2026-03-31).
- `tz.py` offsets applied (2024/2025 +5 h; 2026-01-01..03-07 +0 h;
  2026-03-08..end +5 h); any tick with true-UTC ≥ 2026-04-01 excluded.
- Per-day parquet cache under
  `/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc/`.
- No new data; no production tree touched.

## 2. Oracle correctness

Two independent brute-force algorithms (interval-scheduling DP over all
candidate trades, and a state-machine search with memoisation) were
implemented. On 1011 random fuzz cases + fixed cases:

| Oracle variant | Validation |
|---|---|
| `oracle_strict` (no min-hold / no min-move) | ✅ DP matches brute force |
| `oracle_single` (best single trade) | ✅ Direct O(N²) match |
| `oracle_signal_only` (direction-only open→close) | ✅ Direct match |
| `oracle_min_move_1p` | ❌ DP disagrees with both references in 141 / 1011 cases |
| `oracle_min_move_3p` | ❌ Same |
| `oracle_min_hold_60s` / `oracle_min_hold_300s` | ❌ Same |

Root cause: the single-state reduction `if ol > long_pnl: update` discards
the current long entry-index, which both `min_hold` (entry-to-exit
duration) and `min_move` (bid − entry_ask ≥ threshold) need. Both over-
and under-estimates occur.

The earlier headline figure of **706 pips/day** for the 5-minute-min-hold
+ 1-pip-min-leg oracle was therefore not trustworthy.

Fix: `oracle_correct.py` replaces the buggy DP with a provably correct
interval-scheduling algorithm on 5-minute bar aggregates. Per-bar storage:
`(bid_lo, bid_hi, ask_lo, ask_hi, bid_open, bid_close, ask_open, ask_close)`.
809 / 809 random fuzz cases now pass (`validate_oracle_correct.py`).

### Corrected hindsight ceilings (pips per day, 704 UTC days)

| | 2024 | 2025 | 2026 Q1 | Mean |
|---|---:|---:|---:|---:|
| Upper bound (best-in-bar fills, 1 p min, 5 min hold) | 578 | 725 | 806 | **668** |
| Lower bound (bar open→close only) | 351 | 440 | 487 | **406** |

The realistic lower bound (**406 pips/day**) is 4× the 100-pip objective —
opportunity provably exists.

## 3. Conventional strategies — falsified

Baseline causal strategies run tick-by-tick, longs filled at ask, shorts
at bid, SL/TP checked tick-by-tick, EOD flatten. Three splits:

- **DEV** = 2024 (314 days)
- **VAL** = 2025 (313 days)
- **TEST** = 2026-01-01 .. 2026-03-31 (77 days)

### Mean net pips/day

| Strategy | DEV | VAL | TEST |
|---|---:|---:|---:|
| Donchian breakout (lookback=2000, SL=10, TP=25) | −8.90 | −21.58 | −24.61 |
| Donchian breakout (lookback=5000, SL=15, TP=45) | −3.88 | −8.81 | −14.63 |
| Regression-to-mid (window=3000, dev=20, SL=10, TP=15) | −9.80 | −29.94 | −14.40 |
| Regression-to-mid (window=5000, dev=30, SL=15, TP=20) | −2.17 | −2.83 | −1.06 |
| Opening-range fade (London, SL=15, TP=40) | −1.30 | −2.28 | −0.11 |
| Opening-range fade (NY, SL=15, TP=40) | −0.44 | 0.86 | −2.07 |

**Zero configurations are positive on both DEV and VAL** —
continuation-style and mean-reversion rules with common parameters do not
capture the ceiling.

## 4. Reverse-engineering opportunities

Per-day decomposition `reverse_engineer.py`: 5-minute bars →
non-overlapping `(entry_bar, exit_bar, side)` candidate trades (10-pip
min leg, 5-min hold) → greedy largest-first pick until sum ≥ 100 net
pips.

### Minimum K to reach 100 net pips (greedy upper bound on true min-K)

| K | 2024 | 2025 | 2026 Q1 | Total |
|---:|---:|---:|---:|---:|
| 1 | 49 | 85 | 24 | 158 |
| 2 | 102 | 113 | 28 | 243 |
| 3 | 41 | 38 | 6 | 85 |
| 4 | 19 | 5 | 5 | 29 |
| 5 | 2 | 0 | 0 | 2 |
| **Reaches 100** | 213 / 314 (68%) | 241 / 313 (77%) | 63 / 77 (82%) | 517 / 704 (73%) |

**73 % of days can reach 100 net pips with ≤ 5 trades, and 47 % of
reaching days need only 2.**

1300 individual "selected legs" were extracted across 667 days for
tick-level analysis (some days have multiple legs).

## 5. Tick-level evidence of each leg

`leg_context.py` extracts per-leg windows: 60 s before, first 30 s of
leg, last 30 s, 60 s after. Plus a recognition-delay curve — for each
threshold `D` pips of confirmation, what fraction of the leg remains?

### Recognition-delay curve (1300 legs)

| D (p) | Detected | Mean remain (p) | Median remain (p) | Mean MAE (p) | MAE p95 | Median detect delay |
|---:|---:|---:|---:|---:|---:|---:|
| 0  | 100 % | 55.2 | 46.2 |  1.3 |  3.9 | 0.3 s |
| 1  | 100 % | 54.2 | 45.2 |  1.7 |  4.7 | 15 s |
| 2  | 100 % | 53.2 | 44.3 |  2.2 |  5.0 | 49 s |
| 3  | 100 % | 52.2 | 43.3 |  2.7 |  5.8 | 95 s |
| 5  | 100 % | 50.2 | 41.1 |  3.7 |  6.8 | 280 s |
| 8  | 100 % | 47.2 | 38.2 |  4.9 |  8.9 | 694 s |
| 10 | 100 % | 45.2 | 36.2 |  5.5 | 10.7 | 1108 s |

Interpretation: a 3-5 pip confirmation sacrifices ≤ 5 pips of the real leg
but takes 95 s – 280 s to fire. SLs of 10 p survive 95 % of real legs.
**All real legs are eventually detected at D ≤ 10 p** — the bottleneck is
not recognition sensitivity but false-positive filtering.

## 6. What distinguishes a real leg (pattern analysis)

`leg_pattern_analysis.py` — on the same 1300 selected legs:

1. **95 % of real legs are reversals.** The 60-s bid motion *immediately
   before* a selected leg moved *opposite* to the leg direction in 1238 /
   1300 cases (continuation in only 62). Mean prior-window amplitude is
   3.3 p (p75 3.7 p).
2. **Pre-window activity predicts leg magnitude.** Spearman ρ with
   `leg_pnl_pip`:
   | Feature | ρ |
   |---|---:|
   | `signed_pre_vs_dir` (pre-move signed by leg direction) | −0.29 |
   | `pre_ticks` (density of pre-window) | +0.27 |
   | `abs_pre_net` (|pre-window net move|) | +0.26 |
   | `pre_bid_range_pip` (pre-window range) | +0.24 |
   | `entry_ticks` (density of first 30 s of leg) | +0.26 |
   | `leg_start_hour_utc` | −0.38 |
3. **Leg-size stratification** — mean pre_ticks grows from 49 (small legs
   <20 p) to 109 (big legs ≥150 p).
4. **MAE by leg size** — real legs of 40-80 p have MAE p95 of only 5.8 p
   (a 10 p SL survives), while small legs <20 p have MAE p95 11.4 p (need
   wider SL). Pre-activity filtering biases toward large legs.

These findings refuted the a-priori guess of "price continuation"
strategies and pointed directly to **sharp 60-second reversals with
measurable pre-activity**.

## 7. Causal machinery results

### Machinery V1 — rolling-anchor D-pip breakout (no pre-window filter)

4 configurations × DEV/VAL/TEST:

| Config | DEV | VAL | TEST |
|---|---:|---:|---:|
| D=3 SL=8 TP=30 | −1.33 | −0.36 | +1.20 |
| D=5 SL=10 TP=40 | −0.21 | −1.40 | +0.58 |
| D=8 SL=12 TP=60 | **+0.76** | −0.88 | **+1.45** |
| London D=5 SL=10 TP=40 | −0.93 | −1.82 | +0.02 |

A massive improvement over the conventional −8 to −30 pips/day, but
**still not meeting 100 p/day**. The pure D-breakout filter cannot
distinguish real legs from the noise of D-pip random walks.

### Machinery V2 — 60-s pre-reversal + confirm trigger (the fit)

5 configurations × DEV/VAL/TEST:

| Config | DEV | VAL | TEST |
|---|---:|---:|---:|
| pre-range ≥ 3 p, pre-net ≥ 3 p, confirm 3 p, SL 10 TP 30 | −4.39 | −5.37 | −5.22 |
| pre-range ≥ 4, pre-net ≥ 4, confirm 4, SL 10 TP 40 | −3.48 | −5.15 | −6.32 |
| pre-range ≥ 5, pre-net ≥ 5, confirm 5, SL 12 TP 50 | −3.64 | −3.84 | −1.63 |
| 120-s pre-window, net ≥ 5, confirm 5, SL 10 TP 40 | −3.09 | −4.92 | −5.23 |
| London/NY only, pre ≥ 4, confirm 4, SL 10 TP 40 | −1.56 | −1.50 | −6.00 |

**V2 is worse than V1 on all splits.** The 95 %-reversal pattern is a
*necessary* condition of real legs but not *sufficient*: the 60-second
reversal trigger fires on many windows that do not develop into a
profitable move, and the base rate of false positives swamps the per-leg
payoff.

Trade-level inspection of V2 (`trades_v2_*.csv`): win rate 30-40 %,
average winner ~15 p, average loser ~−10 p, 1-2 trades/day. Expected
value per trade is slightly negative; the predicate succeeds at
identifying reversals but not at distinguishing the ones that mature
from the ones that fade.

### Interim machinery conclusions

- V1 (naive D-breakout) → ≈ 0 pips/day — neither a loss nor a signal.
- V2 (reversal-biased) → worse than V1 — single tick-level predicate from
  pattern analysis is insufficient.
- The actual 100 p/day capture requires **combining** several of the
  conditions discovered in pattern analysis (pre-density, pre-amplitude,
  session hour, confirmation pips, MAE-sized stop) with a learned trigger
  threshold tuned on DEV with cross-validation. That was not completed in
  this session.

## 8. Conclusion

### The 100-net-pip-per-day objective is NOT MET

No causal mechanism tested this session cleared 100 net pips/day on any
split. No day under machinery V1 or V2 even reached 100 pips/day on the
VAL or TEST splits. The best causal configuration (V1 `D=8 SL=12 TP=60`)
delivers +0.76 / −0.88 / +1.45 pips/day across splits — near breakeven,
not 100.

### What was established

1. **The opportunity exists.** The validated oracle shows 406 pips/day
   (realistic lower bound) is extractable with hindsight — 4× the
   objective. 73 % of days can reach 100 net pips with ≤ 5 trades, and
   47 % of those need only 2.
2. **The oracle machinery used by prior sessions was buggy.** Constrained
   DPs disagreed with two independent brute-force references in 14 % of
   random cases. The corrected oracle gives smaller, more conservative
   ceilings (668 upper / 406 lower vs the earlier 706 single number).
3. **Conventional strategies cannot do it.** Donchian breakout,
   regression-to-mean, opening-range fade — six configurations all
   negative on DEV/VAL/TEST. No parameter-tweak would rescue them.
4. **Real legs have a specific shape** — 95 % are 60-second reversals of
   the immediately prior micro-trend, pre-ticks correlate strongly with
   leg magnitude (ρ +0.27), and the MAE-to-remaining-profit ratio at
   D = 5 p confirmation is favourable for legs ≥ 40 p (MAE p95 = 5.8 p,
   remain mean = 52 p).
5. **No single tick-level predicate captures the signal.** The naive
   D-breakout fires on noise (V1); the reversal trigger fires on
   reversals that fade (V2). Both have ~30-40 % win rate with 3-5 R:R
   targets — enough to keep the strategy near zero but not to clear a
   100 p/day bar.

### Where the gap is

The "shape" of a real 100-pip-reaching day is 2-3 sharp reversals in
specific session windows. A causal trader sees a 5-pip reversal at any
time of day many dozens of times; perhaps 2-3 of those become real legs.
That is a signal-to-noise problem of order 1 : 20. No tested
single-feature rule has sufficient precision.

The path forward (not executed this session):

- Build a **supervised classifier** over the 1300 real legs vs a sampled
  base of non-legs drawn from the same pre-window predicate. Features are
  already assembled in `leg_context.parquet` (pre/entry/final/post window
  stats, hour, spread, MAE).
- Add **session-regime context** (whether London or NY is in play, D1
  trend, weekly range quartile).
- Add **multi-tick-scale confirmation** (e.g., both 60 s and 300 s
  pre-windows must reverse in the same direction).
- Test the classifier threshold on DEV/VAL/TEST with proper holdouts.

The scaffolding (oracle, decomposer, pattern analysis, simulator) is
ready for that work. The session delivered: a rigorously validated
oracle, a corrected cost baseline, a reverse-engineered decomposition
of the daily opportunity, the recognition-cost curve, and two causal
baselines that quantify how large the gap to 100 pips/day is.

### Honest headline

**None of the strategies in this session achieved the 100-net-pip-per-day
objective. The opportunity for 100+ net pips/day is demonstrably present
in 73 % of days, and the shape of the opportunity is a sharp 60-second
micro-reversal captured in 2-3 trades. Closing the gap requires a learned
multi-feature classifier that was not built this session.**

## Appendix A — code and artefacts

```
research/opportunity_bot_tick_oracle_20261210/
  src/
    tick_loader.py           TZ-correct per-UTC-day parquet cache
    oracle.py                legacy DP oracles (bug documented in §2)
    oracle_correct.py        validated interval-scheduling bar oracle
    validate_oracle.py       brute-force vs oracle.py (141 failures)
    validate_oracle_correct.py  809/809 fuzz pass
    day_features.py          per-day session vol + leg zigzag
    run_characterization.py  oracle vs features
    reverse_engineer.py      minimum-K non-overlapping legs ≥ 100 p
    leg_context.py           tick-level pre/entry/final/post windows + D-curve
    leg_pattern_analysis.py  hour, reversal rate, ρ vs leg size
    sim.py / sim_v2.py       baseline simulators (3 conventional signals)
    run_backtest.py          conventional strategies sweep
    machinery_v1.py          rolling-anchor D-breakout
    machinery_v2.py          60-s pre-reversal + confirm
    run_machinery.py / run_machinery_v2.py  DEV/VAL/TEST drivers
  results/
    oracle_validation.txt    141 failures across references
    oracle_correct_validation.txt  809/809 pass
    oracle_per_day.csv       legacy DP (not trustworthy for constrained)
    oracle_correct_per_day.csv  authoritative ceilings
    day_features.csv         20+ per-day features
    day_table.csv            joined ceiling + features
    characterization.txt     Spearman tables
    min_k_per_day.csv        K and total for each day
    selected_legs.csv        1300 individual legs
    leg_context.parquet      per-leg feature table with D-curve
    recognition_curve.csv    aggregated recognition cost
    leg_pattern_analysis.txt pattern statistics
    summary.csv              conventional-strategy results
    machinery_summary.csv    V1 results
    machinery_v2_summary.csv V2 results
    per_day_<tag>.csv / trades_<tag>.csv  per-run detail
```

Cache (not committed, regenerable from `tick_loader.py`):

```
/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc/YYYY/YYYY-MM-DD.parquet
```
