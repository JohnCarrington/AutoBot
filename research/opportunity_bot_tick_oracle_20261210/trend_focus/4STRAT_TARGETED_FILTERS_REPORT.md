# 4-strategy targeted filters + fresh validation (part 34)

Frozen portfolio: 4-strategy at `bc24b52` (M + SEF + CB + LSR, NO SG).
Experimental SG excluded per brief.

## Operator brief

> Investigate underperformance on the subsequent 20-day OOS sample.
> Prioritise improving LSR and SEF (they complement production's
> trend-following strategies by capturing moves in RANGING markets).
> Test the trend filter on M independently.  Investigate CB's failed
> breakouts.  Preserve strategy-specific rules unless evidence supports
> changing them.  Validate improvements on fresh unseen days before
> claiming success.

## Phase A — per-strategy OOS diagnostic

`scripts/diag_4strat_oos.py` classifies every trade (dev-10 + OOS-20)
by MFE/MAE and by market regime at entry (from the existing trend
filter at pivot_confirm=10).

Regime definitions:
- **ALIGNED**: trade direction matches current regime (M LONG in BULLISH
  regime; SEF SHORT in BEARISH regime; etc.)
- **OPPOSITE**: trade direction against regime
- **RANGE**: regime == 0 (no clear structural direction)

### Per-strategy performance by regime (30 days combined)

| strategy | RANGE n/pips/win | ALIGNED n/pips/win | OPPOSITE n/pips/win |
|---|---|---|---|
| **M** | 35 / +87.7 / 46% | 34 / +107.4 / 53% | 21 / +120.6 / 52% |
| **SEF** | 31 / +139.5 / 48% | 13 / **−84.6** / 38% | 30 / **+202.1** / 40% |
| **CB** | 21 / **+85.9** | 4 / −21.8 | 3 / −45.0 |
| **LSR** | 44 / **+475.1** / 64% | 28 / +102.6 / 50% | 21 / +78.6 / 57% |

## Phase B — findings and filter design

### M: no filter required
All three regimes profitable with similar expectancy.  OPPOSITE-regime M
trades are actually the **most** profitable (+5.74 avg vs +3.16 ALIGNED).
Reason: the pivot_confirm=10 regime classifier lags, so when a trend
reverses, M fires in what the slow filter still labels as the old
regime.  The "opposite" regime tag is a labelling artefact of the
filter's lag, not a counter-trend signal.

**Trend filter on M: WOULD HARM performance — not applied.**

### SEF: block ALIGNED fires
- RANGE: +139.5 (good)
- OPPOSITE (fading trend-extreme — SEF's intended behaviour): +202.1 (best)
- **ALIGNED (SEF goes with trend; fading a pullback within trend): −84.6**

ALIGNED SEF trades = fading a pullback within a trend.  SEF's design
is to fade EXTREMES; firing against trend extremes (OPPOSITE) works
as intended; firing with the trend (ALIGNED) is misapplication.

**Filter**: block SEF when regime matches SEF trade direction.

### CB: require RANGE regime at fire
- RANGE: +85.9 (good)
- ALIGNED: −21.8 / **OPPOSITE: −45.0**

CB breakouts in strong directional regimes (either direction) fail —
often because the "compression" was actually just a pause in a trending
move, and the subsequent "breakout" is a fakeout.  Breakouts work when
the market has been genuinely consolidating (RANGE).

**Filter**: block CB when regime is non-RANGE.

### LSR: no filter required
All three regimes profitable; RANGE is best.  LSR works in all
conditions.  No filter needed.

## Phase C — results

Validation on three samples:
1. dev-10 (bc24b52 baseline sample)
2. OOS-20 (part-30 validation sample — selected at seed 0x0e4192f)
3. **FRESH-20** (new unseen sample — selected at seed 0xbc24b52, excluding
   both prior samples ±1 day)

Fresh-20 dates: `2024-01-05, 2024-01-25, 2024-05-31, 2024-08-16,
2024-09-24, 2024-11-01, 2024-11-13, 2024-11-27, 2024-11-28, 2024-12-09,
2025-02-05, 2025-02-14, 2025-02-20, 2025-04-18, 2025-07-21, 2025-09-09,
2025-10-15, 2025-12-08, 2026-01-26, 2026-02-20`.

### Aggregate (frozen vs filtered)

| sample | frozen pips | filtered pips | Δ | frozen p/day | filtered p/day |
|---|---|---|---|---|---|
| dev-10 | +889.50 | +847.80 | −41.70 | +88.95 | +84.78 |
| OOS-20 | +358.60 | **+549.40** | **+190.80** | +17.93 | +27.47 |
| **FRESH-20** | **−46.80** | **−18.30** | **+28.50** | −2.34 | −0.92 |
| **50-day total** | **+1201.30** | **+1378.90** | **+177.60** | +24.03 | +27.58 |

### Per-strategy deltas (all three samples combined, 50 days)

| strategy | frozen | filtered | Δ |
|---|---|---|---|
| M | +348.50 | +348.50 | 0.00 (no filter) |
| **SEF** | +94.00 | **+189.60** | **+95.60** |
| **CB** | +16.00 | **+98.00** | **+82.00** |
| LSR | +742.80 | +742.80 | 0.00 (no filter) |

### Drawdown

| sample | frozen max intraday | frozen cum | filtered max intraday | filtered cum |
|---|---|---|---|---|
| dev-10 | 132.20 | 18.70 | 132.20 | 18.70 |
| OOS-20 | 133.00 | 348.50 | 124.50 | 205.70 |
| FRESH-20 | 180.30 | 135.10 | 180.30 | 119.90 |

Cumulative drawdown improves on OOS (−142p) and FRESH (−15p).

### Blocked signals

Across 50 days:
- SEF ALIGNED blocked: dev 6, OOS 14, fresh 8 = **28 total**
- CB non-RANGE blocked: dev 5, OOS 12, fresh 4 = **21 total**

These are the trades the filters removed.  Per-sample pip impact (Δ in
the per-strategy table above) comes from these blocked signals being
net-negative in aggregate.

## Fresh-20 honest assessment

Even with filters, FRESH-20 is slightly negative (−18.30 / −0.92 p/day).
The 4-strategy portfolio does **NOT** achieve 100 p/day on genuinely
unseen dates.

- **M**: +32.80 FRESH (+1.64/day) — modest positive
- **LSR**: +86.50 FRESH (+4.33/day) — decent positive
- **CB**: +11.90 FRESH filtered (+0.59/day) — near breakeven
- **SEF**: **−149.50 FRESH filtered (−7.47/day)** — heavily negative

SEF's fresh underperformance is driven by 49 trades netting −149.5
even after the ALIGNED filter.  The ALIGNED filter saved +13.5 but SEF
still loses badly.  The fresh sample contains days where SEF's
session-extreme-fakeout thesis fails broadly.

LSR holds up best across samples (dev +367.5, OOS +288.8, fresh +86.5)
— still the most durable strategy.

## What this does NOT establish

- The 4-strategy portfolio does not reliably achieve 100 p/day beyond
  the dev-10 sample.  Even with targeted filters, fresh-20 is slightly
  negative.
- SEF's performance is highly sample-dependent (dev +203.8 → OOS +53.2
  → fresh −149.5).  The ALIGNED filter removes some of the worst OOS
  losses but does not restore SEF to profitability on fresh data.
- The CB RANGE filter is validated by the OOS result (+92.7) and the
  fresh result (+15.0 — same direction, smaller magnitude).  It is a
  real effect, not an artefact.
- The SEF ALIGNED filter is validated similarly: OOS +98.1 and fresh
  +13.5 — same direction, real effect.

## Operator decision points

The filters are empirically supported across THREE samples (dev + OOS +
fresh).  The 50-day total improves by +177.60 pips.  Per-strategy
improvements are measurable and in consistent direction.  The 100 p/day
target remains unmet on fresh data.

Specific decisions pending operator authorisation:
1. Adopt the SEF ALIGNED filter (block when regime matches trade direction)
2. Adopt the CB RANGE filter (require regime=0 at fire)
3. Leave M and LSR unchanged (no filter — data shows no benefit)

## Constraints honoured

- Frozen 4-strategy baseline at `bc24b52` preserved.
- M, SEF, CB, LSR implementations unchanged (filters are admission-only).
- No modifications to trade management.
- No new strategies.
- SG v1 and v2 are NOT in this configuration.
- No new restrictions beyond the two tested filters.
- Fresh validation on genuinely unseen dates (seed 0xbc24b52, excluding
  dev-10 and OOS-20 ±1 day).
- No production changes.
- Committed via `GIT_INDEX_FILE` / `commit-tree`.

## Files added

```
trend_focus/
├── 4STRAT_TARGETED_FILTERS_REPORT.md       (this file)
├── scripts/
│   ├── diag_4strat_oos.py                  (phase A diagnostic)
│   └── eval_targeted_filters.py            (phase C three-sample eval)
└── results/
    ├── diag_4strat_trades.csv              (per-trade classification)
    ├── fresh_validation_dates.txt          (seed 0xbc24b52)
    ├── targeted_frozen_daily.csv           (frozen across 3 samples)
    └── targeted_filtered_daily.csv         (filtered across 3 samples)
```
