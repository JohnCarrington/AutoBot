# Opportunity Bot v2 — architecture

Source of truth before any implementation.

This design is a direct consequence of the attribution and persistence
analysis in `REPORT_attribution.md` and the three empirical probes in
`probe_A_missed.csv / probe_B_lag.csv / probe_C_alt_anchors.csv`. Every
component below names the evidence that forced it in and the independent
measurement that will tell us whether it earned its place.

The target is unchanged: capture **100 net pips/day** on GBP/USD. The
oracle shows this is achievable in hindsight on 73 % of days with a
median of 2 trades.

> **Design constraint**: no component is added by analogy with existing
> trading-bot archetypes. Each is justified by at least one documented
> empirical deficiency in the current V1 machinery.

## 1. What the measurements forced

### 1.1 Probe B — matched-pair recognition is far rarer than first reported

The loose match rule used in `REPORT_attribution.md` (same side AND
causal entry anywhere in `[leg_entry_ns, leg_exit_ns]`) counts 438
matches because oracle legs can span the entire trading day.
Re-matching with `lag ≤ 30 min AND same side` yields:

| | loose rule | tight rule (≤ 30 min, same side) |
|---|---:|---:|
| Matches found | 438 | **60** |
| Implied match rate vs 1 300 oracle legs | 33.7 % | **4.6 %** |
| Mean lag (s) | 14 855 | 741 (12 min) |
| Mean price move during lag | 23.4 p | **11.4 p** |

**86 % of the earlier "matches" were coincidental same-side events
hours apart.** The true recognition rate of V1 is therefore
**~ 5 %** of real legs, and when it does recognise one it fires ~ 12
minutes late with ~ 11 pips of the leg already gone. The MISSED and
LATE_ENTRY attributions in `REPORT_attribution.md` are directionally
right but the LATE_ENTRY-vs-MISSED split was over-crediting LATE at
the loose rule's inflated match rate. Corrected directionally:
MISSED is bigger, LATE is smaller — both still land on "entry
recognition dominates."

### 1.2 Probe A — the anchor is not the problem

For 857 missed legs (dropping the 5 where no 1000-tick prior history
existed), at the oracle-leg-start moment the rolling anchor's position
relative to live price (median pips):

| Reference | median pip of price above low | 75-pct pip above low |
|---|---:|---:|
| Rolling 1 000 ticks | 4.1 | 10.0 |
| Window 300 s | 0.1 | 6.3 |
| Window 900 s | 0.1 | 10.2 |
| Session-so-far | 5.4 | 35.2 |

**All reasonable anchors give nearly identical distance-to-low at
leg start** — because price IS at the window minimum when the leg
starts. The anchor choice cannot be the problem.

**The problem is the D = 8-pip confirmation.** With any of these
anchors, the long trigger (`bid > ref_low + 8`) requires 8 extra pips
of movement AFTER leg start. Of the 60 tight-matched pairs, mean move
during lag was 11.4 p — exactly consistent with "wait for 8 pips of
confirmation then 2-3 more pips to add streak length."

### 1.3 Probe A (continued) — many missed legs start FROM new window lows

Among 421 missed LONG legs, 26.8 % started from price AT or BELOW
the rolling-1000-tick low (anchor_lo_pip < 0). For these, a breakout
trigger **cannot fire by construction** — the leg's path is
"continue making new lows, then reverse." A reversal/exhaustion
signature is required for these legs.

**Architectural implication.** The signal set MUST include a
reversal/exhaustion signal that fires at window extremes, not only
breakout-type signals. This is the single most important structural
change vs V1.

### 1.4 Rolling-reference is not globally bad, but its confirmation size is

Wider reference windows (session, 15-min) do fire **more frequently**
across missed legs (session 54 % vs rolling 37 %), but the leads are
15-20 minutes early with noise entries — not useful recognitions of
the real leg. The confirmation size is what dictates lag; narrowing
D from 8 to e.g. 3 pips would in principle cut average lag in half,
at the known cost of more false positives (quantified in the
persistence grid, §1.5). This is a parameter choice, not an
architectural issue — but it belongs inside `EntryTrigger`, not
inside the anchor.

### 1.5 Persistence under corrected EV — overturns the prior "wider stops" finding

Re-ran the full grid on 502 COMPLETE sessions with:
- "Neither" case (4-hour horizon without SL/TP hit) exits at live
  market price (long → bid, short → ask). Spread, delay, slippage
  all applied.
- 2-tick execution delay (entry fills 2 ticks after signal).
- Slippage sweep {0.0, 0.3, 0.5, 1.0} pips per round trip.

**Top 10 unconditional cells at slippage = 0.3 pip/RT (standard IG
RT cost ~ 1.5 pip spread + 0.3 slippage ≈ 1.8 p already baked in):**

| Dir | X_t | Y_s | p_tp | p_sl | p_hz | EV/fire |
|---|---:|---:|---:|---:|---:|---:|
| up   | 15 | 80 | 45 % | 1.7 % | 53 % | **−0.98** |
| up   | 40 | 80 | 12 % | 2.1 % | 86 % | −0.98 |
| up   | 30 | 80 | 21 % | 2.0 % | 77 % | −0.99 |
| up   | 20 | 80 | 35 % | 1.8 % | 63 % | −1.01 |
| up   | 15 | 50 | 45 % | 6.8 % | 48 % | −1.02 |

**No unconditional cell is positive-EV at slip=0.3. Even at slip=0.0,
the best cell is −0.68 p/fire.** The prior "wider stops win" claim
was wrong — it counted the 50-80 % "neither" tail as 0 pnl, hiding
the true cost of parking a position for 4 hours in a mean-reverting
market.

**Conditional D=5 impulse:** still no positive-EV cells. The 5-p
impulse adds no edge.

**Conditional D=10 impulse — here edge appears, but only down-side:**

| Dir | X_t | Y_s | p_tp | p_sl | p_hz | EV/fire | Total pnl (502 d) |
|---|---:|---:|---:|---:|---:|---:|---:|
| down | 60 | 80 | 16 % | 5.2 % | 79 % | **+1.01** | +1 758 |
| down | 60 | 50 | 16 % | 19 % | 65 % | +0.99 | +1 717 |
| down | 40 | 80 | 31 % | 4.8 % | 64 % | +0.84 | +1 453 |
| down | 60 | 30 | 15 % | 40 % | 46 % | +0.80 | +1 382 |
| down | 40 | 50 | 31 % | 19 % | 51 % | +0.67 | +1 155 |
| **up** | — | — | — | — | — | **all negative** | — |

- **Bearish asymmetry confirmed** under corrected costs: 10-p down
  impulses have modest continuation edge; up impulses do not.
- At 3.5 fires/day of D=10 on COMPLETE sessions × +1 pip EV ≈
  **+3.5 pips/day** achievable from this single rule alone.
- The best shapes have **Y_stop similar to or larger than
  X_target** when X is reasonably large — BUT the critical property
  is the generous stop surviving 4h of noise, not a tight target.

**Conditional D=15 impulse:** very few fires per day (1.1), weak
edge. Not actionable on its own.

### 1.6 What all this says about SL / TP sizing

- Prior claim "small target, large stop always wins" is **retracted**.
- Correct claim: **in isolation, the market is unforgivingly efficient
  on random entries** (no cell is unconditionally positive-EV once
  realistic neither-case costs are applied). You cannot buy edge by
  SL/TP geometry alone.
- The modest D=10-down conditional edge (+1 p/fire × 3.5 fires/day ≈
  +3.5 p/day) is the EV ceiling of a pure-trigger strategy with no
  additional filtering. **The 100-p/day target cannot be reached
  this way.** The alpha must come from filtering OUT false-positive
  triggers, i.e., `TransitionRecognizer` + `ExhaustionDetector`
  + `MagnitudeEstimator` producing a much higher-precision subset.

### 1.7 Attribution numbers updated for tight matching

With the tight (≤ 30 min) match rule, the loss decomposition from
`REPORT_attribution.md § 2` is:

| Component | with loose match | with tight match |
|---|---:|---:|
| MISSED | 60 p/day | **~ 95 p/day** (826 loose-missed + 378 coincidental = 1 204 effectively unseen) |
| LATE_ENTRY | 29 p/day | **~ 6 p/day** (60 true matches × 11 p lag average) |
| EXIT_SHORTFALL | 14 p/day | ≈ 5 p/day |
| FALSE_POS_COST | 5 p/day | ≈ 10 p/day (coincidental same-side D-trades absorb into FP) |
| **Total gap** | 108 | ~ 116 (same number, redistributed) |

The redistributed picture makes the entry problem even more acute: the
V1 machinery is operating near-randomly relative to real legs.


## 2. Component design

Each component has (a) the deficiency it addresses, (b) its functional
responsibility, (c) its inputs, (d) its outputs, (e) the independent
measurement by which its effectiveness will be judged.

### 2.1 `TimescaleBus` — continuous multi-scale observation

**Deficiency addressed.** V1 uses a single rolling anchor of 1 000
ticks (~5-10 min of activity depending on density). Probe C shows that
this reference is inappropriate for a substantial fraction of missed
legs — the rolling window already contains the full D-pip range at leg
start, so the breakout trigger has nothing to cross.

**Responsibility.** Ingest each tick and maintain the running
observations each downstream component needs at the timescale it needs
them. No decisions are made here.

**Inputs.** Tick stream `(ts, bid, ask)`.

**Outputs.** On each tick, a dict of windowed statistics:
- `tick_1s_mean_bid`, `tick_5s_mean_bid`, `tick_30s_mean_bid`
- min/max bid over 60 s, 300 s, 900 s, session-so-far, D-1 session
- tick-density (ticks/s) over 60 s, 300 s
- spread quantiles over 60 s, 300 s
- last confirmed swing-high and swing-low (see `StructureMap`)

**Measurement.** Internal: completeness audit — for every leg start in
the test corpus, every requested statistic must be computable from the
stream state at that moment (no look-ahead). No performance metric is
owed by this component beyond that.

### 2.2 `StructureMap` — dynamic structural references

**Deficiency addressed.** Probe C shows the rolling-N-tick reference is
in many cases a worse indicator of a developing move's origin than a
session-so-far or swing-pivot reference. Price breaks out of structure,
not out of an arbitrary N-tick window.

**Responsibility.** Maintain a live list of structural reference
levels: recent confirmed swing highs/lows (3-, 5-, 15-min pivots), the
session's high/low so far, the previous day's high/low/close, nearby
round-number levels (every 50 pips), and D-1 Asia/London/NY extremes.
Each level carries age, strength (how many times tested), and a
"breached" flag.

**Inputs.** Multi-scale observations from `TimescaleBus`.

**Outputs.** On each tick, the nearest-above and nearest-below
structural level in each category, plus their distance in pips.

**Measurement.** For the 826 missed legs, compute what fraction had a
nearby structural level (same side, within 10 pips) present at the
leg's entry bar. Compare with Probe C's alt-anchor fire rates. Target:
≥ 50 % of missed legs would have had a structural-level-based trigger
available ≤ 30 s before leg start.

### 2.3 `ExhaustionDetector` — the prior-micro-trend exhaustion signal

**Deficiency addressed.** The pattern analysis showed 95 % of real legs
are 60-second micro-reversals. V2 tried to catch this with a single
amplitude-threshold rule and failed — precision 30-40 %. Something
softer is needed.

**Responsibility.** Observe the "pre-leg window" (60 s and 300 s). Flag
when the current micro-trend shows **exhaustion markers** — a
combination of:
- rate-of-change decay (tick-density normalised by amplitude dropping),
- spread widening without new extremes,
- time-at-extreme (price hugging the window extreme for ≥ N seconds),
- distance-from-structural-level (near a `StructureMap` pivot).

Output is a 0..1 scalar + the proposed reversal direction, NOT a hard
trigger.

**Inputs.** `TimescaleBus` (density, spread, bid), `StructureMap`
(level proximity).

**Outputs.** `exhaustion_score`, `exhaustion_direction`,
`exhaustion_components` (named contributions for audit).

**Measurement.** On the 1 300 selected legs, ROC of `exhaustion_score`
against leg-start label vs same-score distribution at random matched
ticks. Target: AUC ≥ 0.70. Component ablation: drop each contribution
and see which drops hurt.

### 2.4 `TransitionRecognizer` — early directional transition

**Deficiency addressed.** Probe B shows a median lag of ~ several
seconds between oracle leg start and V1 fire, and a 44-pip mean price
move during that lag. The D = 8 pip breakout confirmation is TOO MUCH
confirmation — it needs 8 pips of actual move before firing, so 8 pips
is the minimum lost on every matched leg. A softer transition signal
is needed.

**Responsibility.** Watch for the earliest sign of directional
transition: a run of consecutive same-direction micro-moves, a break
of the last 5-min micro-range, a bid tick clearing a local structural
level (even by a fraction of a pip). Emits a **weak-signal event**
with a direction and a confidence.

**Inputs.** `TimescaleBus`, `StructureMap`, `ExhaustionDetector`.

**Outputs.** Zero or more weak-signal events per tick, each with
`direction`, `confidence ∈ [0,1]`, `evidence_tags`.

**Measurement.** On the 1 300 legs, measure (a) fraction detected
before leg_start + 5 s, (b) fraction detected before leg_start + 30 s,
(c) false-positive events per day (events that do not match any leg
within 5 min).

### 2.5 `MagnitudeEstimator` — opportunity magnitude + persistence

**Deficiency addressed.** V1's SL=12 / TP=60 is fixed. The persistence
grid (corrected, §1) likely rejects this specific shape. Real legs
range 20 – 260+ pips with tail-heavy distribution; one SL/TP shape
cannot be optimal for all.

**Responsibility.** Given a weak signal from `TransitionRecognizer`,
estimate (i) the expected amplitude of the resulting move and (ii) the
expected drawdown before it hits amplitude. Outputs a magnitude
distribution, not a point estimate.

**Inputs.** Signal evidence tags; `TimescaleBus` historical stats for
the current regime; `StructureMap` distances to next levels.

**Outputs.** `magnitude_p25`, `magnitude_p50`, `magnitude_p75`,
`expected_mae_p75`, `persistence_minutes_p50` — all empirical
estimates derived from analogous historical setups.

**Measurement.** Against the 474 matched oracle legs (held-out
subsample), measure calibration: fraction of actual leg amplitudes
falling in each predicted quantile. Also measure MAE p75 calibration
(actual MAE vs predicted).

### 2.6 `HypothesisArbiter` — competing directional hypotheses

**Deficiency addressed.** V1 opens a single position and ignores
contradicting signals. The reverse-engineering found that on reaching
days with K ≥ 2 legs, the legs are frequently opposite-direction. Two
competing hypotheses must coexist.

**Responsibility.** Maintain a small set of live directional
hypotheses (bull, bear). Each hypothesis has an activation score built
from accumulated `TransitionRecognizer` + `ExhaustionDetector` events.
A hypothesis is "active" when its score crosses a threshold; it stays
active until a terminating event (`TerminationDetector`) flips it.

**Inputs.** `TransitionRecognizer` events, `ExhaustionDetector` score,
current position state.

**Outputs.** Currently-leading hypothesis, its direction and score,
and the loser's score (for `EntryTrigger` size decisions).

**Measurement.** Fraction of matched legs where the arbiter's
leading-hypothesis direction matches the leg's direction at
leg_start − 30 s. Target ≥ 80 %.

### 2.7 `EntryTrigger` — causal entry recognition

**Deficiency addressed.** Single-predicate triggers (breakout,
reversal) each produced ~30-40 % precision at matching real legs.

**Responsibility.** Decide when to actually fire an entry: `arbiter`
is clear + `exhaustion_score` above threshold + magnitude estimate
above a minimum + no position currently held (or `ReentryManager`
permits).

**Inputs.** `HypothesisArbiter`, `ExhaustionDetector`,
`MagnitudeEstimator`, current position state, calendar (session, news).

**Outputs.** `entry_decision: {NO, YES side=+1/-1 size=…}`, plus full
`AttributionLoop` evidence.

**Measurement.** Replicate the four-experiment attribution with the
new trigger. Target: MISSED drops from 60 to ≤ 30 pips/day,
LATE_ENTRY drops from 29 to ≤ 15 pips/day.

### 2.8 `PositionManager` — dynamic movement management

**Deficiency addressed.** Fixed SL = 12 / TP = 60 captures median
16 % / mean 6 % of matched legs. 390 of 438 matched trades exited at
SL even when the move was on-side.

**Responsibility.** Maintain stop and target dynamically from
structure, not static distance. Initial stop at the structural level
behind entry (plus a buffer). Stop trails behind newly-formed swing
lows (long) or highs (short). No fixed TP — instead, exit on
`TerminationDetector` signal.

**Inputs.** Entry decision, `StructureMap`, `ExhaustionDetector`
(for the opposite direction).

**Outputs.** Per-tick, the live stop level. Can also partially close
on magnitude milestones (optional, test).

**Measurement.** For matched-entry simulated runs, compare capture
ratio `D_pnl / leg_A_pnl`. Target median ≥ 50 % (vs current 16 %).

### 2.9 `TerminationDetector` — movement termination

**Deficiency addressed.** 14 pips/day of exit shortfall. Even on
matched trades, exit timing leaves profit on the table.

**Responsibility.** Independent of position state, detect when the
currently-tracked move is terminating: `ExhaustionDetector` fires in
opposite direction, structure break against the move, or extreme-stall
at a `StructureMap` level.

**Inputs.** Same as `ExhaustionDetector` but tagged with current
active hypothesis direction.

**Outputs.** `termination_score`, `termination_direction` ("ending
long move → consider flat/short").

**Measurement.** For 1 300 oracle legs, measure termination-signal
lag at leg_end. Target median ≤ 15 s after true leg_end.

### 2.10 `ReentryManager` — re-entry after a stop

**Deficiency addressed.** 1 667 / 1 774 causal exits were SL; some
fraction of those stopped out while the move was still viable. We
currently rate-limit to 3 entries/day with a 500-tick cooldown.

**Responsibility.** After any exit, decide whether to re-arm the same
direction. Permits re-entry when `HypothesisArbiter` remains firmly
in the stopped-out direction AND `TransitionRecognizer` fires fresh AND
the exit was likely noise-induced (small MAE, no structure break).

**Inputs.** Exit record, current arbiter state, time-since-exit.

**Outputs.** `reentry_allowed: bool` plus audit tags.

**Measurement.** For stopped-out matched trades, fraction where
hypothesis re-entry would have captured ≥ 20 p of remaining move.
Target ≥ 50 % of exits where the hypothesis survives.

### 2.11 `AttributionLoop` — continuous opportunity-loss attribution

**Deficiency addressed.** V1 loss attribution was offline and
post-hoc. We need the same breakdown running live so each session's
output can be inspected and components tuned without regression tests.

**Responsibility.** For every tick, record which components saw what,
decided what, and achieved what. Nightly roll-up computes
MISSED/LATE_ENTRY/EXIT_SHORTFALL/FALSE_POS loss per component.

**Inputs.** All component outputs; oracle legs (computed nightly from
the day's parquet).

**Outputs.** A daily attribution report with the same decomposition
as `REPORT_attribution.md § 2`.

**Measurement.** Residual (A − D) − (MISSED + LATE + EXIT + FP) must
stay < 1 p/day. If not, a component is lying.

## 3. Data flow

```
                                Tick stream
                                     │
                              TimescaleBus
                                     │
                       ┌─────────────┴─────────────┐
                       │                           │
                 StructureMap                 ExhaustionDetector
                       │                           │
                       ├────────── MagnitudeEstimator ──────────┐
                       │                           │             │
                       ├────────── TransitionRecognizer ─┐       │
                       │                                 │       │
                       └────────────────────────── HypothesisArbiter
                                                         │       │
                                          ┌──────────────┼───────┤
                                          ↓              ↓       ↓
                                      EntryTrigger   PositionManager   TerminationDetector
                                          │              ↑       │
                                          ↓              │       ↓
                                       Orders ←───── ReentryManager
                                          │
                                          ↓
                                    AttributionLoop  (every tick + nightly)
```

Every arrow is read-only from producer to consumer; the only mutating
events are entries, exits, and reentries (explicit signals from the
three decision components).

## 4. What is explicitly NOT in the architecture

- No supervised classifier at the top level. A classifier can appear
  INSIDE `ExhaustionDetector`, `TransitionRecognizer`, or
  `MagnitudeEstimator` as an implementation choice — but only if, in
  validation, it beats the hand-engineered feature combinations from
  the pattern analysis. The classifier is one competing hypothesis,
  not a top-level assumption.
- No fixed SL/TP constants. Those live inside `PositionManager` and
  must be justified against the corrected persistence grid.
- No session-long position holds. The oracle requires 2 trades/day
  median; a single all-day position is structurally incapable of
  reaching 100 p/day.

## 5. What the architecture does NOT solve on its own

- Opportunity availability on fragment / partial sessions. If a day
  only has 25 pips of A, the architecture correctly declines to force
  trades. The 100-p/day objective is computed on COMPLETE sessions.
- Spread-widening events (news). `PositionManager` can shrink or
  flatten during wide-spread windows, but the architecture does not
  predict news.
- Market regime changes beyond the 2024-2026 Q1 corpus. The
  architecture's parameter space must be re-tuned on any new
  significant distributional shift.
