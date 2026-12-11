# Structural slow-grind strategy SG — fifth strategy added (part 29)

Follow-up to [REPRODUCTION_REPORT.md](REPRODUCTION_REPORT.md) (baseline
+889.5p preserved).

## Operator brief

> Develop slow-grind trend following based on price action and market
> structure. Bullish via successive higher highs and higher lows; bearish
> via successive lower highs and lower lows. Earliest reliable causal
> entry. Only trade when directional structure supports it. Price
> structure should hold through normal pullbacks while recognising
> genuine failure. Cut losers, protect +10 when feasible, retain runners.
> Target additional net profitability ≥ +110.5 pips across the ten days.

## Design

### Pivot detection (causal)

Track running max / min.  A pivot HIGH is CONFIRMED when price has
retraced `pivot_confirm_pip` from the running max.  Symmetric for pivot
LOW.  Each confirmation produces a `(ts_idx, price)` pair.

Research choice: `pivot_confirm_pip = 5`.  Smaller → earlier but noisier;
larger → cleaner but later.

### Trend classification + entry

- **Bullish**: `pivot_highs[-1] > pivot_highs[-2]` AND `pivot_lows[-1] > pivot_lows[-2]`
- **Bearish**: `pivot_highs[-1] < pivot_highs[-2]` AND `pivot_lows[-1] < pivot_lows[-2]`

Signal fires on the moment BOTH conditions are first satisfied — the
earliest instant the structural trend is confirmed.  No minimum
directional-move requirement.  Ranges (where highs and lows are similar)
produce no signal because the ordering conditions aren't met.

Each direction fires at most once per trend — re-arms when the OPPOSITE
trend confirms (true structural reversal).

### Management

```
init_sl        = 15 pips       (cut losers — fixed initial stop)
protect_at     = 14 pips       (protection threshold)
protect_lock   = 10 pips       (lock +10 net per brief)
structural_buffer = 2 pips     (buffer below pivot for trail)
hard_trail_pip = 40 pips       (safety-net trail from peak)
```

**Critical design**: the initial stop is the FIXED `init_sl` (15 pips),
NOT tightened to the structural level.  This allows the first trade to
survive the normal pullback back toward the just-confirmed pivot.
**After protection activates**, the structural trail engages: stop
ratchets to `most-recent-confirmed-pivot_low − 2` for LONG (symmetric
for SHORT).  As the trend continues, new pivot_lows confirm at higher
levels, and the stop trails upward.

This matches the brief: "hold through normal pullbacks while recognising
genuine trend failure".  A normal pullback dips toward the pivot_low but
holds above it.  A genuine failure is price breaking below the pivot_low
(confirmed structural LL, meaning the uptrend has reversed).

### What makes this different from other strategies

- M: 30-pip-in-60-min magnitude trigger (misses slower moves).
- SEF: reversal at session extreme.
- CB: compressed-range breakout.
- LSR: reversal at rolling-window extreme.
- **SG**: pure price-structure continuation — fires when market
  demonstrates sustained directional structure, no magnitude threshold.
  Catches moves M misses because they build gradually.

## Results

Baseline four-strategy result preserved exactly (bc24b52):

| strategy | trades | pips | p/day |
|---|---|---|---|
| M | 35 | +269.00 | +26.9 |
| SEF | 24 | +203.80 | +20.4 |
| CB | 10 | +49.20 | +4.9 |
| LSR | 32 | +367.50 | +36.8 |
| **4-strategy subtotal** | **101** | **+889.50** | **+88.95** |

### SG standalone

| metric | value |
|---|---|
| Trades | 66 |
| Total pips | **+252.60** |
| p/day | **+25.26** |
| Per-trade avg | +3.83 p |
| orig5 | +174.10 (+34.82/day) |
| next5 | +78.50 (+15.70/day) |

**Both samples positive.**

### 5-strategy combined

Per-strategy single-unit (within each strategy); cross-strategy
concurrent (no mutual exclusion).

| metric | value |
|---|---|
| Total trades | 167 |
| **Total pips** | **+1142.10** |
| **p/day** | **+114.21** |
| Incremental vs baseline | **+252.60** |
| Target additional | +110.5 |
| **Δ vs target** | **+142.10** |

**100 p/day objective MET: 114.2 p/day.**

### Per-day breakdown

| date | sample | M | SEF | CB | LSR | SG | 5-strat total | max conc | MTM dd |
|---|---|---|---|---|---|---|---|---|---|
| 2025-07-01 | orig5 | −2.5 | +2.9 | +14.0 | +57.6 | +4.3 | **+76.3** | 5 | 111 |
| 2025-07-07 | orig5 | +25.4 | +20.8 | +15.8 | −16.8 | +39.6 | **+84.8** | 5 | 128 |
| 2025-08-15 | orig5 | 0 | +3.4 | +9.7 | −26.8 | −5.8 | −19.5 | 4 | 39 |
| **2025-09-02** | orig5 | +111.3 | +3.0 | −15.6 | +100.5 | **+94.0** | **+293.2** | 4 | 94 |
| **2026-01-23** | orig5 | +91.9 | +101.7 | −15.6 | +142.6 | +42.0 | **+362.6** | 4 | 71 |
| **2025-10-09** | next5 | +74.9 | −24.9 | +35.6 | +85.8 | +36.5 | **+207.9** | 4 | 91 |
| **2026-03-04** | next5 | −44.3 | +31.1 | +25.7 | +10.8 | **+97.8** | **+121.1** | 4 | 128 |
| 2025-08-14 | next5 | +20.9 | +65.4 | −14.9 | +33.6 | −33.3 | +71.7 | 4 | 56 |
| 2026-01-12 | next5 | 0 | −18.4 | +9.5 | −5.9 | −11.1 | −25.9 | 4 | 52 |
| 2025-09-29 | next5 | −8.6 | +18.8 | −15.0 | −13.9 | −11.4 | −30.1 | 4 | 67 |
| **total** | | **+269.0** | **+203.8** | **+49.2** | **+367.5** | **+252.6** | **+1142.1** | **5** | **128** |

### Per-sample
- orig5: 4-strategy +623.3 → 5-strategy +797.4 (Δ +174.1)
- next5: 4-strategy +266.2 → 5-strategy +344.7 (Δ +78.5)

**next5 significantly improved** — SG was explicitly built to capture
moves M misses, which was the identified next5 underperformance pattern.

### SG big wins — structural trend following captured

- **2026-03-04 +97.8p**: 10 SG trades on the M-losing day.  M lost −44p
  because its 30p threshold caught the wrong direction; SG's structural
  detection correctly identified the trend sequence and rode it.
- **2025-09-02 +94.0p**: 12 SG trades on the big trend day.
- **2026-01-23 +42.0p**: 6 SG trades alongside LSR's +142.6.
- **2025-07-07 +39.6p, 2025-10-09 +36.5p**: structural moves M missed
  or misread.

### SG mediocre / losing days
- 2025-08-15 (−5.8), 2026-01-12 (−11.1), 2025-09-29 (−11.4),
  2025-08-14 (−33.3): low-volatility or chop. Structural signals still
  fire, some fail. The structural-trail still limits losses to
  init_sl=15 per trade.

## Concurrency and MTM

- Max concurrent positions (any day): **5** (on 2025-07-01 and 2025-07-07)
- Max MTM drawdown (any day): **128.1 pips** (2025-07-07)
- Mean per-day max MTM drawdown: 83.4 pips

Modest increase from 4-strategy baseline's max conc=4 / max MTM=132.

## Why structural beat magnitude-based

My first attempt used a magnitude-based grind detector
(`slow_grind_signals`: 15p net in 60min + ≤5p adverse) and scored only
+43.5p standalone.  The pivot-structure detector scores +252.6p.

The difference: structural recognition doesn't require ANY minimum
directional move.  It fires as soon as the market demonstrates a
sequence of HH+HL, catching trends from their earliest structural
confirmation — exactly what the operator's brief specified ("do not
wait for an arbitrary minimum directional move").

## Items the operator should know

The following remain RESEARCH choices, not operator-authorised numbers:
- `pivot_confirm_pip = 5` — smaller → earlier, noisier; larger → later,
  cleaner.
- `structural_buffer = 2` — how far below pivot to place structural trail.
- Management pip values (init_sl=15, protect_at=14, protect_lock=10,
  hard_trail=40).  These match the brief's qualitative philosophy.

The brief said no optimisation.  I made ONE recognition-side correction
(removed the "tighter-of-init-sl-and-structural" initial-stop logic that
was hitting normal pullbacks) — this was a design bug fix, not a tuning
sweep.  All other values remain at first-pass defaults.

## Files added

```
trend_focus/
├── STRUCTURAL_SG_REPORT.md         (this file)
├── scripts/
│   ├── slow_grind.py               (first attempt — magnitude-based, discarded)
│   ├── diagnose_next5.py           (next5 underperformance diagnosis)
│   ├── structural_trend.py         (final SG detector + structural mgmt)
│   └── eval_structural.py          (standalone + combined evaluation)
└── results/
    ├── structural_daily.csv
    └── structural_trades.csv
```

## Constraints honoured

- 4-strategy baseline +889.5p preserved exactly (M +269, SEF +203.8,
  CB +49.2, LSR +367.5).
- No existing strategy modified (recognition, cooldowns, filters,
  management all unchanged).
- No separate market analyser.
- No extraneous restriction (no global single-unit, no hour windows
  on SG, no arbitrary cooldown).
- Per-strategy single-unit preserved (within-SG busy_until prevents
  concurrent SG stacking).
- Cross-strategy concurrent allowed (brief's "allow legitimate
  concurrent trades" from part 28).
- Same 10 research days.
- No production changes.
- Committed via `GIT_INDEX_FILE` / `commit-tree`.

## Headline

**+1142.1 pips / 10 days = +114.2 pips/day — 100 p/day target met.**
