# CB full-day deployment — stress test (part 19)

Follow-up to [THREE_STRATEGY_REPORT.md](THREE_STRATEGY_REPORT.md).

## Ask

> Run CB in every uncontested trading window throughout the day. Remove the
> pre-London-only restriction. An uncontested opportunity exists when there
> is no open position and no competing valid M or SEF entry signal at that
> moment. Do not retrospectively identify windows using completed trades or
> future signals. Retain the existing CB recognition parameters and
> management initially. Specifically investigate … [each session slot] …
> Report CB signals admitted and blocked, and profitable or losing M/SEF
> trades displaced by CB. Compare against the corrected +400.7-pip
> three-strategy baseline. No new market analyser, parameter optimisation,
> wider replay or production changes.

"Uncontested" is operationalised strictly: the common chronological
execution engine admits a signal when busy_until ≤ sig_ns. Because tick
timestamps are nanosecond-unique, "no competing signal at that moment"
reduces to "no open position" — the engine already enforces this. No
future lookahead is used to screen CB fires; signals are processed in pure
chronological order and the engine's busy_until gate is the only arbiter.

## What changed

Only the CB hour window. Everything else — detector parameters (T=10, R=8,
B=3, G=3, cd=600s), management (init_sl=15/protect_at=18/protect_lock=10/
trail=30), M, SEF — unchanged from part 18.

```
part 18 CB window:   05:00-07:00 UTC (pre-London only)
part 19 CB window:   05:00-18:00 UTC (whole trading day)
```

## Results

| | Baseline M+SEF | Part 18 (pre-London CB) | Part 19 (full-day CB) |
|---|---|---|---|
| Total / 10 d | **+312.10** | **+400.70** | **+190.40** |
| p/day | 31.2 | 40.1 | 19.0 |
| Δ vs baseline | 0 | +88.60 | **−121.70** |
| Δ vs part 18 | — | 0 | **−210.30** |

Removing the pre-London restriction ERASES part 18's gain and inflicts
−121.7 pips of net damage vs the M+SEF baseline. Both samples lose:
orig5 goes from +222.6 baseline → +183.9 full-day; next5 goes from +89.5 →
+6.5.

## Per-day breakdown

| date | sample | bl_total | full M | full SEF | full CB | full_total | Δ | CB raw | CB admit | CB block | M disp | SEF disp | disp_win | disp_loss |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2025-07-01 | orig5 | −19.2 | −20.8 | −15.3 | +8.6 | −27.5 | −8.3 | 22 | 3 | 19 | 2 | 1 | +23.2 | −21.6 |
| 2025-07-07 | orig5 | +25.4 | +31.3 | 0.0 | +50.1 | **+81.4** | **+56.0** | 25 | 2 | 23 | 2 | 0 | +10.2 | −16.1 |
| 2025-08-15 | orig5 | +3.4 | 0.0 | 0.0 | −5.3 | −5.3 | −8.7 | 17 | 2 | 15 | 0 | 1 | +3.4 | 0.0 |
| 2025-09-02 | orig5 | +111.3 | +111.3 | 0.0 | −15.6 | +95.7 | −15.6 | 11 | 1 | 10 | 0 | 0 | 0.0 | 0.0 |
| 2026-01-23 | orig5 | +101.7 | 0.0 | +101.7 | −30.4 | +71.3 | −30.4 | 24 | 2 | 22 | 0 | 0 | 0.0 | 0.0 |
| 2025-10-09 | next5 | +68.0 | +30.1 | 0.0 | +6.9 | +37.0 | **−31.0** | 22 | 3 | 19 | 5 | 1 | **+97.8** | −29.8 |
| 2026-03-04 | next5 | −44.3 | −53.0 | 0.0 | +10.4 | −42.6 | +1.7 | 15 | 2 | 13 | 3 | 0 | +27.4 | −27.7 |
| 2025-08-14 | next5 | +65.4 | 0.0 | +55.3 | −44.5 | +10.8 | **−54.6** | 20 | 3 | 17 | 0 | 1 | +10.1 | 0.0 |
| 2026-01-12 | next5 | −18.4 | 0.0 | 0.0 | −6.1 | −6.1 | +12.3 | 23 | 5 | 18 | 0 | 3 | +12.6 | −31.0 |
| 2025-09-29 | next5 | +18.8 | 0.0 | 0.0 | −24.3 | −24.3 | −43.1 | 18 | 4 | 14 | 0 | 1 | +18.8 | 0.0 |

## Slot analysis — the operator's investigation

CB fires per slot across all 10 days:

| slot | admits | sum pips | mean/trade |
|---|---|---|---|
| **pre_London_5-7** | 10 | **+49.2** | **+4.92** |
| London_morning_7-11 | 5 | −51.1 | −10.22 |
| London_NY_overlap_11-13 | 3 | −18.1 | −6.03 |
| NY_13-16 | 8 | −36.5 | −4.56 |
| late_NY_16-18 | 1 | +6.3 | +6.30 |

Only the pre-London slot has an edge. Every intraday slot (morning,
overlap, NY) is **net negative at the trade level**, independent of
displacement. This is CB's own signal failing — not a side effect of the
common engine.

## Displacement attribution

The common engine blocks 20 M/SEF signals that WOULD have been admitted in
the baseline. Breaking those down by baseline outcome:

| | count | sum pips |
|---|---|---|
| Winners displaced (baseline > 0) | — | **+203.50** |
| Losers displaced (baseline < 0) | — | −126.20 |
| **Net baseline value of displaced trades** | 20 | **+77.30** |

Of the 20 displaced trades:
- 12 were M signals (8 winners, 4 losers)
- 8 were SEF signals (SEF displacement includes some outsized winners —
  2025-10-09 had +97.8 of displaced winners between M and SEF)

The common engine does NOT differentiate winning vs losing signals before
admission; it simply applies busy-until chronologically. Since CB fires
earlier in time on many days, its mediocre trades block M/SEF fires that
would have been higher-quality.

## Accounting identity

```
Δ full vs baseline  = CB own P&L   −  (displaced baseline value)
     −121.7        =   −50.2       −  77.3            +  (small mgmt rebalance)
                  ≈   −127.5
```

The ~5p residual is from M/SEF signals that admit at slightly different
chronological positions in the full book vs the baseline, so their
management exits land on different ticks. The dominant term is the +77.3
of baseline value burnt by displacement.

## Comparison to part 18 in one line

Part 18's +400.7 came from restricting CB to the single slot where its
signal has positive expectancy AND which M/SEF don't crowd. Unrestricting
CB does the opposite — it fires CB in the three slots where its signal has
NEGATIVE expectancy AND which M/SEF DO crowd.

## What this confirms, what it doesn't

### Confirms
- The pre-London restriction in part 18 was not a lucky slot — it was the
  only productive slot. Slot-level P&L is positive only in 5-7h UTC.
- The common chronological execution engine correctly accounts for
  displacement. Baseline vs full-book deltas reconcile to CB own P&L plus
  displaced baseline value within 5 pips.
- Running CB all day with its existing parameters does not reveal hidden
  intraday legs; it reveals that CB's trigger shape — small window
  compression + 3-pip breakout — is specifically suited to the pre-London
  behaviour of GBPUSD, not the intraday range-breakouts during London/NY.

### Does NOT confirm
- Whether a DIFFERENT CB config (longer compression, larger breakout, trend
  or ATR filter) would catch intraday compression breakouts. The brief
  explicitly forbade "parameter optimisation" for this part, so the test
  is of the SAME detector under a wider window. A re-parameterised detector
  for each slot was not attempted.
- Whether a priority-based admission rule (M/SEF first when signals are
  near-simultaneous) would recover some of the displacement loss. The brief
  prohibited future lookahead; same-moment priority is equivalent to pure
  chronological for nanosecond-unique timestamps.
- Whether CB would add value on days outside the 10-day sample. No wider
  replay performed.

## Conclusion

The part-18 result (+400.7 / 10d combined, +88.6 vs baseline, CB
pre-London-only) stands as the best configuration under the standing
constraints. Running CB throughout the day with its existing parameters
degrades the book to **+190.4 / 10d (−121.7 vs baseline)** — a net harm
dominated by negative-expectancy CB trades in London/NY slots and
displacement of winning M/SEF trades.

## Files added

```
trend_focus/
├── CB_FULL_DAY_REPORT.md              (this file)
├── scripts/
│   └── eval_cb_full_day.py            (full-day CB eval + displacement)
└── results/
    ├── cb_full_day_daily.csv
    ├── cb_full_day_trades.csv
    ├── cb_full_day_displacement.csv
    └── cb_full_day_cb_signals.csv
```

Also touched: `scripts/common_execution_engine.py` adds
`run_common_engine_tracked` which returns admitted + skipped signals for
displacement accounting.

## Constraints honoured

- M and SEF unchanged (same tf_momentum, same SEF cell).
- CB **recognition parameters and management** unchanged — only the hour
  window widened from (5, 7) to (5, 18).
- No parameter optimisation: the per-slot slot-level P&L is derived from
  the same CB config, not from per-slot tuned CBs.
- Strict single-unit via the common chronological engine; no future
  lookahead in admission decisions.
- Same 10 research days as parts 11-18; no wider replay.
- No production changes.
- Committed via `GIT_INDEX_FILE` / `commit-tree` (live-tree index untouched).
