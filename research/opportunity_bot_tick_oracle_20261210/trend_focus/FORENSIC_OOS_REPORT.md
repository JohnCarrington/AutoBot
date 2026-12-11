# Forensic analysis of 20-day OOS underperformance (part 31)

Follow-up to [VALIDATION_REPORT.md](VALIDATION_REPORT.md).  Frozen
portfolio at commit `0e4192f`; no changes.

## Headline

OOS underperformance is driven by a **portfolio-wide collapse of
directional recognition accuracy**, not by reduced market opportunity,
parameter drift or new market regime.  The strategies fire on
structurally-similar setups to in-sample, but those setups FOLLOW
THROUGH less often in OOS.

Quantified below.

## Phase 1 — Market opportunity (ruled OUT as cause)

`scripts/forensic_oos.py` → `results/forensic_market_stats.csv`.

| metric | dev-10 mean | OOS-20 mean |
|---|---|---|
| Daily bid range (pips) | 92.8 | 84.8 |
| Median daily range | 79.8 | 75.9 |
| ≥20-pip zig-zag legs per day | 2.1 | 2.9 |
| Sum of leg magnitudes per day | 42.5 | 57.5 |

**OOS actually has MORE directional opportunity per day** (2.9 vs 2.1
legs; 57.5 vs 42.5 total pip-magnitude).  Reduced market opportunity is
NOT the cause.

## Phase 2 — Per-trade classification (the real driver)

Each trade classified by MFE / MAE / pips:
- `runner`:          pips > 10 AND MFE > 20 (clean winner that ran)
- `small_winner`:    pips > 5 AND MFE > 15
- `scratch_win`:     pips > 0 (small positive)
- `giveback`:        pips > 0 AND (MFE − pips) ≥ 8 (gave back profit)
- `late_entry`:      pips < −10 AND MFE ≥ 10 (right direction but entered late enough to lose)
- `small_loss`:      pips ∈ [−10, −5]
- `wrong_direction`: pips < −10 AND MFE < 5 (never went in trade direction)

### Portfolio-wide class totals

| class | dev-10 n | dev-10 pips | OOS-20 n | OOS-20 pips | Δn / dev day | Δn / OOS day |
|---|---|---|---|---|---|---|
| runner | 48 | +1665.7 | 70 | +2163.7 | 4.8/day | 3.5/day |
| small_winner | 40 | +386.8 | 65 | +625.4 | 4.0 | 3.25 |
| scratch_win | 7 | +57.7 | 9 | +56.8 | 0.7 | 0.45 |
| late_entry | 15 | −231.3 | 39 | −644.4 | 1.5 | 1.95 |
| small_loss | 28 | −420.9 | 46 | −689.3 | 2.8 | 2.30 |
| **wrong_direction** | **18** | **−286.7** | **78** | **−1350.3** | **1.8** | **3.90** |

### The critical shift

**Wrong-direction trades per day DOUBLED from 1.8 to 3.9.**  Their per-trade
cost is nearly identical across samples (avg MFE ~2 pips, avg MAE ~15
pips — stops at init_sl), but they occur ×2 as frequently.

Winners held up:
- dev: 95 winners / day-rate 9.5 / +2110p
- OOS: 144 winners / day-rate 7.2 / +2846p

Losers expanded:
- dev: 61 losers / day-rate 6.1 / −938.9p
- OOS: 163 losers / day-rate 8.2 / −2683.9p

### Per-strategy direction failure

| strategy | dev-10 wrong_dir | OOS-20 wrong_dir | OOS n total | OOS wrong% |
|---|---|---|---|---|
| M | 0 | 10 | 55 | 18% |
| SEF | 6 | 21 | 50 | **42%** |
| CB | 2 | 5 | 18 | 28% |
| LSR | 2 | 14 | 61 | 23% |
| **SG** | 8 | **28** | 129 | **22%** |

**M**: had ZERO wrong-direction in dev-10; OOS shows 10 wrong-direction
fires.  M's 30-pip-in-60-min trigger fired on breakouts that reversed
immediately in OOS.

**SEF**: wrong-direction rate rose from 25% to **42%**. OOS session
extremes produce more "fake retreats" that revert to new extremes.

**SG**: wrong-direction rate 12% dev → 22% OOS.  Phase 3 drills into why.

## Phase 3 — SG pivot-quality analysis

SG's HH/HL and LH/LL recognition is identifying GENUINE structural
sequences by the detector's own definition — the pivot amplitudes are
almost identical between samples.

Fire counts per day similar: dev 12.3/day, OOS 12.5/day.
Admitted per day: dev 6.6, OOS 6.45.

### Pivot amplitude distribution (pivot_confirm_pip = 5)

| direction | sample | HH/HL amp median | p25 | p75 |
|---|---|---|---|---|
| LONG | dev-10 | +5.3 (HH), +5.8 (HL) | +2.8 | +9.6 |
| LONG | OOS-20 | +4.9 (HH), +5.5 (HL) | +2.4 | +8.3 |
| SHORT | dev-10 | −5.5 (LH), −4.4 (LL) | — | — |
| SHORT | OOS-20 | −5.1 (LH), −5.4 (LL) | — | — |

**Pivot amplitudes are nearly identical between samples.**  The detector
is not firing on weaker structure in OOS — it is firing on the same
quality of structure.

### What this means

SG's HH/HL detector qualifies a setup by:
1. A new pivot high > the previous pivot high (even by 1 pip)
2. AND a new pivot low > the previous pivot low

In dev-10, 88% of SG trades followed through at least slightly (MFE ≥ 5).
In OOS-20, 78% follow through — **but 22% don't follow through at all**
(wrong_direction, MFE < 5).

The detector isn't distinguishing between:
- (a) A genuine trend where HH+HL is the first visible structural
  confirmation
- (b) A range where HH+HL occurs trivially because the latest swing
  happens to be 2-5 pips above the previous swing, but no sustained
  trend exists

Both (a) and (b) have the SAME pivot amplitudes in SG's data.  The
detector's criteria don't separate them.

### Per-day SG wrong_direction clustering

SG wrong-direction fires in OOS clustered on specific days:
- 2024-10-07: SG −106.5
- 2025-03-03: SG −53.9
- 2025-04-08: SG −40.6
- 2025-08-22: SG −45.3
- 2025-10-06: SG −60.9
- 2025-10-21: SG −46.5

These days had multiple SG fires in alternating directions as price
oscillated around a flat/ranging core.  The SG detector classifies each
HH+HL (or LH+LL) sequence as a trend confirmation; the subsequent
price action reveals that no trend existed, just mean-reversion.

## Phase 4 — LSR resilience

LSR dropped from +36.75 p/day (dev) to +14.44 p/day (OOS) — ×2.5
reduction, but ALL other strategies except CB dropped ×4 to ×∞.

### LSR class-breakdown

| class | dev-10 n | dev-10 pips | OOS-20 n | OOS-20 pips |
|---|---|---|---|---|
| runner | 6 | +401.5 | 17 | +628.1 |
| small_winner | 14 | +135.3 | 15 | +148.9 |
| wrong_direction | 2 | −36.7 | 14 | −252.3 |
| small_loss | 7 | −94.0 | 3 | −55.3 |

**LSR runner rate increased proportionally:** 6/32 = 19% dev → 17/61 =
28% OOS.  The detector finds MORE runners per trade.

Average runner size: dev +66.9 / OOS +36.9 pips.  Runners are smaller
in OOS, but there are more of them.

**Why LSR survived**: LSR fires at compressed-range extreme with
retreat.  The structural re-arm (requires rolling-window extreme moves
≥ R pips from last fired) ensures each fire is from a materially new
level.  When an LSR setup fails (wrong_direction, 23% of OOS trades),
the loss is capped at init_sl=18p.  When it succeeds, the moves are
real — because the compressed-range + retreat pattern persists as a
structural signature of market behaviour at local extremes.

Structural re-arm on R pips (= 15p) above/below prior-fire extreme means
LSR doesn't fire on marginal structure changes — only clear new
structural levels.

### Contrast with SG

- LSR: structural threshold = 15p (compression range R)
- SG: structural threshold = 5p (pivot confirm) with 0 progression

SG's 5p pivot threshold accepts "marginal HH/HL" that LSR would never
qualify.  This is why SG overfit while LSR generalised: **SG's
qualification threshold is below the market's noise floor in OOS.**

## Phase 5 — Drawdown reconciliation

Two metrics measure different things:

### Intraday MTM drawdown
Per-day peak-to-trough of total open-position equity DURING that day.
Measured at 60-second grid.  Each day has its own value; the
headline is the MAX across days.

| sample | max intraday MTM dd | on day |
|---|---|---|
| dev-10 | 128.10 pips | 2025-07-07 |
| OOS-20 | 184.30 pips | 2025-10-06 |

### Cumulative (day-close) MTM drawdown
Equity at day close = cumulative sum of day-net-pips.  Running peak,
running drawdown.  Headline is the MAX drawdown reached over the
replay.

| sample | max cumulative dd | at date | equity at trough | equity at peak |
|---|---|---|---|---|
| dev-10 | 30.10 pips | 2025-09-29 | +476.40 | +506.50 |
| OOS-20 | **476.80 pips** | 2025-05-30 | **−19.50** | +457.30 |

### Explanation of the dev-10 pair

- Max intraday dd (128.10p) is far larger than max cumulative dd (30.10p).
- This happened because dev-10 had **almost no losing streak at the
  day-close level** (only 3 losing days out of 10, each loss small).
  The one day with 128p of intraday MTM swing (2025-07-07) ended +84.8
  net pips — a profitable day with a deep intraday dip.
- Cumulative dd of 30.1 came from one day losing −30.1 (2025-09-29)
  from a peak that was later recovered.

### Explanation of the OOS-20 pair

- Max intraday dd (184.30p) on 2025-10-06 — that day lost −178.7 net.
- Max cumulative dd of 476.80 reached on 2025-05-30, when cumulative
  equity fell to −19.50 vs a peak of +457.30 reached on 2024-07-11.
- Between those two dates (10 months of trading days in OOS), the
  system had a cumulative losing streak of 476.80 pips.

**These two numbers are consistent — they measure different things.**
- Intraday 184.30 = worst single-day open-position swing
- Cumulative 476.80 = worst multi-day equity drawdown

Neither value contradicts the other.  Both derive from the daily and
trade logs committed with the validation report.

## Phase 6 — Portfolio-wide direction failure, by failure mode

### By strategy, OOS-20 pip-contribution attribution:

| strategy | OOS net | runner contribution | wrong_direction cost | late_entry cost |
|---|---|---|---|---|
| M | +46.7 | +541.2 | −263.5 | −169.1 |
| SEF | +53.2 | +411.1 | −323.3 | −120.9 |
| CB | −30.1 | +101.5 | −78.4 | −30.0 |
| LSR | +288.8 | +628.1 | −252.3 | −183.1 |
| SG | −202.2 | +481.8 | −432.8 | −141.3 |
| **total** | **+156.4** | **+2163.7** | **−1350.3** | **−644.4** |

Every strategy has strong runner contribution.  The runners alone
would produce roughly +2160 pips (144 p/day).  **The portfolio is
losing this profit to +78 wrong-direction trades and +39 late-entry
trades.**

If wrong-direction and late-entry counts had merely MATCHED the
in-sample rate (18+15=33 total over 10 days, scaled to 20 days = 66
total vs observed 117), the OOS total would be much closer to the
targeted rate.

## Diagnosis — the underlying causes

By the brief's categories:

1. **Reduced market opportunity**: NO — OOS has more legs per day.
2. **Incorrect directional recognition**: **YES — primary cause**.
   Wrong-direction trades doubled per-day.  SG and SEF most affected.
3. **Entries occurring too late**: YES — late-entry trades doubled.
   On trending OOS days, strategies entered after the first leg had
   already run.
4. **Trading ranging markets as though trending**: **YES, specifically SG**.
   SG's pivot_confirm_pip=5 accepts marginal HH/HL sequences that in
   ranging markets look identical to trend confirmations.  Confirmed
   by identical pivot-amplitude distributions in samples that produced
   wildly different outcomes.
5. **Premature exits**: NOT the primary cause.  Winner distribution is
   fine; runner rate is 3.5/day OOS vs 4.8/day dev — slightly lower
   but proportional to the shift in direction accuracy.
6. **Excessive profit giveback**: NO — only 2 giveback trades in each
   sample.
7. **Repeated losing entries during same movement**: Per-strategy
   single-unit admission prevents this within each strategy.  Across
   strategies, the common engine admits one concurrent trade per
   strategy, which is working as designed.

## Summary of causes

| cause | role | evidence |
|---|---|---|
| Direction misrecognition | PRIMARY | 78 OOS wrong-direction trades vs 18 in dev (×4.3); worst strategies SG (+20%p), SEF (+42%) |
| Late entries | CONTRIBUTING | 39 OOS late_entry trades vs 15 in dev (×2.6); −644.4 OOS pips lost on right-direction-wrong-timing |
| SG trading ranges as trends | SG-SPECIFIC | SG pivot_confirm_pip=5 admits marginal HH/HL sequences; identical pivot-amplitude distributions produce ×2 wrong-direction rate; trades 2024-10-07/2025-10-06 et al show SG firing alternately LONG and SHORT in flat markets |
| LSR resilience | POSITIVE | Structural re-arm on R=15p (3× SG's 5p) filters out marginal setups; LSR fires 15% as often as SG but with higher per-trade quality |

## What this does NOT establish

- The frozen portfolio parameters are not retuned or validated against
  the OOS sample in any way.
- No recommendation is made for modification.
- Operator instructed that improvements require explicit instruction.

## Constraints honoured

- No strategy modified.
- No parameters changed.
- No new restrictions.
- No new strategy.
- No production changes.
- Analysis uses the same tick cache; no re-download.
- Committed via `GIT_INDEX_FILE` / `commit-tree`.

## Files added

```
trend_focus/
├── FORENSIC_OOS_REPORT.md                 (this file)
├── scripts/
│   └── forensic_oos.py                    (phases 1-4 analysis)
└── results/
    ├── forensic_market_stats.csv          (phase 1 output)
    ├── forensic_trades_dev-10.csv         (phase 2 classified trades)
    ├── forensic_trades_OOS-20.csv
    └── forensic_sg_pivots.csv             (phase 3 output)
```
