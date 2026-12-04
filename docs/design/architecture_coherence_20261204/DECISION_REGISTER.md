# Architecture coherence: decision register

Approved by the owner, 4 December 2026. The design is `DESIGN.md` (rev 2); options and implications are in `DECISIONS.md`.

- Nothing implemented or deployed.
- The PIA First investigation is separate.
- The research queue is suspended.

| ID | Decision | Approved option | Notes |
|---|---|---|---|
| D-1 | Owner and class of the destination | **D, a chain:** intermediate destination = nearest zone of any class beyond the impulse, "so far" levels excluded; termination candidate = first zone meeting STP's counter-trend criteria (Moderate or better, reachable, with a Major counter-trend destination). Computed in the planner; the forecaster displays it | |
| D-2 | Held or re-derived | **B, held per impulse** until reached (then the continuation assessment), replaced (continuation confirmed), or invalidated (impulse ended) | C (upgrade to a stronger zone) is a possible later option; not in scope |
| D-3 | What suspends or refuses with-trend entries | **D:** the hourly tiring test (existing rule 3 definition) while new extremes print; and the room to the destination smaller than the strategy's own stop | Split by CL-2: tiring sets the global phase; room is per trade |
| D-4 | Minimum class for a turning area | **A, Moderate** (`planner.min_entry_class`) | |
| D-5 | Trend-day 2b exemption | **B:** applies only while the global phase is HEALTHY in the trend day's direction; lapse and return recorded | |
| D-6 | New level families | **A, not now;** decide after the PIA First research | New families would enter as level-map families, observe first (`DECISIONS.md` clarification 4) |
| D-7 | Phase-aware exits | **A, out of scope** | |

## Clarifications (owner, 4 December 2026)

| ID | Clarification | Built into the design as |
|---|---|---|
| CL-1 | Reaching an intermediate destination suspends new with-trend entries pending a continuation assessment. It does not by itself mean the overall trend is exhausted | The new phase **DESTINATION_REACHED**, separate from EXHAUSTED. Leaves to HEALTHY (confirmed zone break plus 1h CONTINUATION; the destination moves to the next zone), to EXHAUSTED (1h or 4h exhaustion recipe), to CORRECTING, or stays put (pause). `DESIGN.md` section 5 |
| CL-2 | Remaining travel versus a strategy's stop is a per-trade admission assessment, not the market phase. One coherent STP market assessment for all strategies | The phase is global and depends on no per-trade quantity. The room check runs after the phase check in C2, for each idea, and never changes the phase. Every decision record cites the same assessment time. `DESIGN.md` section 2 |

## Scope boundary

**In scope:** changes C-1 to C-7 (`DESIGN.md`).

**Out of scope:**
- new level families (D-6);
- destination upgrades (D-2 C);
- Trade Manager exits (D-7);
- analyser rule changes;
- strategy changes;
- profitability backtests;
- deployment.
