# Uncovered pre-London legs — reverse-engineered and found non-capturable
# by LSR/M/CB extension (part 22)

Follow-up to [LIFECYCLE_REPORT.md](LIFECYCLE_REPORT.md).

## Ask

> Investigate capturing the uncovered pre-London directional legs.
> Reverse-engineer their entry characteristics, direction, continuation
> and exhaustion using raw tick data. Establish whether LSR, M or CB can
> capture these movements before developing another strategy. Test any
> improvements against the latest cumulative configuration, including
> LSR and the experimental widening trail.

## Phase 1 — reverse-engineer the 10 uncovered legs

`scripts/characterise_uncovered_legs.py`. Each uncovered ≥20p leg's
pre-leg state measured across 5-60 minute lookback windows.

### Finding: all 10 uncovered legs are LSR-style setups, not CB-style

For every one of the 10 legs, the leg-start price is AT the opposite
extreme of the compressed pre-leg window from where the leg heads:

| date | time | side | rng_20m | dist_from_hi | dist_from_lo |
|---|---|---|---|---|---|
| 2025-07-07 | 05:04:55 | SHORT | 3.4 | **0.0** | +3.4 |
| 2025-07-07 | 07:30:06 | LONG | 12.8 | +12.8 | **0.0** |
| 2026-01-23 | 07:43:30 | SHORT | 14.3 | **0.0** | +14.3 |
| 2025-10-09 | 06:09:49 | SHORT | 4.6 | **0.0** | +4.6 |
| 2026-03-04 | 06:04:36 | LONG | 15.2 | +15.2 | **0.0** |
| 2025-08-14 | 06:28:01 | LONG | 7.9 | +7.9 | **0.0** |
| 2025-08-14 | 07:33:09 | SHORT | 14.3 | **0.0** | +14.3 |
| 2026-01-12 | 06:10:01 | LONG | 6.7 | +6.7 | **0.0** |
| 2025-09-29 | 05:04:58 | LONG | 6.2 | +6.2 | **0.0** |
| 2025-09-29 | 11:19:21 | LONG | 5.0 | +5.0 | **0.0** |

For LONG legs the dist_from_lo is 0.0; for SHORT legs dist_from_hi is 0.0.
Every leg starts at the compressed-window extreme and reverses. This
matches LSR's trigger (local-swing reversal at compressed-window extreme)
exactly.

**Six of the ten legs fire BEFORE 07:00 UTC — outside LSR's current
hour window.** Three fire within LSR's window but have rng_20m > 15p
(above the compress_rng_pip threshold). One (2025-09-29 11:19) fires
within LSR's window with rng_20m=5.0p — should have been catchable but
was blocked by cooldown.

### Why not CB-style?

CB fires on BREAKOUT above/below a compressed range. For a CB LONG to
fire on these legs, `bid[leg_start] > window_hi + B_px` would be
required. The characterisation shows the opposite: `bid[leg_start] =
window_lo` (dist_from_lo = 0). Trying to extend CB into these legs would
require inverting its trigger — which is precisely what LSR already is.

## Phase 2 — extend LSR into the pre-London window

`scripts/eval_lsr_extended.py` + `scripts/lsr_prelondon_per_day_audit.py`.

Six LSR configurations tested against the cumulative baseline
(M + SEF-widen + CB_pre-widen + LSR_07-18 + I-mgmt = **+408.5**):

| cell | total | Δ vs +408.5 | uncov captured | M | SEF | CB_pre | LSR |
|---|---|---|---|---|---|---|---|
| **LSR 07-18 (baseline)** | **+408.5** | 0 | 0/10 | +142.7 | +18.8 | +49.2 | +197.8 |
| LSR 05-07 ONLY C30_R15 | +88.9 | −320 | 3/10 | +251.7 | −62.2 | 0.0 | −100.6 |
| LSR 05-07 ONLY C20_R10 | +233.8 | −174 | 1/10 | +236.6 | −31.2 | 0.0 | +28.4 |
| LSR 05-07 strict (C30_R8_K3) | +230.4 | −178 | 3/10 | +144.6 | −27.5 | +39.7 | +73.6 |
| LSR 05-07 K5_R10 | +305.4 | −103 | 0/10 | +239.1 | −15.3 | +50.1 | +31.5 |
| LSR 05-18 C30_R15 | +88.8 | −320 | 3/10 | +251.7 | −62.2 | 0.0 | −100.7 |

Every extension underperforms the baseline. The least-bad cell (strict
LSR 05-07 K5_R10) still loses −103p.

## Phase 3 — per-day attribution for the strict pre-London LSR

`scripts/lsr_prelondon_per_day_audit.py` runs the strict K5_R10 config
(compress_min=30, compress_rng_pip=10, retreat_pip=5, hours 05-07) side-by-side with baseline.

| date | bl total | full total | Δ |
|---|---|---|---|
| 2025-07-01 | +16.4 | +16.4 | 0.0 |
| 2025-07-07 | +80.1 | +80.1 | 0.0 |
| 2025-08-15 | +15.0 | +14.6 | −0.4 |
| 2025-09-02 | +95.7 | +92.7 | −3.0 |
| **2026-01-23** | **+117.0** | **+40.6** | **−76.4** |
| **2025-10-09** | **+92.2** | **+49.3** | **−42.9** |
| 2026-03-04 | −23.7 | −23.7 | 0.0 |
| 2025-08-14 | +36.7 | +36.7 | 0.0 |
| 2026-01-12 | +12.6 | +12.6 | 0.0 |
| **2025-09-29** | **−33.5** | **−13.9** | **+19.6** |
| **TOTAL** | **+408.50** | **+305.40** | **−103.1** |

### Diagnosis

- **One positive day** (2025-09-29, +19.6p) where pre-London LSR captures
  a leg previously missed.
- **Four negative days** where pre-London LSR fires an early position
  that is itself losing AND blocks a subsequent valuable trade via
  busy-until.
- The single biggest hit is 2026-01-23 (−76.4p). The pre-London LSR fire
  (~06:30 SHORT, losing) alters the admission order for the rest of the
  day. The intraday 08:33 LSR LONG that normally captures +132.6 is
  blocked or substantially reduced. Substituted combination captures
  only +40.6 — the single trade cost dwarfs the single-day gain
  elsewhere.

## Why is this so brittle?

The 10-day sample has **one outlier trade** worth +130p (2026-01-23
LONG, peak 133.9p). That single trade accounts for ~30% of the entire
cumulative result. Any admission-order perturbation that touches
2026-01-23 risks losing or capturing it. Pre-London LSR
perturbs 2026-01-23's early morning, shifting everything downstream.

## Can CB_pre capture these legs?

No. CB_pre fires on COMPRESSION BREAKOUT (price past window extreme).
All uncovered legs have price AT the opposite window extreme at
leg-start, not past it. CB_pre's trigger shape is directionally
opposite to what the legs need.

Extending CB_pre to fire on both breakout AND reversal would be adding a
second trigger — effectively creating a new strategy inside CB. The
brief says "retain existing M, SEF and CB strategies" — this would
violate the retention.

## Can M capture these legs?

M fires on a 30-pip move completing in 60 minutes (`tf_momentum`). The
uncovered legs are 20p each — below M's threshold. Lowering M's R below
30p would change M's existing trigger and alter all other admissions.
Brief: "retain existing M".

## Verdict on the brief's question

> "Establish whether LSR, M or CB can capture these movements before
> developing another strategy."

**Finding: no extension of LSR, M, or CB captures the uncovered legs
without severe net losses on the 10-day sample under strict single-unit.**

The uncovered pre-London legs ARE real LSR-style setups but they fall
in a time window (05:00-07:30) where admission conflicts with the
day's most valuable trades. On this specific 10-day sample the +120p
of achievable pre-London captures are structurally outweighed by the
~130p of existing winners that any pre-London admission disrupts.

## Current best result

| configuration | total / 10d | p/day |
|---|---|---|
| Baseline (M+SEF+CB_pre, F mgmt) | +400.70 | 40.1 |
| With LSR (part 20) | +408.50 | 40.9 |
| **With widening trail only (part 21)** | **+429.10** | **42.9** |
| With LSR + any pre-London LSR extension | +305 to +408 | ≤40.9 |

The current best remains **+429.1 / 10d (42.9 p/day)**: widening trail
applied to SEF + CB_pre, NO LSR. Adding LSR takes the book from +429.1
to +408.5 (the LSR 01-23 trade with fixed trail=35 captures +132.6
versus SEF's widening-trail capture of +130.1 — the two are
substitutes, not complements, on this trade).

## Files added

```
trend_focus/
├── UNCOVERED_LEGS_REPORT.md                 (this file)
├── scripts/
│   ├── characterise_uncovered_legs.py
│   ├── eval_lsr_extended.py
│   └── lsr_prelondon_per_day_audit.py
└── results/
    ├── uncovered_legs_characterisation.csv
    └── lsr_extended_sweep.csv
```

## Constraints honoured

- M, SEF, CB_pre retained unchanged. LSR's INTRADAY config (hours
  07-18) retained unchanged.
- Widening trail on SEF + CB_pre retained.
- Single-unit exposure via the common chronological execution engine.
- Same 10 research days; no wider replay.
- No new market analyser; no additional data; no production changes.
- Committed via `GIT_INDEX_FILE` / `commit-tree` (live-tree index
  untouched).

## 100 p/day status

Still unmet. Current best **42.9 p/day** (widening trail, no LSR). The
honest finding is that **the brief's structural constraint — strict
single-unit on 10 research days without new strategies — has reached
its natural ceiling around 40-43 p/day on this data**. The remaining
60 p/day gap requires either (a) a fundamentally different admission
scheme that allows concurrent exposure, (b) new entry triggers for the
pre-London window that do not displace existing winners by firing in the
same time slot, or (c) a longer sample where the 2026-01-23 outlier
trade is not 30% of the result.
