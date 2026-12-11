# Validation of frozen 5-strategy portfolio on 20 unseen days (part 30)

Frozen portfolio: commit **0e4192f** on
`research/backtest-integrity-audit-20261210`.

## Methodology

### Date selection (pre-registered, before any execution)

- Candidate dates = all days in the tick cache
  (`/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc/`) with
  ≥ 20,000 ticks.  Total candidate pool: **582 dates**.
- Excluded: the 10 development dates AND their ±1 adjacent days
  (23 dates total excluded).
- Final validation pool: **559 dates**.
- **Seed**: `0x0e4192f` = 14,948,655 — derived from the frozen portfolio
  commit hash.  Deterministic and reproducible; documented in
  `scripts/validate_select_dates.py`.
- Sampled 20 dates with the above seed.

### Pre-registered validation dates (sorted)

```
2024-01-02
2024-01-12
2024-02-20
2024-04-22
2024-07-11
2024-10-07
2024-11-18
2025-01-06
2025-03-03
2025-03-11
2025-03-18
2025-04-08
2025-04-24
2025-05-30
2025-06-02
2025-08-22
2025-10-06
2025-10-21
2025-11-18
2025-12-11
```

### Execution

- Exact strategy implementations from 0e4192f (`validate_portfolio.py`
  imports `tf_momentum`, `session_extreme_fakeout_signals`,
  `compression_breakout_multi_signals`,
  `local_swing_reversal_signals`, `structural_trend_signals` and
  `manage_structural_trade` unchanged).
- Same per-strategy single-unit + cross-strategy concurrent admission.
- Same tick cache, bid/ask pricing, SLIP=0.3p, DELAY=2 ticks.

## Part 1 — 10-day baseline reproducibility

Rerun of the 10 development dates with the frozen code reproduces the
established figures exactly.

| strategy | reproduced | expected (0e4192f) | Δ |
|---|---|---|---|
| M | +269.00 | +269.00 | 0.00 |
| SEF | +203.80 | +203.80 | 0.00 |
| CB | +49.20 | +49.20 | 0.00 |
| LSR | +367.50 | +367.50 | 0.00 |
| SG | +252.60 | +252.60 | 0.00 |
| **Combined** | **+1142.10** | **+1142.10** | **0.00** |

Daily average: **+114.21 p/day**.  10-day baseline reproduced bit-for-bit.

## Part 2 — 20-day OOS validation

### Daily results

| date | M | SEF | CB | LSR | SG | combined | wins | losses | max conc | max MTM dd |
|---|---|---|---|---|---|---|---|---|---|---|
| 2024-01-02 | +47.4 | +128.2 | +9.6 | +96.4 | −70.5 | **+211.1** | 7 | 6 | 4 | 60 |
| 2024-01-12 | −21.7 | −3.1 | +18.0 | +33.2 | +3.9 | +30.3 | 10 | 8 | 4 | 128 |
| 2024-02-20 | +27.1 | +29.7 | 0 | +33.1 | +25.6 | +115.5 | 7 | 3 | 3 | 27 |
| 2024-04-22 | +35.7 | +16.5 | 0 | +29.5 | −21.4 | +60.3 | 4 | 5 | 4 | 55 |
| 2024-07-11 | +2.4 | −29.1 | 0 | +69.6 | −2.8 | +40.1 | 7 | 8 | 4 | 102 |
| 2024-10-07 | −5.1 | −21.0 | +9.8 | +2.2 | **−106.5** | **−120.6** | 4 | 12 | 4 | 154 |
| 2024-11-18 | +23.2 | +51.1 | −16.1 | −56.1 | −30.5 | −28.4 | 2 | 6 | 4 | 78 |
| 2025-01-06 | +41.9 | −37.0 | −16.0 | +3.0 | +62.5 | +54.4 | 14 | 13 | 4 | 69 |
| 2025-03-03 | +60.1 | −79.3 | −15.1 | −84.4 | −53.9 | **−172.6** | 4 | 15 | 4 | 182 |
| 2025-03-11 | +1.5 | −37.4 | −13.9 | +61.5 | −33.6 | −21.9 | 7 | 9 | 4 | 95 |
| 2025-03-18 | −3.9 | +31.4 | +9.8 | −22.2 | +10.5 | +25.6 | 7 | 6 | 4 | 81 |
| 2025-04-08 | −39.0 | −21.3 | −30.6 | +0.8 | −40.6 | **−130.7** | 14 | 19 | 4 | 143 |
| 2025-04-24 | −30.5 | −30.4 | −15.5 | +54.3 | +41.7 | +19.6 | 8 | 6 | 3 | 43 |
| 2025-05-30 | **−88.9** | +6.4 | −15.2 | −26.6 | +22.1 | −102.2 | 7 | 10 | 4 | 114 |
| 2025-06-02 | −21.0 | +20.4 | +42.0 | +14.3 | +83.1 | **+138.8** | 11 | 5 | 4 | 81 |
| 2025-08-22 | +76.2 | −46.1 | −15.2 | +107.0 | −45.3 | +76.6 | 6 | 10 | 4 | 68 |
| 2025-10-06 | −34.5 | −15.5 | −16.3 | −51.5 | **−60.9** | **−178.7** | 3 | 12 | 3 | 184 |
| 2025-10-21 | 0 | +37.2 | +9.2 | +28.9 | −46.5 | +28.8 | 11 | 5 | 4 | 73 |
| 2025-11-18 | −16.1 | +7.9 | −16.1 | −3.1 | +0.9 | −26.5 | 7 | 6 | 3 | 60 |
| 2025-12-11 | −8.1 | +44.6 | +41.5 | −1.1 | +60.0 | **+136.9** | 6 | 3 | 5 | 102 |

### Aggregate

| metric | value |
|---|---|
| **Total net pips** | **+156.40** |
| **Daily average** | **+7.82 p/day** |
| Total trades | 313 |
| Wins | 146 |
| Losses | 167 |
| Breakeven | 0 |
| **Win rate** | **46.6%** |
| **Profit factor** | **1.058** |
| Profitable days | 12 |
| Losing days | 8 |
| Days ≥ 100 net pips | 4 |
| Best day | 2024-01-02 (**+211.10**) |
| Worst day | 2025-10-06 (**−178.70**) |
| Max concurrent positions | 5 |
| Max intraday MTM drawdown | **184.30 pips** (2025-10-06) |
| Max cumulative MTM drawdown (day-close basis) | **476.80 pips** |

### Individual strategy OOS contributions

| strategy | in-sample (10d) | OOS (20d) | OOS p/day | assessment |
|---|---|---|---|---|
| M | +269.00 | **+46.70** | +2.34 | collapsed (×6 reduction) |
| SEF | +203.80 | +53.20 | +2.66 | sharp drop |
| CB | +49.20 | **−30.10** | −1.51 | reversed to loss |
| LSR | +367.50 | **+288.80** | **+14.44** | the only strategy that generalises |
| SG | +252.60 | **−202.20** | −10.11 | **reversal — overfit** |
| **total** | **+1142.10** | **+156.40** | **+7.82** | |

## Verdict

**The 100 pips/day objective was NOT met in out-of-sample validation.**

- **In-sample daily avg**: 114.21 p/day
- **Out-of-sample daily avg**: **7.82 p/day**
- **Reduction ratio**: 93%

### Per-strategy diagnosis

- **LSR is the only strategy that generalises.** OOS contribution
  (+288.80 / 20 days = +14.44 p/day) is close in rate to in-sample
  (+367.50 / 10 days = +36.75 p/day) — some drop but still meaningfully
  positive and consistent across days.
- **SG (structural slow-grind) reversed sign.** In-sample +252.60,
  OOS −202.20. The newest strategy exhibits the classic overfitting
  pattern — strong in-sample result on 10 days, negative on 20 unseen
  days.  On 7 of the 20 OOS days SG contributed ≤ −30 pips;
  particularly severe on 2024-10-07 (−106.5), 2025-10-06 (−60.9),
  2025-03-03 (−53.9), 2025-04-08 (−40.6), 2025-08-22 (−45.3),
  2025-10-21 (−46.5), 2025-11-18 (little impact).
- **M** OOS contribution is ×6 lower.  The strategy still fires but
  per-trade expectancy drops substantially.
- **SEF** OOS contribution is ×4 lower.
- **CB** OOS contribution is negative.

### Other metrics

- Win rate drops from **58.1%** (in-sample) to **46.6%** (OOS).
- Profit factor drops from **2.18** to **1.06** (near break-even).
- Max cumulative drawdown rises from 30.10 (in-sample) to **476.80**
  (OOS) — i.e., the equity curve on the OOS sample draws down by nearly
  ×16 the in-sample value.

## Scope compliance

- No parameter optimisation performed on the OOS sample.
- No strategy modified.
- No restrictions added.
- No new strategy.
- Results reported accurately, as the brief directed.
- No attempt made to improve the result.
- Same tick cache; no data re-download.
- No production changes.
- Committed via `GIT_INDEX_FILE` / `commit-tree`.

## Files added

```
trend_focus/
├── VALIDATION_REPORT.md                    (this file)
├── scripts/
│   ├── validate_select_dates.py            (pre-registered date selection)
│   └── validate_portfolio.py               (reproduce baseline + run OOS)
└── results/
    ├── validation_dates.txt                (the 20 selected dates)
    ├── validation_baseline_daily.csv       (reproduction of 10-day baseline)
    ├── validation_baseline_trades.csv
    ├── validation_oos_daily.csv            (20-day OOS)
    └── validation_oos_trades.csv
```
