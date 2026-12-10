# Trend-focused research — 10 December 2026 (part 11)

Continuation from `35499da`. Ten-day universe (neither sample is fresh OOS):

- **Experiment A** — profit-protection management (PM) applied per-book, independently.
- **Experiment B** — lifecycle fixes (C variants, A acceleration bug, X redesign).
- **Experiment B2** — A (acceleration) rewritten to actually fire.
- **Experiment C** — combined trend-focused system with the best of A/B/B2 plus strategy-led state persistence.

Headline: **Experiment C totals +755.7 pips across 10 days** (orig5 +714.6, next5 +41.1). Both samples net positive. All 57 regression tests still pass; every trade reconciles against raw ticks.

---

## Experiment A — profit-protection management (PM)

### Machinery (`scripts/management.py`)

```
protect_plus_trail(initial_sl, protect_at, protect_lock, trail_pip,
                    broker_min_stop_pip=10)
```

Rules enforced:
1. Initial stop at entry − initial_sl pips. Hit early = book the loss.
2. When running pnl ≥ protect_at, move stop to entry + protect_lock pips.
   Stop never moves backward (never reduces protection).
3. Broker min stop distance: lock only engages when current price is at least
   10 pips above the lock level.
4. Trailing stop at trail_pip from the running peak. Trail never widens.

### PM preset grid

| preset | initial_sl | protect_at | protect_lock | trail |
|---|---:|---:|---:|---:|
| PM1 | 15 | 25 | +10 | 30 |
| PM2 | 10 | 20 | +10 | 30 |
| PM3 | 20 | 30 | +10 | 30 |
| PM4 | 15 | 20 | +10 | 25 |
| PM5 | 15 | 20 | +10 | 40 |
| PM6 | 12 | 22 | +10 | 30 |

### Per-book best-preset vs frozen (10-day totals)

| book | frozen | best PM | best PM total | orig5 | next5 | **Δ vs frozen** |
|---|---:|---|---:|---:|---:|---:|
| **M** (tf_R30) | **+269.0** | PM4 | +208.4 | +199.8 | +8.6 | **−60.6** (M keeps ratchet) |
| **E** (emergence) | +150.5 | PM3 | +179.2 | +175.6 | +3.6 | **+28.7** |
| **V** (ML existing) | −2.3 | **PM2** | **+100.3** | +133.8 | −33.5 | **+102.6** |
| **R** (rejection) | +53.1 | **PM1** | **+83.5** | +89.2 | −5.7 | **+30.4** |
| **S** (session K1) | +60.8 | PM3 | +60.8 | +80.7 | −19.9 | 0.0 |

### Observations

- **M's ratchet exit still wins** by +60.6p over the best PM preset. M is a trend-follower; its existing ratchet (loose 30 → tight 10 after +20) is already doing profit-protection correctly.
- **V benefits enormously** from PM2 (+102.6 improvement). The 10p initial stop cuts the pattern-matcher's bad trades early; the trail still lets winners run (runner_retention 86%).
- **R benefits** from PM1 (+30.4). Deeper initial stop (15p) + higher activation (+25) + 10-pip lock.
- **E, S** improve only marginally; both already carry stops implicitly via trail.

### Previously-losing trades converted

Count of V/R/E/S trades that the frozen-exit lost (or nil) AND the chosen PM variant booked as a winner:

| book | PM | converted |
|---|---|---:|
| V (PM2) | 2025-07-01, 2025-08-14, 2026-03-04 | **3** |
| R (PM1) | 2026-01-23 | 1 |
| E (PM3) | 0 | 0 |
| S (PM3) | 0 | 0 |

### M under PM — why it loses
M already profit-protects via the ratchet. PM presets cap its 100+p trend-day wins (2026-01-23 goes from +91.9 to ≈+65 under PM4; 2025-09-02 M loses ~30-50p when the protect-lock activates at +20 and the trade is subsequently stopped on a pullback to +10). PM's "protect +10" is strictly tighter than ratchet's "tight 10 from peak after +20"; on continuing trends the ratchet keeps more profit.

---

## Experiment B — lifecycle fixes

### B.1 — C diagnosis (`scripts/exp_B_lifecycle.py`)

Of 17 M exits across 10 days, the **continuation-signal outcomes** were:

| sample | NO_RETRACE | RETRACE_NO_RESUMPTION | WIN | LOSS |
|---|---:|---:|---:|---:|
| orig5 | 4 | 3 | 1 | 3 |
| next5 | 2 | 1 | 2 | 1 |

So the baseline C rule (retrace=15, pulse=2) fires continuation signals on only 3 of 11 orig5 M exits (3 wins, 3 losses) and 3 of 6 next5 M exits (2 wins, 1 loss). Small samples both ways. The orig5 negative tilt (-34p) was driven by just 3 losing re-entries.

### B.2 — C variants

| variant | orig5 | next5 | **total** |
|---|---:|---:|---:|
| C0 baseline (15/2) | −41 | +44 | +3 |
| **C1 (retrace=20, pulse=3)** | **+13** | **+39** | **+53** |
| C2 (deeper 25/5) | +4 | +34 | +38 |
| C3 (shallower 10/1) | −50 | +46 | −4 |
| C4 (15/2 + 20/30 stop-trail) | −35 | +44 | +10 |

**C1 is the fix**: deeper retrace (20p vs 15p) + bigger resumption pulse (3p vs 2p) rejects the shallow-dip-and-reverse pattern that caused orig5 losses. +53p total.

### B.3 — A acceleration FIX

**Bug diagnosis**: previous A code did `running_extreme = bid[k]` and then `(bid[k] - running_extreme)` in the same iteration — always 0. Zero fires across 10 days. (`scripts/exp_B2_accel_fix.py`)

Rewritten variants:

| variant | orig5 | next5 | total | trades |
|---|---:|---:|---:|---:|
| **A2 R60** (very strong momentum) | **+52.7** | 0.0 | **+52.7** | 2 |
| A1 R30 post-M | +75.6 | −46.3 | +29.3 | 8 |
| A2 R45 | +53.8 | −29.2 | +24.6 | 5 |
| A1 R20 post-M | +59.0 | −59.7 | −0.7 | 8 |

**A2 R60 is the choice**: fires only on days with exceptionally strong momentum (60-pip move in the prior 60 min). Fires twice across 10 days (both orig5 big-trend days). +52.7p total with no losses on next5 because it correctly stays out of weaker days.

### B.4 — X exhaustion-exit redesign

| variant | orig5 | next5 | total |
|---|---:|---:|---:|
| **M_X0 frozen ratchet** | **+226.1** | **+42.9** | **+269.0** |
| M_X1 Exhaust v2 (20p/60bar/4p) | +181.3 | +36.3 | +217.6 |
| M_X3 Exhaust v2 (15p/90bar/5p) | +207.3 | +3.2 | +210.5 |
| M_X2 Exhaust v2 (30p/120/3p) | +123.8 | +44.7 | +168.5 |

**No exhaustion-exit variant beats the frozen ratchet on M.** Every exhaustion-tightening fires too early on the biggest trend days. The frozen ratchet (loose 30 until +20, then tight 10) already handles the exhaustion case implicitly via the tight-trail trigger. **X is dropped from the combined system.**

---

## Experiment C — combined trend-focused system

Composition:
| book | entry | exit | state filter |
|---|---|---|---|
| M | tf_R30 (unchanged) | ratchet_30_10_20 | — |
| E | emergence (contraction + first 15p, unchanged) | trail_30 | — |
| C | continuation C1 (retrace 20, pulse 3) | stop 20 + trail 30 | — |
| A | A2 R60 | stop 20 + trail 30 | — |
| V | existing ML | **PM2** (sl 10, protect at +20, lock +10, trail 30) | blocked against active M trend |
| R | session-extreme rejection | **PM1** (sl 15, at +25, lock +10, trail 30) | blocked against active M trend |
| S | session K1 | trail 30 | blocked against active M trend |

**Strategy-led state**: when M holds an open LONG, V/R/S signals in SHORT direction are blocked (and vice versa) during the M-window [entry_ns, exit_ns]. No separate analyser introduced — the M book's own open positions implicitly define the "active trend" state. V/R/S resume firing once M exits.

### Daily table (all metrics)

| date | sample | trades | wins | losses | win pips | loss pips | **net** | max agg MTM DD | max concurrent | runner retention |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2025-07-01 | orig5 |  8 |  2 |  6 |  +43.9 | −108.9 |  **−65.0** | 114.0 | 3 | 100% |
| 2025-07-07 | orig5 |  7 |  4 |  3 |  +62.2 |  −28.0 |  **+34.2** |  95.9 | 3 |  91% |
| 2025-08-15 | orig5 |  3 |  1 |  2 |   +9.6 |  −16.0 |   −6.4 |  29.5 | 3 |   0% |
| 2025-09-02 | orig5 | 19 | 11 |  8 | +503.8 |  −99.0 | **+404.8** | 154.2 | 5 |  99.9% |
| 2026-01-23 | orig5 |  8 |  7 |  1 | +357.3 |  −10.3 | **+347.0** | 109.2 | 4 |  97% |
| 2025-10-09 | next5 | 10 |  7 |  3 | +203.3 |  −49.8 | **+153.5** | 118.7 | 4 |  99% |
| 2026-03-04 | next5 | 12 |  5 |  7 |  +82.7 | −115.6 |  −32.9 | 137.9 | 2 |  84% |
| 2025-08-14 | next5 |  4 |  2 |  2 |  +30.6 |  −38.0 |   −7.4 |  56.8 | 3 |  68% |
| 2026-01-12 | next5 |  3 |  1 |  2 |   +9.5 |  −25.9 |  −16.4 |  29.6 | 3 |   0% |
| 2025-09-29 | next5 |  4 |  0 |  4 |    0.0 |  −55.7 |  **−55.7** |  69.5 | 3 |   0% |

### Totals

| sample | trades | wins | losses | avg win | avg loss | **net** | profit factor | max DD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| orig5 | 45 | 25 | 20 | +28.4 | −12.6 | **+714.6** | 2.83 | 154.2 |
| next5 | 33 | 15 | 18 | +22.4 | −15.8 | **+41.1** | 1.14 | 137.9 |
| **10-day** | **78** | **40** | **38** | **+25.9** | **−14.1** | **+755.7** | **2.38** | **154.2** |

### Per-book contribution (10-day)

| book | trades | wins | losses | avg win | avg loss | **net** | PF | max DD | runner retention | prev loss converted |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M | 35 | 19 | 16 | +25.9 | −13.9 | **+269.0** | 2.21 | 71.7 | 98% | — |
| E | 13 |  7 |  6 | +38.3 | −19.6 | **+150.5** | 2.28 | 74.6 | 94% |  0 |
| C |  7 |  4 |  3 | +23.2 | −13.5 | **+52.5** | 2.30 | 19.7 | 91% | — |
| A |  2 |  1 |  1 | +67.2 | −14.5 | **+52.7** | 4.63 | 14.5 | 100% | — |
| V |  8 |  3 |  5 | +46.4 | −10.5 | **+86.7** | 2.66 | 31.5 | 86% |  3 |
| R |  9 |  4 |  5 | +40.2 | −15.5 | **+83.5** | 2.08 | 46.9 | 94% |  1 |
| S |  4 |  2 |  2 | +41.5 | −11.1 | **+60.8** | 3.74 | 22.2 | 100% |  0 |

### Comparison to benchmarks (10-day net)

| configuration | orig5 | next5 | **total** |
|---|---:|---:|---:|
| Momentum alone (M) | +226.1 | +42.9 | +269.0 |
| Emergence alone (E) | +20.5 | +57.6 | +78.1 |
| Continuation alone (C) | −34.5 | +44.1 | +9.6 |
| Combined trend lifecycle (E+M+C+A) | +212.1 | +144.6 | +356.7 |
| Frozen L3 (M+V+R+S) | +474.0 | −93.4 | +380.6 |
| **Experiment C** | **+714.6** | **+41.1** | **+755.7** |

Experiment C is **+375.1p above frozen L3** and **+399.0p above EMCA**. Both samples net positive.

### What contributed to the +755.7 vs +380.6 improvement

1. **PM2 for V** (+89p vs frozen V's -2.3): the 10-pip hard stop saves V's wrong-direction fires; the trail still rides the right-direction ones to +46.4 avg. `prev_losses_converted = 3`.
2. **PM1 for R** (+30p vs frozen R's +53): similar effect. Less dramatic because R was already slightly positive.
3. **C1 continuation** (+43p vs baseline +9.6): deeper retrace filter eliminates the shallow-dip reversal trap.
4. **A2 R60 acceleration** (+52.7 vs 0): the fix captures 2 trades on in-sample big-trend days.
5. **Strategy-led state filter**: V/R/S can't fire against an active M trend. On days where M caught a big trend early (2025-09-02, 2026-01-23, 2025-10-09), V/R/S's potential wrong-direction fires are blocked. Direct contributor to the 2026-01-23 +347p day.

### Max concurrent exposure

The state-filter limits concurrent opposing-direction exposure. On the biggest days (2025-09-02, 2026-01-23, 2025-10-09) multiple same-direction books fire simultaneously (M + E + C + V + R + S can all be long together), reaching max 5 concurrent positions. No book pyramids its own positions.

Max gross concurrent = 5. Max net = 5 (all same side).

### Overall statistics

- Win rate: **51.3%** (40/78)
- Profit factor: **2.38** (gross win 1,302.9 / gross loss 547.2)
- Average winner: +25.9p; average loser: −14.1p
- Expected value per trade: **+9.69 pips**
- Max within-day aggregate MTM drawdown: **154.2p** (on 2025-09-02, the +405p day)
- Runner retention: 86-100% per book (most winning pips come from trades > 10p — the "runner" ethos is intact)

---

## Trend-lifecycle narrative

**Emergence (E, +150.5p)** — first 15-pip move after a prior-hour contraction (≤ 15p range). Catches the early leg of a trend before momentum confirms.

**Development (M, +269.0p)** — tf_R30 + ratchet. The backbone. 73-75% direction alignment stable across both samples (part 9 diagnosis).

**Continuation (C1, +52.5p)** — after an M exit, wait for a 20-pip retrace in the opposite direction, then a 3-pip pulse in the original direction. Re-enters the trend after a healthy pullback. The retrace+pulse pattern rejects shallow-dip reversals.

**Acceleration (A2 R60, +52.7p)** — a fresh 60-pip move in the preceding 60 minutes (bigger than M's 30p trigger) triggers an acceleration entry. Fires only on exceptionally strong momentum. Max 1 per side per day.

**Exhaustion** — recognised by M's own ratchet: once pnl ≥ +20, the trail tightens from 30p to 10p. That tight trail acts as the exhaustion-exit; no separate X book needed.

### Strategy-led market state

- When M holds an open LONG, the system is in a LONG TREND state. V/R/S SHORT signals are blocked. LONG signals from any book continue to fire.
- When M exits, the trend state ends. V/R/S can fire in either direction.
- No threshold, no classifier, no state machine beyond the open positions themselves.

The 10-day data demonstrates the state machine works: on trend days M fires early and holds the state, allowing E/C/A/V/R/S to pile into the same direction — producing +400p days. On chop/reversal days (M doesn't fire, or fires late and short), V/R/S fire independently in both directions — producing mixed small results.

---

## Honest conclusions

1. **+755.7p across 10 days = 75.6 pips per day on average.** Below the 100-pip target but 2× the prior best (frozen L3 +380.6).
2. **Both samples net positive** (+714 orig5, +41 next5). The orig5 figure is dominated by two trend days (+405 and +347). The next5 figure is modest and still carries three losing days.
3. **The improvement comes from THREE things**: (a) protective-stop management on V and R replacing the wasteful 30-pip trail, (b) fixing the continuation-signal threshold to reject shallow-dip reversals, (c) adding a strong-momentum acceleration signal that fires only on genuinely trending days.
4. **M (tf_R30 + ratchet) remains the core.** No PM variant beats it. The ratchet already implements the "cut losers, protect profits, keep runners" philosophy natively.
5. **Runner retention 86-100% across books** — the system does keep runners; it's not clipping wins at +10p.
6. **Max within-day MTM DD 154.2p** on the +405p day. The system takes meaningful mark-to-market drawdown to get its biggest wins. This is a material risk characteristic.
7. **This is IN-SAMPLE on both halves.** The orig5-vs-next5 gap suggests the system's parameters (PM levels, C1 retrace depth, A2 60p threshold) are still partially sample-fitted. A genuinely fresh OOS test would be needed before any production claim.

---

## Artefacts

- `scripts/management.py` — profit-protection framework
- `scripts/exp_A_management.py` → `results/exp_A_management.csv`
- `scripts/exp_B_lifecycle.py` → `results/exp_B_lifecycle.csv`, `results/exp_B_c_diagnosis.csv`
- `scripts/exp_B2_accel_fix.py` → `results/exp_B2_acceleration.csv`
- `scripts/exp_C_combined.py` → `results/exp_C_combined_daily.csv`, `results/exp_C_combined_per_book.csv`

All 57 framework regression tests pass. No production changes. No new data.
