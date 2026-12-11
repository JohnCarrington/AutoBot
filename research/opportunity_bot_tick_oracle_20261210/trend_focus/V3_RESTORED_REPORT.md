# V3 restored strategies — event-dedup + strategy-specific filters +
# concurrent engine (part 27)

Follow-up to [SIGNAL_DEFECT_CORRECTION.md](SIGNAL_DEFECT_CORRECTION.md).

## Operator correction

> "The requirement was to remove extraneous system restrictions, NOT to
> dismantle valid strategy-specific recognition criteria and filters."

Confirmed misunderstanding corrected. The strategy-specific filters
(SEF warmup/hours/min_room, CB_pre hours 05-07, LSR hours 7-18, M
session-open lockout) are empirically-supported design elements from
parts 17, 18 and 20 — NOT extraneous restrictions.

Only the global single-unit cross-strategy admission (E1) is extraneous
and remains removed.

## What was kept vs removed

### Kept (strategy-specific recognition / design)
- **M**: `R_pip=30, K_min=60, lock_min=30` (30-min session-open lockout).
- **SEF**: `K=8, W=10, warmup=60, hours 7-18 UTC, min_room=15`.
- **CB_pre**: `T=10, R=8, B=3, G=3, hours 05-07 UTC`.
- **LSR**: `T=30, R=15, K=4, W=15, touch_tol=0.5, hours 7-18 UTC`.
- Data-quality span filter on CB and LSR (`window ≥ 0.8×T`).

### Kept (duplicate-signal correction from part 26)
Structural re-arm per strategy, tied to each strategy's own mechanics:
- M re-arms when condition is continuously False for `K_min` minutes
- SEF re-arms when a NEW session extreme is ≥ K pips beyond last-fired
- CB re-arms when bid crosses to the opposite side of prior fire's
  compression range
- LSR re-arms when rolling-window extreme moves ≥ R pips from last-fired

### Removed (confirmed extraneous)
- Global single-unit cross-strategy admission (E1)
- Wall-clock cooldowns (replaced by structural re-arm above)
- Adhoc "1-second de-dupe" on M
- Trading-window buffer (5-min deadline buffer T3)

## Event counts (10 days)

| strategy | v3 events | genuinely distinct per operator trace |
|---|---|---|
| M | 28 | one per sustained R-pip-in-K-min condition episode |
| SEF | 35 | one per significant new session extreme + retreat |
| CB | 16 | one per compressed-range breakout |
| LSR | 39 | one per rolling-window extreme reversal |
| **total** | **118** | — |

For 2026-01-23 the trace shows 14 events across the four strategies —
roughly 2-5 per identifiable leg; different strategies read the same
move from different angles (session extreme vs local extreme vs
compression breakout), which is legitimate.

## Individual strategy standalone results

Each strategy's signals run through the concurrent engine alone (no
other strategy present), each trade independently managed with its own
management profile:

| strategy | trades | net pips | p/day | mgmt |
|---|---|---|---|---|
| M | 28 | **+141.5** | +14.15 | ratchet_30_10_20 |
| SEF | 35 | **−22.6** | −2.26 | F (15/18/10/30) |
| CB_pre | 16 | **+130.2** | +13.02 | F |
| LSR | 39 | **+49.3** | +4.93 | I (18/20/10/35) |

Per-trade expectancy:
- M: +5.05 p/trade (modest positive)
- SEF: −0.65 p/trade (net-losing on this 10-day sample under event-dedup)
- CB_pre: +8.14 p/trade (strongest expectancy)
- LSR: +1.26 p/trade (modest positive)

## Combined result (all four, concurrent engine)

Because each trade runs independently in the concurrent engine (no
single-unit displacement), the combined total exactly equals the sum of
standalones:

**+298.4 pips / 10 days = +29.8 pips/day**

| sample | pips |
|---|---|
| orig5 | +396.6 (79.3 p/day) |
| next5 | −98.2 (−19.6 p/day) |

### Per-day breakdown

| date | sample | M | SEF | CB | LSR | total | conc | MTM dd |
|---|---|---|---|---|---|---|---|---|
| 2025-07-01 | orig5 | −32 | −93 | −1 | −37 | **−163** | 4 | 186 |
| 2025-07-07 | orig5 | +16 | +11 | 0 | −45 | −17 | 4 | 105 |
| 2025-08-15 | orig5 | 0 | +6 | +10 | −17 | −2 | 4 | 34 |
| **2025-09-02** | orig5 | +87 | −3 | +104 | +101 | **+289** | 4 | 64 |
| **2026-01-23** | orig5 | +67 | +65 | −16 | +173 | **+289** | 6 | 77 |
| 2025-10-09 | next5 | +12 | −52 | +36 | −36 | −40 | 4 | 169 |
| 2026-03-04 | next5 | −16 | +19 | +33 | −1 | +36 | 5 | 123 |
| 2025-08-14 | next5 | +21 | +36 | −15 | −31 | +11 | 4 | 54 |
| 2026-01-12 | next5 | 0 | −22 | +10 | −19 | −31 | 4 | 58 |
| 2025-09-29 | next5 | −14 | +9 | −31 | −40 | −75 | 4 | 83 |
| **total** | | **+142** | **−23** | **+130** | **+49** | **+298** | **6** | **186** |

## Concurrency and mark-to-market

| metric | value |
|---|---|
| Max concurrent positions (any day) | **6** (on 2026-01-23) |
| Max MTM drawdown (any day) | **186 pips** (on 2025-07-01) |
| Mean per-day max MTM drawdown | 95 pips |

With proper event-based deduplication, concurrent exposure is modest
(peak 6, typical 4-5). This is what "legitimate concurrent" looks like
in the absence of duplicate-fire artefacts.

## Comparison across configurations

| configuration | trades | total / 10d | p/day | max conc | max MTM | notes |
|---|---|---|---|---|---|---|
| Part 18 (single-unit baseline, cooldowns) | 44 | +400.7 | 40.1 | 1 | — | — |
| Part 20 (single-unit + LSR, cooldowns) | ~50 | +408.5 | 40.9 | 1 | — | — |
| Part 23 (concurrent, cooldowns kept, originals) | 1101 | +5333.5 | 533.4 | 80 | 2253 | duplicate-fire artefact |
| Part 25 (concurrent, v1 edge-only dedup, no filters) | 1614 | +8259.1 | 826 | 126 | 1738 | duplicate-fire artefact |
| Part 26 (v2 structural re-arm, no filters) | 200 | +355.5 | 35.6 | 10 | 223 | correct dedup; filters wrongly removed |
| **Part 27 (v3 structural re-arm + filters restored)** | **118** | **+298.4** | **29.8** | **6** | **186** | **honest** |

### Observations

- Honest result **+29.8 p/day** is lower than the single-unit baseline
  (40.1 p/day). This is because single-unit was preferentially admitting
  the most-correlated-with-winners trades (first to fire during a trend
  = typically the winner), while concurrent admits ALL legitimate
  signals including losers.
- Per-strategy diagnosis is now credible: CB_pre has the strongest
  per-trade expectancy (+8.14 p); SEF is net-negative on this sample
  (−0.65 p).
- The previous +5333 / +8259 / +826 p/day headlines **were artefacts of
  duplicate signals** firing 50-100 times on the same underlying move,
  each spawning an independent concurrent trade.

## Spread / slippage separation (re-confirmed)

Verified in part 26 and re-stated here:
- Buy enters at ASK, exits at BID → spread PAID via bid/ask
- Sell enters at BID, exits at ASK → spread PAID
- `SLIP = 0.3p` subtracted additionally (common.py:106, 115)
- 2026-01-23 spread median 0.6p (p99 1.5p)
- Per round-trip friction ≈ 0.6-1.5p spread + 0.3p slip = 0.9-1.8p

For 118 trades × 0.9p ≈ 106p of friction baked into +298.4p result.

## 100 p/day status

**Not met.** +29.8 p/day on this 10-day sample with properly-deduplicated
event-based signals, strategy-specific filters restored, concurrent
engine, research management values.

Bridge configurations that OVERLAP opportunities:
- Single-unit admission (part 20 approach): 40.9 p/day — admits one of
  many near-duplicate signals during a trend, which happens to be a winner.
- Properly deduplicated with filters (this part): 29.8 p/day — each
  distinct opportunity fires once and runs to its own exit.

Neither reaches 100 p/day on this sample. The gap reflects both the
cost of execution (spread + slip ≈ 1p / trade) and the nature of the
signals themselves.

## Items still awaiting operator decision

(Unchanged from part 25 audit)

1. Specific management pip values (15/18/10/30 F, 18/20/10/35 I, ratchet
   30/10/20) are RESEARCH choices, not operator-authorised numbers.
2. Per-strategy management profile assignment (F for SEF/CB, I for LSR,
   ratchet for M) is a RESEARCH choice.
3. Realistic SLIP assumption for GBPUSD.
4. Position concurrency cap (if any) — max 6 observed under this
   configuration.
5. MTM drawdown acceptability — max 186p observed.

## Files added

```
trend_focus/
├── V3_RESTORED_REPORT.md             (this file)
├── scripts/
│   ├── strategies_event_v3.py        (event-dedup + strategy filters)
│   └── eval_v3_restored.py           (individual + combined eval)
└── results/
    ├── v3_restored_daily.csv
    └── v3_restored_trades.csv
```

## Constraints honoured

- No new admission restriction introduced.
- No strategy parameter changed (recognition + strategy-specific
  filters match parts 17, 18, 20).
- No management parameter changed (F, I, ratchet unchanged).
- No optimisation.
- Same 10 research days.
- No production changes.
- Committed via `GIT_INDEX_FILE` / `commit-tree` (live-tree index
  untouched).
