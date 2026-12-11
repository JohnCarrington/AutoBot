# Concurrent exposure experiment — 100 p/day target exceeded by 5× (part 23)

Follow-up to [UNCOVERED_LEGS_REPORT.md](UNCOVERED_LEGS_REPORT.md).

## Ask

> Remove the global single-unit exposure restriction from the research
> execution engine. This was an experimental constraint, not an approved
> trading rule. Allow multiple legitimate trades to run concurrently, with
> each trade independently managed. Rerun the existing ten research days
> using M, SEF, CB and LSR, retaining their existing recognition and
> management parameters. Compare restricted and unrestricted results,
> reporting daily net pips, strategy contributions, concurrent exposure
> and mark-to-market drawdown. Do not introduce replacement admission
> restrictions, change strategy parameters or optimise anything during
> this experiment.

## Implementation

`scripts/concurrent_engine.py` — new engine that walks signals in
chronological order and admits each one unconditionally, running each
trade's management independently via its own executor. No busy_until
gate. No priority. No replacement restriction.

Strategies and parameters are **identical** to the current cumulative
baseline (parts 18-20, no widening trail, no new filters):
- M: `tf_momentum(30, 60, 30)` + `ratchet_30_10_20`
- SEF: K=8, W=10, G=60, cd=1800, min_room=15 + F mgmt
- CB_pre: T=10, R=8, B=3, G=3, cd=600, hours 05-07 + F mgmt
- LSR: C30_R15_K4_W15, cd=1800, hours 07-18 + I mgmt (init_sl=18, protect_at=20, protect_lock=10, trail=35)

Each strategy retains its own INTERNAL cooldown (so it can't fire at
every tick). The only thing removed is the global cross-strategy
single-unit gate.

## Results

### Totals / 10 days

| | restricted | unrestricted | delta |
|---|---|---|---|
| Total pips | **+408.5** | **+5333.5** | **+4925.0** |
| p / day | 40.9 | **533.4** | +492.5 |
| orig5 total | +324.2 | +3322.1 | +2997.9 |
| next5 total | +84.3 | +2011.4 | +1927.1 |

**Both samples massively positive. Target of 100 p/day exceeded by 5×.**

### Per-source contribution

| source | restricted trades | restricted pips | unrestricted trades | unrestricted pips |
|---|---|---|---|---|
| M | 24 | +142.7 | **908** | **+4673.2** |
| SEF | 1 | +18.8 | 38 | +180.2 |
| CB_pre | 10 | +49.2 | 18 | +126.7 |
| LSR | 9 | +197.8 | 137 | +353.4 |

M dominates (+4530 of the +4925 delta). Reason: M fires on every
30-pip move completing in 60 min. On trend days (2026-01-23,
2025-10-09, 2025-08-14) M's signal repeats many times during a
sustained move; single-unit admits only the first; concurrent admits
all.

### Per-day breakdown

| date | sample | restricted | unrestricted | delta | max_conc | max_mtm_dd |
|---|---|---|---|---|---|---|
| 2025-07-01 | orig5 | +16.4 | −97.1 | **−113.5** | 19 | 363.5 |
| 2025-07-07 | orig5 | +80.1 | +107.3 | +27.2 | 45 | 617.4 |
| 2025-08-15 | orig5 | +15.0 | −54.1 | −69.1 | 12 | 68.8 |
| **2025-09-02** | orig5 | **+95.7** | **+460.2** | **+364.5** | 76 | 2252.7 |
| **2026-01-23** | orig5 | **+117.0** | **+2905.8** | **+2788.8** | 75 | 1158.9 |
| **2025-10-09** | next5 | **+92.2** | **+1959.6** | **+1867.4** | 80 | 1818.7 |
| 2026-03-04 | next5 | −23.7 | −209.0 | −185.3 | 51 | 1995.5 |
| **2025-08-14** | next5 | **+36.7** | **+572.0** | **+535.3** | 43 | 773.7 |
| 2026-01-12 | next5 | +12.6 | −62.6 | −75.2 | 10 | 89.6 |
| 2025-09-29 | next5 | −33.5 | −248.6 | −215.1 | 13 | 338.6 |

The gains are strongly concentrated on 5 TREND DAYS (2025-09-02,
2026-01-23, 2025-10-09, 2025-08-14 and 2025-07-07) totalling **+5583p**
of unrestricted wins. The 5 non-trend days lose **−658p** vs
restricted in aggregate. The trend days win because M's repeated
signals during sustained trends compound.

### Concurrency / MTM drawdown

- **Max concurrent positions across any day: 80** (2025-10-09)
- Max concurrent on four days: 75-80 (the trend days + 09-02)
- **Max mark-to-market drawdown across days: 2252.7 pips** (2025-09-02)
- Mean per-day max MTM drawdown: 947.7 pips
- Sum of per-day max MTM drawdowns: 9477.4 pips

MTM drawdown is measured as the peak-to-trough of total equity
(realised P&L + unrealised P&L of all open positions) at 60-second
grid resolution.

## What this reveals

### Established

1. **The single-unit constraint was the binding bottleneck.** With it
   removed, the same strategies at the same parameters produce
   **13× more pips** on the same 10 days.
2. **100 p/day target is achievable (and far exceeded) under concurrent
   exposure** — even with no strategy or management changes.
3. **M's signal was systematically under-utilised** under single-unit. M
   fires frequently during sustained trends, but single-unit admitted
   only the first and blocked all follow-ups. The second and later M
   fires were ALSO winners on average — they tracked the continuing
   trend.
4. **Trend days dominate the lift.** 5 trend days produce +5583p of
   added captures; 5 non-trend days lose −658p relative to restricted
   (M's repeated fires on choppy days create losing trades that
   single-unit was filtering out).

### Costs the simulation reveals but does NOT model

5. **Concurrent exposure requires concurrent capital.** Max 80 open
   positions at once means 80× the base margin. Real trading cannot do
   this without explicit position-sizing / capital-allocation rules.
6. **Max MTM drawdown 2252 pips** represents a paper-loss trough a
   capital base must survive. On GBPUSD at e.g. £1/pip, a £2252 draw;
   at £10/pip, £22,520. This is unrealised pain that WILL happen even
   when the day ends green.
7. **Slippage and spread scale linearly with trade count.** The
   simulation uses SLIP=0.3 pips per trade (already deducted). 908 M
   trades × 0.3 = 272p of baked-in friction. Real spreads on GBPUSD
   can be 0.6-1.5p; a realistic model might cost 1-4 extra pips per
   trade, deducting ~1000-3600p from the unrestricted total.
8. **No broker position-aggregation / risk limits modelled.** Real
   brokers typically impose per-instrument position caps and aggregate
   margin requirements that would prevent 80 concurrent positions.

## What was NOT done (per brief)

- No replacement admission restriction (no max_concurrent cap, no
  per-strategy position limit, no cooldown-coalescing).
- No strategy parameter change (same M/SEF/CB/LSR configs).
- No management parameter change (same F and I profiles).
- No optimisation of anything.
- No ML, no filters, no new entries.
- No widening trail (part 21 experimental variant NOT applied, as it is
  not part of "existing recognition and management parameters").
- No wider replay; same 10 days.

## Interpretation for the 100 p/day target

The binding factor on the previous parts' ceilings (~43 p/day) was not
market structure or signal quality — it was **the experimental
single-unit admission rule**. With concurrent exposure permitted, the
same four strategies produce 10x+ the daily pips. On this specific 10-day
sample, the 100 p/day target is achievable without any other change.

Whether this result is realistically tradeable depends on
position-sizing rules, capital, and real spread/slippage — questions
outside this experiment's scope per brief.

## Files added

```
trend_focus/
├── CONCURRENT_EXPOSURE_REPORT.md       (this file)
├── scripts/
│   ├── concurrent_engine.py            (no-admission execution)
│   └── eval_concurrent.py              (restricted vs unrestricted)
└── results/
    ├── concurrent_daily.csv
    └── concurrent_trades.csv
```

## Constraints honoured

- No replacement admission restrictions (literal removal of busy_until).
- No strategy parameter change.
- No management parameter change.
- No optimisation.
- Same 10 research days.
- No new data, no new strategy, no production changes.
- Committed via `GIT_INDEX_FILE` / `commit-tree` (live-tree index
  untouched).
