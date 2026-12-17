# STP projection engine: equivalence results (16 December 2026)

> **S1 correction, 16 Dec (owner).** The engine's S1 zigzag now has the swing-flip correction (`S1_CORRECTION.md`).
> The recorder checks below compare the recorder's ORIGINAL rule, which the engine keeps as `s1_original=True` for
> tests and checks only. `equiv_recorder.py` and `history_sensitivity.py` pass that flag. The TD and tree checks do
> not involve swings.

Design: `stp_projection_functional_design_step1_20261216.md` revision 2 (autobot_reports 082760d), F1–F4, and the
step 3 conditions (§3 items 2 and 3). The engine is `planner/projection/` (pure Python; production interpreter
`/opt/autobot/.venv`, no numpy or sklearn). Every run used `nice -n 19`.

| # | Check | Script (output file) | Compared | Mismatches |
|---|---|---|---|---|
| 1 | Ported `td.py` + `bars.py` vs the frozen reference (1dc1fb0) | `equiv_td.py` (`equiv_td_output.txt`) | 30,258 events (21,239 non-Combo = the stage 1 scope), 444,907 bars, the per-bar state of all 20 runs | **0** |
| 2 | S1 move and Fibonacci levels vs the live recorder, 6–16 Dec | `equiv_recorder.py` (`equiv_recorder_output.txt`) | 238 swing records (1h: 78 reversal, 59 state, 54 extension; 4h: 13, 18, 16); 113 Fibonacci level sets; 4,017 fields | **0** |
| 3a | Pure-Python trees vs scikit-learn `predict` | `equiv_trees.py` | every row of `rows_1h_R.csv.gz` (5,835) and `rows_4h_R.csv.gz` (1,381), 5 quantiles each, 63 missing-value cells | **0** (max abs diff 0.0, bit-identical) |
| 3b | End-to-end features and quantiles vs the recorder's reversal records | `equiv_recorder.py` | 78 `reversal_model_1h` + 13 `reversal_model_4h` records: q10–q90, plus 13 recorded features of each row | **0** |
| 4 | Causality and the one-candle look-ahead trap | `tests/technical/test_projection_engine.py` | see the tests | pass |

## 1. DeMark port

- Sample: the stage 1 sample (stage 1 `data.py` loader and its cache): bid 2024, 2025, 2026 and mid 2026; M5, M15,
  M30, H1, H4; each calendar year run separately, as stage 1 `crosscheck.py` did.
- Compared with Python `==` on the whole event dicts (floats included), not rounded:
  - all event kinds, Combo included;
  - the light per-bar state on all 20 runs, and the full state (`light=False`, running risk level) on H1 and H4;
  - `bars.build` output of the reference and the port on every timeframe, plus `1dfx` and `1wfx`.
- Stage 1's count was 21,239 events. It excluded Combo. The port reproduces that number exactly, and 30,258 with
  Combo.
- A1 (deferred perfection of a superseded setup) is not inside `td.py`, as in the reference, which stays frozen. The
  engine applies A1 when it reads events. The engine reports only the latest setup per side, which by construction
  has not been superseded.
- Port addition: the option `last_state_only` (speed only). It keeps only the final bar's state. Events are
  unchanged, and a unit test checks this.

## 2–3b. Recorder records 6–16 December

- The engine was run at the `as_of` of every swing record: 191 distinct times.
- Data:
  - the production candle store;
  - the STP validation store as `history`, for the days the production 5-minute store does not hold (it begins on
    25 Oct 2026).
- Checks on every record:
  - direction, origin price and time, extreme and its time, ATR;
  - Fibonacci F0.618–F2.618 for extension and state records. Where all levels were already passed, the passed list
    is compared, with no level ahead;
  - for reversal records: the terminated extreme, the confirmation time, q10–q90, and the row's recorded features.
    These are td setup, sequential and Combo; htf setup, sequential and Combo; rsi, rei, leg_n, leg_ratio,
    move_size_atr, move_bars and pullback_atr.
- Prices were compared as equality of the 0.1-rounded values.
- Result: **0 mismatching records**.

**Store overlap.** On 23 days (25 Oct to 19 Nov) both stores hold a file. Two of them differ:
- 16 Nov: the production store has 2 more candles, 22:55 and 23:00 UTC.
- 19 Nov: the production store has 1 more candle, 18:35 UTC.

The recorder reads the validation store before 18 Nov, so it lacks the two 16 Nov candles. By default the engine
lets the store win. `history_first_before=date(2026, 11, 18)` reproduces the recorder's file choice exactly. The
6–16 Dec results are identical either way (see the sensitivity section).

## Sensitivity to history (production store only) and timing

This is a functional check: which candle store the engine must read to reproduce the recorder's inputs, plus the
engine's timing. It is not a study of trading results. Script `history_sensitivity.py` (`history_sensitivity_output.txt`,
run with `--no-mid`; an earlier run with mid on gave the timing below).

The engine was run at all 191 `as_of` times in three ways:
- **A:** production store + validation history (the run that matched the recorder exactly above);
- **B:** the production store only. This is the engine's default and the production configuration (roadmap ruling,
  16 Dec);
- **C:** A with `history_first_before = 18 Nov`, the recorder's exact file choice.

| Field | A vs B (production only) | A vs C |
|---|---|---|
| move_1h, fib, move_4h | 0 of 191 differ | 0 |
| extent 1h and 4h: q10–q90, from_utc, terminated extreme | 0 | 0 |
| features the models use, bit for bit | 0 | 104 (1h, ulp level; the 2 extra 16 Nov candles reach the Wilder RSI) |
| features the models do not use | 191 (4h `rsi` only, about 3e-6; MOM is not in the 4h model) | 0 |
| td block 5m, 15m, 30m, 1h | 0 | 0 |

**Result.**
- On 6–16 Dec, **the production store alone gives every output identical to the recorder's.**
- The path-dependent state converged well inside the shorter window: zigzag swings, TD countdowns, and the Wilder RSI
  of the 1h model to the bit.
- This is shown for this period, not guaranteed in general. The windows are fully covered by production 5-minute
  candles (from 25 Oct 2026) only:
  - from **3 Apr 2027** for the 1h window (160 days);
  - from **29 Nov 2027** for the 4h window (400 days).
- Before those dates a shorter start could in principle change:
  - an early swing, and through it `leg_n`;
  - a long-running TD countdown, mainly the daily (`htf`) counts of the 4h model.
- Neither happened here.

**Timing** (production interpreter, 400 days of 5-minute candles = about 82,000 candles, nice 19, host loaded by
other jobs):

| Configuration | Cold first call | Median | Max |
|---|---|---|---|
| mid on | 3.3 s | 1.7 s | 4.1 s |
| mid off | 2.7 s | 1.5 s | 2.8 s |

- "Cold" means the per-day file cache is empty.
- A planner process that runs hourly keeps the cache. Only the files that changed are read again.

## Finding: the S1 zigzag flips on every bar after an outside bar larger than its reversal

This is reported as found. **Nothing was changed.** The engine reproduces the recorder, as it must.

- When one hourly bar's range exceeds 1.5 × ATR14 and the bars after it stay inside it, `dataset.zigzag` reverses on
  **every** following bar:
  - on reversal it re-seeds the new extreme from the bars `iE..i`, which includes the big bar itself;
  - the next bar then crosses the opposite threshold again.
- Origin and extreme are then the two ends of the same bar, and the direction alternates hourly.
- In the recorder's 6–16 Dec records this happened twice:
  - 6 Dec 22:00 to 7 Dec 08:00, on the 4 Dec 13:00 bar;
  - 9 Dec 20:00 to 10 Dec 16:00, on the 9 Dec 19:00 bar (an 86-pip range against a 1.5 × ATR of about 30).
- In each case 10–20 consecutive hourly records alternate up and down. Each is a "reversal" with a fresh R-model
  projection.
- Any STP use of `move_1h`, `fib` or `extent['1h']` sees this alternation. The owner decides whether it needs a
  treatment.
