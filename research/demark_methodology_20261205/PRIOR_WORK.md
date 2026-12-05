# Earlier AutoBot work on DeMark, and what it did not cover

Recovered 5 December 2026 from the research branches, sandboxes and memory notes.

| Study | Where | DeMark elements used | How they were used |
|---|---|---|---|
| Research 6 extension, 4 Dec | branch `research/trend-exhaustion-20261204`, `docs/research/td_sequential_exhaustion_20261204.md`; code `research/td_sequential_20261204/td_core.py` | Setup 9 (price flip, perfection), TDST, Sequential countdown 13 with the bar-8 qualifier, cancellation (opposite setup, close beyond TDST), recycling (size ratio 1–1.618), TD Risk Level | **Isolated signals** on 15m, 1h and 4h, each tested alone: reversal share at matched pullback depth, advance warning against random bars, pullback-or-reversal split, stand-alone fade trades. Result: no edge. One 4h countdown 13 fade row positive (27 trades) but not significant after ~84 tests; kept for reference only by the owner |
| Trend termination methodology, 5 Dec | branch `research/trend-termination-methodology-20261205`, `research/termination_methodology_20261205/` (`tm.py` `td_state`, `td_timing.py`) | Setup count, Sequential countdown, one Combo variant | **Maturity readings only**, 1h and 4h, recorded at each decision and compared with the move left. Result: no reading changed the move left (≈0.65 ADR). Known defects reported then: a completed 4h countdown (18 Nov) stayed "13" on 4 Dec (stale state); Combo was not cancelled by TDST and only one version was used |
| Structural price projection, 5 Dec | branch `research/trend-termination-analysis-20261204`, `research/structural_projection_20261205/` | none by name; but its "daily S1/S2 midpoint" (12925.6) is algebraically **identical to DeMark's TD Range Projection low on a day that closes below its open** (see REPORT section 4.1) | ex-ante check and history test of the midpoint as a turning level (25.1% turns at the level vs 27.3% at offsets) |

## Elements of the complete methodology never examined before

- **TD Combo** in its published form (both versions; its own risk level; its cancellation).
- **Countdown deferral** ("13+") as a measure, and the bar-8 qualifier as a **price requirement** known in advance.
- **Setup perfection as a price requirement** (the low that bars 8/9 must reach).
- **Recycling and cancellation variants** and how much they change the counts.
- **TD Risk Levels** as invalidation prices for an exhaustion call (only used as stops before).
- **TD Propulsion** and its price objectives.
- **Price projections**: TD Range Projection (by name, and on the FX trading day), TD Line breakout objectives,
  TD Relative Retracement levels.
- **Multi-timeframe relationships**: counts on 15m, 30m, 1h, 2h, 4h, daily and weekly read together, rather than
  one timeframe at a time.
- **DeMark momentum**: TD REI and TD DeMarker, including the duration rule, and divergence at the count.
- **Confirmation** after a count (price flip, TD qualifiers), kept separate from maturity and projection.
- **The separation of maturity, termination price and confirmation**, which the earlier studies mixed together.
