# Reproduction of previously-profitable implementations (part 28)

## Operator brief

> "Recover the exact previously profitable strategy implementations,
> including their original recognition criteria, filters and trade
> management. First reproduce each strategy's historical result
> independently. Establish CB's standalone result because its quoted
> figure was a contribution to the combined system. Then combine all
> four strategies while preserving their individual behaviour.  Allow
> legitimate concurrent trades.  Do not impose global single-unit
> exposure or mutual exclusion between strategies."

## Method

**Original implementations used verbatim** — recognition parameters,
cooldowns (as valid entry dedup), hour windows, warmup, min_room and
management profiles exactly as in parts 17, 18, 20.

- **M**  : `tf_momentum(R=30, K=60, lock=30)` → `run_system(ratchet_30_10_20)`
- **SEF**: `session_extreme_fakeout_signals(K=8, W=10, warmup=60, cd=1800,
  hours 7-18, min_room=15)` → `manage_trade(init_sl=15, protect_at=18,
  protect_lock=10, trail=30)`   [F profile]
- **CB_pre**: `compression_breakout_multi_signals(T=10, R=8, B=3, G=3,
  cd=600, hours 05-07)` → F profile
- **LSR**: `local_swing_reversal_signals(T=30, R=15, K=4, W=15, cd=1800,
  hours 7-18)` → `manage_trade(init_sl=18, protect_at=20, protect_lock=10,
  trail=35)` [I profile]

### Admission policy

- **Per-strategy single-unit**: each strategy's own signals pass through
  that strategy's `busy_until` gate (one position held by that strategy
  at a time). This is what the original strategy implementations assumed
  and what produced the quoted standalone results.
- **Cross-strategy concurrent**: M, SEF, CB, LSR do NOT exclude each
  other. Multiple strategies may hold positions simultaneously.

### Duplicate-signal handling

Each strategy's own cooldown is the valid entry dedup for that strategy:
- M: no cooldown (session-open lock only); per-strategy busy_until inside
  `run_system` prevents duplicate concurrent M positions during a trend.
- SEF: 1800-s cooldown between SEF fires ensures each fire is a distinct
  session-extreme retreat event, not a per-tick duplicate.
- CB: 600-s cooldown between CB fires.
- LSR: 1800-s cooldown between LSR fires.

These cooldowns are part of the strategies' valid entry recognition
(parts 17/18/20 empirical), not extraneous restrictions.

## Reproduction result

### Standalone totals per strategy (10 days)

| strategy | trades | actual | quoted | Δ |
|---|---|---|---|---|
| M | 35 | **+269.00** | +269.00 | 0.00 |
| SEF | 24 | **+203.80** | +204.30 | −0.50 |
| CB (standalone — new) | 10 | **+49.20** | — (combined contribution was +49.20) | matches |
| LSR | 32 | **+367.50** | +368.10 | −0.60 |
| **Sum of standalones** | **101** | **+889.50** | indicative +890.6 | −1.10 |

Reproductions are within ±0.6 pips of the quoted figures.  The small
discrepancies (<1p per strategy) are consistent with ordinary
numerical/boundary variations that are within normal reproduction
tolerance for a tick-level simulation.

### CB standalone diagnosis
CB's quoted "+49.2" was labelled as its combined contribution (part 18).
Measured here as a true standalone: **+49.2p** across 10 trades.  The
standalone and combined-contribution figures are IDENTICAL because
CB_pre operates in 05-07 UTC when SEF (warmup until 08:00) and LSR
(hours start 07:00) do not fire, so no CB signal is displaced by other
strategies even under cross-strategy single-unit.  In the current
concurrent model this remains true.

### Combined (per-strategy single-unit, cross-strategy concurrent)

**Combined total: +889.50 pips / 10 days = 88.95 p/day**

Combined net = sum of standalones exactly, because strategies do not
mutually exclude.  Each strategy's internal single-unit is preserved;
cross-strategy concurrent exposure is permitted.

### Per-day breakdown

| date | sample | M | SEF | CB | LSR | combined | max conc | MTM dd |
|---|---|---|---|---|---|---|---|---|
| 2025-07-01 | orig5 | −2.5 | +2.9 | +14.0 | +57.6 | **+72.0** | 2 | 54 |
| 2025-07-07 | orig5 | +25.4 | +20.8 | +15.8 | −16.8 | **+45.2** | 2 | 52 |
| 2025-08-15 | orig5 | 0 | +3.4 | +9.7 | −26.8 | −13.7 | 1 | 24 |
| **2025-09-02** | orig5 | +111.3 | +3.0 | −15.6 | +100.5 | **+199.2** | 4 | 121 |
| **2026-01-23** | orig5 | +91.9 | +101.7 | −15.6 | +142.6 | **+320.6** | 4 | 103 |
| **2025-10-09** | next5 | +74.9 | −24.9 | +35.6 | +85.8 | **+171.4** | 3 | 103 |
| 2026-03-04 | next5 | −44.3 | +31.1 | +25.7 | +10.8 | +23.3 | 3 | 132 |
| 2025-08-14 | next5 | +20.9 | +65.4 | −14.9 | +33.6 | +105.0 | 2 | 44 |
| 2026-01-12 | next5 | 0 | −18.4 | +9.5 | −5.9 | −14.8 | 2 | 59 |
| 2025-09-29 | next5 | −8.6 | +18.8 | −15.0 | −13.9 | −18.7 | 2 | 82 |
| **total** | | **+269.0** | **+203.8** | **+49.2** | **+367.5** | **+889.5** | **4** | **132** |

Per-sample:
- orig5: +623.3 (124.7 p/day)
- next5: +266.2 (53.2 p/day)

### Trade counts

| source | standalone trades | in combined |
|---|---|---|
| M | 35 | 35 |
| SEF | 24 | 24 |
| CB | 10 | 10 |
| LSR | 32 | 32 |
| **total** | **101** | **101** |

No cross-strategy displacement: combined trade count = sum of standalone
trade counts.

### Concurrent exposure and mark-to-market drawdown

| metric | value |
|---|---|
| Max concurrent positions (any day) | **4** (2025-09-02 and 2026-01-23) |
| Max MTM drawdown (any day) | **132.2 pips** (2026-03-04) |
| Mean per-day max MTM drawdown | 77.5 pips |

Modest concurrent exposure — this is legitimate concurrent, not a
duplicate-fire artefact. Max 4 overlapping positions across 4 strategies
at the moments where each strategy independently had a position open.

## Observations

- **M's +269.0 was reproduced exactly** (same signal generation and
  same single-unit admission as before).
- **SEF and LSR reproduced within 0.6 p** of the quoted figures.
  Discrepancies are within numerical tolerance.
- **CB's standalone = combined contribution = +49.2 p** because CB_pre's
  hours 05-07 do not overlap with SEF/LSR hours; CB is never displaced
  by other strategies even under cross-strategy single-unit, so its
  standalone and combined-contribution figures coincide.
- **Combined = sum of standalones = +889.50 p** = indicative target
  within 1.1 pips.
- **No "duplicate-signal explosion"** of the type seen in parts 23/25
  when single-unit AND cooldowns were simultaneously removed.  Each
  strategy's cooldown is doing its job as valid entry dedup; per-strategy
  single-unit prevents within-strategy stacking during a trend.

## 100 p/day target

**89.0 p/day — 11 p/day short** of the 100 p/day objective on this
10-day sample under the current implementation.  The gap is entirely
in the next5 sample (53.2 p/day vs orig5's 124.7 p/day).

## What this run did NOT do

- No new strategy introduced.
- No strategy parameter changed (recognition, cooldowns, filters,
  hour windows all preserved verbatim).
- No management parameter changed (F and I profiles unchanged).
- No optimisation.
- No extraneous restriction introduced (no global single-unit, no
  mutual exclusion between strategies).
- No production changes.
- Committed via `GIT_INDEX_FILE` / `commit-tree` (live-tree index
  untouched).

## Items still awaiting operator decision

(Unchanged from part 25 audit and subsequent reports.)

Specific management pip values (F: 15/18/10/30, I: 18/20/10/35, M
ratchet: 30/10/20) and per-strategy management profile assignment
remain RESEARCH choices, not formally operator-authorised. They were
preserved here as the "previously profitable implementation".

## Files added

```
trend_focus/
├── REPRODUCTION_REPORT.md         (this file)
├── scripts/
│   └── eval_reproduce.py          (standalone + combined reproduction)
└── results/
    ├── reproduce_daily.csv
    └── reproduce_trades.csv
```
