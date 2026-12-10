# Tick-level opportunity bot research — 10 December 2026 session

This is a continuation of the opportunity-bot-prototype line. Prior sessions
quantified a 5-minute hindsight ceiling of ~150-171 pips/day and falsified
four causal strategies (grind, fast, reversal, combined movement engines,
plus the original AutoBot NMS price-leg replay). This session uses the full
**tick** archive, applies the documented TZ corrections, excludes the
corrupted 2026-04 tail, and re-measures both hindsight and causal
performance against the 100-net-pips-per-day objective.

## Inputs

- 52.99M GBP/USD ticks across 704 true-UTC calendar days (2024-01-01 to
  2026-03-31) from `/mnt/volume_lon1_1778405456698/ticks/`.
- TZ rule from `reports-public/2026-09-28_bb_pierce_rsi/tz.py`: 2024/2025
  +5 h; 2026-01-01..03-07 +0 h; 2026-03-08..end +5 h.
- Ticks with true-UTC ≥ 2026-04-01 excluded (feed collapses to 2-dp).
- No new data downloaded; no production tree touched.

## Code & artefacts

```
research/opportunity_bot_tick_oracle_20261210/
  src/
    tick_loader.py           TZ-correct per-UTC-day parquet cache
    oracle.py                7 hindsight ceilings (JIT'd)
    day_features.py          per-day session vol + leg zigzag
    run_characterization.py  feature↔oracle Spearman + stratification
    sim.py                   tick-level simulator + 3 signal functions
    sim_v2.py                "Session Impulse Trend" signal + runner
    run_backtest.py          multi-strategy DEV/VAL/TEST sweep
  results/
    oracle_per_day.csv       704 rows, 7 ceilings per day
    day_features.csv         704 rows, 20+ features per day
    day_table.csv            joined ceiling+features
    characterization.txt     Spearman + stratification tables
    summary.csv              strategy × split × pips/day
    per_day_<tag>.csv        per-strategy per-day PnL (one per run)
    trades_<tag>.csv         per-trade log (one per run)
```

Cache directory (not committed; regenerable from tick_loader.py):

```
/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc/YYYY/YYYY-MM-DD.parquet
```

## Hindsight oracle (tick-level, bid/ask-aware)

Longs fill at ask and exit at bid; shorts the reverse; all pips are net of
the paid spread. Seven ceilings, all legs min-amplitude filtered where
noted:

| Mean pips/day         | 2024 | 2025 | 2026 Q1 |
|-----------------------|-----:|-----:|--------:|
| Unlimited switches, 0 pip min | 1,748 | 2,428 | 3,173 |
| 1-pip min leg                 | 1,503 | 2,089 | 2,678 |
| 3-pip min leg                 |   938 | 1,314 | 1,633 |
| 60-second min hold + 1 p      | 1,108 | 1,439 | 1,649 |
| **5-minute min hold + 1 p**   |   **617** |   **763** |   **838** |
| **Single best trade**         |    **66** |    **78** |    **85** |
| Signal only (open→close)      |    31 |    37 |    44 |

Percentage of days where the 1-pip-min oracle clears 100 pips:
2024 83.4 %, 2025 85.9 %, 2026-Q1 98.7 %.

### Key implications for a 100-pip objective

1. **Single-trade ceiling < target.** The mean best-single-trade day is
   66-85 pips. Any strategy that takes one trade per day cannot average
   100 net pips.
2. **Signal-only is insufficient.** Knowing the daily direction and holding
   from open to close delivers only 31-44 pips/day.
3. **Intraday switching required.** The 5-minute-min-hold oracle is 617-838
   pips/day — any 100-pip strategy must capture ≥13 % of that ceiling with
   multiple directional entries per day.

## Day characterisation

Spearman correlation vs the 300-second-min-hold ceiling (704 days):

| Feature                 | ρ      |
|-------------------------|-------:|
| london_vol_pip          | +0.906 |
| ticks                   | +0.893 |
| ny_vol_pip              | +0.839 |
| bid_range_pip           | +0.806 |
| largest_leg_pip         | +0.774 |
| biggest_5m_impulse_pip  | +0.722 |
| spread_pip_p95          | −0.263 |
| weekday                 | −0.385 |

Oracle is a monotone function of **London-session activity**. Spread is
mildly adverse; later-week days are quieter.

Fraction of days clearing the 100-pip 300-s-hold oracle by largest-leg
amplitude:

| Largest leg (pips) |   n | Fraction ≥ 100 p |
|--------------------|----:|-----------------:|
| < 30               |  92 | **12 %**         |
| 30 – 60            | 219 | 97 %             |
| 60 – 100           | 245 | 100 %            |
| 100 – 150          |  94 | 100 %            |
| 150 – 200          |  29 | 100 %            |
| ≥ 200              |   3 | 100 %            |

~13 % of days are structurally below the 100-pip target even in hindsight.
The remaining 87 % of days contain enough price movement — the challenge
is causal capture, not availability.

London-open impulse (08:00-08:15 UTC):
mean |pips| 5.6, p95 16.5, fraction ≥ 5 pips 42.8 %.

NY-open impulse (13:00-13:15 UTC):
mean |pips| 4.2, p95 12.1, fraction ≥ 5 pips 35.2 %.

## Causal strategies tested

All strategies run on the tick stream with spread-aware fills, SL/TP
checked tick-by-tick, EOD flatten. Splits are strict: no param from VAL
or TEST was used to tune anything.

- **DEV**   = 2024 (314 days)
- **VAL**   = 2025 (313 days)
- **TEST**  = 2026-01-01 .. 2026-03-31 (77 days)

<!-- RESULTS_TABLE_PLACEHOLDER -->

<!-- CONCLUSION_PLACEHOLDER -->
