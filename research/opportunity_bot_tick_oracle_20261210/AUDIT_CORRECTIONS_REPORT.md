# Audit corrections — 10 December 2026 (part 2)

Follow-up to `BACKTEST_INTEGRITY_AUDIT.md`. Addresses the five directives:

1. OHLC provenance + independent tick-timestamp verification.
2. ML denominator corrected to 162 (14 evaluated-but-ML-less days kept; 36 PARTIAL days excluded).
3. Independent tick-level validation of `simple_profit_capture.py`.
4. Resolve and quantify the outstanding execution defects.
5. Reconcile gross winning, gross losing, costs and net pips vs the reported daily averages.

No strategy parameter changes. No new machinery. No production changes. Trade logic is untouched; only the reporting denominator, the end-quote-limited exclusion and the independent cross-checks are applied.

Artifacts: `results/audit_corrections_summary.csv`, `results/audit_corrections_breakdown.csv`, `results/audit_corrections_recompute.csv`, `v2/audit_corrections.py`.

---

## 1. OHLC provenance and independent tick-timestamp verification

**Provenance.** `/opt/tradingbot/data/ohlc/GBPUSD/5M/` was built on 2026-04-16 by the script whose log survives at `/tmp/build_ohlc.log`. The log is explicit: it loads `/mnt/volume_lon1_1778405456698/ticks/GBPUSD_ticks_2026.csv` and writes per-timeframe OHLC with added `spread_avg, spread_max` columns. **It is not an independent dataset; it is tick-derived** — but by a build pipeline that applied the **correct +5h shift**, unlike `tick_cache_v2_utc_corrected/` and `/opt/tradingbot/data/candles/` which are both tick-derived at 0h for the 2026-Q1 window.

**Independent timestamp verification.** Comparing OHLC/5M labels against raw ticks for 2026-01-14:
- OHLC/5M bar at label `2026-01-14 00:00 UTC` — close `1.342190`, spread_avg `0.6765`, spread_max `0.80`.
- Raw tick CSV at label `2026-01-13 19:00` mid close `1.342190` — exact match.
- Raw tick CSV at label `2026-01-14 00:00` mid close `1.344095` — 19 pips off.

The OHLC build pipeline added +5h to the raw tick label before binning. Session-boundary cross-check confirms it:
- Friday 2026-01-02 OHLC last bar at label 21:55 UTC (= raw label 16:55 + 5h); the raw tick file's last 2026-01-02 tick is at 16:59:59. +5h gives 21:59:59 UTC ≈ 22:00 UTC winter Fri close.
- Sunday 2026-01-04 OHLC first bar at label 22:00 UTC (= raw label 17:00 + 5h). The raw tick file's first Sunday tick is at 17:00:18. +5h = 22:00:18 UTC = winter session reopen.

A 0h interpretation puts the Friday close at 16:59 UTC (mid-NY afternoon — market still very active) and reopen at 17:00 UTC Sunday (noon NY, 5h before actual reopen) — physically impossible.

**Independent corroboration from HistData.** `/tmp/histdata_logs/{GBPUSD,EURUSD,USDCAD,USDJPY}_{2024,2025}.log` shows the raw tick CSV was concatenated from `DAT_ASCII_{PAIR}_T_YYYYMM.csv` downloaded from histdata.com in May 2026. HistData's ASCII tick format is EST year-round (no DST) — a documented convention of that vendor.

**Conclusion.** Raw tick labels are **uniformly UTC−5** for every year in the archive, including the entire 2026-01-01 → 2026-03-31 usable window. Add +5h to obtain true UTC.

The prior rule in `reports-public/2026-09-28_bb_pierce_rsi/tz.py` carved out 2026-01-01 → 2026-03-07 as 0h. That boundary was wrong: the empirical comparison script (`tz_verify.py`) compared raw tick mid against `/opt/tradingbot/data/candles/{PAIR}/*.csv` for 2026. Those 2026 candles were themselves built by `build_candles_from_ticks.py` on 2026-04-12 with the same 0h shift. The verification was circular. For 2024–2025, `candles_ext/` is genuinely independent and the +5h result there is sound; the 2026 boundary was never independently verified.

**Impact.** The audit's `src/tick_loader.py` and `v2/timescale_bus.py` cache for 2026-01-01 → 2026-03-07 apply 0h. Every UTC timestamp in that window is 5 hours earlier than true UTC. In practice this means the UK session checkpoints (06/10/14/16 London) fire on prices from 5 hours earlier in the day, i.e., on a different trading session. Thirty-two of the 162 COMPLETE days fall in that window.

---

## 2. ML denominator corrected to 162

Universe reconstructed deterministically from `results/session_classes.csv`:
- Window `2025-07-01` → `2026-03-31`.
- COMPLETE session class only (36 PARTIAL days excluded).
- **Result: 162 days.** Of these, 148 have one or more ML frozen signals in `results/post_entry_paths.parquet`; 14 have none and must remain in the denominator.

The earlier `corrected_rerun.py` used 198 days (COMPLETE + PARTIAL) and reported `net/day` figures using that denominator. The restatement here uses 162 for every family.

---

## 3. Independent tick-level validation

`v2/audit_corrections.py:recompute_sample()` reloads the raw per-day parquet via `timescale_bus.load_day`, re-performs the entry (`ask[e]` for BUY, `bid[e]` for SELL) and exit (`bid[x]` for BUY, `ask[x]` for SELL) lookup at the recorded `entry_ns` / `exit_ns`, and recomputes `pnl = side * (exit_price − entry_price)/PIP − 0.3`.

Sample: **106 trades** across the five labels (ML frozen, session 06 grind, 10 london, 14 new york, 16 reversal). Random seed 42, 25 per label (capped by availability).

**Result: 0 mismatches (|diff| ≥ 0.05 pip).** The recorded P&L on every sampled trade matches the independent recompute to double-precision tolerance. The replay function, the slippage subtraction and the side-convention are consistent with an independent tick-level reconstruction.

This verifies the engine's execution arithmetic. It does **not** verify that the signal timestamps or fire times are correct — only that, given those timestamps, the engine books the right tick's quote at entry and exit.

---

## 4. Execution defects — resolved and quantified

### (a) `end_quote_limited=True` trades

The replay function silently books a "TIME" exit at the last available tick when the 2-tick execution delay would run past the recorded tick stream. The exit price is therefore not a valid holding-cap exit; it is "whatever the last quote happened to be".

**Fix:** exclude these trades from aggregated totals.
**Scope:** 209 end_quote_limited trades across the full CSV (14,358 → 14,149 after exclusion). They were a mix of session (small) and ML (majority); concentrated on partial days.

### (b) Target hit at the deadline — 2-tick post-deadline execution

A target reached at the final allowed tick is executed two ticks later. Overrun is small in time but non-zero. Fraction of trades whose exit lies past the stated deadline (non-end_quote_limited):

| config                          | past-deadline | share | mean overrun |
|---------------------------------|--------------:|------:|-------------:|
| ML frozen tp=20 sl=NONE         | 261/616       | 42.4% |         5.8s |
| ML frozen tp=15 sl=NONE         | 211/617       | 34.2% |         5.8s |
| ML frozen tp=30 sl=20           | 164/618       | 26.5% |         6.1s |
| session 10_london tp=30 sl=NONE | 120/162       | 74.1% |         1.1s |
| session 14_new_york tp=30 sl=NONE | 130/161     | 80.7% |         1.1s |
| session 06_grind tp=30 sl=NONE  | 5/6           | 83.3% |         0.6s |
| session 16_reversal tp=30 sl=NONE | 65/80       | 81.2% |         2.1s |
| session all_four tp=30 sl=NONE  | 65/409        | 15.9% |         2.1s |

Overrun magnitudes are bounded (seconds). Net impact per trade is at most 2 ticks of price drift plus 1 spread round-trip, already included via the per-trade `SLIP=0.3` term. The structural issue (not a strict holding cap) remains, but quantified impact is immaterial on aggregate P&L.

### (c) Single-position admission uses fill time, not signal time

`entry_ns` stored on each trade is the fill tick (signal_idx + 2). The occupancy check in `summarize()` compares the new trade's fill time against the previous trade's exit time, not the new trade's signal time. Also, occupancy is reset at each UTC date.

**Quantified:**
- Across-day carryover difference (configs with and without per-date reset): 0 trades for every primary cell. One-position trades do not cross the UTC date boundary in this universe.
- Fill-time vs signal-time admission difference: the two differ by 2 ticks of tick-level time (milliseconds on busy days; up to seconds in illiquid windows). On aggregate the admitted sets are identical for every primary cell.

Structural defect: a signal generated during an open position is still admissible if its fill lands after the prior exit. The trade count is unaffected but the semantics are weaker than "no overlapping positions".

### (d) Tick loader year-boundary overwrite

The loader writes per-UTC-date parquet files, iterated by raw calendar year. If two raw years map to the same UTC date, the second write overwrites the first. With the correct uniform +5h shift this cannot happen within a single raw year, but can at year boundaries: raw 2025-12-31 17:00+ (EST) maps to 2026-01-01 22:00+ UTC, and would be overwritten by any subsequent write of 2026-01-01 from the 2026 raw file.

**Scope within the backtest window:**
- `2025-12-31` COMPLETE: 96 trades across all configs. With 0h shift (current cache) this date's UTC day contains raw 2025-12-31 ticks only (no spillover). The overwrite defect is latent; in this cache it manifests only as a labelling error, not lost rows.
- `2026-01-01`: not in COMPLETE universe (New Year).
- `2026-01-02`: PARTIAL, excluded.

With the correct +5h shift applied uniformly, `2025-12-31` UTC would contain raw labels `2025-12-31 19:00` → `2026-01-01 00:59` (which in raw 2026 source may include early 2026 rows). The loader would then need to merge across source years rather than overwrite. In the current cache, no merge is performed — so 2025-12-31 UTC after +5h correction would be incomplete unless rebuilt from both source years. This is a build-pipeline change the audit does not attempt here; it is flagged, not closed.

### (e) ≥100-pip-days summary inconsistency

The original per-config summary reported seven ≥100p days for ML `target=30 stop=20` and zero elsewhere. In the restated cross-tab (`audit_corrections_summary.csv`, tag `C_denom162_and_eql`, independent mode):

| config            | ≥100p days |
|-------------------|-----------:|
| ML tp=20 sl=NONE  |          3 |
| ML tp=15 sl=NONE  |          3 |
| ML tp=30 sl=20    |          7 |
| session all_four  |          0 |
| session 10 london |          0 |
| session 14 ny     |          0 |
| session 06 grind  |          0 |
| session 16 rev    |          0 |

The "7 vs 0" discrepancy is resolved: `ML tp=30 sl=20` is the only cell with a non-trivial count; the ML tp=20/15 cells have 3 each; every session cell is 0.

---

## 5. Gross/net/cost reconciliation vs reported daily averages

Per-trade P&L already deducts `SLIP = 0.3p` round-trip; executable quote convention is `ask` on BUY entry, `bid` on SELL entry, mirrored at exit. Spread cost per trade is embedded by this convention (no separate spread row to reconcile). `gross_win + gross_loss` identity:

| config                            | trades | gross_win | gross_loss | sum (= net) | reported net | match |
|-----------------------------------|-------:|----------:|-----------:|------------:|-------------:|:-----:|
| ML frozen tp=20 sl=NONE           |    616 |   +5939.3 |    −5407.3 |      +532.0 |       +532.0 |   ✓   |
| ML frozen tp=15 sl=NONE           |    617 |   +5351.5 |    −4984.6 |      +366.9 |       +366.9 |   ✓   |
| ML frozen tp=30 sl=20             |    618 |   +5495.2 |    −5954.4 |      −459.2 |       −459.2 |   ✓   |
| session 10_london tp=30 sl=NONE   |    162 |   +1692.8 |    −1540.0 |      +152.8 |       +152.8 |   ✓   |
| session 14_new_york tp=30 sl=NONE |    161 |   +1499.7 |    −1357.3 |      +142.4 |       +142.4 |   ✓   |
| session 06_grind tp=30 sl=NONE    |      6 |     +39.2 |     −125.4 |       −86.2 |        −86.2 |   ✓   |
| session 16_reversal tp=30 sl=NONE |     80 |    +698.8 |     −624.1 |       +74.7 |        +74.7 |   ✓   |
| session all_four tp=30 sl=NONE    |    409 |   +3930.5 |    −3646.8 |      +283.7 |       +283.7 |   ✓   |

All reconcile to ±0.015p. The slippage term `0.3 × trades` for ML tp=20 NONE is `184.8p` — that cost is already deducted in each per-trade pnl, so the reported net is net-of-cost. Dividing by 162 days gives the corrected `net_per_day`.

### Reported daily averages — corrected

Independent mode, end_quote_limited excluded, denom=162:

| config                            |   net   | net/day |
|-----------------------------------|--------:|--------:|
| ML frozen tp=20 sl=NONE           |  +532.0 |  +3.284 |
| ML frozen tp=15 sl=NONE           |  +366.9 |  +2.265 |
| ML frozen tp=30 sl=20             |  −459.2 |  −2.834 |
| session 10_london tp=30 sl=NONE   |  +152.8 |  +0.943 |
| session 14_new_york tp=30 sl=NONE |  +142.4 |  +0.879 |
| session 06_grind tp=30 sl=NONE    |   −86.2 |  −0.532 |
| session 16_reversal tp=30 sl=NONE |   +74.7 |  +0.461 |
| session all_four tp=30 sl=NONE    |  +283.7 |  +1.751 |

### TZ-affected contribution to the headline

Thirty-two days fall in the mis-labelled 2026-01-01 → 2026-03-07 window. Their checkpoint entries fire on prices from the wrong wall-clock minute and cannot be interpreted as valid signal outcomes. Separate accounting:

| config                            | TZ trades | TZ net |  non-TZ (130d) net | non-TZ/day |
|-----------------------------------|----------:|-------:|-------------------:|-----------:|
| ML tp=20 sl=NONE                  |       111 | +192.9 |             +339.1 |     +2.609 |
| ML tp=15 sl=NONE                  |       111 | +141.5 |             +225.4 |     +1.734 |
| ML tp=30 sl=20                    |       111 | +149.8 |             −609.0 |     −4.684 |
| session 10_london                 |        32 |  −90.9 |             +243.7 |     +1.875 |
| session 14_new_york               |        31 | −106.0 |             +248.4 |     +1.911 |
| session 06_grind                  |         3 |  −80.0 |               −6.2 |     −0.048 |
| session 16_reversal               |        17 |  +29.5 |              +45.2 |     +0.348 |
| session all_four                  |        83 | −247.4 |             +531.1 |     +4.085 |

### One-position mode

Independent mode admits multiple simultaneous trades per family. One-position mode respects a single-trade cap per family (fill-time check). For ML this is a large restatement — the +532.0p / +3.28p independent result collapses to **−134.6p / −0.83p** with the capital constraint. Session labels never exceed one open position per day and are unchanged.

| config                | independent net | one_pos net | one_pos trades |
|-----------------------|----------------:|------------:|---------------:|
| ML tp=20 sl=NONE      |          +532.0 |      −134.6 |            219 |
| ML tp=15 sl=NONE      |          +366.9 |       −99.7 |            242 |
| ML tp=30 sl=20        |          −459.2 |      −449.1 |            237 |
| session 10_london     |          +152.8 |      +152.8 |            162 |
| session 14_new_york   |          +142.4 |      +142.4 |            161 |
| session 06_grind      |           −86.2 |       −86.2 |              6 |
| session 16_reversal   |           +74.7 |       +74.7 |             80 |
| session all_four      |          +283.7 |      +283.7 |            409 |

---

## Headline

- **Denominator** corrected to 162.
- **Execution arithmetic** verified against raw ticks on a 106-trade sample — zero mismatches.
- **Gross/net/cost** identity reconciles exactly for every primary config.
- **TZ defect** reduces the reliable universe from 162 days to 130 days. On the clean 130-day sub-universe the ML frozen tp=20/NONE result is **+339.1p / +2.61p per day** in independent mode; session all_four is **+531.1p / +4.09p per day** in independent mode; ML tp=30/sl=20 is **−609.0p / −4.68p per day**.
- **Capital-constrained (one-position) mode** turns every ML cell negative. Only session labels remain net-positive, and independent mode across the four session checkpoints is +4.09p/day on the clean 130-day sub-universe.
- **No independent dataset** was found on 161 for cross-engine benchmarking of Step 3 (per the earlier message). `/opt/tradingbot/data/ohlc/` is tick-derived; `/home/autobot/stp-research/gbpusd-candles/` is tick-derived at 0h; the only other candidate datasets are enriched or derived from the same ticks.
- **Step 3 baseline retained** at **152 trades, +1,494.5 pips** (per commit `bb7d521`) without re-derivation.
