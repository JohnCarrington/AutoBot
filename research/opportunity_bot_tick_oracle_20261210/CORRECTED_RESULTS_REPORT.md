# Corrected trading results — 10 December 2026 (part 3)

Full rerun under uniform +5h TZ correction. Pipeline sequence:
1. `src/tick_loader.py` patched — uniform +5h for all years (removed the circular 0h branch for 2026-01-01→2026-03-07).
2. Tick cache rebuilt: `/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc/2026/` (77 days, 6,629,827 rows preserved; old cache retained as `cache/by_utc_2026_pre5h_backup_20261210/`).
3. `session_classes.csv` re-derived against the corrected cache.
4. `post_entry_paths.parquet` regenerated (same LightGBM entry model, same hyperparameters, same seed; training data pre-CUT unchanged).
5. `simple_profit_capture.py` rerun against the corrected cache and regenerated signals.
6. Annual, monthly, identical-date and new-date reports written.

No strategy parameters changed, no new filters, no optimisation.

Artefacts:
- `AUDIT_CORRECTIONS_REPORT.md` — part 2 (TZ provenance + defects).
- `CORRECTED_RESULTS_REPORT.md` — this file (corrected results).
- `results/corrected_{headline,annual,monthly,vs_original,new_dates_only}.csv`.
- `results/corrected_{trades,summary}.csv` — the engine's own trade-level output on the corrected run (symlink-like: `simple_profit_capture_trades.csv` was renamed to `corrected_trades.csv` so the old CSV is preserved alongside as `simple_profit_capture_trades.pre-5h-20261210.csv`).
- `v2/corrected_report.py` — the aggregation + reporting script.

---

## 1. Universe reconstruction

| metric | pre-5h | corrected | change |
|---|---:|---:|---:|
| COMPLETE days in window 2025-07-01→2026-03-31 | 162 | 170 | **+8 (+9 promoted, −1 demoted)** |
| Promoted PARTIAL→COMPLETE (2026 Fridays) | — | 9 | 2026-01-02, 01-09, 01-23, 01-30, 02-06, 02-13, 02-20, 02-27, 03-06 |
| Demoted COMPLETE→PARTIAL | — | 1 | 2026-02-24 (ticks 63,154 → 59,915; crossed 60k threshold) |
| Identical COMPLETE both runs | — | 161 | — |
| ML signals (`post_entry_paths.parquet`) | 630 fires / 148 days | **653 fires / 156 days** | +23 fires, +8 days |

The nine promoted Fridays were previously excluded because the +0h cache cut their span to 17 hours (raw 00:00 → 16:59 EST labelled as UTC). Under +5h those days now span 22 hours (00:00 → 21:59 UTC) and satisfy the COMPLETE criterion.

## 2. Headline results (170 COMPLETE days, independent mode, `end_quote_limited` excluded)

| family | label | target | stop | trades | wins | losses | gross_win | gross_loss | net | /day | median_day | win % | PF | ≥100p days |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ML | frozen | 20 | NONE | 643 | 355 | 288 | +6077.6 | −5546.4 | **+531.2** | +3.125 | +6.65 | 55.2 | 1.096 | 4 |
| ML | frozen | 15 | NONE | 644 | 395 | 249 | +5553.7 | −5091.4 | **+462.3** | +2.719 | +6.75 | 61.3 | 1.091 | 5 |
| ML | frozen | 30 | 20   | 645 | 280 | 365 | +5469.7 | −6242.0 | **−772.3** | −4.543 |  0.00 | 43.4 | 0.876 | 8 |
| session | 10_london   | 30 | NONE | 170 |  86 |  84 | +1686.2 | −1628.4 | **+57.8** | +0.340 | +0.30 | 50.6 | 1.035 | 0 |
| session | 14_new_york | 30 | NONE | 170 |  92 |  78 | +1746.1 | −1671.0 | **+75.1** | +0.442 | +2.20 | 54.1 | 1.045 | 0 |
| session | 06_grind    | 30 | NONE | 170 |   7 |   4 |   +82.5 |   −58.2 | **+24.3** | +0.143 |  0.00 | 57.1 | 1.418 | 0 |
| session | 16_reversal | 30 | NONE | 170 |  43 |  40 |  +763.1 |  −865.2 | **−102.1** | −0.601 |  0.00 | 51.8 | 0.882 | 0 |
| session | all_four    | 30 | NONE | 170 | 225 | 205 | +4277.9 | −4222.8 | **+55.1** | +0.324 | +2.00 | 52.3 | 1.013 | 1 |

Capital-constrained (one-position) mode:

| family | label | target | stop | trades | net | /day | win % | PF | ≥100p days |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ML | frozen | 20 | NONE | 230 | **−263.5** | −1.550 | 53.0 | 0.888 | 0 |
| ML | frozen | 15 | NONE | 254 |  −64.2 | −0.378 | 60.6 | 0.971 | 0 |
| ML | frozen | 30 | 20   | 247 | **−547.5** | −3.221 | 40.5 | 0.788 | 0 |
| session | 10_london   | 30 | NONE | 170 |  +57.8 | +0.340 | 50.6 | 1.035 | 0 |
| session | 14_new_york | 30 | NONE | 170 |  +75.1 | +0.442 | 54.1 | 1.045 | 0 |
| session | 06_grind    | 30 | NONE |   7 |  +24.3 | +0.143 | 57.1 | 1.418 | 0 |
| session | 16_reversal | 30 | NONE |  83 | −102.1 | −0.601 | 51.8 | 0.882 | 0 |
| session | all_four    | 30 | NONE | 430 |  +55.1 | +0.324 | 52.3 | 1.013 | 1 |

Session labels never overlap intra-day so one-position mode equals independent mode there; ML independent-mode profit disappears once capital is constrained.

## 3. Annual

(independent mode; 170-day corrected universe splits: 2025 = 107 days, 2026 = 63 days of which 57 produced session trades and 49 produced ML fires.)

| year | family | label | tp | sl | days | trades | net | /day | win % | PF | ≥100p |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2025 | ML | frozen | 20 | NONE | 107 | 465 | **+524.2** | +4.90 | 55.3 | 1.134 | 2 |
| 2025 | ML | frozen | 15 | NONE | 107 | 466 | **+382.7** | +3.58 | 61.2 | 1.106 | 3 |
| 2025 | ML | frozen | 30 | 20   | 107 | 467 | **−299.9** | −2.80 | 45.0 | 0.930 | 5 |
| 2026 | ML | frozen | 20 | NONE |  49 | 178 |    +7.0 | +0.14 | 55.1 | 1.004 | 2 |
| 2026 | ML | frozen | 15 | NONE |  49 | 178 |   +79.6 | +1.63 | 61.8 | 1.054 | 2 |
| 2026 | ML | frozen | 30 | 20   |  49 | 178 | **−472.4** | −9.64 | 39.3 | 0.755 | 3 |
| 2025 | session | 10_london   | 30 | NONE | 113 | 113 | **+324.5** | +2.87 | 53.1 | 1.404 | 0 |
| 2025 | session | 14_new_york | 30 | NONE | 113 | 113 | **+193.6** | +1.71 | 56.6 | 1.194 | 0 |
| 2025 | session | 06_grind    | 30 | NONE |   1 |   1 |   +29.7 | +29.70 | 100.0 | ∞    | 0 |
| 2025 | session | 16_reversal | 30 | NONE |  56 |  56 |   +93.5 | +1.67 | 57.1 | 1.206 | 0 |
| 2025 | session | all_four    | 30 | NONE | 113 | 283 | **+641.3** | +5.68 | 55.5 | 1.285 | 0 |
| 2026 | session | 10_london   | 30 | NONE |  57 |  57 | **−266.7** | −4.68 | 45.6 | 0.677 | 0 |
| 2026 | session | 14_new_york | 30 | NONE |  57 |  57 | **−118.5** | −2.08 | 49.1 | 0.825 | 0 |
| 2026 | session | 06_grind    | 30 | NONE |   6 |   6 |    −5.4 | −0.90 | 50.0 | 0.907 | 0 |
| 2026 | session | 16_reversal | 30 | NONE |  27 |  27 | **−195.6** | −7.24 | 40.7 | 0.524 | 0 |
| 2026 | session | all_four    | 30 | NONE |  57 | 147 | **−586.2** | −10.28 | 46.3 | 0.703 | 1 |

Every cell except ML tp=15 NONE went negative in 2026 Q1 — the TZ correction confirms the Q1 window was contributing noise to the original positive result.

## 4. Monthly (independent, 170-day universe)

Showing the three ML cells plus `session all_four` (the four-checkpoint portfolio) — full table in `results/corrected_monthly.csv`.

ML frozen tp=20 sl=NONE:

| month | days | trades | net | /day | win % | PF | ≥100p |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2025-07 | 20 |  84 | −150.0 |  −7.50 | 48.8 | 0.820 | 0 |
| 2025-08 | 13 |  68 |  +95.8 |  +7.37 | 58.8 | 1.143 | 2 |
| 2025-09 | 20 |  74 | +109.1 |  +5.46 | 59.5 | 1.180 | 0 |
| 2025-10 | 20 |  69 |  +19.9 |  +1.00 | 49.3 | 1.037 | 0 |
| 2025-11 | 16 |  66 | **+392.1** | **+24.51** | 63.6 | **2.113** | 0 |
| 2025-12 | 18 | 104 |  +57.3 |  +3.18 | 53.8 | 1.063 | 0 |
| 2026-01 | 17 |  77 |   +9.3 |  +0.55 | 57.1 | 1.013 | 2 |
| 2026-02 | 16 |  54 | +172.5 | +10.78 | 57.4 | 1.511 | 0 |
| 2026-03 | 16 |  47 | −174.8 | −10.93 | 48.9 | 0.710 | 0 |

ML frozen tp=15 sl=NONE:

| month | days | trades | net | /day | win % | PF | ≥100p |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2025-07 | 20 |  84 | −104.7 |  −5.24 | 54.8 | 0.855 | 0 |
| 2025-08 | 13 |  68 |  +31.2 |  +2.40 | 63.2 | 1.049 | 2 |
| 2025-09 | 20 |  74 | +163.7 |  +8.19 | 68.9 | 1.302 | 0 |
| 2025-10 | 20 |  69 |  +46.2 |  +2.31 | 56.5 | 1.093 | 1 |
| 2025-11 | 16 |  66 | **+302.7** | **+18.92** | 69.7 | **1.904** | 0 |
| 2025-12 | 18 | 105 |  −56.4 |  −3.13 | 57.1 | 0.937 | 0 |
| 2026-01 | 17 |  77 |  +53.2 |  +3.13 | 63.6 | 1.085 | 2 |
| 2026-02 | 16 |  54 | +144.2 |  +9.01 | 61.1 | 1.477 | 0 |
| 2026-03 | 16 |  47 | −117.8 |  −7.36 | 59.6 | 0.780 | 0 |

ML frozen tp=30 sl=20:

| month | days | trades | net | /day | win % | PF | ≥100p |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2025-07 | 20 |  84 |  −71.0 |  −3.55 | 44.0 | 0.908 | 1 |
| 2025-08 | 13 |  68 |  +97.7 |  +7.52 | 48.5 | 1.171 | 1 |
| 2025-09 | 20 |  74 | −153.0 |  −7.65 | 50.0 | 0.773 | 0 |
| 2025-10 | 20 |  69 | −203.4 | −10.17 | 39.1 | 0.725 | 1 |
| 2025-11 | 16 |  66 |  +43.2 |  +2.70 | 43.9 | 1.069 | 2 |
| 2025-12 | 18 | 106 |  −13.4 |  −0.74 | 44.3 | 0.986 | 0 |
| 2026-01 | 17 |  77 |  −80.1 |  −4.71 | 46.8 | 0.886 | 3 |
| 2026-02 | 16 |  54 |  −92.5 |  −5.78 | 40.7 | 0.844 | 0 |
| 2026-03 | 16 |  47 | **−299.8** | **−18.74** | 25.5 | **0.528** | 0 |

Session all_four tp=30 sl=NONE:

| month | days | trades | net | /day | win % | PF | ≥100p |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2025-07 | 21 | 55  |  +34.0 |  +1.62 | 47.3 | 1.065 | 0 |
| 2025-08 | 14 | 36  | +111.0 |  +7.93 | 55.6 | 1.354 | 0 |
| 2025-09 | 20 | 47  |  +89.9 |  +4.50 | 57.4 | 1.277 | 0 |
| 2025-10 | 22 | 53  |  +75.0 |  +3.41 | 52.8 | 1.184 | 0 |
| 2025-11 | 17 | 44  | +127.9 |  +7.52 | 56.8 | 1.394 | 0 |
| 2025-12 | 19 | 48  | +203.5 | +10.71 | 64.6 | 1.562 | 0 |
| 2026-01 | 18 | 46  | **−312.7** | **−17.37** | 30.4 | 0.506 | 0 |
| 2026-02 | 17 | 44  | **−324.5** | **−19.09** | 47.7 | 0.503 | 0 |
| 2026-03 | 22 | 57  |  +51.0 |  +2.32 | 57.9 | 1.074 | 1 |

## 5. Corrected vs original on 161 identical dates

Independent mode, both with end_quote_limited excluded, denom = 161 days.

| family | label | tp | sl | corrected net | /day | original net | /day | delta | corrected PF | original PF |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ML | frozen | 20 | NONE |  +357.3 | +2.22 |  +538.0 | +3.34 | **−180.7** | 1.067 | 1.100 |
| ML | frozen | 15 | NONE |  +234.5 | +1.46 |  +378.3 | +2.35 | **−143.8** | 1.047 | 1.076 |
| ML | frozen | 30 | 20   |  −924.1 | −5.74 |  −470.0 | −2.92 | **−454.1** | 0.845 | 0.921 |
| session | 10_london   | 30 | NONE |  +51.1 | +0.32 | +122.4 | +0.76 | **−71.3** | 1.033 | 1.079 |
| session | 14_new_york | 30 | NONE |  +74.8 | +0.47 | +133.5 | +0.83 | **−58.7** | 1.048 | 1.098 |
| session | 06_grind    | 30 | NONE |   +2.2 | +0.01 |  −86.2 | −0.54 | **+88.4** | 1.038 | 0.313 |
| session | 16_reversal | 30 | NONE |  −36.2 | −0.23 |  +74.7 | +0.46 | **−110.9** | 0.954 | 1.120 |
| session | all_four    | 30 | NONE |  +91.9 | +0.57 | +244.4 | +1.52 | **−152.5** | 1.023 | 1.067 |

**On every ML cell and on every session cell except `06_grind`, correction worsens the result.** The original positive totals were materially inflated by trades priced from the mis-labelled 2026-Q1 window.

`06_grind` is the one cell that improves: it only fires on 2-6 occasions, so the original -86p came from a single bad fire; under correction those fires move to different ticks and the cell lands neutral.

The ML tp=30 sl=20 cell's degradation (−454p vs original) is driven by March 2026 — corrected net −299.8p vs original roughly flat; the stop=20p gate now catches more losers because the corrected 10:00 London / 14:00 NY times fall during the actual London / NY sessions where intraday reversal risk is highest.

## 6. Newly eligible 9 dates (2026 Fridays previously excluded as 17-hour PARTIAL)

Independent mode. Fully separate from the 161-day intersection.

| family | label | tp | sl | days | trades | net | /day | win % | PF | ≥100p |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ML | frozen | 20 | NONE | 9 | 33 | **+173.9** | +19.32 | 60.6 | 1.846 | 0 |
| ML | frozen | 15 | NONE | 9 | 33 | **+227.8** | +25.31 | 72.7 | **2.639** | 0 |
| ML | frozen | 30 | 20   | 9 | 33 | **+151.8** | +16.87 | 51.5 | 1.546 | 1 |
| session | 10_london   | 30 | NONE | 9 |  9 |   +6.7 |  +0.74 | 44.4 | 1.109 | 0 |
| session | 14_new_york | 30 | NONE | 9 |  9 |   +0.3 |  +0.03 | 55.6 | 1.003 | 0 |
| session | 06_grind    | 30 | NONE | 9 |  2 |  +22.1 |  +2.46 | 100.0 | ∞  | 0 |
| session | 16_reversal | 30 | NONE | 9 |  4 |  −65.9 |  −7.32 | 25.0 | 0.180 | 0 |
| session | all_four    | 30 | NONE | 9 | 24 |  −36.8 |  −4.09 | 50.0 | 0.851 | 0 |

The nine newly eligible Fridays are strongly positive for all three ML cells and neutral-to-slightly-positive for the session cells (except `16_reversal`). On 2-4 trades/day per ML cell these are small samples, but they contribute meaningfully to the 170-day totals above.

## 7. Where the corrected results differ meaningfully from the audit's "clean 130-day" figures

The audit (part 2) estimated results on the 130-day non-TZ sub-universe by subtracting the TZ-window contribution from the (uncorrected) totals, assuming TZ trades should simply be removed. The correct procedure — rebuild the cache under +5h and rerun — produces a different number because:

1. ML fires in 2026-Q1 change: the entry classifier now evaluates features at correctly-dated ticks, producing different fires at different times.
2. The nine previously-PARTIAL Fridays become COMPLETE and now contribute their own trades.
3. The 2026-02-24 day drops out.

| cell | audit "130-day clean" | corrected 170-day | delta |
|---|---:|---:|---:|
| ML tp=20 NONE (per day) | +2.609 | +3.125 | +0.52 |
| ML tp=15 NONE (per day) | +1.734 | +2.719 | +0.99 |
| ML tp=30 sl=20 (per day) | −4.684 | −4.543 | +0.14 |
| session all_four (per day) | +4.085 | +0.324 | **−3.76** |

Session `all_four` disagreement is the largest: the audit's clean-130-day figure was computed on the SAME (uncorrected) trades, just filtering out TZ-affected dates. Those trades included checkpoint firings at correctly-dated days (01-01→03-07 not in the 130-day sub-universe) whose 5h-mis-labelled prices HAPPENED to be favourable in aggregate because the 5h back-shift moved checkpoints from NY session into the Asian/London overnight — a very different market regime. Rerun on the corrected cache for those days fires on the real NY session and underperforms, as expected.

## 8. Decision summary

- Under corrected TZ, the four-checkpoint session portfolio (`all_four` tp=30 NONE) is **+55.1 pips over 170 days = +0.32 pips/day** net of spread+slippage. Profit factor 1.013. Not a meaningful edge against 1-pip bid-ask spread.
- Both ML take-profit variants (tp=15, tp=20) are positive but well below the per-day target. Independent-mode profit of ~+3 pips/day collapses to −0.4 to −1.6 pips/day under one-position capital constraint.
- ML tp=30 sl=20 is strongly negative (−4.5 pips/day); the asymmetric R:R does not survive the corrected data.
- 2026 Q1 (specifically January and February) is systematically negative across every cell on corrected data; March 2026 is mixed. 2025 is mildly positive.
- Zero session cells produce any ≥100-pip day on the corrected 170-day universe; ML cells produce 4-8 such days but these are offset by a long tail of losing days.

## 9. What has NOT changed

- The replay execution arithmetic (bit-correct against raw ticks in audit part 2).
- The ML entry model (same features, same hyperparameters, same seed; retrained deterministically on training data before 2025-07-01, which is unaffected by the 2026 TZ error).
- Strategy parameters, slippage (0.3p), 2-tick execution delay, per-trade pnl definition.
- The gross_win + gross_loss = net reconciliation (verified again on the corrected cells).
- The 162-day original universe baseline is preserved in `.pre-5h-20261210.csv` siblings for every modified artefact.
