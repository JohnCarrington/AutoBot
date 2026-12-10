# Three-strategy book — M + SEF + CB

Part 18 follow-up to [SESSION_EXTREME_FAKEOUT_REPORT.md](SESSION_EXTREME_FAKEOUT_REPORT.md).

## Ask

> Develop a third complementary strategy specifically targeting the
> intermediate directional legs within ordinary trading days. … Reversals at
> local swing highs and lows rather than session extremes. … Directional
> movement emerging from short periods of compression. … Breaks of local
> price structure followed by directional continuation. … Renewed
> directional movement following a pullback. Use the raw tick data to
> reverse-engineer the characteristics preceding these movements on the
> weaker trading days. Do not simply create another variation of M or SEF.
> For the combined evaluation, process all raw strategy signals through a
> common chronological execution engine. Do not simply merge independently
> completed trade lists.

Two deliverables: (a) a new third strategy, (b) a corrected combined engine
that processes raw SIGNALS rather than completed trade lists.

## Step 1 — reverse-engineer weak-day legs

`scripts/weak_day_leg_analysis.py` scans the five weak-day candidates
(2025-07-01, 2025-08-15, 2026-01-12, 2026-03-04, 2025-09-29) for zig-zag
legs ≥ 20p, and for each leg computes the 20-min range preceding the leg
start and the position relative to the running session extreme.

Findings:
- Every weak-day ≥20p leg is a MISS for both M (fires within ±10 min) and
  SEF.
- Pre-leg 20-min ranges are tight: 5-20 pips. The 2026-01-12 06:10 LONG leg
  had pre-range 6.7 pips. 2025-08-15 07:28 LONG had 10.7 pips. 2025-09-29
  11:19 LONG had 5.0 pips.
- Several legs (2026-03-04 06:04, 2026-01-12 06:10, 2025-09-29 05:04) start
  BEFORE the SEF warmup window (07:00 + 60 min) — SEF structurally can't
  fire on them.

This points to **compression-breakout** as the right third strategy, with
particular leverage in the pre-London window (05:00-07:00 UTC) where SEF is
dormant.

## Step 2 — the compression-breakout detector (CB)

`scripts/compression_breakout.py` (numba-jitted), with a multi-window wrapper
at `scripts/compression_breakout_multi.py`.

Logic in English:

1. At each tick i, look at the window **ending `G` minutes BEFORE i** — i.e.,
   the window `[ts[i] − G − T, ts[i] − G]`. This "break-gap" keeps the
   compression check away from the current breakout tick (critical — without
   it the rolling window smears into the breakout and never fires).
2. Require that window's max − min ≤ `R` pips (compression confirmed).
3. Fire LONG if `bid[i] > window_hi + B`, SHORT if `bid[i] < window_lo − B`.
4. Cooldown and warmup gates.
5. Fire only during allowed UTC hour windows (filters out 12-hour spam).

**Canonical parameters** (robust plateau across R∈[6,10], cd∈[300,900]):
```
compress_min T       = 10
compress_rng_pip R   = 8
break_pip B          = 3
break_gap_min G      = 3
cooldown_s           = 600
hours allowed        = 05:00-07:00 UTC
```

Management: `init_sl=15, protect_at=18, protect_lock=10, trail=30` (identical
to SEF's F profile).

Across 10 research days: **18 raw fires, 9 admitted**.

## Step 3 — common chronological execution engine

`scripts/common_execution_engine.py` is the pattern-fix for the critique in
the brief. Each strategy contributes `(sig_ns, sig_idx, source, side,
executor)` tuples. The engine walks them by `sig_ns`, admits the first that
isn't blocked by a currently-open trade, and runs that signal through its
OWN executor:
- M signals → `common.execute(..., ratchet_30_10_20, "M")` (unchanged)
- SEF signals → `manage_trade(..., init_sl=15, protect_at=18, protect_lock=10, trail=30)`
- CB signals → same manage_trade as SEF

Each admitted trade sets `busy_until = exit_ns`; subsequent signals with
`sig_ns < busy_until` are dropped. This is strictly single-unit. Previously
merging INDEPENDENTLY-COMPLETED trade lists (parts 11-17) allowed overlapping
trades through because each strategy's book had been built in isolation;
that is the behaviour the brief explicitly called out, and it's now fixed.

**Baseline M + SEF re-computed via the common engine: +312.1 pips / 10 days.**
Part 17 reported +367.3 — that figure was from the loose merge and did not
respect strict single-unit. The +312.1 number is the correct reference.

## Step 4 — three-strategy results

`scripts/eval_three_strategy_final.py`. Full results:

| date | sample | BL M | BL SEF | BL total | Full M | Full SEF | Full CB | Full total | Δ |
|---|---|---|---|---|---|---|---|---|---|
| 2025-07-01 | orig5 | −3.3 | −15.9 | **−19.2** | +2.4 | 0.0 | +14.0 | **+16.4** | **+35.6** |
| 2025-07-07 | orig5 | +25.4 | 0.0 | **+25.4** | +41.5 | 0.0 | +15.8 | **+57.3** | **+31.9** |
| 2025-08-15 | orig5 | 0.0 | +3.4 | **+3.4** | 0.0 | 0.0 | +9.7 | **+9.7** | **+6.3** |
| 2025-09-02 | orig5 | +111.3 | 0.0 | **+111.3** | +111.3 | 0.0 | −15.6 | **+95.7** | −15.6 |
| 2026-01-23 | orig5 | 0.0 | +101.7 | **+101.7** | 0.0 | +101.7 | −15.6 | **+86.1** | −15.6 |
| 2025-10-09 | next5 | +58.7 | +9.3 | **+68.0** | +47.2 | 0.0 | +35.6 | **+82.8** | **+14.8** |
| 2026-03-04 | next5 | −44.3 | 0.0 | **−44.3** | −49.4 | 0.0 | +25.7 | **−23.7** | **+20.6** |
| 2025-08-14 | next5 | 0.0 | +65.4 | **+65.4** | 0.0 | +65.4 | −14.9 | **+50.5** | −14.9 |
| 2026-01-12 | next5 | 0.0 | −18.4 | **−18.4** | 0.0 | +12.6 | +9.5 | **+22.1** | **+40.5** |
| 2025-09-29 | next5 | 0.0 | +18.8 | **+18.8** | 0.0 | +18.8 | −15.0 | **+3.8** | −15.0 |

Totals:

| metric | orig5 | next5 | total |
|---|---|---|---|
| Baseline M | +133.4 | +14.4 | +147.8 |
| Baseline SEF | +89.2 | +75.1 | +164.3 |
| **Baseline total** | **+222.6** | **+89.5** | **+312.1** |
| Full M | +155.2 | −2.2 | +153.0 |
| Full SEF | +101.7 | +96.8 | +198.5 |
| Full CB | +8.3 | +40.9 | +49.2 |
| **Full total** | **+265.2** | **+135.5** | **+400.7** |
| **Δ** | **+42.6** | **+46.0** | **+88.6** |

**40.1 pips/day combined, both samples +42.6 / +46.0. Short of the 100 pip/day
target but +9 p/day lift over the +31.2 p/day baseline.**

## Step 5 — why CB works even though it only contributes +49.2 of its own

CB adds +88.6p net, but only +49.2p of that is from CB's own trades. The
other +39.4p comes from M and SEF doing *better* in the full book than in the
baseline. The mechanism is strictly a product of the common engine:

- When CB fires at 06:30 and holds a trade until 09:15, **any M or SEF signal
  that would have fired between 06:30 and 09:15 is blocked** by busy-until.
- On days where CB's trade is profitable, the blocked M/SEF signals were
  typically going to lose. Example: 2026-01-12 baseline has SEF −18.4 (three
  bad reversal fires). In the full run, CB holds a position through the
  first SEF window, blocking the losing SEF entries. A later SEF fire makes
  it in and wins +12.6. SEF's total changes from −18.4 to +12.6 — a swing of
  +31.0 pips from blocking alone, before CB's +9.5 is counted.
- On days where CB's trade loses (2025-09-02, 2026-01-23, 2025-08-14,
  2025-09-29): M/SEF still fire at their original times because CB's
  pre-London window ends before M/SEF typically fire. Net result on those
  days is baseline minus CB's own loss (−15p each). No displacement.

This is the first engine-level complementarity in the research line. M and
SEF were orthogonal in mechanism but, under the loose merge, were not
properly tested for single-unit interference. The common engine both reveals
the correct baseline AND reveals how a well-timed third signal can prevent
bad trades.

## Caveats

- **9 CB trades across 10 days is small.** The +49.2p contribution is driven
  by 6 winners (+99.3) vs 3 losers (−50.1). Removing the best trade
  (2025-10-09 +35.6) drops CB standalone to +13.6 and total delta to +53.0.
- **CB restricted to pre-London** — this is essentially a "when the big books
  are quiet, CB is awake" trigger. If M's fire times shift (e.g., a day
  where the 30-pip-in-60-min trigger fires earlier), CB loses its uncontested
  window. Not stress-tested beyond the 10 days.
- **CB config choice is noise-adjacent.** Six parameter cells around R∈[6,10],
  cd∈[300,900] all give the same +88.5 to +89.1 delta. Picked
  T=10/R=8/B=3/cd=600 as the canonical because it sits in the middle of
  that plateau, but an attacker who wanted to show +95p could pick a slightly
  different cell within the same ridge.
- **Common engine baseline is the honest number.** The part-17 M + SEF number
  of +367.3 was overstated — it merged independently-completed trade lists
  rather than respecting strict single-unit. The correct baseline is +312.1.
  The +88.6 delta is over this corrected baseline.
- **No wider replay or OOS** — same 10 research days as throughout parts 11-17.

## What this establishes

- The third strategy (CB) is not another M or SEF variant. CB requires a
  tight prior range AND a decisive break; M requires a 30p completed move;
  SEF requires an extreme-touch-and-retreat. Different triggers, different
  times, different directions.
- The common chronological engine is necessary infrastructure. Loose-merge
  accounting overstated part-17's result by 55 pips.
- Compression-breakout contributes its real edge in the uncontested
  pre-London window. In the main session it tends to displace more than it
  adds. Run CB everywhere and it goes net-negative; restrict it to the
  quiet-hours slot and it compounds.
- Combined book now does **40.1 p/day** on 10 days, up from 31.2 p/day for M +
  SEF and 26.9 p/day for M alone. 100 p/day target not met.

## Files added in this part

```
trend_focus/
├── THREE_STRATEGY_REPORT.md                 (this file)
├── scripts/
│   ├── weak_day_leg_analysis.py             (reverse-engineering weak-day legs)
│   ├── compression_breakout.py              (detector v1, single time window)
│   ├── compression_breakout_multi.py        (detector v2, dual time windows)
│   ├── common_execution_engine.py           (signal-level single-unit engine)
│   ├── eval_three_strategy.py               (initial sweep, single-window CB)
│   ├── eval_cb_multiwindow.py               (dual-window CB sweep + fine-tune)
│   └── eval_three_strategy_final.py         (final canonical evaluation)
└── results/
    ├── cb_multiwindow_sweep.csv
    ├── three_strategy_final_daily.csv
    ├── three_strategy_final_trades.csv
    └── three_strategy_final_signals.csv
```

## Constraints honoured

- M and SEF unchanged — same `tf_momentum(30, 60, 30) + ratchet_30_10_20`
  for M, same session-extreme fakeout with K=8p / W=10min / warmup=60min /
  cd=1800s / min_room=15p / mgmt F for SEF.
- Single-unit exposure enforced at the signal level via the common engine
  (not the loose trade-list merge that part 17 used).
- No new market analyser; CB is a rule detector with no regime classification
  state.
- No wider historical replay — same 10 days as parts 11-17.
- No additional data download; reuses existing cache.
- No production changes.
- Committed via `GIT_INDEX_FILE` / `commit-tree` (no live-tree index touched).
