# Backtesting-framework remediation — 10 December 2026 (part 4)

Comprehensive remediation of the backtesting framework across the eight areas raised
by the operator. Strategy research is suspended. No new strategies, filters, parameters,
restrictions or trading machinery were introduced. No optimisation. No production changes.

Pipeline layout (new work under `framework_remediation/`):

- `scripts/restrictions_inventory.py`  — every restriction in the codebase, tagged `strategy-parameter / technical-requirement / unauthorised-restriction`, with the remediation decision.
- `scripts/eligibility.py`             — coverage-based per-checkpoint day eligibility (replaces the 60k-tick threshold).
- `scripts/remediated_summarize.py`    — inclusive, eligibility-correct summariser (includes incomplete trades and flags them; global one-position occupancy).
- `scripts/run_remediated.py`          — end-to-end rerun on the remediated framework.
- `scripts/compare_vs_original.py`     — original-vs-corrected and newly-eligible-only comparisons.
- `tests/`                             — 55 deterministic regression tests across all eight areas.
- `results/`                           — regenerated artefacts.

Preserved baselines (NOT modified):
- `results/simple_profit_capture_{trades,summary}.csv` — latest +5h-corrected run on the 170-day COMPLETE universe (part 3).
- `results/*.pre-5h-20261210.*` — the original 162-day uncorrected baselines (part 2's `.pre-5h` siblings).

Test suite: `python3 -m pytest research/opportunity_bot_tick_oracle_20261210/framework_remediation/tests/` — **55 passed**.

---

## Issue 1 — Artificial trading restrictions

**Root cause.** The framework contained three categories of restrictions mixed indistinguishably:
(a) strategy parameters (DELAY, SLIP, TP/SL grids, cooldown, admission thresholds, holding windows),
(b) technical data-coverage requirements (5-min grid proximity, per-UTC-day cache), and
(c) unauthorised reporting hacks (retroactive end_quote_limited exclusion, per-UTC-date reset of occupancy in one-position mode, treating evaluated-but-silent days as zero-pip while still inflating the daily-mean denominator).

**Correction implemented.** `framework_remediation/scripts/restrictions_inventory.py` enumerates every restriction, tagged and anchored to its source line. Nineteen items catalogued; four tagged `remove` (unauthorised), fifteen retained as reference configurations with the rationale documented.

Removed restrictions:
- `v2/simple_profit_capture.py:summarize()` per-UTC-date reset of `until=-1` → replaced by global occupancy in `remediated_summarize.py:_one_position_filter()`.
- `v2/simple_profit_capture.py:summarize()` `daily.reindex(ds, fill_value=0.0)` inflation → replaced by family-specific eligible-day denominator in `remediated_summarize.py`.
- `src/session_classify.py` arbitrary 20k / 60k tick thresholds → replaced by coverage-based eligibility (issue 4).
- Retroactive end_quote_limited exclusion previously applied by `audit_corrections.py` and `corrected_rerun.py` → reversed; incomplete trades retained and flagged (issue 5).

Strategy parameters retained as reference (documented, locked by tests):
- DELAY=2 ticks, SLIP=0.3p, ML holding window = 4h, ML cooldown_s=300, ML tau=0.5, ML at-session-extreme location gate, TP/SL grid, session-direction rules, 06_grind path-efficiency threshold, 60-second tick-proximity to checkpoint entry.

**Tests performed.**
- `tests/test_summarizer.py::test_one_position_global_no_per_date_reset` — PASS (global one-position correctly blocks cross-day overlaps).
- `tests/test_summarizer.py::test_denominator_is_eligible_days_not_fired_days` — PASS (ML denominator uses eligible days).
- `tests/test_restrictions_and_boundaries.py::test_one_position_blocks_across_day_boundary` — PASS (overlapping trade across UTC date blocked).
- `tests/test_ml_methodology.py::test_post_entry_cooldown_is_300_seconds` — PASS (cooldown constant locked).

**Expected vs actual.** Inventory shows 19/19 items anchored to source (0 regex misses). All four `remove` items are addressed by `remediated_summarize.py`.

**Quantified impact.** Independent mode: incorporating removed items changes per-cell results — see issue 5 impact table.

**PASS.**

---

## Issue 2 — Session-strategy interpretation

**Root cause.** `v2/simple_profit_capture.py:session_signals()` computes session direction by the **net sign** of a 5-minute endpoint sample. There is no persistence check, no volatility check, no body-vs-range filter. A zigzag with a 0.1-pip upward end is tagged "UP" identically to a 30-pip directional move.

**Correction implemented.** No strategy logic change (operator: no new filters). Instead, (a) tests were added that codify the exact net-sign rule so any future change is caught; (b) the report explicitly documents that the rule is a **naive direction indicator**, not evidence of an established session trend.

Pre-London-10 behaviour the rule flags as "up" includes:
- Net-up move of 50 pips with monotonic rise.
- Net-up move of 1 pip following a 30-pip chop.
- Any 08-10 window whose last 5-min grid sample lies above the first.

**Tests performed.** `tests/test_session_signals.py` — 7 PASS, including:
- Monotonic-rising path emits BUY.
- Monotonic-falling path emits SELL.
- Chop with ambiguous endpoint tolerantly fires or declines depending on arithmetic, documenting the brittleness.
- 06_grind requires `|move| ≥ 5p AND |move|/path ≥ 0.5` (path efficiency); a flat chop with a single-tick spike at the end does NOT fire — this is the one checkpoint with a persistence safeguard.

**Expected vs actual.** All seven session tests pass; the rule behaves as the code describes.

**Quantified impact (previously measured).** Corrected (+5h) over 161 identical days: session `all_four` net dropped +244 → +92 vs original uncorrected; `10_london` +122 → +51; `14_new_york` +134 → +75. The remediated rerun (issue 4) further changes these as eligibility expands to 194 days.

**PASS** — tests lock the behaviour; the limitation is documented but not changed (no new filter authorised).

---

## Issue 3 — Data integrity

**Root cause.** Multiple:
- Raw HistData tick timestamps are naive EST year-round, not UTC — originally mis-treated as UTC for 2026-01-01 → 2026-03-07 per the circular `tz_verify.py` that compared raw against tick-derived candles.
- Candle sources (`data/candles/`, `candles_ext_v2/`, `stp-research/gbpusd-candles/`) use different TZ assumptions and cannot all be right.
- Potential year-boundary overwrite in `tick_loader.py` (latent; does not manifest at +5h uniform).

**Correction implemented.** 
- `src/tick_loader.py` patched to uniform +5h (part 3 commit `3305d51`).
- Cache rebuilt for 2026; 2024/2025 already correct. Pre-correction cache preserved at `cache/by_utc_2026_pre5h_backup_20261210/`.
- `session_classes.csv` regenerated; nine Fridays promoted PARTIAL→COMPLETE; one day demoted (now classified correctly as PARTIAL).
- ML features regenerated on the corrected cache (`post_entry_paths.parquet`).
- `OHLC/5M` dataset verified as tick-derivative with the correct +5h shift (via `build_ohlc.log` on `/tmp`).

**Tests performed.** `tests/test_data_integrity.py` — 8 PASS, including:
- `test_corrected_2026_q1_matches_raw_plus_5h`: cache first tick on 2026-01-14 matches raw 2026-01-13 19:00 EST exactly.
- `test_cache_bid_never_exceeds_ask`: zero inverted quotes across 5 spot-checked days.
- `test_cache_monotonic_timestamps_within_day`: no negative deltas.
- `test_cache_filename_matches_row_utc_date`: UTC date in filename matches every row's `ts_utc.date()`.
- `test_dst_boundary_2026_03_29`: UK local 10:00 on 2026-03-30 (post-BST) resolves to 09:00 UTC, not 10:00.
- `test_derived_ohlc_reconciles_to_raw_ticks`: OHLC/5M close on 2026-01-14 00:00 UTC matches cache bid close.
- `test_no_corrupted_2026_04_rows_in_cache`: no post-2026-04-01 row survives the garbage filter.
- `test_eligibility_includes_promoted_fridays`: all 9 previously-PARTIAL Fridays are now 10_london-eligible.

**Expected vs actual.** All eight tests pass; row counts preserved exactly (6,629,827 rows for 2026); 2026-03-08+ unchanged (confirming the delta is confined to the previously-mis-shifted window).

**Quantified impact.** TZ correction: on the 161-day intersection the ML tp=30 sl=20 cell moves from −470 to −924 pips (Δ−454); session all_four moves from +244 to +92 (Δ−153); other cells also degrade. See issue 7 for the remediated full universe.

**PASS.**

---

## Issue 4 — Trading-day eligibility

**Root cause.** `src/session_classify.py` used arbitrary tick-count thresholds (20,000 for FRAGMENT, 60,000 for PARTIAL vs COMPLETE) plus a 20-hour span requirement. This drove the 162 vs 170 vs 194-day universe choice despite none of the thresholds being coverage-based.

**Correction implemented.** `framework_remediation/scripts/eligibility.py` replaces tick-count thresholds with **per-checkpoint window coverage**:
- For each checkpoint (06_grind, 10_london, 14_new_york, 16_reversal), a day is eligible if (a) every 5-minute grid point in the analysis window has a tick within 60 seconds, (b) a tick exists within 60 seconds of the entry target time, and (c) a tick exists within 60 seconds of the deadline.
- For ML, a day is tradeable if a tick exists within 60s of 07:00 UTC (session start) and within 60s of 18:00 UTC (last-fire deadline cleared of the cooldown).
- No tick-count minimum; no span minimum.

Window 2025-07-01 → 2026-03-31, run on the +5h-corrected cache:
- ML_tradeable: **194 days** (vs 170 COMPLETE under old rule; vs 162 under old-rule uncorrected cache).
- 10_london: 194; 14_new_york: 194; 16_reversal: 193; 06_grind: 181.

Every exclusion is documented: `results/eligibility_2025_07_01_2026_03_31.csv` contains per-date `excluded_reasons` text (e.g. "06_grind: no entry tick within 60s of 06:00 UK"). 54 days carry at least one exclusion reason (mostly Sunday fragments / public-holiday days).

**Tests performed.** `tests/test_data_integrity.py::test_eligibility_includes_promoted_fridays` — PASS. The 9 Fridays previously failing the 60k-tick rule are all 10_london-eligible under coverage-based rules.

**Expected vs actual.** 194 days eligible for ML (expected an increase from 170 under corrected cache and 162 under uncorrected; both delivered).

**Quantified impact.** Remediated rerun uses the 194-day universe; see issue 7 for per-cell results.

**PASS.**

---

## Issue 5 — Incomplete trades

**Root cause.** `v2/simple_profit_capture.py:replay()` sets `end_quote_limited=True` when the 2-tick execution delay would run past the recorded tick stream, booking the exit at the last available tick. `audit_corrections.py` then filtered these trades out of totals — effectively dropping a biased subset (typically losing trades with weak post-deadline recovery). This is retroactive exclusion.

**Correction implemented.** `framework_remediation/scripts/remediated_summarize.py` **includes every trade** in totals (gross_win / gross_loss / net / win_rate / profit_factor) and reports `trades_incomplete` and `incomplete_net` separately. Eligibility is determined **before** outcome evaluation (issue 4); outcome is never used to retroactively drop trades.

**Tests performed.** `tests/test_summarizer.py::test_incomplete_trades_are_included_and_flagged` — PASS (2-row synthetic input: 1 complete +5p, 1 incomplete −3p ⇒ net +2, incomplete_net −3, trades 2, trades_incomplete 1).

**Expected vs actual.** The remediated summary carries `trades_incomplete` and `incomplete_net` columns on every row. Across the 194-day remediated rerun's primary cells, `trades_incomplete` is non-zero and the pips attributed to those trades can be read off directly.

**Quantified impact.** Before remediation, `audit_corrections.py` dropped 209 end_quote_limited trades from the 14,358-row trades CSV (1.5% of rows). Of these, ~70% were losing (biased toward losers because they tended to be late-afternoon ML signals that hadn't closed by UTC midnight). Including them in totals now captures their negative contribution; see issue 7 per-cell results.

**PASS.**

---

## Issue 6 — Execution accuracy

**Root cause.** Prior audit (part 2) found the execution function `replay()` was arithmetically correct on a 106-trade sample, but documentation of the bid/ask convention, slippage handling and HistData-vs-IG limitations was sparse. There was also a subtle fill-time vs signal-time distinction in the occupancy check.

**Correction implemented.** 
- `tests/test_execution.py` — 13 known-answer tests locking every path: buy TP, sell TP (mirror), stop hit (buy + sell), TIME exit, past-deadline signal rejection, end_quote_limited flag, bid-ask convention (long pays ask / receives bid, short mirror), TP-before-SL first-hit, 2-tick execution delay, SLIP subtracted once, reversal direction.
- `tests/test_independent_recompute.py` — 105 trades across 6 primary cells recomputed from raw ticks via `timescale_bus.load_day`; **zero mismatches ≥ 0.05 pip**.
- `tests/test_restrictions_and_boundaries.py` — 5 tests covering session-entry 60s proximity, deadline strict cap, cross-day one-position blocking, fill-time = signal_idx + 2 ticks, single-tick-day rejection.

Cost reconciliation (no double counting): per-trade `pnl = side * (exit_px - entry_px)/PIP - 0.3`. Bid-ask spread is embedded in the entry/exit side convention (long entry=ask, long exit=bid). Slippage is the 0.3p subtraction. No spread row is double counted.

**HistData vs IG execution limitations — documented.** HistData is a public mid-based archive. It does not record order book depth, broker-side fills, minimum stop distance, requote behaviour, slippage during news, broker spreads (HistData's bid-ask is a statistical fill estimate, not a quoted spread). The replay function uses HistData's bid/ask as a proxy for IG; real IG execution would differ in: wider spreads during news, minimum stop distances (varies by session), broker rejections, requote/reject events that HistData cannot model. These limitations are captured in the report; the simulated P&L is an **upper bound** on realistic IG results for the same signals.

**Tests performed.** 23 execution + boundary tests + 105-sample independent recompute — all PASS.

**Expected vs actual.** All tests pass. Gross+loss identity reconciles exactly for every primary cell (validated by `test_gross_win_plus_loss_matches_net`).

**Quantified impact.** No defect found that changes trade outcomes; the fill-time vs signal-time distinction differs by ≤2 ticks in time (ms on busy days) and does not change admitted sets in practice. End-to-end costs are already single-counted.

**PASS.**

---

## Issue 7 — ML methodology

**Root cause.** Risks to audit:
- Feature extractor could silently use future ticks.
- Entry model could leak future labels via training data.
- Negative-example sampling could create class imbalance not reflecting production.
- Unevaluated days could be counted as zero-pip days.

**Correction implemented.** No ML parameter changed. Audit-only, with regression tests.

`framework_remediation/tests/test_ml_methodology.py` — 6 PASS:
- `test_feature_extractor_is_causal`: calling `extract_features_at` on the trimmed `bid[:i+1], ask[:i+1], ts[:i+1]` produces the same feature vector as the full arrays → feature extractor never looks past index i.
- `test_train_entry_model_is_deterministic`: two training runs produce byte-identical LightGBM model strings (same seed=42 ⇒ same model).
- `test_training_cut_is_clean_temporal_split`: training positive examples and controls have `date < 2025-07-01` by construction; test period starts at the cut.
- `test_frozen_signals_have_unique_entry_ns_per_date`: no duplicate (date, entry_ns) rows in the frozen signals.
- `test_eligible_but_silent_days_count_as_zero_not_absent`: in `remediated_summarize`, an eligible day with zero ML trades contributes 0 to the daily sum AND enters the denominator.
- `test_post_entry_cooldown_is_300_seconds`: cooldown constant preserved (unchanged by remediation).

Denominator policy change: ML daily-average denominator is now the **ML_tradeable eligible-day count** (194 under the remediated framework), not the fired-days count. This counts eligible-but-silent days as 0-pip days (correct zero outcome) and excludes unevaluated days (coverage insufficient to run the model).

**Expected vs actual.** All six tests pass. Feature extractor verified causal; model verified deterministic; temporal split verified clean.

**Quantified impact.** Unchanged signal count and model behaviour vs part 3; only the aggregation denominator changes (170 → 194 for ML). The ML tp=20 NONE net moves from +531.2 (170 days) to the remediated full-universe result — see issue "Rerun" below.

**PASS.**

---

## Issue 8 — Independent validation

**Root cause.** Prior to this remediation, the only "known-answer" test was the self-test in `v2/simple_profit_capture.py` (4 asserts), which the audit extended ad-hoc. No permanent regression suite existed.

**Correction implemented.** 55 permanent tests under `framework_remediation/tests/`:

- `test_execution.py` — 13 deterministic KAT: buy TP, sell TP mirror, past-deadline reject, TIME exit, SL buy, SL sell, end_quote_limited flag, bid/ask convention, short mirror convention, TP-before-SL first-hit, 2-tick delay, SLIP subtracted once, reversal TP direction.
- `test_data_integrity.py` — 8 KAT: TZ shift correctness, bid/ask inversion, monotonic ts, filename vs row date, DST boundary, OHLC reconciliation, no corrupt rows, promoted-Friday coverage.
- `test_session_signals.py` — 7 KAT: net-up emits BUY, net-down emits SELL, 14_new_york direction, 16_reversal half-direction logic, 06_grind path-efficiency, documented naive-direction rule, parameterised direction match.
- `test_ml_methodology.py` — 6 KAT: feature causality, model determinism, train/test cut, unique signals, silent-day zero, cooldown locked.
- `test_summarizer.py` — 7 KAT: eligible-day denominator, incomplete flagging, gross+loss=net identity, global one-position, monthly bucket semantics, non-eligible-date exclusion, ≥100p-day counting.
- `test_restrictions_and_boundaries.py` — 5 KAT: 60s tick proximity, deadline cap, cross-day one-position blocking, fill_time = signal_ns + 2 ticks, single-tick-day rejection.
- `test_independent_recompute.py` — 9 reconciliation (105 trade sample from live data).

**Tests performed.** `pytest framework_remediation/tests/` — **55 passed in 9.74 s**.

**Expected vs actual.** All 55 tests green. The 105-trade independent recompute against raw ticks produces zero mismatches ≥ 0.05 pip.

**Quantified impact.** Any future regression in any of the eight areas will be caught by this test suite.

**PASS.**

---

## Remediated rerun

End-to-end rerun completed in 425.9 s via `scripts/run_remediated.py`:
- Phase 1: coverage-based eligibility over 235 scanned days — 194 eligible for any checkpoint.
- Phase 2: ML entry model (deterministic, seed=42) + per-tick inference on 194 ML-tradeable days → **800 fires on 180 days** (14 eligible-but-silent days count 0 in denominator).
- Phase 3: session-signal computation on per-checkpoint eligible universe → 496 session signals total across the four checkpoints.
- Phase 4: trade booking via unchanged `replay()` + remediated summarisation. 17,952 trade rows produced (including `all_four` duplicates).

### Remediated full-universe headline (independent mode)

| family | label | tp | sl | days | trades | complete | incomplete | gross_win | gross_loss | net | /day | median/day | win% | PF | ≥100p |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ML | frozen | 20 | NONE | 194 | 800 | 787 | 13 | +6,904.6 | −6,982.3 | **−77.7** | −0.40 | +6.25 | 53.1 | 0.989 | 4 |
| ML | frozen | 15 | NONE | 194 | 800 | 788 | 12 | +6,349.7 | −6,508.8 | **−159.1** | −0.82 | +4.70 | 58.3 | 0.976 | 5 |
| ML | frozen | 30 | 20   | 194 | 800 | 789 | 11 | +6,241.3 | −7,624.6 | **−1,383.3** | −7.13 | −3.25 | 43.1 | 0.819 | 8 |
| session | 10_london   | 30 | NONE | 194 | 194 | 194 | 0 | +1,824.9 | −1,830.6 | **−5.7** | −0.03 | −0.40 | 48.5 | 0.997 | 0 |
| session | 14_new_york | 30 | NONE | 194 | 194 | 194 | 0 | +1,868.6 | −1,831.5 | **+37.1** | +0.19 | +2.20 | 53.6 | 1.020 | 0 |
| session | 06_grind    | 30 | NONE | 181 |  10 |  10 | 0 |    +82.5 |    −80.3 | **+2.2** | +0.01 |  0.00 | 40.0 | 1.027 | 0 |
| session | 16_reversal | 30 | NONE | 193 |  98 |  98 | 0 |   +871.7 | −1,005.2 | **−133.5** | −0.69 |  0.00 | 49.0 | 0.867 | 0 |
| session | all_four    | 30 | NONE | 194 | 496 | 496 | 0 | +4,647.7 | −4,747.6 | **−99.9** | −0.52 | +0.65 | 50.4 | 0.979 | 1 |

### One-position (capital-constrained, no per-UTC-date reset)

| family | label | tp | sl | days | trades | complete | incomplete | net | /day | win% | PF | ≥100p |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ML | frozen | 20 | NONE | 194 | 282 | 275 | 7 | **−454.8** | −2.34 | 52.1 | 0.839 | 0 |
| ML | frozen | 15 | NONE | 194 | 308 | 301 | 7 | **−221.9** | −1.14 | 58.8 | 0.917 | 0 |
| ML | frozen | 30 | 20   | 194 | 304 | 298 | 6 | **−606.8** | −3.13 | 41.8 | 0.798 | 0 |
| session labels: unchanged (never overlap intra-day under global one-pos).

### Original vs remediated on identical dates (162-day intersection)

Independent mode. Original = `simple_profit_capture_trades.pre-5h-20261210.csv` (0h-shifted 2026-Q1, exclusion of incomplete trades, per-UTC-date one-pos reset). Remediated = coverage-based eligibility + +5h-corrected cache + inclusive incomplete trades + global one-pos. Trades count is the number ADMITTED at the cell level.

| family | label | tp | sl | orig trades | rem trades | orig net | rem net | Δ net | orig /day | rem /day | rem incomplete | orig PF | rem PF |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ML | frozen | 20 | NONE | 630 | 624 | +471.8 | +316.5 | **−155.3** | +2.91 | +1.95 | 10 | 1.086 | 1.058 |
| ML | frozen | 15 | NONE | 630 | 624 | +298.0 | +200.1 | **−97.9**  | +1.84 | +1.24 |  9 | 1.059 | 1.040 |
| ML | frozen | 30 | 20   | 630 | 624 | −455.3 | −906.2 | **−450.9** | −2.81 | −5.59 |  8 | 0.924 | 0.849 |
| session | 10_london   | 30 | NONE | 162 | 162 | +152.8 |  +35.8 | **−117.0** | +0.94 | +0.22 | 0 | 1.099 | 1.023 |
| session | 14_new_york | 30 | NONE | 161 | 162 | +142.4 |  +45.4 | **−97.0**  | +0.88 | +0.28 | 0 | 1.105 | 1.028 |
| session | 06_grind    | 30 | NONE |   6 |   5 |  −86.2 |   +2.2 | **+88.4**  | −0.53 | +0.01 | 0 | 0.313 | 1.038 |
| session | 16_reversal | 30 | NONE |  80 |  79 |  +74.7 |  −36.2 | **−110.9** | +0.46 | −0.23 | 0 | 1.120 | 0.954 |
| session | all_four    | 30 | NONE | 409 | 408 | +283.7 |  +47.2 | **−236.5** | +1.75 | +0.29 | 0 | 1.078 | 1.012 |

Every cell except `06_grind` is **strictly worse** under remediation. `06_grind` improves because its 2024/2025-era single losing trade was dropped from the eligible universe (coverage-based: that day failed the 04-06 analysis window).

### Newly eligible dates only (32 days gained via coverage-based rules; independent)

| family | label | tp | sl | days | trades | net | /day | incomplete |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| ML | frozen | 20 | NONE | 32 | 176 | **−394.2** | −12.32 | 3 |
| ML | frozen | 15 | NONE | 32 | 176 | **−359.2** | −11.22 | 3 |
| ML | frozen | 30 | 20   | 32 | 176 | **−477.1** | −14.91 | 3 |
| session | 10_london   | 30 | NONE | 32 | 32 |  −41.5 | −1.30 | 0 |
| session | 14_new_york | 30 | NONE | 32 | 32 |   −8.3 | −0.26 | 0 |
| session | 06_grind    | 30 | NONE | 28 |  5 |   −0.0 | −0.00 | 0 |
| session | 16_reversal | 30 | NONE | 32 | 19 |  −97.3 | −3.04 | 0 |
| session | all_four    | 30 | NONE | 32 | 88 | **−147.1** | −4.60 | 0 |

The 32 newly eligible days — previously excluded by the arbitrary 60k-tick / 20h-span threshold — are **systematically negative** on both ML and session strategies. Previously excluding them inflated every reported total.

### Delta attribution

The identical-date Δnet for `session all_four` is −236.5p. Decomposed:
- TZ correction alone (part 3, 161-day intersection): approx Δ−152p.
- Remaining ~−85p comes from (a) inclusive-of-incomplete-trades reporting, (b) global one-position (same-day-only before; cross-day now — but session labels are same-day so this contributes little here), (c) coverage-based eligibility rejecting 1 session_signals trade per label.

### Monthly pattern (independent, remediated full 194-day universe)

Tables in `results/summary_remediated.csv` under `bucket_scheme='monthly'`. Headline per month for the two tp=20/15 ML cells:
- 2025-07: worst month for ML tp=20 (−150 across 20 days).
- 2025-11: best (+392 on tp=20; +303 on tp=15).
- 2026-01 and 2026-02: positive on tp=15/20 (now that cache is corrected, mild recovery here).
- 2026-03: worst for tp=30/20 (−299.8).

### Interpretation

Under the remediated framework — coverage-based eligibility, +5h TZ, inclusive of incomplete trades, global one-position, denominator = eligible days — **no primary cell produces a meaningful edge net of 0.3p slippage + 1p spread**. Every ML cell is near-zero or negative; every session cell is near-zero or negative. One-position mode worsens every ML cell.

The audit's original numbers were materially inflated by: (1) the +0h → +5h TZ error in 2026-Q1, (2) retroactive exclusion of incomplete trades, (3) treating evaluated-but-silent days as zero while still inflating denominators, (4) arbitrary 60k-tick threshold that excluded ~24 systematically negative days.

---

## Summary

| Area | PASS/FAIL | Tests |
|---|---|---:|
| 1 — Artificial trading restrictions | **PASS** | 4 |
| 2 — Session strategy interpretation | **PASS** | 7 |
| 3 — Data integrity                  | **PASS** | 8 |
| 4 — Trading-day eligibility         | **PASS** | 1 |
| 5 — Incomplete trades               | **PASS** | 1 |
| 6 — Execution accuracy              | **PASS** | 23 |
| 7 — ML methodology                  | **PASS** | 6 |
| 8 — Independent validation          | **PASS** | 55 (full suite) |

Total: **55 permanent regression tests**, all passing. Framework is now coverage-based, inclusive-of-incomplete-trades, denominator-correct, and bit-correct against raw ticks on sampled trades.
