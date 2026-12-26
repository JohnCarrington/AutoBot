# GBPUSD 1–5 December 2025: corrected full tick replay

**Complete: +66.39 net pips** (unrounded `66.39315384615384615384615385`). This supersedes the incomplete/incorrectly warmed early-week attempts. No production deployment or entry/management/configuration changes were made. The frozen 12-slot revision is `0676b4c07a4ad608d6dd9f32ab629b7da84435ab` and the unchanged recovery launcher is at `460eb261b262f033881b46dd4d7b5f77a7efb22e`.

| Date (UTC) | Recorded ticks (all processed) | Trades | W/L/flat | Peak simultaneous | Net pips |
|---|---:|---:|---:|---:|---:|
| 1 Dec | 92,322 | 9 | 2/7/0 | 3 | +14.55 |
| 2 Dec | 62,907 | 12 | 3/9/0 | 4 | -108.85 |
| 3 Dec | 68,937 | 20 | 12/7/1 | 12 | +308.50 |
| 4 Dec | 64,063 | 11 | 3/8/0 | 4 | -64.20 |
| 5 Dec | 53,351 | 18 | 1/17/0 | 12 | -83.60 |
| **Total** | **341,580** | **70** | **21/48/1** | **12** | **+66.39** |

Native strategy labels (net pips, trades): direct price movement +213.40 (27), EMA pullback +17.30 (6), slow grind +10.50 (10), STP structural -20.61 (11), range trade -40.00 (2), level reversal -114.20 (14). Totals are calculated from full precision, not displayed rounded values.

## Verification and reproduction

- All 298 runtime source blob hashes checked before and after the week. All 230 corrected week inputs, 209 control inputs, and 211 frozen union files checked before and after. Corrected production H4 warm-up and the first M5 full-engine readiness passed on each of the five separately cold-started days.
- Original 17 Dec control independently reproduced all 16 ledger rows and +699.25 pips before the weekly test; the unchanged launcher reverified that result and the earlier 1 Dec startup check. All five weekly days were freshly replayed, 00:00–21:00 UTC, 252 five-minute candles each, 70/70 paper entries and closes reconciled independently using actual paper fills and partial exits. No open positions remained. The 12-position cap was respected.
- Exact reproduction instructions: see the parent recovery README and use the archived private input commit `e25f3ec47861a2f3e2182f214e0feccb11d97203`. Use a fresh work directory and the same launcher; the tested Python 3.12.16 and actual replay dependency versions are recorded in `corrected_week_summary_20261226.json` (these installed versions are not all identical to the frozen repository requirements). The same recovered environment was used for the control and all five days. The launcher was not altered. Compare each full native trade row, summary and readiness record; timing measurements are not expected to be identical. Journal hashes document this execution, not a guarantee that all incidental output bytes are identical on a different host.
- Calendar limitation: the missing original Finnhub calendar JSON was reconstructed from historical release sources and is checksum-pinned; unchanged production calendar rules and historical receipt masking were used. Thus the result is reproducible against the archived reconstructed calendar, not claimed to be a byte-for-byte replication of unavailable calendar data. `week_calendar_recovery_notes.md` records the sources and assumptions.
- One fresh five-day run was completed, with its trades independently reconciled; a second independent end-to-end five-day rerun was not performed. This is a historical paper test, not evidence of live profitability.

Artifacts: full native matched trade ledgers, native output, readiness, summary, and SHA-256 hashes of individual native run artifacts. No raw market feed, credentials, production journals or orders have been published in this branch.
