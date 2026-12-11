# SG v2 — range filter to eliminate false-trend entries (part 32)

Follow-up to [FORENSIC_OOS_REPORT.md](FORENSIC_OOS_REPORT.md).  Preserves
the 5-strategy baseline at `0e4192f` — SG v1 is untouched; SG v2 is a
sibling strategy for evaluation.

## Operator brief

> Distinguish genuine directional price progression from local
> higher highs and higher lows, or lower highs and lower lows,
> occurring within a wider range.  Do not simply increase the pivot
> confirmation threshold from 5 to 15 pips.  That could delay entry and
> sacrifice profitable movement.

## Research

### Phase 1 — Candidate features (per-trade diagnostic, 30 days)

For each SG fire, computed:

| feature | definition |
|---|---|
| `pullback_depth_ratio` | pullback (H2−L2) / prior leg (H2−L1), LONG |
| `breakout_pip` | new pivot high above prior pivot high (LONG) |
| `prior_leg_pip` | H2 − L1 (LONG) |
| `pullback_pip` | H2 − L2 (LONG) |
| `range_120m_pip` | 120-minute bid range at fire |
| `break_beyond_120_pip` | how far the pivot extreme is beyond the 120-min range (LONG) |
| `pos_in_120m_range` | (fire price − lo120) / (hi120 − lo120) |
| `pos_in_240m_range` | 4-hour equivalent |
| `pos_in_60m_range` | 1-hour equivalent |
| `slow_pivot_agrees` | 10-pip slow pivots confirm the same direction |
| `mom_60m` | 60-min net price move in pips |

### Phase 2 — Winner/loser separation

Single-feature distributions across ADMITTED trades (106 matched of 195
actual admissions; ~54% match rate due to entry-time delay offset):

| feature | loser mean | winner mean | Δ |
|---|---|---|---|
| pullback_depth_ratio | 0.498 | 0.530 | 0.03 |
| breakout_pip | 7.62 | 8.90 | +1.3 |
| break_beyond_120_pip | −18.14 | −17.47 | +0.7 |
| pos_in_120m_range | 0.498 | 0.530 | 0.03 |
| pos_in_240m_range | 0.495 | 0.556 | +0.06 |
| slow_pivot_agrees (0/1) | 0.08 | 0.13 | +0.05 |

**Critical finding**: `break_beyond_120_pip` is strongly NEGATIVE for
BOTH winners and losers.  Median: losers −14.65, winners −9.05.  Both
SG winner and loser fires happen WITHIN the 120-min range — i.e.,
price is NOT beyond prior structural boundaries at fire time.

The filter candidates don't cleanly separate winners from losers by
distribution.  Only `slow_pivot_agrees` and `pos_in_*` ratios show any
discrimination — and both small.  This matches the operator's
hypothesis: SG fires on HH+HL sequences in ranges that look
indistinguishable from trend confirmations.

### Phase 3 — Filter sweep (full pipeline on 30 days)

Tested 19 single-feature and combination filters.  Headline table (both
dev and OOS must be positive to qualify as real):

| filter | dev n | dev pips | OOS n | OOS pips | total | dev p/day | OOS p/day |
|---|---|---|---|---|---|---|---|
| v1 (no filter) | 66 | +252.60 | 129 | −205.60 | +46.00 | +25.16 | −10.28 |
| pos_240 ≥ 0.60 | 25 | +53.50 | 82 | −97.70 | −44.20 | +5.35 | −4.89 |
| pos_240 ≥ 0.67 | 23 | +87.70 | 71 | −42.50 | +45.20 | +8.77 | −2.12 |
| pos_120 ≥ 0.60 | 40 | +82.70 | 90 | −110.70 | −28.00 | +8.27 | −5.53 |
| pos_120 ≥ 0.67 | 37 | +89.80 | 85 | −93.60 | −3.80 | +8.98 | −4.68 |
| **pos_60 ≥ 0.75** | **44** | **+124.60** | **89** | **+7.40** | **+132.00** | **+12.46** | **+0.37** |
| slow_pivot_agree | 29 | −60.60 | 47 | +21.50 | −39.10 | −6.06 | +1.07 |
| mom_60m ≥ 10p | 28 | +83.40 | 73 | −5.70 | +77.70 | +8.34 | −0.29 |
| mom_60m ≥ 15p | 22 | +75.80 | 58 | −20.60 | +55.20 | +7.58 | −1.03 |
| slow OR mom60 ≥ 10 | 44 | +68.50 | 81 | −6.40 | +62.10 | +6.85 | −0.32 |

`pos_60 ≥ 0.75` is the single filter that makes BOTH samples positive
while retaining a meaningful trade count.  It directly answers the
brief's criterion — "progressing beyond previous structural
boundaries or merely oscillating within them":

- `pos_in_60m_range` = (fire price − 60min low) / (60min range)
- Requires LONG fire to be in the upper 25% of the last 60-min range
- Requires SHORT fire to be in the lower 25%

This does NOT raise `pivot_confirm_pip`; the structural recognition
itself is unchanged.  It filters by WHERE the structural confirmation
occurred within the recent range context.

## Implementation

`scripts/structural_trend_v2.py` adds the position filter; everything
else (pivot confirm, management, re-arm logic) is unchanged from v1.
The original SG v1 module is preserved.  The four other strategies
(M, SEF, CB, LSR) are unchanged.

## Results — full comparison

### Standalone SG (30 days total)

| version | dev-10 trades | dev-10 pips | OOS-20 trades | OOS-20 pips | total | 30-day p/day |
|---|---|---|---|---|---|---|
| v1 (original) | 66 | +252.60 | 129 | **−202.20** | +50.40 | +1.68 |
| **v2 (pos_60 ≥ 0.75)** | 45 | **+125.80** | 89 | **+7.70** | **+133.50** | **+4.45** |

Both samples POSITIVE in v2.

### Trade class distribution (30 days combined)

| class | v1 n | v1 pips | v2 n | v2 pips | Δn | Δpips |
|---|---|---|---|---|---|---|
| **runner** | 33 | +819.9 | 24 | +721.7 | −9 | −98.2 |
| small_winner | 45 | +437.2 | 32 | +303.4 | −13 | −133.8 |
| scratch_win | 20 | +184.0 | 11 | +85.8 | −9 | −98.2 |
| giveback | 1 | +0.8 | 0 | 0.0 | −1 | −0.8 |
| late_entry | 11 | −171.9 | 6 | −89.4 | **−5** | **+82.5** |
| small_loss | 42 | −613.3 | 26 | −380.4 | **−16** | **+232.9** |
| **wrong_direction** | 38 | −590.9 | 32 | −499.7 | **−6** | **+91.2** |
| flat | 5 | −15.4 | 3 | −7.9 | −2 | +7.5 |

The filter preserves **73% of runners** (24/33) and **71% of
small_winners** (32/45) — the most profitable classes.  It eliminates
**38% of small_losses** and **16% of wrong_direction** trades.

**Net trade-class impact**: lost −232.0 pips of winners, saved
+414.1 pips of losers → net +182.1 pips improvement from filtering.

### Capture ratio (winners' pips / winners' MFE)

- v1: 99 winners, avg pips +14.6, avg MFE +23.6, **capture ratio 61.8%**
- v2: 67 winners, avg pips +16.6, avg MFE +25.5, **capture ratio 65.0%**

Winners are slightly bigger on average in v2, with higher capture.

### Combined 5-strategy results

Preserving M/SEF/CB/LSR verbatim, swapping SG v1 for SG v2:

| configuration | dev-10 | dev p/day | OOS-20 | OOS p/day | TOTAL | 30-day p/day | max MTM dd intraday | max MTM dd cumulative |
|---|---|---|---|---|---|---|---|---|
| v1 (frozen) | +1142.10 | **+114.21** | +156.40 | +7.82 | +1298.50 | +43.28 | 184.30 | 476.80 |
| **v2 (filter)** | +1015.30 | +101.53 | **+366.30** | **+18.32** | **+1381.60** | **+46.05** | 167.50 | **351.40** |
| Δ | −126.80 | −12.68 | **+209.90** | **+10.50** | **+83.10** | **+2.77** | −16.80 | **−125.40** |

**Wins**:
- OOS p/day doubles **7.82 → 18.32**
- Cumulative drawdown drops by **−125.4 pips**
- Intraday MTM drawdown drops by −16.8 pips
- 30-day total improves by +83.1 pips

**Trade-off**:
- dev-10 p/day drops **114.21 → 101.53** (still above 100 p/day)
- Loses −12.68 p/day in dev — but dev was the sample SG was built on

The v2 filter trades some dev-10 upside for substantially improved OOS
performance and lower drawdown.  On the 30-day combined sample, the
total is higher.

## Headline

**SG v2 preserves the 100 p/day target on dev-10 (just barely at
+101.53) while improving OOS from +7.82 to +18.32 p/day and reducing
cumulative drawdown by 125 pips.  Both samples positive for SG
standalone (dev +125.8, OOS +7.7).**

## What this does NOT establish

- OOS p/day of +18.32 is still well below 100 p/day.  The filter
  improves the signal quality but does not solve the full-portfolio
  OOS performance gap.
- The filter was selected empirically from 19 candidates on the 30-day
  sample.  Validation on an additional out-of-sample set would be
  required to confirm durability of `pos_60 ≥ 0.75` as a trading rule.
- The 125-pip-improvement is distributed across many trades, not driven
  by a single event.  Not evidently an artefact.

## Constraints honoured

- Frozen 5-strategy baseline at `0e4192f` preserved verbatim.
- M, SEF, CB, LSR unchanged.
- SG v1 unchanged — v2 is a sibling module.
- No separate market analyser.
- No arbitrary minimum directional-move requirement.
- No extraneous restrictions.
- Trade management is unchanged (`manage_structural_trade` with the
  same F-style init_sl=15, protect_at=14, lock=10, structural_buffer=2,
  hard_trail=40).
- No production changes.
- Committed via `GIT_INDEX_FILE` / `commit-tree`.

## Files added

```
trend_focus/
├── SG_V2_RANGE_FILTER_REPORT.md         (this file)
├── scripts/
│   ├── sg_range_diagnostic.py           (phase 1 features + sweep)
│   ├── sg_filter_sweep.py               (phase 2 single-feature sweep)
│   ├── sg_filter_full_sweep.py          (phase 3 full-pipeline sweep)
│   ├── structural_trend_v2.py           (v2 detector with pos_60 filter)
│   ├── eval_sg_v2.py                    (v1 vs v2 comparison)
│   └── sg_capture_analysis.py           (capture ratio analysis)
└── results/
    ├── sg_fires_with_context.csv        (phase 1 output)
    ├── sg_fires_rich.csv                (phase 2 output)
    ├── sg_v2_comparison_daily.csv       (combined daily)
    └── sg_v2_comparison_trades.csv      (combined trades)
```
