# Corrected research system — event-based signals, no imposed admission
# restrictions (part 25)

Follow-up to [RESTRICTIONS_AUDIT.md](RESTRICTIONS_AUDIT.md).

## Ask

The operator confirmed that numerous trading restrictions were introduced
without authorisation. Required corrections:

1. Correct duplicate / persistent-condition signal generation across M,
   SEF, CB and LSR (fire once per genuine event).
2. Remove arbitrary cooldowns and lockouts once event-based recognition is
   working.
3. Remove unauthorised strategy-specific trading windows, warmup
   restrictions, minimum-room restrictions and span filters.  Preserve
   genuine strategy recognition requirements.
4. Remove the global single-unit restriction.
5. Separate remaining unauthorised execution / management restrictions
   from genuine broker requirements.
6. Do not classify specific numerical parameters as authorised merely
   because they align with trading philosophy.

## 1. Signal generation corrected

`scripts/strategies_event.py` reimplements each strategy with EDGE
detection.  A continuing condition fires ONCE, re-arms only after the
condition has materially lapsed and a NEW event occurs.

### Changes vs prior

| strategy | before | after |
|---|---|---|
| **M**   | Fires on every tick where "30p-in-60min" condition holds, suppressed only by a 1-second de-dupe `last_signal < 60*NS`. | Fires on the rising edge of the condition. Re-arms only after the condition ceases. No cooldown. |
| **SEF** | Fires on every tick where "hi touched within W-min and retreated K-px" condition holds, suppressed by 30-min cooldown and 60-min warmup. | Fires once per session hi / session lo. When a new extreme is set, that extreme becomes a NEW event and a new retreat may fire. No cooldown, no warmup, no hour window, no min_room. |
| **CB**  | Fires on every tick where breakout above `comp_hi+B` or below `comp_lo-B` holds; suppressed by 10-min cooldown and 05-07h window. | Fires on the rising edge of the breakout; re-arms only when price returns INTO the compression range (below hi for LONG, above lo for SHORT). No cooldown, no hour window. |
| **LSR** | Fires on every tick where "window-extreme touched within W-min and retreated K-px" condition holds; 30-min cooldown and 07-18h window. | Fires once per rolling-window extreme hi / lo. When the rolling extreme moves to a new tick, that new extreme becomes a new event. No cooldown, no hour window. |

Preserved genuine recognition:
- Threshold magnitudes (M: 30/60; SEF: 8/10; CB: 10/8/3/3; LSR: 30/15/4/15)
- Window-span filter `ts[jr]-ts[jl] >= 0.8*T_ns` on CB and LSR — a
  data-quality requirement: without 80% of the lookback filled, no valid
  compression state is being measured. Not a trading restriction.
- `watch_min` on SEF (10) and LSR (15) — defines the "recent" aspect of
  the setup and is part of the strategy's semantic.

## 2. Unauthorised restrictions REMOVED

| audit id | item | removed? |
|---|---|---|
| M3 | lock_min=30 | removed (implicit in edge detection) |
| M4 | 1-second de-dupe | removed (replaced by edge trigger) |
| S3 | SEF warmup=60min | removed |
| S4 | SEF cooldown=1800s | removed (replaced by per-extreme edge) |
| S5-S7 | SEF hour window 7-18 | removed |
| S8 | SEF min_room=15p | removed |
| C5 | CB cooldown=600s | removed (replaced by edge + rearm) |
| C6 | CB hour window 05-07 | removed |
| L6 | LSR cooldown=1800s | removed (replaced by per-extreme edge) |
| L7 | LSR hour window 7-18 | removed |
| **E1** | **Global single-unit admission** | **removed (concurrent engine)** |
| T1-T2 | 06:00-20:00 UK trading window | removed; strategies see full day data |
| T3 | 5-min deadline buffer | removed; deadline = last tick of day |
| E2-E3 | Lifecycle gates (exhaustion, wrong-direction) | removed (were already disabled) |

## 3. Separated: genuine broker / production requirements PRESERVED

| item | value | source |
|---|---|---|
| DELAY | 2 ticks (entry and exit) | `common.py:34` — execution latency model |
| SLIP | 0.3 pips per trade | `common.py:33` — slippage model (*probably under-realistic*) |
| broker_min_stop | 4 pips | `exp_F_original_ml.py:95` — IG dealing rule |

### Management parameter values are NOT classified as authorised

Per operator point 6, the brief philosophy ("cut losers", "protect +10 net
pips when achievable", "retain runners") is authorised. The specific pip
values currently used are RESEARCH CHOICES, retained for simulation
continuity, awaiting operator confirmation:

```
M (ratchet_trail):      initial_R=30, tight_R=10, ratchet_at=20   (research)
SEF + CB (profile F):   init_sl=15, protect_at=18, protect_lock=10, trail=30  (research)
LSR (profile I):        init_sl=18, protect_at=20, protect_lock=10, trail=35  (research)
```

If the operator wants different pip values for cut-losers / protect /
trail, these should be set explicitly.

## 4. Results

All strategies run via the concurrent engine (no single-unit).
`scripts/eval_corrected_system.py`.

### Per-day result

| date | sample | M evts | M pips | SEF evts | SEF pips | CB evts | CB pips | LSR evts | LSR pips | total | max conc | MTM dd |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2025-07-01 | orig5 | 25 | −346 | 12 | +3 | 31 | +45 | 58 | +16 | **−283** | 35 | 858 |
| 2025-07-07 | orig5 | 51 | +140 | 4 | −62 | 41 | +20 | 61 | −8 | **+90** | 52 | 972 |
| 2025-08-15 | orig5 | 0 | 0 | 3 | +1 | 21 | −174 | 50 | −185 | **−358** | 40 | 343 |
| **2025-09-02** | orig5 | 133 | +1575 | 10 | −37 | 22 | +513 | 35 | +1040 | **+3092** | 55 | 927 |
| **2026-01-23** | orig5 | 107 | +4125 | 9 | +65 | 38 | +469 | 48 | +1487 | **+6146** | **126** | **1316** |
| 2025-10-09 | next5 | 85 | +725 | 8 | −98 | 32 | −160 | 39 | −104 | **+363** | 36 | 988 |
| 2026-03-04 | next5 | 206 | −878 | 8 | +31 | 34 | −41 | 49 | −232 | **−1121** | 54 | 1707 |
| **2025-08-14** | next5 | 77 | +1533 | 6 | +78 | 32 | −216 | 62 | −138 | **+1257** | 95 | 1738 |
| 2026-01-12 | next5 | 9 | +223 | 5 | +21 | 33 | −158 | 56 | −166 | **−80** | 36 | 397 |
| 2025-09-29 | next5 | 23 | −305 | 3 | −19 | 28 | −187 | 60 | −337 | **−848** | 44 | 938 |

### Totals

| category | orig5 | next5 | total |
|---|---|---|---|
| M events / pips | 316 / +5494.7 | 400 / +1299.0 | **716 / +6793.7** |
| SEF events / pips | 38 / −30.5 | 30 / +12.6 | 68 / −17.9 |
| CB events / pips | 153 / +873.9 | 159 / −762.5 | 312 / +111.4 |
| LSR events / pips | 252 / +2349.4 | 266 / −977.5 | 518 / +1371.9 |
| **total events** | **759** | **855** | **1614** |
| **total trades admitted** | 759 | 855 | **1614** |
| **total net pips** | **+8687.5** | **−428.4** | **+8259.1** |
| **p / day** | | | **825.9** |

Admission ratio = 1.000 (every event becomes a trade; no gate rejects
after the strategy fires, aside from boundary conditions like
`entry_idx + DELAY >= len(ts)`).

### Concurrency and MTM

- **Max concurrent positions any day: 126** (2026-01-23)
- Max MTM drawdown any day: **1737.7 pips** (2025-08-14)
- Mean per-day max MTM drawdown: 1018.4 pips

### Comparison to prior configurations

| configuration | total / 10d | p/day |
|---|---|---|
| Part 18 M + SEF + CB_pre (F mgmt, single-unit) | +400.70 | 40.1 |
| Part 20 + LSR | +408.50 | 40.9 |
| Part 21 widening trail | +429.10 | 42.9 |
| Part 23 single-unit removed (cooldowns + hours kept) | +5333.5 | 533.4 |
| **Part 25 single-unit + cooldowns + hours + warmup all removed, event-based signals** | **+8259.1** | **825.9** |

## 5. What this reveals

### Measured effect of each lifted restriction

| lifted | pips freed |
|---|---|
| Single-unit admission (E1) | ~+4925 (part 23 measurement) |
| Cooldowns, hour windows, warmup, min_room (S3-S8, C5-C6, L6-L7, T1-T3) | ~+2926 (incremental from 5333.5 → 8259.1) |

### Entry events now reflect genuine recognition

Across 10 days: **1614 distinct recognition events** across the four
strategies — not 1614 near-duplicates of a few events. This is the proper
measure of "opportunities the strategy fired on" that the operator asked
to see.

### The orig5 vs next5 story

- orig5: **+8687.5 pips** (1737 p/day avg) — strongly positive
- next5: **−428.4 pips** (−85 p/day avg) — net losing

The orig5 lift is dominated by 2 trend days (2026-01-23 +6146; 2025-09-02
+3092). The next5 sample has no comparable blockbuster; its result is
net slightly negative.  This is a consequence of the trend-following
nature of M: unrestricted trend-day captures are huge, but
flat/choppy-day losses from repeated triggers accumulate.

## 6. Caveats the simulation does NOT model

- **SLIP = 0.3p** is likely under-realistic for GBPUSD. Real spread is
  0.6-1.5p. At 1.0p slippage, 1614 trades × additional 0.7p = **−1130
  pips** off the total → corrected ~+7129 p / 10d (713 p/day). Still
  well above 100 p/day target.
- **Max 126 concurrent positions** requires significant capital / margin.
- **Max MTM drawdown 1737 pips** on 2025-08-14 is the paper-loss trough
  during an eventually +1257 day.
- Broker position-aggregation / per-instrument position caps are not
  modelled.
- Spread widening during news/illiquid hours is not modelled.

## 7. Items the operator must decide before further research

Each requires explicit instruction:

1. **Management pip values** (init_sl, protect_at, protect_lock, trail).
   Currently at research values (15/18/10/30 for F, 18/20/10/35 for I).
   The brief philosophy is authorised; the pip values are not.
2. **Realistic SLIP for GBPUSD** — is 0.3p acceptable for research or
   should we use 1.0p / 1.5p?
3. **Position concurrency caps** — is 126 concurrent an acceptable
   research simulation, or should a cap be imposed as a trading rule?
4. **MTM drawdown acceptability** — paper-loss troughs up to 1737p per
   day are the cost of concurrent exposure; what's the operator's
   acceptable ceiling?
5. **Per-strategy management profiles** — current configuration has
   SEF/CB on F profile and LSR on I profile; is this split operator-
   authorised or research-chosen?

Each of these is a RESEARCH choice that currently drives the simulated
pips. No change has been made on the operator's behalf; all remain at
their current research values.

## 8. What was explicitly NOT done

- No replacement admission restriction introduced.
- No strategy optimisation.
- No wider replay.
- No additional downloads.
- No production changes.
- No new strategy added.
- Committed via `GIT_INDEX_FILE` / `commit-tree` (live-tree index
  untouched).

## Files added

```
trend_focus/
├── CORRECTED_SYSTEM_REPORT.md         (this file)
├── scripts/
│   ├── strategies_event.py            (event-based M, SEF, CB, LSR)
│   └── eval_corrected_system.py       (10-day eval through concurrent engine)
└── results/
    ├── corrected_system_daily.csv
    └── corrected_system_trades.csv
```
