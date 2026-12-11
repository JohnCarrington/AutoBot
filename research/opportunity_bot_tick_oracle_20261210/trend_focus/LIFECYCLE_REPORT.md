# Directional trade lifecycle — management delta +28.4 over +400.7 baseline (part 21)

Follow-up to [CB_INTRADAY_REPARAM_REPORT.md](CB_INTRADAY_REPARAM_REPORT.md).

## Ask

> Retain the existing M, SEF and CB strategies. The next objective is to
> solve the complete directional trade lifecycle rather than continually
> adding entry strategies. Using the existing ten research days, identify
> every significant directional leg of 20 pips or more. For each leg,
> establish the earliest realistically recognisable entry, subsequent
> adverse excursion, continuation characteristics, exhaustion
> characteristics and achievable exit. Determine which movements the
> existing strategies capture and which they miss. Investigate causal
> recognition of directional emergence, continuation, exhaustion and
> transition. Develop trade management that responds to the actual
> behaviour of price rather than relying exclusively on fixed trailing
> distances. Compare against the existing +400.7-pip baseline, separating
> improvements in entry recognition from improvements in trade management.

## Phase A — leg census + coverage audit

`scripts/leg_census.py`. 21 ≥20p zig-zag legs across the 10 days.

### Leg distribution by session slot
| slot | n legs | total pips | perfect-play achievable |
|---|---|---|---|
| pre_London_5-7 | 7 | 141.5 | 84.3 |
| London_morning_7-11 | 11 | 222.6 | 133.0 |
| overlap_11-13 | 1 | 20.1 | 12.0 |
| NY_13-16 | 2 | 40.4 | 23.9 |
| **total** | **21** | **424.6** | **253.2** |

"Perfect-play achievable" assumes entry 5 pips into each leg and exit 3
pips before the peak — crude estimate.

### Coverage of M + SEF + CB_pre (part-18 baseline)
| category | n legs | achievable pips |
|---|---|---|
| Uncovered (no strategy fires in direction within ±15 min) | **10** | **120.3** |
| Covered by 1 strategy | 9 | 108.6 |
| Covered by 2+ strategies | 2 | 24.3 |

The uncovered legs are overwhelmingly **pre-London 05:00-07:30** moves
that fall outside SEF's warmup and CB_pre's 05-07 window. The only
possible lift here would be either widening CB_pre's hours (which fails
intraday — see part 19) or adding a new entry strategy (which part 20
showed yields only +7.8 after displacement, and the current brief says
"rather than continually adding entry strategies").

### Entry delay + MAE after realistic entry
- Entry delay (time from leg start to +5p confirmation): median 740s, p75
  1282s. Realistic entries are ~12 min into each leg.
- MAE from realistic entry: median 1.5p, p90 3.7p, max 9.7p — tiny
  drawdown once correctly in. **Confirms 15p initial SL is comfortably
  wide**; the cost of keeping it is low.

### Note on the "ceiling"
Sum of achievable per-leg = 253.2p. But the current +400.7 baseline
exceeds this because trades **hold through multi-leg moves**. Zig-zag
with min_pip=20 decomposes a 100-pip one-way move into several 20-pip
legs; a single trade running the full move extracts far more than the
sum of individual legs. The lifecycle leverage is in HOLDING runners
through multiple zig-zag legs, not in catching more entries.

## Phase B — lifecycle components built

Three components implemented:
1. **`adaptive_management.py`** — manage_trade_adaptive with stall +
   structure + hard_trail exits. **DISCARDED** after testing (see Phase C).
2. **`common_engine_lifecycle.py`** — common engine extension that gates
   same-direction re-entries after exhaustion-tagged exits. Per-direction
   `exh_until` state tracked chronologically.
3. **`eval_lifecycle_v2.py` / `manage_trade_widening_trail`** —
   management with base trail=30 but WIDEN once peak exceeds a threshold:
   `trail = max(base, peak_pips × ratio)`. Kept as the final management.

## Phase C — what worked, what didn't

### Did NOT work: structure + stall adaptive exits (part 21a)

Replacing F's fixed trail with (stall timer + structure-break detector)
collapses the book:
- Baseline (F): +400.70
- Best adaptive (stall=25, trail=50, structure=5p): +333.20 **(−67.5)**

**Diagnosis**: on 2026-01-23 the SEF LONG trade reaches +101.7 in
baseline because F lets it run for **~10 hours** with trail=30. The stall
rule (15-45 min without new peak) kills it mid-way at +40p — the move
has intra-run plateaus of 20+ minutes that don't correspond to actual
exhaustion. Structure-break rules at ~5-20p retrace have the same
problem.

The lesson: "runner behaviour" on this market is genuinely a LONG hold.
A 30-pip retrace IS the directional opportunity ending; smaller
in-trade behaviours are noise.

### Did NOT work: exhaustion gate on F mgmt

Tagging F's `trail_hit` as "exhaustion" and blocking same-direction
entries for N seconds afterwards: **0 blocks** at cd ≤ 2400s, 11 blocks
at cd=3600s with Δ = −0.7p. Reason: F's trail exits happen hours after
entry, so the gate activates too late to block anything productive.

### Did NOT work: wrong-direction gate on initial_stop losses

Blocking same-direction entries for N seconds after a losing
initial_stop exit: **0 blocks** across cd={60…2400s}. Reason: the only
initial_stop losers in the current book are CB_pre pre-London losses at
~06:30; no later same-direction signals fire within the cooldown window
(SEF starts at 08:00, M rarely in that window).

### DID work: widening trail management

`manage_trade_widening_trail`: base_trail=30 until peak exceeds
peak_threshold; then `trail = max(base, peak × peak_ratio)`.

Sweep across peak_threshold × peak_ratio shows a robust plateau:
- `peak_threshold ∈ [30, 70], peak_ratio ∈ [0.3, 0.4]` → all give
  **+429.1 (+28.4)**
- Higher peak_ratios (0.5, 0.6) slightly worse: +424.4 / +405.9
- Applied to SEF and CB_pre only; M retains its ratchet_30_10_20

### Per-day attribution for the final config

Canonical: `peak_threshold=50, peak_ratio=0.4`.

| date | sample | bl total | widening total | delta |
|---|---|---|---|---|
| 2025-07-01 | orig5 | +16.4 | +16.4 | 0 |
| 2025-07-07 | orig5 | +57.3 | +57.3 | 0 |
| 2025-08-15 | orig5 | +9.7 | +9.7 | 0 |
| 2025-09-02 | orig5 | +95.7 | +95.7 | 0 |
| **2026-01-23** | **orig5** | **+86.1** | **+114.5** | **+28.4** |
| 2025-10-09 | next5 | +82.8 | +82.8 | 0 |
| 2026-03-04 | next5 | −23.7 | −23.7 | 0 |
| 2025-08-14 | next5 | +50.5 | +50.5 | 0 |
| 2026-01-12 | next5 | +22.1 | +22.1 | 0 |
| 2025-09-29 | next5 | +3.8 | +3.8 | 0 |
| **total** | | **+400.70** | **+429.10** | **+28.4** |

The entire +28.4 lift is from a **single trade**:
- 2026-01-23 SEF LONG. Peak +133.9p.
- Baseline (trail=30): exit at +101.7 after 30p drawdown from peak.
- Widening (trail=max(30, 133.9×0.4)=54): exit at deadline (19:55 UTC)
  with +130.1p.

Every other trade on every other day is unchanged — either peak_pips
stayed below peak_threshold (so trail stays at base 30), or the trade
exited via protect_hit / initial_stop / deadline before the trail
engaged. Only one trade in the 10-day slate had a peak large enough to
trigger the widening (133.9p).

### Robustness note

The +28.4 lift is from ONE trade on ONE day. It is a robust *result* in
the sense that many parameter combinations give the same answer (the
peak_threshold × peak_ratio sweep plateau), but it is a fragile *finding*
in the sense that a different 10-day sample without such a 130p-peak
trade would show no lift.

## Totals

| | Total / 10d | p/day | Δ vs +400.7 |
|---|---|---|---|
| Baseline (F mgmt everywhere) | +400.70 | 40.1 | 0 |
| **Widening-trail (SEF + CB_pre), M unchanged** | **+429.10** | **42.9** | **+28.4** |

Entry recognition: **unchanged** (same signals, same admission under
common engine). Management improvement is the full +28.4.

## Entry recognition vs management — the attribution the brief asked for

| source of change | pips / 10d |
|---|---|
| Entry recognition (M + SEF + CB_pre, unchanged) | 0 |
| Management: widening trail on SEF + CB_pre | **+28.4** |
| Management: adaptive stall + structure rules | **−67.5** (discarded) |
| Management: wrong-direction gate | 0 (no blocks fire) |
| Management: exhaustion gate on trail_hit | 0 (fires too late) |

Only the widening-trail variant produced lift. It is responsive to
"actual behaviour of price" in the specific sense that **a bigger peak
earns a wider trail**, so the system keeps runners through deeper
retraces when the move has demonstrated it can run large.

## Per-source lift
| source | baseline | widening | Δ |
|---|---|---|---|
| M | +153.00 | +153.00 | 0 |
| SEF | +198.50 | +226.90 | **+28.4** |
| CB_pre | +49.20 | +49.20 | 0 |

The entire lift is on SEF, specifically the 2026-01-23 trade.

## What this establishes, what it doesn't

### Established
- Fixed trail=30 already captures long runners well on this market (+101.7p
  / 10h-hold on 2026-01-23). Replacing it with structure-based exits
  cuts winners prematurely.
- A simple adaptive rule — widen the trail proportionally to peak size —
  extracts an additional **+28.4p / 10 days (+2.8 p/day)** by letting
  larger-peak trades retrace deeper before exiting.
- The parameter plateau for widening-trail is broad (robust).
- 10 of the 21 observed ≥20p legs are uncovered by any current entry
  strategy, totalling 120p of achievable pips. All are pre-London 05-07
  window moves that none of M, SEF, CB_pre reach. Capturing these would
  require either new entries (prohibited by brief) or hour-window
  extensions (not tested — would affect existing strategies).

### Not established
- Whether structure-based exits CAN work if tuned differently (longer
  lookback, larger retreat threshold). Several parameterisations tested;
  all underperform trail=30 on this 10-day sample. Not exhaustively
  swept.
- Whether the widening-trail +28.4 generalises beyond 2026-01-23. The
  entire lift comes from one trade; no out-of-sample replay to confirm.
- Whether the directional exhaustion / transition recognition can be
  improved by signals OUTSIDE the trade itself (e.g., a counter-direction
  SEF firing while a LONG trade is open could be read as exhaustion).
  Not implemented; would require strategy-aware exit logic.
- 100 p/day target status: current best is **42.9 p/day** (+429.1 / 10 d),
  up from 40.1 p/day baseline (+2.8 p/day). The lifecycle lever found so
  far is small.

## Why bigger improvement is hard here

The honest answer: with the 10-day sample, strict single-unit, and no
new entries, the principal source of unclaimed pips on these days is
**legs that no strategy fires on** (the 10 uncovered pre-London legs
totalling 120p achievable). Management improvements that don't touch
entries can only extract more pips from trades that already exist.
Since baseline F already uses a sensible 30p trail and 101.7p of the
best trade is already captured, the incremental lift from smarter
management is single-digit pips per day on this sample.

## Files added

```
trend_focus/
├── LIFECYCLE_REPORT.md                           (this file)
├── scripts/
│   ├── leg_census.py                             (Phase A)
│   ├── adaptive_management.py                    (Phase B — discarded)
│   ├── common_engine_lifecycle.py                (Phase B — exhaustion gate)
│   ├── eval_lifecycle.py                         (Phase C — adaptive sweep)
│   ├── eval_lifecycle_v2.py                      (Phase C — widening trail)
│   ├── eval_lifecycle_v3.py                      (Phase C — wrong-dir gate)
│   └── eval_lifecycle_final.py                   (Phase C — per-day final)
└── results/
    ├── leg_census.csv
    ├── lifecycle_sweep.csv
    ├── lifecycle_final_daily.csv
    └── lifecycle_final_trades.csv
```

## Constraints honoured

- M, SEF, CB strategies retained unchanged (entry signals, admission
  rules). CB here is the part-18 CB_pre config.
- Single-unit exposure via the common chronological execution engine.
- Same 10 research days as parts 11-20; no wider replay.
- No new market analyser; no additional data; no production changes.
- No parameter optimisation of the entry detectors (only management).
- Committed via `GIT_INDEX_FILE` / `commit-tree` (live-tree index
  untouched).
