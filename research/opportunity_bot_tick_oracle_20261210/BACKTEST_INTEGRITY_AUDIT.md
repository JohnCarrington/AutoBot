# Backtest integrity audit — 10 December 2026

Status: **FAIL / research conclusions suspended pending independent UTC alignment and replay reconciliation.** No strategy or production changes.

## Independently inspected evidence

- AutoBot commit 354db3d: src/tick_loader.py, src/session_classify.py, results/session_classes.csv, v2/timescale_bus.py.
- AutoBot commit e36643f: v2/simple_profit_capture.py.
- AutoBot_161 permanent raw archive at 5c5e40f, research-data/GBPUSD/ticks/.
- Five original gzip files fetched directly, independently decompressed, with gzip CRC and uncompressed length verified. All 154,102 rows accounted for. The raw labels below are not asserted to be UTC.

| Raw date | Rows | First raw timestamp | Last raw timestamp |
|---|---:|---|---|
| 2025-12-14 | 11566 | 17:04:11.257 | 23:59:56.013 |
| 2026-01-04 | 14869 | 17:00:18.665 | 23:59:59.678 |
| 2026-01-09 | 67070 | 00:00:00.696 | 16:59:59.130 |
| 2026-02-01 | 39625 | 17:04:06.427 | 23:59:59.928 |
| 2026-03-15 | 20972 | 16:04:02.323 | 23:59:56.811 |

The loader adds five hours in 2025, zero hours from 2026-01-01 through 2026-03-07, and five hours thereafter. The raw winter Sunday opening labels do not exhibit a five-hour change at the year boundary. The January Friday closing label is 16:59:59, not the expected winter UTC close near 21:59:59. Adding five hours gives the expected Friday close and the same approximate Sunday opening as December. This is strong evidence of an erroneous zero-offset period. The exact UTC mapping must still be checked against independently timestamped prices, not just market hours. The archive manifest repeats the disputed rule and is not independent corroboration. Its referenced original timezone verification script has not been recovered in this audit.

## Confirmed sample-selection problem

Every Friday from 2026-01-02 through 2026-03-06 (10 Fridays) has a 17-hour cached span and is classified PARTIAL. December Fridays have 22-hour spans; mid-March Fridays have 21-hour spans. January/February Sunday fragments span seven hours rather than about two. The latest simplified replay includes 49 complete 2026 days; all ten affected Fridays are excluded. Other days may be excluded due to the arbitrary 60,000-tick threshold, even with adequate coverage of the requested trading windows. A complete-day label is not proof of gap-free coverage.

## Independent raw-quote arithmetic illustration

2026-01-09 is one of the excluded Fridays. Using the simple London/New York direction rule, raw bid/ask quotes, two-tick delay and 0.3 pip round-trip slippage, an independent calculation of the timed exits gives:

| Assumed raw-to-UTC offset | Checkpoint | Side | Entry | Exit | Net pips |
|---|---|---|---:|---:|---:|
| 0h | 10:00 London | SELL | 1.34110 | 1.34065 | +4.2 |
| +5h | 10:00 London | SELL | 1.34098 | 1.34354 | -25.9 |
| 0h | 14:00 New York | BUY | 1.34065 | 1.34063 | -0.5 |
| +5h | 14:00 New York | BUY | 1.34354 | 1.34175 | -18.2 |

This is a raw-price diagnostic, not a rerun of the full strategy or an independent reference-price alignment. It illustrates how a five-hour error changes the prices and results materially; correction does not necessarily improve profitability. The example was not selected for profit.

## Execution review

Independent synthetic checks of the exact replay function reproduced +10.7 pips for mirrored buy and sell cases (spread and slippage included). Basic sign and pip multiplication passed those checks. They do not prove the aggregate results are correct.

Reproduced issues:
- A four-hour time exit on a stream ending after eleven seconds is silently booked at the last available quote, as TIME with end_quote_limited=True. The flag is not used to exclude or separately reconcile the trade in summary.
- A target reached at the deadline is executed two ticks after it. That may be a valid execution-delay model but it is not a strict holding cap; boundary handling must be explicitly reconciled.
- Single-position mode checks candidate fill time against the prior exit, not candidate signal/admission time. It can admit a signal generated while the prior position is still open. It also resets occupancy at each UTC date.
- Tick loader writes per-day parquet files in separate yearly passes; if two raw years map to the same UTC date, a later write can overwrite an earlier one. Actual lost rows from this mechanism have not been established.
- Summary supplied by the operator is internally inconsistent: it reports seven >=100-pip days for ML target30/stop20, and elsewhere says zero such days under any stop. The per-trade CSV must resolve this discrepancy.

## Required next action on 161 (no downloads or strategy changes)

1. Locate the existing independently UTC-timestamped candles/candles_ext and the original tz.py verification evidence. Record their provenance and actual schema. Do not use bars derived from the disputed tick cache as the reference.
2. Match raw tick-derived five-minute returns and prices to the independent candles over representative dates in every offset period and around DST/year boundaries. Compare offsets 0,+4,+5 and any other supported by source metadata; report match counts, return correlation, price error, and the best-vs-next-best separation. If reference data are absent or ambiguous, report the blocker rather than asserting UTC.
3. Rebuild a separate cache only after the offset is established. Reconcile raw counts and all excluded rows, preserve millisecond timestamps and quotes, detect cross-file overlaps and gaps, and classify coverage by actual requested trading windows. Do not overwrite the existing archive or cache.
4. Independently verify buy/sell, target/stop, timed exit, missing quote, delayed fill, session boundary and single-position admission using known-answer fixtures. Reconcile individual raw tick trades and daily sums; flag unavailable execution instead of silently treating the last quote as an ordinary fill. Compare identical strategy parameters and report before/after results on identical dates, plus newly eligible dates separately.
5. Only after this passes, regenerate time-dependent ML features/labels and rerun the frozen specification with corrected chronology. Preserve the old results for comparison. No strategy optimization.

The audit has established a material timestamp anomaly and specific execution/reporting defects. It has not established the corrected aggregate P&L, a profitable strategy, or the fraction of prior losses attributable to the defects.
