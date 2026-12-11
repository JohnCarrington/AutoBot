# Market-level trend filter — three-configuration comparison (part 33)

Follow-up to [SG_V2_RANGE_FILTER_REPORT.md](SG_V2_RANGE_FILTER_REPORT.md).
Preserves the frozen 5-strategy baseline at `0e4192f` — M, SEF, CB, LSR,
SG v1 are untouched; this part adds a separate module
(`market_trend_filter.py`) that gates signal ADMISSION.

## Strategy classification (per operator brief)

The filter should only gate TREND-FOLLOWING strategies.  Reviewing
original definitions:

| strategy | nature | gate by trend filter? |
|---|---|---|
| **M** (30p-in-60min momentum) | trend-following | **YES** |
| **SEF** (session-extreme fakeout, retreat K pips) | counter-trend / mean-reversion | NO — fades extremes |
| **CB** (compression breakout above hi+B) | directional breakout | **YES** |
| **LSR** (rolling-window extreme reversal) | counter-trend / mean-reversion | NO — local reversal |
| **SG** (HH+HL / LH+LL structure) | trend-following | **YES** |

Three trend-followers are gated; SEF and LSR left operational.

## Market trend filter design

`scripts/market_trend_filter.py` — single causal regime classifier.

### Mechanism
1. Maintain "slow" pivots with `pivot_confirm_pip = 10` (coarser than
   SG's 5p — structural rather than tactical).
2. At each tick, regime ∈ {−1, 0, +1}:
   - **+1 (BULLISH)**: `slow_pivot_highs[-1] > [-2]` AND `slow_pivot_lows[-1] > [-2]`
   - **−1 (BEARISH)**: `slow_pivot_highs[-1] < [-2]` AND `slow_pivot_lows[-1] < [-2]`
   - **0 (RANGING)**: structural ordering is inconsistent, or fewer than
     2 slow pivots formed yet
3. Regime updates only at pivot confirmations; persists between
   confirmations.  Transitions through 0 (RANGING) whenever ordering
   becomes inconsistent.

### Causality
At tick `i`, the regime depends only on `bid[0..i]` and pivots confirmed
at ticks ≤ `i`.  No look-ahead.  No end-of-day reclassification.

### Gating
`allow(sign, regime_at_fire)`: trend-follower signal admitted only if
regime matches sign.  Ranging regime (0) blocks BOTH directions.

### Regime behaviour (sample)
On three dev-10 days the filter reports ~10-14 regime changes per day,
with regime split approximately 15-25% BULLISH, 25-35% BEARISH, 50-55%
RANGING.  The market is routinely in one of these three states for
minutes-to-hours and transitions throughout the day.

## Three configurations compared

All configurations run through the frozen trade-management and
per-strategy-single-unit + cross-strategy-concurrent admission:

- **v1**: Original 5-strategy portfolio (SG v1, no additional filter).
- **v2**: Portfolio with SG v2 pos_in_60m_range filter (from part 32).
- **mkt**: Portfolio with market trend filter gating M, CB, SG v1.
  SEF and LSR unrestricted.

## Aggregate results (10 dev + 20 OOS = 30 days)

| metric | v1 | v2 | mkt |
|---|---|---|---|
| dev-10 total pips | +1142.10 | +1015.30 | +651.30 |
| **dev p/day** | **+114.21** | +101.53 | +65.13 |
| OOS-20 total pips | +156.40 | +366.30 | +459.20 |
| **OOS p/day** | +7.82 | +18.32 | **+22.96** |
| **30-day total** | +1298.50 | **+1381.60** | +1110.50 |
| 30-day p/day | +43.28 | +46.05 | +37.02 |
| Max intraday MTM dd | 184.30 | 167.50 | 189.70 |
| **Max cumulative MTM dd** | 476.80 | 351.40 | **168.80** |

### Interpretation

- **v1**: highest dev performance; collapses OOS; largest drawdown
- **v2**: best 30-day total; moderate drawdown; both samples positive
- **mkt**: best OOS p/day (+22.96, nearly 3× v1); best cumulative
  drawdown (−65% vs v1); but dev p/day halves

### Per-strategy contributions

| strategy | v1 trades / pips | v2 trades / pips | mkt trades / pips |
|---|---|---|---|
| M | 90 / +315.70 | 90 / +315.70 | **56 / +184.70** |
| SEF | 74 / +257.00 | 74 / +257.00 | 74 / +257.00 |
| CB | 28 / +19.10 | 28 / +19.10 | **6 / +0.10** |
| LSR | 93 / +656.30 | 93 / +656.30 | 93 / +656.30 |
| SG | 195 / +50.40 | 134 / +133.50 | **66 / +12.40** |

Notable individual effects of the market filter:
- **M**: trades down 90 → 56 (−38%); dev contribution halves (+269 → +77.8)
  BUT **OOS contribution more than doubles (+46.7 → +106.9)**.  The
  filter prevents OOS counter-trend M fires.
- **CB**: trades down 28 → 6 (−79%); CB_pre signals are mostly in
  pre-London where the market filter has few confirmed slow pivots →
  regime often undefined (RANGING) → most CB blocked.
- **SG**: trades down 195 → 66 (−66%); dev contribution turns slightly
  NEGATIVE (−35.8); OOS modestly positive (+48.2).

## Blocked-trade analysis

The filter blocked 238 trend-follower signals across 30 days.
Matching to v1 trades to see what they WOULD have earned:

| block type | count | pips |
|---|---|---|
| Profitable trades blocked (would-be winners lost) | 114 | **+1944.40** |
| Losing trades blocked (losses prevented) | 124 | −1832.60 |
| **Net if blocks hadn't fired** | | **−111.80** |

Per-strategy:
- M: 26 wins (+625.3) / 29 losses (−448.3) blocked
- CB: 11 wins (+214.7) / 10 losses (−154.1) blocked
- SG: 77 wins (+1104.4) / 85 losses (−1230.2) blocked

The filter blocks roughly 50/50 wins vs losses on trade count — not
dramatically better than random.  On SG specifically, net block is
+125.8p (losses saved > winners lost by a slim margin).  On M and CB,
winners blocked > losses saved.

## Trend recognition delay

Measured against ground-truth zig-zag ≥20-pip legs (78 total across 30
days):

| metric | value |
|---|---|
| Legs recognized by filter (regime matched direction before leg end) | 35 / 78 (45%) |
| Legs never recognized within leg window | 43 (55%) |
| Among recognized, median delay from leg start | **618 s (~10 min)** |
| Mean delay | 3230 s (~54 min) |
| p75 delay | 6435 s (~107 min) |

**The filter misses the first half of most ≥20-pip legs.** With
`pivot_confirm_pip = 10`, a pivot can only confirm after a 10-pip
retrace, which for most legs occurs mid-way through the leg's run.
Legs that run straight without 10-pip retrace never trigger pivot
confirmation during the leg and are classified RANGING the entire time.

This matches the trade-level result: the filter blocks genuine trend
moves it hasn't yet recognized.

## Summary by operator's success criteria

| criterion | v1 | v2 | mkt |
|---|---|---|---|
| Daily p/day (30d) | 43.3 | **46.1** | 37.0 |
| Both samples positive | NO (OOS +7.8 but was −202 on SG) | YES | YES |
| OOS p/day | 7.8 | 18.3 | **23.0** |
| Max cumulative drawdown | 476.8 | 351.4 | **168.8** |
| 100 p/day dev preserved | YES (114) | marginal (102) | NO (65) |
| Strategies left operational | all 5 | all 5 | **SEF, LSR unrestricted; M/CB/SG filtered** |

## Verdict

- **v2 (pos_in_60m filter)** is the best 30-day total result (+1381.60)
  and preserves dev's 100 p/day margin.
- **mkt (market trend filter)** gives the BEST OOS result and the
  LOWEST drawdown, at the cost of significant dev underperformance.
- The two filters address different problems: v2 filters marginal SG
  entries; mkt filters all trend-follower entries in ranging regimes.
- The filters are complementary in principle — combining both was NOT
  tested here (operator asked for independent measurement).  A
  combined `v2 + mkt` config is a natural next experiment if the
  operator decides.

### What this does NOT establish

- `pivot_confirm_pip = 10` for the market filter was a default
  research choice, not optimised.  Smaller confirms would reduce
  recognition delay but add noise.
- The filter's recognition delay (median 10 min, mean 54 min) means it
  structurally cannot capture short or sharp trends.
- Blocked-trade analysis shows the filter is roughly break-even on
  blocking wins vs losses — the drawdown improvement comes more from
  REDUCING EXPOSURE than from selecting better trades.

## Constraints honoured

- Frozen 5-strategy baseline at `0e4192f` preserved.
- M, SEF, CB, LSR, SG v1 implementations unchanged.
- No modifications to trade management.
- No new strategies.
- `market_trend_filter.py` is a sibling module gating admission; it
  does not alter strategy recognition.
- No production changes.
- Same 30 research days.
- Committed via `GIT_INDEX_FILE` / `commit-tree`.

## Files added

```
trend_focus/
├── MARKET_TREND_FILTER_REPORT.md         (this file)
├── scripts/
│   ├── market_trend_filter.py            (regime classifier)
│   └── eval_market_trend_filter.py       (three-config comparison)
└── results/
    ├── trend_filter_daily.csv            (per-day per-config)
    ├── trend_filter_blocked.csv          (all blocked signals)
    ├── trend_filter_blocked_matched.csv  (blocked → v1 outcome)
    └── trend_filter_recog_delay.csv      (per-leg recognition delay)
```
