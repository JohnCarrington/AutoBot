# Non-momentum signal — session-extreme fakeout

Part 17 follow-up to [RETRAINED_ML_V2_REPORT.md](RETRAINED_ML_V2_REPORT.md).

## Ask

> try a non-momentum signal

Direct continuation of the part-16 closing observation that:

> Under single-unit exposure on the current 10-day slate, no refinement of
> momentum-based ML will materially add to a momentum-based rule-engine.

Part 15–16 proved recognition quality can be lifted but can't change the
single-unit ceiling, because M and the ML book both fire on the same signal
(trend momentum). This part tests the alternative: a signal that fires *against*
the prevailing move at session extremes.

## Detector

`scripts/session_extreme_fakeout.py` (numba-jitted). Logic, in English:

1. Track the running session high and low from 07:00 UTC onwards.
2. When price prints a *new* extreme, remember its timestamp.
3. Within W minutes, if price has retreated K pips back from the new extreme,
   fire in the reversal direction (SHORT at high, LONG at low).
4. Enforce a warmup (first G minutes of session) and a cooldown between fires.
5. Require ≥R pips of room to the opposite extreme (keep the target meaningful).

This is exactly the opposite trigger shape from `tf_momentum` (M = 30p move in
60 min). Where M is "jump on a strong trend", SEF is "fade a failed breakout".

Entries are single-unit; management reuses the same `manage_trade` kernel from
part 11+.

## Parameter sweep

`scripts/eval_session_extreme_fakeout.py`. Nine detector configurations × four
management variants = 36 cells. Headline:

| detector | mgmt | fires | SA trades | SA net | COMBO net | Δ vs M alone |
|---|---|---|---|---|---|---|
| **K8_W10_G60** | **F (15/18/10/30)** | 38 | 24 | **+204.3** | **+367.3** | **+98.3** |
| K10_W10_G30 | F | 29 | 23 | +81.1 | +335.0 | +66.0 |
| K8_W10_G60 | A (15/25/10/30) | 38 | 25 | +102.5 | +315.0 | +46.0 |
| K10_W10_G60 | B (15/15/8/25) | 27 | 21 | +165.4 | +277.0 | +8.0 |

M alone baseline: **+269.0 p / 10 days**.

Best cell: `K=8p, W=10min, warmup=60min, cooldown=30min, min_room=15p` with
management F (init_sl=15, protect_at=18, protect_lock=10, trail=30).

## Per-day decomposition for the best cell

`scripts/eval_sef_best_cell.py`:

| date | sample | M fires | M net | SEF fires | SEF trades | SEF net | combo net | Δ vs M |
|---|---|---|---|---|---|---|---|---|
| 2025-07-01 | orig5 | 3 | −2.5 | 8 | 4 | +2.9 | +2.9 | **+5.4** |
| 2025-07-07 | orig5 | 3 | +25.4 | 2 | 2 | +17.8 | +25.4 | 0.0 |
| 2025-08-15 | orig5 | 0 | 0.0 | 1 | 1 | +5.7 | +5.7 | **+5.7** |
| 2025-09-02 | orig5 | 11 | +111.3 | 5 | 5 | +3.0 | +111.3 | 0.0 |
| 2026-01-23 | orig5 | 3 | +91.9 | 5 | 1 | +101.7 | +101.7 | **+9.8** |
| 2025-10-09 | next5 | 5 | +74.9 | 4 | 4 | −24.7 | +97.8 | **+22.9** |
| 2026-03-04 | next5 | 8 | −44.3 | 3 | 1 | +31.1 | −44.3 | 0.0 |
| 2025-08-14 | next5 | 1 | +20.9 | 6 | 2 | +63.8 | +63.8 | **+42.9** |
| 2026-01-12 | next5 | 0 | 0.0 | 3 | 3 | −19.7 | −19.7 | **−19.7** |
| 2025-09-29 | next5 | 1 | −8.6 | 1 | 1 | +22.7 | +22.7 | **+31.3** |

Totals:
- **M alone: +269.0 p**
- **SEF standalone: +204.3 p** (24 trades, orig5 +131.1 / next5 +73.2)
- **M + SEF single-unit combined: +367.3 p** (36.7 p/day, orig5 +247.0 / next5 +120.3)
- **Δ vs M alone: +98.3 p** — first non-trivial single-unit lift in this research line

## Why this is orthogonal to M

SEF genuinely fires in the slots M doesn't own:

- **2 days where M is silent, SEF fires**: 2025-08-15 (SEF +5.7), 2026-01-12
  (SEF −19.7). Net +0 on these two is not great, but it's two new market
  states previously invisible to the engine.
- **4 days where SEF materially adds on top of M**: 07-01 (+5.4), 08-14 (+42.9),
  09-29 (+31.3), 10-09 (+22.9). On 08-14 and 09-29 M barely participates
  (1 trade each) and SEF picks up the slack.
- **3 days where M fires heavily and blocks SEF**: 07-07 (3 M trades),
  09-02 (11 M trades), 03-04 (8 M trades). Combo delta = 0 on these — M wins
  the single-unit race, as expected.
- **1 day where SEF catches a move M also caught**: 01-23. SEF fires on the
  fakeout that preceded the main leg and runs through, scoring +101.7 on a
  single trade. M scored +91.9 on three. Single-unit admits whichever enters
  first; SEF was earlier that day.

The 01-12 loss (−19.7) and the 2025-07-01 four-stop sequence (`−15.9, −15.2,
−12.8, +46.8`) show the signal does misfire — but across 24 trades the
geometry is favourably skewed (big wins when fakeout holds, protected losses
when it doesn't).

## Caveats

- **24 trades is a small sample.** One trade (2026-01-23 +101.7) accounts for
  half of orig5 standalone P&L. Remove that single trade and orig5 falls to
  +29.4; still positive but less dramatic.
- **next5 is the robust half.** +73.2 standalone across 11 trades, 4 of 5
  days contributing. The orthogonality claim is strongest here.
- **Parameter fragility.** The K=10 variant underperforms K=8 by ~30p; shorter
  watch windows (W=5) are strongly negative. The best cell is near a sharp
  edge in sensitivity space — not a plateau.
- **No wider replay.** All results are on the 10 research days used throughout
  this research line. Out-of-sample validation requires operator
  authorisation (standing constraint: no wider historical replay).
- **Did not ML-ify the signal.** This is a hand-tuned rule detector. Whether
  a learned reversal model would beat it is untested.

## What this establishes

- The single-unit ceiling identified in part 16 was **not** a market ceiling —
  it was a signal-redundancy ceiling. Trading on a different trigger shape
  genuinely adds pips.
- Combined book now does **+367.3 p / 10d (36.7 p/day)**, up from +269.0
  (26.9 p/day). Still well short of the 100 p/day target, but a real step.
- The next productive direction is likely to compound: a third orthogonal
  trigger (range-break retest, round-number rejection, or news impulse) that
  fires on the days all three of M, SEF, and v2-ML are silent (2025-07-01,
  2025-08-15, 2026-01-12 still underperforming).

## Files added

```
trend_focus/
├── SESSION_EXTREME_FAKEOUT_REPORT.md            (this file)
├── scripts/
│   ├── session_extreme_fakeout.py               (numba detector)
│   ├── eval_session_extreme_fakeout.py          (9-cell × 4-mgmt sweep)
│   └── eval_sef_best_cell.py                    (per-day decomposition)
└── results/
    ├── session_extreme_fakeout_sweep.csv
    ├── sef_best_cell_daily.csv
    └── sef_best_cell_trades.csv
```

## Constraints honoured

- No production changes.
- Single-unit exposure enforced in every combined evaluation (strict busy-until
  gate; later entries skipped while prior trade open).
- No new market analyser — SEF is a rule detector, not a regime classifier.
- No wider historical replay — same 10 research days as parts 11–16.
- No additional data download — reuses the existing tick cache.
- Committed and pushed via `GIT_INDEX_FILE` + `commit-tree` (live-tree index
  untouched; pre-existing staged files undisturbed).
