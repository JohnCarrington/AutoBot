# Research system restrictions audit (part 24)

Follow-up to [CONCURRENT_EXPOSURE_REPORT.md](CONCURRENT_EXPOSURE_REPORT.md).

## Scope

Complete inventory of every restriction, gate, filter, cooldown, time window,
holding period, admission rule, exposure limit and management constraint in
the research execution path. Each item is classified as either:

- **R (recognition)**: parameter that defines WHAT the strategy IS. Removing
  it changes the strategy's nature (e.g., M's "30p in 60min" is M).
- **I (imposed restriction)**: parameter that constrains WHEN or IF trades
  fire/live, chosen during research without explicit operator authorisation
  as a permanent trading rule.
- **A (authorised)**: a constraint the operator explicitly included in brief
  philosophy or confirmed (e.g., "protect +10 net pips when achievable").

All file paths below are relative to
`research/opportunity_bot_tick_oracle_20261210/`.

Signal counts across the 10 research days are from
`scripts/audit_restrictions.py`.

## 1. Entry recognition / entry-level gates

### M — tf_momentum
File: `strategy_research/scripts/entries_and_exits.py:38`

| # | item | class | value | line | authorised? | 10-day impact |
|---|---|---|---|---|---|---|
| M1 | R_pip (trigger magnitude) | **R** | 30p | 51 | implicit (strategy definition) | — |
| M2 | K_min (lookback window) | **R** | 60 min | 43 | implicit | — |
| M3 | lock_min (session-open lockout) | **I** | 30 min | 39 | NO | 0 suppressed (lockout doesn't bite because first qualifying signal falls after 06:30 anyway) |
| M4 | 1-second de-dupe `ts[i] - last_signal < 60 * NS` | **I** | 1s | 46 | NO | not independently measured; functions as tick-level dedup |

### SEF — session_extreme_fakeout
File: `trend_focus/scripts/session_extreme_fakeout.py`

| # | item | class | value | line | authorised? | 10-day impact |
|---|---|---|---|---|---|---|
| S1 | retreat_pip K | **R** | 8p | 63 | implicit (strategy definition) | — |
| S2 | watch_min W | **R** | 10 min | 64 | implicit | — |
| S3 | **warmup_min G** | **I** | 60 min | 65 | NO | 2 signals suppressed |
| S4 | **cooldown_s CD** | **I** | 1800s (30 min) | 66 | NO | **5903 signals suppressed** (5941 raw → 38) |
| S5 | **session_start_h** | **I** | 7 UTC | 67 | NO | contained in S7 |
| S6 | **session_end_h** | **I** | 18 UTC | 68 | NO | contained in S7 |
| S7 | hour-window 7-18 vs 5-20 | **I** | 7-18 | 67-68 | NO | 3 signals suppressed |
| S8 | min_room_pip R | **I** | 15p | 69 | NO | 3 signals suppressed |

### CB_pre — compression_breakout_multi
File: `trend_focus/scripts/compression_breakout.py` + `compression_breakout_multi.py`

| # | item | class | value | line (multi) | authorised? | 10-day impact |
|---|---|---|---|---|---|---|
| C1 | compress_min T | **R** | 10 min | 27 | implicit | — |
| C2 | compress_rng_pip R | **R** | 8p | 28 | implicit | — |
| C3 | break_pip B | **R** | 3p | 29 | implicit | — |
| C4 | break_gap_min G | **R** | 3 min | 30 | implicit (needed for correct logic) | — |
| C5 | **cooldown_s** | **I** | 600s (10 min) | 31 | NO | **511 signals suppressed** (529 → 18) |
| C6 | **hours 05-07 UTC** | **I** | start_a=5, end_a=7 | 32 | NO | 198 signals suppressed (vs 05-20) |
| C7 | window-span filter `ts[jr]-ts[jl] >= 0.8*T_ns` | **I** | 0.8×T | 70 | NO (quality filter; prevents firing on edge-of-data) | — |

### LSR — local_swing_reversal
File: `trend_focus/scripts/local_swing_reversal.py`

| # | item | class | value | line | authorised? | 10-day impact |
|---|---|---|---|---|---|---|
| L1 | compress_min T | **R** | 30 min | 54 | implicit | — |
| L2 | compress_rng_pip R | **R** | 15p | 55 | implicit | — |
| L3 | retreat_pip K | **R** | 4p | 56 | implicit | — |
| L4 | watch_min W | **R** | 15 min | 57 | implicit | — |
| L5 | touch_tol_pip | **R** | 0.5p | 58 | implicit | — |
| L6 | **cooldown_s** | **I** | 1800s | 59 | NO | **30,428 signals suppressed** (30,565 → 137) |
| L7 | **hours_start / hours_end** | **I** | 7-18 | 60-61 | NO | 48 signals suppressed |
| L8 | window-span filter `ts[i-1]-ts[k] >= 0.8*T_ns` | **I** | 0.8×T | 69 | NO (quality) | — |

## 2. Trade management

### F profile (SEF, CB_pre; the "default" management)
File: `trend_focus/scripts/exp_F_original_ml.py:93`

| # | item | class | value | line | authorised? | notes |
|---|---|---|---|---|---|---|
| F1 | init_sl (initial stop loss, pips) | **A** (cut losers) | 15p | 94 | YES (brief: "cut losers early") but pip value chosen by research | — |
| F2 | protect_at (pips to trigger protection) | **A** | 18p | 94 | YES (brief: "protect +10 net pips when achievable") — value chosen | — |
| F3 | protect_lock (pips to lock after protection) | **A** | 10p | 94 | YES (brief: "+10 net pips") | — |
| F4 | **trail_pip (fixed drawdown from peak)** | **I** | 30p | 94 | PARTIAL (brief: "keep runners"; but part 21 explicitly asked NOT to rely on fixed trail distances) | — |
| F5 | broker_min_stop | **R** (broker rule) | 4p | 95 | YES (IG dealing rule) | — |
| F6 | delay (entry/exit delay in ticks) | **R** | 2 | 95 | YES (production convention, modelling execution latency) | — |

### I profile (LSR)
File: `trend_focus/scripts/eval_four_strategy.py` and others

| # | item | class | value | authorised? | notes |
|---|---|---|---|---|---|
| I1 | init_sl | **A** | 18p | YES (cut losers) | widened from F's 15 |
| I2 | protect_at | **A** | 20p | YES | widened from F's 18 |
| I3 | protect_lock | **A** | 10p | YES | |
| I4 | **trail_pip** | **I** | 35p | PARTIAL | widened from F's 30 |

### Ratchet exit for M
File: `strategy_research/scripts/common.py:155`

| # | item | class | value | line | authorised? |
|---|---|---|---|---|---|
| R1 | initial_R (wide trail) | **R** | 30p | 156 | implicit (M's characteristic exit) |
| R2 | tight_R | **R** | 10p | 156 | implicit |
| R3 | ratchet_at | **R** | 20p | 156 | implicit |

### Execution kernel
File: `strategy_research/scripts/common.py:69 (execute)`

| # | item | class | value | line | authorised? |
|---|---|---|---|---|---|
| X1 | DELAY (entry+exit tick lag) | **A** | 2 | 34 | YES (production convention) |
| X2 | SLIP (slippage, deducted once per trade) | **A** | 0.3p | 33 | YES (production convention — probably **UNDER**estimated vs real 0.6-1.5p spread) |

## 3. Execution engine admission

File: `trend_focus/scripts/common_execution_engine.py:30`

| # | item | class | value | line | authorised? | 10-day impact |
|---|---|---|---|---|---|---|
| **E1** | **Global single-unit** (`busy_until` gate across all strategies) | **I** | enforced | 42 | **EXPLICITLY REVOKED (part 23)** — operator stated "this was an experimental constraint, not an approved trading rule" | **Suppresses 1057 trades** (restricted admits 44, concurrent admits 1101). Suppressed value: +4925p / 10d |

File: `trend_focus/scripts/common_engine_lifecycle.py:33` (optional extension to E1)

| # | item | class | value | line | authorised? |
|---|---|---|---|---|---|
| E2 | exhaustion_cooldown_s (post-exit direction block) | **I** | 1200s default | 34 | NO; experimental; 0 blocks in final cumulative |
| E3 | wrong_direction_cooldown_s | **I** | 0 default | 35 | NO; experimental; 0 blocks |

## 4. Trading-window and date constraints

File: `strategy_research/scripts/common.py:50 (uk_window)`

| # | item | class | value | line | authorised? | 10-day impact |
|---|---|---|---|---|---|---|
| T1 | uk_window default start_h | **I** | 6 UK local | 50 | NO (research convention; may differ from operator's trading hours) | strategies restricted to tick data from 06:00-20:00 UK |
| T2 | uk_window default end_h | **I** | 20 UK local | 50 | NO (research convention) | |
| T3 | Per-day deadline `dl = e_ns - 5 * 60 * NS` (force exit 5 min before window end) | **I** | 5 min buffer | eval_concurrent.py:104 etc. | NO; chosen to avoid end-of-window artefacts | not quantified but forces late trades to deadline-exit |

## 5. Per-day data constraints

File: `experiments_v2/scripts/common_10d.py`

| # | item | class | value | authorised? |
|---|---|---|---|---|
| D1 | TEN_DAYS fixed to 5 in-sample + 5 OOS | **A** | 10 specific dates | YES (operator-set research sample) |

## 6. Summary — suppression counts across the 10 days

Measured in `scripts/audit_restrictions.py`:

```
STRATEGY-LEVEL (dominates): SUPPRESSED SIGNALS (not trades)
  SEF cooldown=1800s:     5903 raw signals suppressed
  CB  cooldown=600s:       511 raw signals suppressed
  LSR cooldown=1800s:    30428 raw signals suppressed
  SEF warmup / hours / min_room: ~8 total (negligible)
  CB hours 05-07:          198 signals suppressed (vs 05-20h)
  LSR hours 7-18:           48 signals suppressed (vs 5-20h)

ENGINE-LEVEL (binding):      SUPPRESSED TRADES
  Single-unit admission:  1057 trades suppressed (1101 → 44)
                          Measured pips impact: +4925 pips / 10 days
                          = +492.5 pips/day suppressed
```

**Strategy cooldowns suppress SIGNALS, many of which are near-duplicates of
the same event. Single-unit admission suppresses TRADES — distinct
opportunities — and is by far the most costly measured restriction.**

## 7. Classification by authorisation status

### Restrictions EXPLICITLY REVOKED by the operator (as of part 23)
- E1: Global single-unit admission. "This was an experimental constraint,
  not an approved trading rule."

### Restrictions AUTHORISED by brief philosophy
- F1-F3, I1-I3 (cut losers / protect +10 / init_sl values at 15-18 pips are
  implementation of the brief philosophy). Specific pip values are research
  choices within that philosophy.
- F5: broker_min_stop=4 is an IG dealing-rule reality.
- X1 (DELAY=2), X2 (SLIP=0.3): production conventions. **SLIP is probably
  under-realistic** — real GBPUSD spread is 0.6-1.5p; a more honest value
  would reduce all pip results proportionally to trade count.
- D1: 10 research days (operator-specified).

### Restrictions NOT AUTHORISED (chosen during research, not briefed as
permanent rules)
- M3 (lock_min=30), M4 (1s dedup)
- S3 (warmup=60), S4 (cooldown=1800), S5-S7 (hours 7-18), S8 (min_room=15)
- C5 (cooldown=600), C6 (hours 05-07), C7 (window-span 0.8×T)
- L6 (cooldown=1800), L7 (hours 7-18), L8 (window-span 0.8×T)
- F4 (trail=30), I4 (trail=35) — operator asked (part 21) to move away from
  fixed trailing but experiments stayed with fixed trail.
- E2, E3 (lifecycle gates — experimental, currently disabled)
- T1-T3 (06:00-20:00 UK trading window, 5-min deadline buffer)

## 8. Potential profitability impact (operator-facing)

Using part 23 numbers as the quantitative anchor:

| removal | measured impact on 10-day net |
|---|---|
| **Single-unit admission (E1)** | +4925 pips (restricted 408.5 → concurrent 5333.5) |
| Widening F's fixed trail (F4) | +28.4 pips (part 21 — only affects 1 trade with 133p peak) |
| Opening strategy hour windows (S5-7, C6, L7) | per-leg captures but may displace winners on same days (part 22 showed net LOSS of ~103p when LSR extended) |
| Reducing cooldowns (S4, C5, L6) | large nominal signal-count increase but most are duplicates; concurrent engine with existing cooldowns already captures sustained trends via repeated independent fires |

**Observation on counts vs value**: strategy cooldowns suppress many SIGNALS
but the signals they suppress are largely duplicates of the same tick-level
event (e.g., LSR fires on every tick where retreat>K after a touch, until
cooldown). The common chronological engine's single-unit gate was the only
restriction that systematically suppressed DISTINCT trading opportunities.

## 9. Items NOT a restriction (for completeness)

- `single_unit_engine.py` exists but is not used by the current cumulative
  config. `common_execution_engine.py` is the active engine.
- `exp_*_*.py` files are past-experiment scripts; no runtime effect on
  current results.
- `adaptive_management.py` (part 21) — contains discarded structure/stall
  logic. Not currently used.
- `common_engine_lifecycle.py` — includes exhaustion/wrong-direction
  cooldowns, but both are 0 in the final cumulative configuration (E2, E3).

## 10. Items the operator may wish to decide

The following remain in the code and would benefit from explicit operator
guidance before any further research changes:

1. **Strategy cooldowns** — should S4 (SEF 1800s), C5 (CB 600s), L6 (LSR 1800s) be the de-duplication logic that keeps a strategy from firing on every qualifying tick of the same event? They clearly suppress near-duplicates. The right value depends on what counts as "the same event" per strategy. These are not natively documented as operator-authorised.

2. **Strategy hour windows** — S7 (SEF 7-18), C6 (CB_pre 05-07), L7 (LSR 7-18). Each was chosen in a specific research moment (parts 17, 18, 20). None is a durable trading rule.

3. **Fixed-trail management (F4=30, I4=35)** — part 21 brief explicitly asked for exits responsive to price behaviour rather than fixed trail. Testing of adaptive variants yielded either -67.5p (stall/structure) or +28.4p (widening-trail, driven by one trade). The current cumulative best (+408.5 single-unit, +5333.5 concurrent) uses fixed trail.

4. **Trading window (T1-T3)** — 06:00-20:00 UK local, deadline 19:55. These are research framework defaults; the operator has not specified them as trading hours.

5. **SLIP=0.3p** — likely under-realistic for GBPUSD. If adjusted to 1.0p, the 908 M trades in the concurrent run would cost an additional ~635p — i.e., concurrent total +5333.5 → ~+4700p.

## 11. What was intentionally NOT done

- No new restriction introduced in this audit (no replacement admission
  rule, no filters, no clamps).
- No strategy parameter changed.
- No management parameter changed.
- No optimisation.
- No production changes.
- No wider replay.
- Committed via `GIT_INDEX_FILE` / `commit-tree` (live-tree index
  untouched).

## Files added

```
trend_focus/
├── RESTRICTIONS_AUDIT.md          (this file — operator review document)
├── scripts/
│   └── audit_restrictions.py      (per-strategy suppression-count measurement)
└── results/
    └── audit_restrictions_counts.csv
```
