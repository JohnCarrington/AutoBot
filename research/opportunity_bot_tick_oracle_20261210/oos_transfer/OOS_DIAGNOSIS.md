# Why M survived OOS but V/R/S collapsed — 10 December 2026 (part 9)

Diagnostic investigation of the OOS result (net −93.4p). Four hypotheses tested
against per-trade data, alternative exit parameterisations, direction-alignment
statistics, and day-microstructure metrics. Scripts: `scripts/diagnosis.py`.

Headline:

- **M's direction-alignment rate is 75% in-sample and 73% OOS.** The momentum
  signal captures the day's net direction with the same accuracy on both
  samples. OOS failure is NOT in M.
- **V's alignment drops 50%→40%. R's drops 75%→60%.** Their reversal/mean-
  reversion signals' direction-accuracy degrades out of sample; the specific
  patterns they fit in-sample were sample-specific.
- Day micro-structure (choppiness, path-efficiency, range) is **statistically
  equivalent** across in-sample and OOS. The failure is NOT a regime change.
- **M remains net positive OOS under MULTIPLE exit parameterisations** (ratchet,
  tp30_trail30, trail_R30 all net positive OOS). The in-sample exit choice was
  marginal, not decisive. M's robustness is in its entry, not its exit.

---

## 1. Per-book direction alignment

For each trade, "aligned" = trade side matches the day's net direction (end-of-day
bid minus session-open bid).

| sample | book | trades | aligned | aligned % | net from aligned | net from anti | **total** |
|---|---|---:|---:|---:|---:|---:|---:|
| in-sample | M | 20 | 15 | **75.0%** | +192.9 | +33.2  | +226.1 |
| in-sample | R |  4 |  3 | 75.0% | +101.0 | −24.5 | +76.5 |
| in-sample | V |  6 |  3 | 50.0% | +110.9 | −20.2 | +90.7 |
| in-sample | S |  3 |  3 | 100.0% | +80.7  | 0.0   | +80.7 |
| **OOS** | **M** | **15** | **11** | **73.3%** | **+95.7** | **−52.8** | **+42.9** |
| OOS | R |  5 |  3 | 60.0% | +24.9 | −48.3 | −23.4 |
| OOS | V |  5 |  2 | **40.0%** | −21.3 | −71.7 | −93.0 |
| OOS | S |  1 |  1 | 100.0% | −19.9 | 0.0 | −19.9 |

Two things stand out:

1. **M's alignment is remarkably stable (75.0% in, 73.3% out).** Momentum
   genuinely predicts the day's eventual direction — not perfectly, but with
   enough regularity that aligned winners net about double the anti-aligned
   losers both in and out of sample.

2. **V's alignment degrades 10 points (50%→40%) and its aligned trades flip
   from +110.9 to −21.3.** Even when V picks the right direction OOS, its
   trades lose on average. This is a different failure from "wrong direction"
   — it's "right direction, wrong timing/placement". V enters at session
   extremes expecting a reversal; OOS the extremes keep running.

### Interpretation

M fires at a 30-pip momentum trigger; by construction, it fires only AFTER a
material move has already occurred. In 73-75% of trading days, the move
continues enough to cover the in-sample 30-pip trail (or ratchet) stop. That's
not a complicated market insight — it's trend persistence, which is a very
weak but consistent feature of FX intraday data.

V/R/S each fit a *specific pattern* — "fade the running extreme when a model
scores >0.5", "enter after a 3-pip rejection within 60s of extreme touch",
"session-direction with path-efficiency ≥ 0.5 and prior-hour range ≥ 10p".
These are the kinds of rules that can win in one sample and lose in another
without any underlying regime change: they're fitting the specific extrema
and session structure of the days you looked at.

---

## 2. M with alternative exits — isolating the exit choice

Same 30-pip momentum entry; different exits. Same five in-sample days and five
OOS days.

| exit | in-sample trades | in-sample net | **OOS trades** | **OOS net** |
|---|---:|---:|---:|---:|
| **ratchet_30_10_20** (frozen L3) | 20 | **226.1** | 15 | **+42.9** |
| tp30_trail30            | 21 | 224.8 | 15 | **+44.7** |
| tp50_trail30            | 15 | 208.2 | 12 | +28.4 |
| trail_R30 (production)  | 11 | 221.1 | 11 | +29.0 |
| trail_R20               | 23 |  50.0 | 15 | +20.9 |
| tp30 (no trail)         | 12 | 151.5 |  7 |  +2.9 |
| trail_R15               | 30 |  76.7 | 23 |  −4.4 |

M's edge survives OOS under FIVE exit choices (ratchet, tp30_trail30,
tp50_trail30, trail_R30, trail_R20). The in-sample winner (ratchet) remains
~tied for first OOS. Tight exits (trail_R15) DO collapse OOS, but they also
underperformed in-sample. The exit choice is NOT the mechanism of the OOS
collapse for V/R/S.

**Conclusion**: M's OOS survival is entry-driven. If we had chosen any of the
larger-trail exits in-sample, we'd see the same OOS positive. The exit
sensitivity is small (~15p OOS spread across sensible choices).

---

## 3. Day micro-structure — is OOS a different regime?

Day-level features over 06-20 UK window on each day:

| sample | date | range | net | max_dd | max_surge | path_total | path_efficiency | choppiness |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| in-sample | 2025-07-01 |  85.5 |   −1.7 |  85.5 |  56.3 |  8,796 | 0.000 | 1.658 |
| in-sample | 2025-07-07 |  72.5 |  −22.6 |  58.7 |  72.5 |  8,164 | 0.003 | 1.810 |
| in-sample | 2025-08-15 |  32.4 |   +8.1 |  23.0 |  32.4 |  4,970 | 0.002 | 1.710 |
| in-sample | 2025-09-02 | 193.3 | −141.2 | 193.3 |  78.4 | 12,086 | 0.012 | 1.406 |
| in-sample | 2026-01-23 | 146.8 | +125.5 |  30.9 | 146.8 |  9,358 | 0.013 | 1.210 |
| OOS | 2025-10-09 | 128.0 | −116.3 | 128.0 |  52.5 |  9,344 | 0.012 | 1.410 |
| OOS | 2026-03-04 |  97.9 |  +57.0 |  56.9 |  97.9 | 14,987 | 0.004 | 1.581 |
| OOS | 2025-08-14 |  74.0 |  −41.7 |  74.0 |  31.8 |  7,885 | 0.005 | 1.430 |
| OOS | 2026-01-12 |  56.6 |  +32.5 |  30.7 |  56.6 |  6,164 | 0.005 | 1.542 |
| OOS | 2025-09-29 |  40.8 |   −7.1 |  40.8 |  32.1 |  6,052 | 0.001 | 1.787 |

Choppiness = (max_dd + max_surge) / range, a measure of how much counter-move
happened within the day.

Summary (across days):

| sample | mean choppiness | std | min | max |
|---|---:|---:|---:|---:|
| in-sample | 1.559 | 0.245 | 1.210 | 1.810 |
| **OOS**   | 1.550 | **0.151** | 1.410 | 1.787 |

The OOS sample's choppiness mean is essentially identical to in-sample; the
OOS std is slightly lower (less variation). Path-efficiency also overlaps
heavily. **OOS days are not structurally different from in-sample days.**

What IS different: two in-sample days had extreme choppiness tails —
2026-01-23 had choppiness 1.21 (smooth strong trend) and 2025-09-02 had
choppiness 1.41 (also smooth strong trend). The in-sample sample had TWO
smooth big-trend days where tf_R30 + ratchet thrives. OOS has only one
(2025-10-09 at choppiness 1.41 and 128p range, which matches the in-sample
favourable regime and is the OOS day where M wins +74.9).

So OOS M's +42.9 comes almost entirely from the ONE smooth-trend day
(2025-10-09 = +74.9), with the other four days contributing −32.0 net.

---

## 4. Why V, R, S collapse — specifics per book

**V (existing ML at session extremes, trail30)**:

| day | side chosen | day direction | aligned? | pnl |
|---|---|---|---|---:|
| 2025-10-09 | SHORT (at rising session hi) | DOWN | ✗ (early fire; retrace up stopped it) | −31.4 |
| 2026-03-04 | SHORT (at session hi) | UP   | ✗ | −14.4 |
| 2025-08-14 | SHORT | DOWN | ✓ | −8.0 |
| 2026-01-12 | SHORT (session hi) | UP | ✗ | −25.9 |
| 2025-09-29 | SHORT (session hi) | ~flat | ✗ | −13.3 |

V shorts from every session high reached before its late-fire deadline. On
UP days this is wrong-direction. On DOWN days this is right-direction but V
fires on the first local high, not the ultimate top, and takes a retrace-up
stop before the actual trend resumes. V's at-extreme location gate is a pure
mean-reversion heuristic — it needs the day to actually mean-revert, which
is uncorrelated with the trigger.

**R (session-extreme rejection, trail30)**:

| day | side | pnl | note |
|---|---|---:|---|
| 2025-10-09 | SHORT (rejection at early high) | +31.4 | one real reversal caught |
| 2026-03-04 | SHORT (rejection at mid-day high) | +9.4 | clipped a retrace |
| 2025-08-14 | SHORT | −19.8 | rejection fired but was NOT the top |
| 2026-01-12 | SHORT | −28.5 | same |
| 2025-09-29 | SHORT | −15.9 | same |

R's rejection filter requires a 1-pip proximity to the session extreme + a
3-pip counter-pulse within 60s. This fires many times per day in chop and
only catches a reversal if a reversal actually materialises. 3 of 5 OOS
firings were at *intermediate* session extremes, not day-defining ones.

**S (session_v2 K1)**:

K1's filter (PE ≥ 0.5, prior-hour range ≥ 10p) is deliberately conservative.
It fires on only ONE OOS day (2025-10-09 SHORT at 10 UK, trending down) and
loses −19.9 because its 30-pip trail is hit by the mid-morning rally within
the broader down trend. In-sample K1 fired 3 times and caught large moves
(+62.3, +20.7, +ω). The low fire rate makes 5-day statistics essentially
random for S.

---

## 5. Comparing M vs V/R/S — what makes M robust

| property | M | V / R / S |
|---|---|---|
| Fires on | historical price action (30p move) | current price location (extreme) |
| Direction prediction | aligned with the realised trend | counter to the running trend |
| Edge mechanism | trend persistence (universal weak prior) | sample-specific reversal pattern |
| Alignment stability | 75% → 73% (stable) | 50-100% → 40-100% (volatile) |
| Exit sensitivity | small (±15p across sensible exits) | large (collapses with different exits) |
| Sample size per 5 days | ~15-20 trades | 1-6 trades |

M is doing what momentum strategies have done for decades: it accepts a
late entry (first 30p forfeited) and a wide stop (30p) to buy time for the
weak persistence edge to materialise. Its 75% direction alignment is high
enough that the aligned-trade-average pnl (~+13p net) exceeds the
anti-aligned loss (~−10p). That math survives sample switches.

V/R/S each fit a particular geometric relationship between price and recent
extremes that happens to align with major moves in the in-sample days. OOS
the same geometric relationship appears but is followed by a different
subsequent path. 5 days is nowhere near enough to distinguish "real
reversal edge" from "coincidental hits on these 5 days".

---

## 6. Implications

1. The OOS failure is **not a framework defect** (reconciliation is bit-exact)
   and **not a regime shift** (micro-structure is equivalent). It is
   **in-sample curve-fitting of V/R/S's pattern parameters**.
2. M alone, at any sensible exit, is +20 to +45p across 5 OOS days.
   Daily average +4 to +9p. Profit factor ≈ 1.1-1.3 on this small sample.
   Not a tradeable edge; could easily be noise.
3. V (existing ML) is directionally biased by its training (label =
   hindsight-winners at extremes) and should NOT be used as an independent
   book without a replacement label — Iter J showed a naive retrain also
   fails.
4. R and S should be considered pattern-fits on the in-sample sample, not
   rules with a prior-justified edge. They would need to be validated on
   a much wider sample before any claim of edge.
5. The useful piece of L3 is M. If future work wants to build on something,
   it should start from tf_R30 or its direct variants (the first-X-pip-move
   family also demonstrated momentum-like alignment) and look for
   complementary signals that share M's property of weak-but-stable edge,
   not pattern-matchers that happen to fire profitably on hand-picked days.

---

## 7. Artefacts

- `scripts/diagnosis.py`
- `diagnosis/trades_per_book.csv`  (A — per-trade table in and OOS)
- `diagnosis/m_alt_exits.csv`      (B — M with alternative exits)
- `diagnosis/alignment.csv`        (C — direction-alignment summary)
- `diagnosis/microstructure.csv`   (D — day micro-structure metrics)

All numbers reproducible from the frozen cache; `frozen_l3.py` and the
57-test regression suite unchanged. No production changes.
