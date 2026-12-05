# Architecture coherence: decisions D-1 to D-7 and clarifications

**Status, 5 December 2026: implementation preserved, not activated.** The owner recorded the decisions in `IMPLEMENTATION_REPORT.md` section 7. All four switches stay off, further architectural implementation and testing are suspended, and production remains on 6e50e66. No deployment is authorised.

Companion to `DESIGN.md`. Owner's request, 4 December 2026: review each decision individually.

- No implementation, deployment or backtest.
- The counts below come from STP's own logs, `technical.jsonl` (20 Nov–4 Dec) and `recommendations.jsonl`. They describe how STP behaves, not profitability.

## How often each kind of destination occurs (descriptive)

**Forecaster first targets** (hourly, 20 Nov–4 Dec, 176):

| Class | Count | Share |
|---|---|---|
| Major | 76 | 43% |
| Moderate | 66 | 38% |
| Minor | 27 | 15% |
| Other | 7 | 4% |

- **70 of the 176 (40%) include a "so far" level:** today's or the session's high or low.

**Planner with-trend analyses:** 54 of 390 (14%) found no Major destination, so no plan was made.

## D-1. Who owns the destination, and what minimum class must it have?

**Options**

| Option | Owner and class | Today at 06:00 | Implications |
|---|---|---|---|
| A | Planner, Major only (today's planner rule) | none (no Major zone below) | No destination about 14% of the time, so no protection exactly in extended moves. That is today's failure |
| B | One projection in the planner, using the forecaster's rule: nearest zone of any class, "so far" levels excluded | 12912.6 (daily S2, Minor) | Always a destination when any level exists. Minor destinations are closer, so with-trend entries stop earlier. Some healthy trends will run straight through a Minor level, and entries refused near it are winners lost |
| C | As B, Moderate or better | 12869.9–12873.6 (Moderate) | Fewer, stronger destinations, often far away. Today the 09:29 sell would **not** have been refused (room 51.8) |
| D | Chain: B as the intermediate destination, C as the termination candidate (see clarification 1) | intermediate 12912.6, termination candidate 12869.9–12873.6 | Separates "how far the move should reach next" from "where it may end". Slightly more to publish and explain |

**Recommendation: D.** It is B for stopping with-trend entries, plus the strongest zone as the termination candidate. The planner owns it, and the forecaster displays it.

**Implications if approved**
- One source of truth replaces two (I-2).
- The forecaster's targets change, and that change shows on the dashboard.
- This is part of change C-2/C-4.

## D-2. Is the destination held per impulse, or re-derived each hour?

| Option | Behaviour | Implications |
|---|---|---|
| A | Re-derived every hour from the current price (the forecaster now) | The destination follows price. 40% of targets so far include a "so far" level, so on 4 Dec it became 12931.8 at 08:00 and 12925.1 at 09:00. Room to it is then always small, so entries would be refused all through any running trend. It is not a projection |
| B | Held from when the impulse is confirmed until it is reached, invalidated, or replaced by a new impulse | A real projection that can be checked afterwards (reached or not, how far it overshot). It does not move with price. If the projection is poor, it stays poor until the next impulse |
| C | Held, but upgraded when a stronger zone appears between price and the held destination | Responds to new structure (for example a new hourly swing). Adds a rule for "stronger", which the existing zone class already defines |

**Recommendation: B**, with C as a later option once the projection's record is visible.

**Implications if approved:** the dashboard shows each destination's projection time and status (pending, reached, invalidated). That record is the base for judging destination quality, and for D-6.

## D-3. What counts as "approaching exhaustion"?

| Option | Rule | Implications |
|---|---|---|
| A | Only the destination touched (STP's 3-pip touch rule) | No new number. Entries stop only at the destination. Today 09:29 (12.8 pips away) would not have been refused |
| B | Room to the destination smaller than the strategy's own stop | Uses each strategy's existing stop (12 or 15 pips). Read as: the trade cannot travel as far as it risks before the structure is in the way. Refuses entries one stop-width before the destination. Today: refuses 09:29 (and 01:08, a winner) |
| C | Room smaller than the strategy's own first target | Stricter: most targets are large (100 on news or trend days), so almost every with-trend entry would be refused. Not workable |
| D | B, or the hourly "tiring" test (rule 3's existing definition) while new extremes print | Adds a momentum warning. Today it fired only overnight and after the low, so it changes nothing today. Elsewhere it may stop entries in a fading leg that has not reached its destination |

**Recommendation: D** (B plus the existing tiring test, as already in DESIGN section 5).

**Implications if approved**
- With-trend strategies, including the slow grind and the EMA pullback, stop opening once room to the destination falls below their own stop, or the hourly is tiring.
- Some trends that run past their destination lose entries. The first record of how often that happens will come from the live demo.

## D-4. Minimum class for a turning area (counter-trend opportunities)

| Option | Rule | Implications |
|---|---|---|
| A | Existing Moderate (`planner.min_entry_class`) | The same standard as every STP opportunity. Today the 12925.1 Minor level at 09:00 does not qualify; 12912.6–12922.5 (Moderate) at 10:00 does, so the 10:30 bounces are authorised and the 09:15 one is not |
| B | Any class | More counter-trend opportunities, including at single levels like a lone daily S2. Many more Stage B authorisations against the trend |
| C | Major only | Very few counter-trend opportunities in extended moves (no Major zone below price today) |

**Recommendation: A.** Turning areas then use the same zone standard as every other STP entry; nothing new is introduced.

**Implications if approved:** counter-trend buys are possible below a 4-hour swing low only at Moderate or stronger zones, and still only with the strategy's own rejection confirmation (Stage B).

## D-5. Does the trend day's RSI stretch exemption follow the phase?

| Option | Behaviour | Implications |
|---|---|---|
| A | Unchanged: whole day once started | Today rule 2b was off for sells from 06:00 to 20:30 |
| B | The exemption applies only while the phase is HEALTHY in the trend day's direction | Re-checked on every idea. It lapses at APPROACHING or EXHAUSTED and returns with a new impulse. Today it would have stayed on until the 09:29 refusal (HEALTHY until then), so no trade changes today |
| C | Remove the trend-day exemption entirely | Undoes the owner's 21 Nov rule. Trend-day sells would face 2b again (the 08:50 sell, RSI 3 23.6, would have been refused) |

**Recommendation: B.** It keeps the owner's rule while the trend is healthy and withdraws it when the structure says the move is ending.

**Implications if approved:**
- The trend day's start and end records are joined by "exemption lapsed" and "exemption returned" records.
- This is change C-6.

## D-6. Add level families (pivot midpoints, measured legs, others) to the level map?

| Option | Behaviour | Implications |
|---|---|---|
| A | Not now; decide after the separate investigation into trend termination price projection and exhaustion measurement | The destination uses today's level families (pivots, previous day and week, sessions, historical swings, hourly swings, round numbers, moving averages, Bollinger) |
| B | Add pivot midpoints and Camarilla now | Today 12925.6 (daily S1/S2 midpoint) would have joined the map, and the 07:40 and 07:45 sells would have had too little room. But the research found these levels are no closer to the external forecast levels than chance on the forecasts we hold |
| C | Add a measured-leg projection family now | The equal-leg projection gave 12925.4 today. The same research caveat applies, and it has more free choices (which legs) |

**Recommendation: A.** The architecture takes new families without change (clarification 4). The evidence to choose one does not exist yet.

**Implications if approved:** today's results stand as in DESIGN section 6. The destination's quality improves only when a family with evidence is added.

## D-7. Phase-aware exits in the Trade Manager

| Option | Behaviour | Implications |
|---|---|---|
| A | Out of scope now (the Trade Manager unchanged) | Open with-trend trades keep their own exits when the phase turns. Today the 08:50 sell stayed open until stopped at 12:10 |
| B | On EXHAUSTED or later, tighten or close open with-trend trades | Would protect open trades at the destination, but changes trade management, which the brief excludes for now, and needs its own rules and approval |

**Recommendation: A.** Revisit once the phase has a live record.

**Implications if approved:** the remediation changes admission only. Exits stay as they are.

---

## Clarifications

### 1. Intermediate destination or potential trend termination area?

STP publishes a chain, not a single level:
- **Intermediate destination:** the nearest zone of any class beyond the current impulse (D-1 B), held per impulse (D-2). It means "the next place the structure expects price to reach". It controls with-trend admission (D-3) and does not claim the trend ends there.
- **Termination candidate:** the first zone in the chain that passes STP's counter-trend criteria: Moderate or stronger (D-4), reachable, and with a Major zone available as the counter-trend's own destination (the existing planner rule). Only this zone can carry a counter-trend opportunity (a turning area).

The two may be the same zone. On 4 Dec at 10:00 the intermediate destination (12912.6, daily S2, Minor at 06:00) had become part of a Moderate zone (12912.6–12922.5), so it was both. At 06:00 they differed: intermediate 12912.6, termination candidate 12869.9–12873.6.

### 2. When price reaches a destination, is continuation towards the next level still viable?

On arrival (STP's touch rule) the phase becomes EXHAUSTED, and with-trend entries stop. From there:

| What happens next | Evidence (existing rules) | Phase | Destination |
|---|---|---|---|
| Momentum confirms through the zone | a confirmed close beyond the zone (STP's existing zone-break rule, D-20) **and** CONTINUATION on the 1h recipe (new extreme, histogram moving away from zero, close beyond the middle band) | back to **HEALTHY** | the next zone in the chain becomes the destination |
| Momentum fails at the zone | the 1h EXHAUSTION or CORRECTION_LIKELY recipe, or the hourly tiring test | stays **EXHAUSTED** | held; the zone is offered as a turning area if it qualifies (D-4) |
| Price pauses: neither break nor failure | no confirmed break, no exhaustion recipe | stays **EXHAUSTED** | held; no with-trend entries until a confirmed break |
| Price moves back away | CORRECTION_ACTIVE, or the analyser ends the trend | **CORRECTING** | held |

So continuation is judged viable only after it has shown itself: a confirmed break with momentum. That matches C2's existing principle that continuation through a structural level needs a confirmed breakout.

### 3. Temporary correction or genuine trend exhaustion?

**It cannot be known in advance.** Research 6 found that at the same pullback depth no feature tested separates a pullback from a reversal. The architecture therefore does not predict which it is. It recognises each as it becomes visible in the structure, and acts the same way meanwhile:
- **Both cases:** after EXHAUSTED or CORRECTING, no new with-trend entries until the impulse resumes with a new extreme and CONTINUATION.
- **Temporary correction:** shows as the impulse resuming. The phase returns to HEALTHY with a new destination.
- **Genuine exhaustion:** shows as REVERSED: STP's existing 4-hour structure break (D-20) or REVERSAL_RISK (4h MACD crossing, or a daily break). Entries in the old direction are then refused, and the new direction starts as HEALTHY once STP confirms it.

The objective is to stop entering in an ending direction, not to buy the turn. So what matters is that the phase stops with-trend entries at the destination or at exhaustion, whichever of the two turns out to be true.

### 4. How do better termination levels from the trend termination investigation fit in?

**The destination and turning areas come from STP's level map** (`levels/current.py` plus `planner/zones.py`). A better level source enters as a new level family:
1. The levels get a family name and provenance, like the existing families.
2. `zones.py` clusters them with the others, and zone class counts families as now. A projected level that coincides with existing structure makes a stronger zone.
3. The destination chain and the termination candidate pick it up automatically. The phase, admission and Stage B logic do not change.

To keep the evidence-first approach:
- **Observe first.** A new family is first recorded only: shown on the dashboard and logged as a "candidate destination".
- **Then judge on its record.** D-2 B makes every destination checkable: reached or not, and how far price went past it. Its record would then be compared with the existing destinations on the live demo.
- **Then switch it in,** behind its own switch, only on the owner's approval (D-6).
