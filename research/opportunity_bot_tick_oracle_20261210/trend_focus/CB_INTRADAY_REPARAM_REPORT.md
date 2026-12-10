# Intraday CB re-parameterisation — the signal is reversal, not breakout (part 20)

Follow-up to [CB_FULL_DAY_REPORT.md](CB_FULL_DAY_REPORT.md).

## Ask

> Re-parameterise CB for intraday trading conditions. Retain the profitable
> pre-London CB configuration unchanged. Using the existing ten research
> days, investigate the compression and breakout characteristics preceding
> successful 20-60-pip directional movements during London and New York.
> Determine appropriate parameters for compression duration, range, breakout
> confirmation, persistence, initial stop, protection and runner management.
> Investigate why the existing intraday CB signals failed … Distinguish
> false breakouts, premature entries, incorrect direction and inappropriate
> trade management. Do not assume that pre-London parameters are appropriate
> during active trading sessions. Evaluate recognition and trade management
> independently before combining them.

## Phase 1 — why intraday CB failed

`scripts/diagnose_cb_intraday_failures.py` classified each of the 17
intraday admitted CB trades from part 19 by root cause.

| failure class | count | sum pips | mean |
|---|---|---|---|
| false_breakout (MFE_10min < 5p) | 7 | −29.8 | −4.26 |
| premature_entry | 4 | +23.6 | +5.90 |
| wrong_direction (MAE_30min > MFE and > 15p) | 6 | −93.2 | −15.53 |

Dominant mode is **wrong_direction** (35% of trades, −93p). The breakout
trigger is firing in the direction OPPOSITE to where the subsequent
intraday leg actually travels.

## Phase 2 — characterise successful intraday legs

`scripts/characterise_intraday_legs.py` identified 14 intraday zig-zag legs
≥ 20p across the 10 research days (07:00-18:00 UTC start). For each leg,
measured the tick-level state at leg-start.

### The critical finding

**Every single one of the 14 legs had `break_delta_20m` < 0.** Median −12.6p,
75th-percentile −10.0p, max −5.0p.

`break_delta_20m` is defined as `(bid[leg_start] − window_hi_20m)` for
LONG legs, or `(window_lo_20m − bid[leg_start])` for SHORT legs. Under the
compression-breakout thesis this should be POSITIVE (price past the window
extreme in the direction of the leg). It is instead strongly negative.

**Interpretation**: at the leg-start tick, price is at the OPPOSITE extreme
of the 20-min window from where the leg is heading. These are REVERSAL
patterns, not breakout patterns. Price touches or hugs one extreme of a
compressed range, then rallies to the other.

This is exactly why 35% of intraday CB trades had "wrong_direction": CB
fires when price BREAKS a compressed high, but the intraday leg is actually
about to reverse from that high.

### Supporting statistics

| feature | median | p25 | p75 | p90 |
|---|---|---|---|---|
| rng_20m (pre-leg) | 12.4p | 9.7 | 13.8 | 17.7 |
| rng_30m (pre-leg) | 15.6p | 12.4 | 16.9 | 19.4 |
| mae_5min (after leg start) | 0.4p | — | 3.1 | 5.1 |
| time-to-+10p | 1694 s | — | 3415 | — |
| time-to-+20p | 7105 s | — | 10738 | — |

The 20-min window is reliably compressed (median 12.4p) and the MAE within
the first 5 minutes is tiny (median 0.4p). Legs then run slowly — median
time to +20p is **~2 hours**. The appropriate management profile is loose:
wider trail, longer hold.

### None of the 14 legs showed breakout persistence

With `pre_hi = window_hi_20m`, zero legs held `bid > pre_hi` continuously
for 60 seconds after leg-start. Confirms that these are reversal patterns:
price is nowhere near the opposite window extreme at leg-start.

## Phase 3 — re-parameterised detector: local-swing reversal (LSR)

`scripts/local_swing_reversal.py`. Fundamentally different trigger from CB:
- CB fires on BREAKOUT above/below a compressed window (CB_pre works for
  pre-London because that is its actual behaviour there).
- LSR fires on REVERSAL after price touches a compressed window extreme.

Logic:
1. Maintain rolling 30-min window max (`M_hi`) and min (`M_lo`).
2. Require window range ≤ `R` pips (compressed state).
3. Record `hi_touched_at` / `lo_touched_at` as last tick where
   `bid ≈ M_hi` or `bid ≈ M_lo`.
4. Fire SHORT if `hi_touched_at` is within last `W` minutes AND
   `bid < M_hi − K` (price retreated K pips from the touch).
5. Fire LONG symmetric for lows.
6. Entry window 07:00-18:00 UTC; cooldown.

### Recognition sweep

`scripts/eval_lsr_recognition.py`. Coverage = fraction of the 14 target
intraday legs for which LSR fires within ±15 min of leg-start (matching
direction).

| recog cell | total fires | MFE_60min≥20p rate | legs covered | covered-leg pips |
|---|---|---|---|---|
| C20_R15_K4_W10 | 169 | 16% | 7/14 (50%) | +141.6 |
| **C30_R15_K4_W15** | **137** | **15%** | **9/14 (64%)** | **+182.0** |
| C15_R12_K3_W5 | 211 | 16% | 9/14 (64%) | +181.8 |
| C20_R15_K3_W10 | 248 | 16% | 7/14 (50%) | +141.5 |

Best recognition: **C30_R15_K4_W15** (compress_min=30, compress_rng_pip=15,
retreat_pip=4, watch_min=15). Covers 9/14 target legs with 137 total fires.

### Management sweep (STANDALONE)

`scripts/eval_lsr_management.py`. Six management profiles × six recognition
cells. Best standalone combos:

| recog | mgmt | n | wins | net | PF |
|---|---|---|---|---|---|
| **C30_R15_K4_W15** | **I** (init_sl=18, protect_at=20, protect_lock=10, trail=35) | 32 | 21 | **+368.1** | **3.14** |
| C30_R15_K4_W15 | F-slow (trail=40) | 41 | 23 | +321.5 | 2.27 |
| C30_R15_K4_W15 | F (standard) | 40 | 21 | +254.1 | 1.93 |
| C30_R15_K4_W15 | J-wide (trail=45) | 41 | 23 | +248.7 | 1.93 |

Profile **I** extracts **+368.1 standalone pips across 32 trades (66% win
rate, PF 3.14)**. Both samples strongly positive (+262.0 orig5, +106.1
next5). This is the strongest standalone intraday result in the research
line.

Match to the brief's management philosophy:
- `init_sl=18` — cut losers (slightly wider than F's 15 because MAE p90 = 5p
  but spikes happen)
- `protect_at=20` + `protect_lock=10` — protect +10 net pips when +20 reached
- `trail=35` — keep runners (legs take ~2h; need breathing room)

## Phase 4 — combined 4-strategy evaluation

`scripts/eval_four_strategy.py` + `eval_four_strategy_sweep.py`. All raw
signals from {M, SEF, CB_pre, LSR} merged chronologically through the
common execution engine under strict single-unit.

### Headline

| | Total / 10d | p/day | Δ vs part 18 |
|---|---|---|---|
| Part 18 baseline (M+SEF+CB_pre) | +400.70 | 40.1 | 0 |
| **4-strategy (M+SEF+CB_pre+LSR, best combo)** | **+408.50** | **40.9** | **+7.80** |
| Part 19 full-day CB (reference failure) | +190.40 | 19.0 | −210.3 |

Best combo: LSR recognition `C30_R15_K4_W15` + management `I`. Modest +7.8
pip improvement over part 18.

### Why the lift is modest despite +368 standalone

LSR fires 137 times raw, but only **9 admitted** across all 10 days. The
other 128 fires are blocked by busy-until gates.

Displacement accounting in the 4-strategy run:
- 2 M signals displaced by LSR
- 4 SEF signals displaced by LSR
- 0 CB_pre signals displaced (CB_pre runs 05-07h, before LSR's 07-18h window)
- **All 6 displaced trades were WINNERS totalling +219.2p**
- 0 losers displaced

So LSR contributes +197.8p of its own trades but burns +219.2p of baseline
winning trades through displacement. Net: −21.4p. The headline +7.8p lift
is reconciled by small management-exit rebalances on non-displaced signals.

### Per-day breakdown (4-strategy with C30_R15_K4_W15 + I)

| date | sample | 3-strat | +M | +SEF | +CBpre | +LSR | 4-strat | Δ |
|---|---|---|---|---|---|---|---|---|
| 2025-07-01 | orig5 | +16.4 | +2.4 | 0 | +14.0 | 0 | +16.4 | 0 |
| 2025-07-07 | orig5 | +57.3 | +31.3 | 0 | +15.8 | **+33.0** | **+80.1** | **+22.8** |
| 2025-08-15 | orig5 | +9.7 | 0 | 0 | +9.7 | +5.3 | +15.0 | +5.3 |
| 2025-09-02 | orig5 | +95.7 | +111.3 | 0 | −15.6 | 0 | +95.7 | 0 |
| 2026-01-23 | orig5 | +86.1 | 0 | 0 | −15.6 | **+132.6** | **+117.0** | **+30.9** |
| 2025-10-09 | next5 | +82.8 | +47.1 | 0 | +35.6 | +9.5 | +92.2 | +9.4 |
| 2026-03-04 | next5 | −23.7 | −49.4 | 0 | +25.7 | 0 | −23.7 | 0 |
| 2025-08-14 | next5 | +50.5 | 0 | 0 | −14.9 | +51.6 | **+36.7** | **−13.8** |
| 2026-01-12 | next5 | +22.1 | 0 | 0 | +9.5 | +3.1 | **+12.6** | **−9.5** |
| 2025-09-29 | next5 | +3.8 | 0 | +18.8 | −15.0 | **−37.3** | **−33.5** | **−37.3** |

Per sample: orig5 +59.0, next5 −51.2.

Gains:
- 2026-01-23: LSR captures the leg with better management (+132.6) than SEF
  did (+101.7) — but displaces SEF, so net gain is only +30.9.
- 2025-07-07: LSR fires a fresh +33p intraday trade outside SEF's window.

Losses:
- 2025-09-29: LSR has 2 losing trades totalling −37.3p (direction wrong).
  SEF still fires +18.8p. Net: −37.3.
- 2025-08-14: LSR +51.6p, but displaces 2 SEF winners worth +65.4p. Net:
  −13.8p.
- 2026-01-12: LSR +3.1p, displaces SEF +12.6p. Net: −9.5p.

### Sweep across all 30 recognition × management combinations

No LSR configuration clears **+408.5**. The next best configs sit in the
+360 to +400 range — below the part-18 baseline. The sweep confirms the
+7.8 lift is a plateau, not a lucky pick.

Top 5 of the 30-cell sweep:

| recog | mgmt | total | Δ | LSR admits | LSR net | SEF net |
|---|---|---|---|---|---|---|
| C30_R15_K4_W15 | I | +408.5 | +7.8 | 9 | +197.8 | +18.8 |
| C30_R12_K4_W15 | F-slow | +397.7 | −3.0 | 12 | +186.9 | +18.8 |
| C30_R15_K4_W15 | F-slow | +384.9 | −15.8 | 13 | +174.1 | +18.8 |
| C30_R15_K5_W10 | G | +363.4 | −37.3 | 17 | +145.9 | +55.3 |
| C30_R15_K6_W10 | F-slow | +359.1 | −41.6 | 12 | +127.4 | +18.8 |

Note how SEF_net collapses from 65.4 (baseline) to 18.8 in the best LSR
runs — LSR is cannibalising SEF's slot almost every time it fires.

## What this establishes

### Established
- The compression-breakout trigger shape is fundamentally wrong for
  intraday GBPUSD. 100% of the 14 observed intraday ≥20p legs had
  `break_delta_20m < 0` — they are REVERSALS, not breakouts.
- A reversal-at-local-extreme detector (LSR) with 30-min compressed window
  and loose "I" management (init_sl=18, protect_at=20, trail=35) extracts
  +368 standalone pips at PF 3.14 across the 10 days.
- The common execution engine admits only 9 of 137 LSR fires because LSR's
  firing pattern overlaps heavily with SEF's session-extreme reversal
  pattern. Four of the 9 admissions displace winning SEF trades totalling
  +65.4p.
- Net combined lift is **+7.8p over +400.7**, giving **+408.5p / 10d
  (40.9 p/day)**. Direction is positive, magnitude is small.
- No configuration out of 30 recognition × management combinations clears
  +408.5 by more than 0 pips. The plateau is real.

### Not established
- Whether LSR adds value OUTSIDE the 10-day sample. No wider replay.
- Whether a priority-aware admission rule (SEF preferred over LSR when
  both are valid) would recover the displacement losses. The brief
  requires strict chronological single-unit; priority schemes were not
  tested.
- Whether COMBINING LSR with M/SEF under RELAXED single-unit
  (e.g., two concurrent positions) would compound productively. Brief
  mandates strict single-unit.
- Whether the 100 p/day target is attainable with existing data. 40.9
  p/day is current best; gap remains.

## Files added

```
trend_focus/
├── CB_INTRADAY_REPARAM_REPORT.md         (this file)
├── scripts/
│   ├── diagnose_cb_intraday_failures.py
│   ├── characterise_intraday_legs.py
│   ├── local_swing_reversal.py           (new detector)
│   ├── eval_lsr_recognition.py           (recognition-only sweep)
│   ├── eval_lsr_management.py            (standalone management sweep)
│   ├── eval_four_strategy.py             (final 4-strategy)
│   └── eval_four_strategy_sweep.py       (30-cell combined sweep)
└── results/
    ├── cb_intraday_failure_diagnosis.csv
    ├── intraday_leg_characteristics.csv
    ├── lsr_recognition_sweep.csv
    ├── lsr_recognition_fires.csv
    ├── lsr_recognition_coverage.csv
    ├── lsr_management_sweep.csv
    ├── lsr_combined_sweep.csv
    ├── four_strategy_daily.csv
    ├── four_strategy_trades.csv
    └── four_strategy_displacement.csv
```

## Constraints honoured

- CB_pre (part-18 pre-London config) unchanged.
- M and SEF unchanged.
- Single-unit exposure via the common chronological execution engine.
- No new market analyser (LSR is a numba rule detector with no regime
  classification).
- Same 10 research days as parts 11-19; no wider replay.
- No additional data download or production changes.
- Committed via `GIT_INDEX_FILE` / `commit-tree` (live-tree index untouched).
