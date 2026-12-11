# Signal-generation defect correction (part 26)

Follow-up to [CORRECTED_SYSTEM_REPORT.md](CORRECTED_SYSTEM_REPORT.md).

## Operator challenge

> "The duplicate-signal problem has not been demonstrated to be resolved."

Confirmed.  The v1 "edge detection" fired at every transition of the
condition from False to True.  In a trend where the condition oscillates
near threshold, this produces many duplicates for the same opportunity.

## Diagnostic — 2026-01-23 tick-by-tick trace

`scripts/trace_0123.py` lists every v1 event with time, price and leg
membership.

### Ground-truth legs (`zigzag_legs(min_pip=20)`)

| leg | window | side | pips | bid start → end |
|---|---|---|---|---|
| 0 | 01:16 → 06:57 | SHORT | +20.2 | 1.35042 → 1.34840 |
| 1 | 06:57 → 07:43 | LONG | +20.5 | 1.34840 → 1.35045 |
| 2 | 07:43 → 08:25 | SHORT | +20.0 | 1.35045 → 1.34845 |
| 3 | 08:25 → 09:06 | LONG | +20.3 | 1.34845 → 1.35048 |

4 distinct ≥20p legs identifiable as "the opportunities".

### v1 event stream for 2026-01-23 (abridged, LONG direction around 09:30)

The 09:30-10:30 window produced 47 M LONG events from a single
sustained ~14p advance where the condition oscillated above/below the
30-pip threshold.  Representative excerpt:

```
 24  09:30:00  M  LONG  bid=1.35194  leg=None
 26  09:30:55  M  LONG  bid=1.35122   ← condition flipped
 27  09:30:58  M  LONG  bid=1.35127
 28  09:31:36  M  LONG  bid=1.35124
 29  09:31:37  M  LONG  bid=1.35123
 30  09:31:55  M  LONG  bid=1.35123
 31  09:32:26  M  LONG  bid=1.35122
 ... [41 more fires within the next hour, same underlying move]
```

### v1 totals for 2026-01-23 (part 25)

- M: 107 events (fires on every tick where condition crosses threshold)
- SEF: 9 events (fires per rising session extreme)
- CB: 38 events (fires per re-breakout + small retrace into range)
- LSR: 48 events (fires per rolling-window extreme change)
- **Total: 202 events for 4 real ≥20p legs = 50.5 events per leg**

This is the duplicate defect.  "Edge detection" was insufficient because
the condition is not binary — it flickers above/below threshold during
normal price oscillation within an ongoing trend.

## Fix — structural re-arm (v2)

`scripts/strategies_event_v2.py`.  Each strategy now has per-direction
"armed" state.  Firing disarms that direction.  Re-arming requires a
STRUCTURAL counter-move defined by the strategy's own mechanics (not a
wall-clock cooldown):

| strategy | re-arm rule | rationale |
|---|---|---|
| M | After LONG fire, re-arm when `cond_long` has been continuously FALSE for K_min minutes (= full lookback window) | The trend has demonstrably ended — no R-pip up-move exists anywhere in the last K_min minutes |
| SEF | After SHORT fire at session hi H1, re-arm when a NEW hi H2 > H1 + K emerges | Significantly higher new extreme = genuine new opportunity |
| CB | After LONG fire at breakout above `hi+B`, re-arm when bid drops below `last_compression_lo` | Price must structurally cross back through the compression range |
| LSR | After SHORT fire at rolling-window hi H1, re-arm when the rolling-window hi drops below H1 - R | Previous high is structurally invalidated |

All thresholds derive from each strategy's own recognition parameters
(K_min, retreat K, compression R, breakout B).  No wall-clock cooldowns.
No arbitrary parameters.

## v2 trace for 2026-01-23 (verification)

`scripts/trace_0123_v2.py`. 27 events total, down from 202.

```
  0  01:15:36  CB    LONG   leg=None  (pre-day setup)
  1  01:18:29  LSR   SHORT  leg=0
  2  02:57:19  LSR   LONG   leg=0    (counter-direction mid-leg)
  3  06:50:36  CB    SHORT  leg=0
  4  07:00:06  SEF   LONG   leg=1
  5  07:00:36  CB    LONG   leg=1
  6  07:44:53  SEF   SHORT  leg=2
  7  08:39:53  CB    LONG   leg=3
  ... 19 more events through 20:41 covering afternoon rally
```

Same-direction events per identified leg:

| leg | same-direction events |
|---|---|
| 0 SHORT | 2 (LSR 01:18, CB 06:50) |
| 1 LONG | 2 (SEF 07:00, CB 07:00) |
| 2 SHORT | 1 (SEF 07:44) |
| 3 LONG | 1 (CB 08:39) |

Four different strategies reading the same move from different angles
produces 1-2 events per leg — not the 15-50 seen in v1.  Different
strategies firing on the same leg is legitimate (SEF reads session
extreme, LSR reads local extreme, CB reads compression breakout).

The remaining 19 of 27 events on 2026-01-23 fall AFTER leg 3
(09:06).  The zig-zag `min_pip=20` from the UK-window scan tagged only
the four morning legs; the afternoon has a sustained 110p rally that
zigzag didn't decompose into 20p segments.  Events 8-26 are
distributed across this afternoon move with each strategy firing 2-3
times at progressively higher structural levels — distinct setups, not
duplicates.

## New 10-day totals

| strategy | v1 events (part 25) | v2 events (this part) | reduction |
|---|---|---|---|
| M | 716 | 33 | −95% |
| SEF | 68 | 46 | −32% |
| CB | 312 | 71 | −77% |
| LSR | 518 | 50 | −90% |
| **total** | **1614** | **200** | **−88%** |

### Per-day breakdown (v2 corrected)

| date | events | M | SEF | CB | LSR | total net | max conc | MTM dd |
|---|---|---|---|---|---|---|---|---|
| 2025-07-01 | 28 | −32 | −68 | +85 | −27 | −44 | 10 | 223 |
| 2025-07-07 | 17 | +16 | −47 | −9 | +21 | −18 | 5 | 130 |
| 2025-08-15 | 12 | 0 | −10 | −19 | +3 | −26 | 8 | 55 |
| **2025-09-02** | 22 | +87 | −3 | +1 | **+242** | **+327** | 5 | 82 |
| **2026-01-23** | 27 | +64 | −33 | 0 | **+323** | **+354** | 8 | 97 |
| 2025-10-09 | 22 | +12 | −52 | −28 | −9 | −77 | 6 | 195 |
| 2026-03-04 | 23 | −81 | +2 | +39 | +4 | −36 | 6 | 126 |
| 2025-08-14 | 17 | +21 | +36 | −36 | −4 | +17 | 5 | 47 |
| 2026-01-12 | 18 | +25 | +21 | −47 | −54 | −54 | 6 | 129 |
| 2025-09-29 | 14 | −14 | −6 | −49 | −18 | −87 | 8 | 129 |
| **total** | **200** | **+98** | **−160** | **−63** | **+481** | **+356** | **10** | **223** |

### Headline

**+355.5 pips / 10 days = +35.6 p/day**
- orig5: +592.8 / +118.6 p/day
- next5: −237.3 / −47.5 p/day

## 126 → 10 concurrent positions

`compute_concurrency_and_mtm` measured 126 concurrent on 2026-01-23
in part 25.  With corrected signal generation, that figure drops to 8
on the same day, 10 maximum across all 10 days.  **The 126 figure was
almost entirely duplicate M signals on the same morning rally** — each
spawning an independent trade with its own 15p stop.  Not 126 distinct
opportunities; ~4 distinct morning legs that fired 100+ times each.

## Comparison to prior configurations

| configuration | total / 10d | trades | p/day |
|---|---|---|---|
| Part 18 (single-unit, cooldowns, hour windows) | +400.70 | 44 | 40.1 |
| Part 23 (single-unit lifted; cooldowns + hours kept) | +5333.5 | 1101 | 533.4 |
| Part 25 (all restrictions lifted; v1 edge detect) | +8259.1 | 1614 | 825.9 |
| **Part 26 (v2 structural re-arm; defect fixed)** | **+355.5** | **200** | **35.6** |

The massive +5333 / +8259 numbers from parts 23 and 25 **were artefacts
of duplicate signals**, not reflections of real trading potential.
Each duplicate signal spawned a concurrent position; the 100+ positions
on a trend day collectively earned a lot of pips but represented 1-4
genuine opportunities repeated many times.  After proper deduplication,
the concurrent-engine result **drops to +35.6 p/day — fractionally BELOW
the part-18 single-unit baseline of 40.1 p/day**.

In other words: on this 10-day sample, removing single-unit admission
when signals are properly deduplicated does NOT materially outperform
single-unit admission.

## Spread and slippage verified SEPARATE

Per operator request, verified in `common.py:execute()`:

- **Entry at ASK** (buy) or **BID** (sell)
- **Exit at BID** (closing a buy) or **ASK** (closing a sell)
- Measured tick-data spread (2026-01-23): median 0.6p, p90 0.9p, p99 1.5p

The bid/ask execution already PAYS the spread via these choices.

`SLIP = 0.3p` subtracted once per trade (line 106, 115) is **additional**
slippage, not spread.  Total execution cost per round-trip:
  ≈ `(ask − bid)` + 0.3p = spread + 0.3p

For 2026-01-23 median: 0.6p spread + 0.3p slip = 0.9p friction per trade.
For 200 trades × 0.9p = 180p of friction baked into the +355.5 result.

## Items flagged in part 25 still awaiting operator decision

Unchanged from the restrictions audit; no new restrictions imposed:

1. Management pip values (init_sl, protect_at, protect_lock, trail) —
   remain at research values 15/18/10/30 (F) and 18/20/10/35 (I).
2. Realistic SLIP for GBPUSD — 0.3p slip is additional to spread already
   paid; spread median 0.6p is captured realistically.
3. Position concurrency caps — max 10 observed with corrected signals.
4. MTM drawdown acceptability — max 223p observed.
5. Per-strategy management profile assignment (F for SEF/CB, I for LSR).

## What was NOT done

- No new admission restriction introduced.
- No strategy parameter changed.
- No management parameter changed.
- No wider replay.
- No production changes.
- Committed via `GIT_INDEX_FILE` / `commit-tree` (live-tree index
  untouched).

## Honest conclusion

**The previous +533 p/day and +826 p/day headlines were spurious.**
They came from duplicate signal firing creating hundreds of independent
concurrent positions, not from distinct trading opportunities.  With
the signal-generation defect corrected:

- Clean count of distinct opportunities: **200 events / 10 days = 20/day**
- Clean net result: **+355.5 p / 10 days = 35.6 p/day**
- Max concurrent exposure: **10 positions**
- The 100 p/day target is **NOT met** on this 10-day sample under any of
  (restricted single-unit, concurrent with properly deduplicated
  signals).

## Files added

```
trend_focus/
├── SIGNAL_DEFECT_CORRECTION.md         (this file)
├── scripts/
│   ├── strategies_event_v2.py          (structural re-arm)
│   ├── trace_0123.py                   (v1 defect trace)
│   ├── trace_0123_v2.py                (v2 verification trace)
│   └── eval_corrected_v2.py            (full 10-day eval with v2)
└── results/
    ├── corrected_v2_daily.csv
    └── corrected_v2_trades.csv
```
