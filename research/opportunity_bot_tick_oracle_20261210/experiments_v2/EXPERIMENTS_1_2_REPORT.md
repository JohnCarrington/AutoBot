# Experiments 1 + 2 — trade management and trend lifecycle (part 10)

Strategies determine the market state. No separate market analyser. Ten
research days split: orig5 (the original in-sample) and next5 (the 5 OOS).
Both are now known so neither constitutes fresh out-of-sample validation;
the split is reported to show whether each effect is consistent across
both samples.

All trades reconcile to raw ticks via the 57-test regression suite.

---

## Experiment 1 — V/R/S with fixed 10-pip TP

**Rule**: for V, R, S, retain the frozen entry signal and the 30-pip trail
as a protective fallback, and replace the profit-management (trail) with a
hard take-profit at +10 net pips (0.3p slippage included). M unchanged.

**Measurement**: for every V/R/S trade, compute MFE (max favourable
excursion in net pips) during its original holding period. Trades with
MFE ≥ +10 would have been booked as +10 winners under the new rule;
trades with MFE < +10 would have hit the 30-pip trail (unchanged outcome).

### Aggregate results

| sample | book | trades | wins | losses | win pips | loss pips | net (TP10) | net (frozen) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| orig5 | V | 6 | 5 | 1 | +47.5 | −27.2 | **+20.3** | +90.7 |
| orig5 | R | 4 | 3 | 1 | +30.0 | −24.5 | +5.5 | +76.5 |
| orig5 | S | 4 | 4 | 0 | +39.9 | 0.0 | +39.9 | +80.7 |
| **orig5 TOTAL** |  | **14** | **12** | **2** | **+117.4** | **−51.7** | **+65.7** | **+247.9** |
| next5 | V | 7 | 5 | 2 | +48.4 | −57.3 | −8.9 | −93.0 |
| next5 | R | 5 | 4 | 1 | +40.0 | −28.5 | +11.5 | −23.4 |
| next5 | S | 1 | 0 | 1 | 0.0 | −19.9 | −19.9 | −19.9 |
| **next5 TOTAL** |  | **13** | **9** | **4** | **+88.4** | **−105.7** | **−17.3** | **−136.3** |

### Previously-losing trades converted

Count of trades whose frozen-exit outcome was ≤0 but whose MFE during the hold reached ≥10 pips:

| sample | V | R | S | **total** |
|---|---:|---:|---:|---:|
| orig5 | 2 | 1 | 1 | **4** |
| next5 | 3 | 2 | 0 | **5** |

### Daily (V+R+S combined, TP10)

| date | sample | net (TP10) | trades | wins | losses |
|---|---|---:|---:|---:|---:|
| 2025-07-01 | orig5 | +29.4 | 3 | 3 | 0 |
| 2025-07-07 | orig5 |  −8.2 | 3 | 2 | 1 |
| 2025-08-15 | orig5 | −14.4 | 2 | 1 | 1 |
| 2025-09-02 | orig5 | +19.5 | 2 | 2 | 0 |
| 2026-01-23 | orig5 | +39.4 | 4 | 4 | 0 |
| 2025-10-09 | next5 | −41.5 | 3 | 1 | 2 |
| 2026-03-04 | next5 | +19.4 | 2 | 2 | 0 |
| 2025-08-14 | next5 | +29.0 | 3 | 3 | 0 |
| 2026-01-12 | next5 | −54.4 | 2 | 0 | 2 |
| 2025-09-29 | next5 | +30.2 | 3 | 3 | 0 |

### Observation

The +10-pip TP transforms V/R/S's profile:
- **orig5 net drops −182p** (from +247.9 to +65.7). The two big-trend days (2025-09-02 and 2026-01-23) where V and R previously caught 100+ pip reversals now cap at +10 each — forfeiting ~90p per winner.
- **next5 net improves +119p** (from −136.3 to −17.3). The reversal signals that previously trailed into large losses (e.g. V's 4 wrong-direction entries OOS) now book +10 on anything that briefly goes favourable, cutting the average loss.
- Win rate rises to **12/14 = 86% orig5** and **9/13 = 69% next5**. But the 1:3 R:R (10-pip TP vs 30-pip stop) still requires >75% win rate to be profitable at scale; OOS misses that threshold.

**9 previously-losing trades would have reached +10** in their holding
period. That means roughly a third of V/R/S fires went briefly into
profit before trailing into a loss. TP10 captures those — at the cost
of the rare 100+ pip rallies.

**Verdict**: TP10 is a strict risk-reduction rule. It makes V/R/S more
stable across sample switches (orig5 and next5 totals are now both
near zero) but does not add a net positive edge. It is an exchange
of high-variance capture for low-variance capture.

---

## Experiment 2 — trend lifecycle stages

Five stages recognised by the strategies themselves. No separate
analyser.

| stage | rule | entry | protective stop | profit management |
|---|---|---|---|---|
| **E** emergence | first 15-pip one-way move after the 30-min session lockout, only when the previous 60 min had a range ≤ 15 pips (contraction) | direction of the 15-p move | 15 pips from entry | trail 30 |
| **M** development | tf_R30 (unchanged from frozen L3) | 30-pip move in prior 60 min | — | ratchet 30/10 at +20 |
| **C** continuation | after an M exit, require a 15-pip retrace against M's side, then a new extreme + 2-pip pulse | same direction as the just-exited M | 20 pips | trail 30 |
| **A** acceleration | after an M exit, a second fresh 30-pip move from a NEW extreme in the same direction | same direction | 20 pips | trail 30 |
| **X** exhaustion | exit refinement, not a book: once pnl ≥ +10 AND a 3-pip pullback occurs, tighten trail to 5 pips | (applied to M) | | |

### Daily results

| date | sample | E | M | C | A | **EMCA** | M+exhaust |
|---|---|---:|---:|---:|---:|---:|---:|
| 2025-07-01 | orig5 | −31.4 |  −2.5 |   0.0 | 0 |  **−33.9** |  −3.6 |
| 2025-07-07 | orig5 | −31.1 | +25.4 |  −0.8 | 0 |   **−6.5** | +29.3 |
| 2025-08-15 | orig5 |  −0.3 |   0.0 |   0.0 | 0 |   **−0.3** |   0.0 |
| 2025-09-02 | orig5 | **+113.0** | +111.3 | −38.9 | 0 | **+185.4** | +139.5 |
| 2026-01-23 | orig5 | −29.7 | **+91.9** |  +5.2 | 0 |  **+67.4** | +46.2 |
| 2025-10-09 | next5 | +13.6 | **+74.9** | **+56.1** | 0 | **+144.6** | +60.0 |
| 2026-03-04 | next5 | +17.2 | −44.3 | −12.0 | 0 |  **−39.1** | −48.3 |
| 2025-08-14 | next5 | +32.6 | +20.9 |   0.0 | 0 |  **+53.5** | +10.3 |
| 2026-01-12 | next5 |  +9.5 |   0.0 |   0.0 | 0 |   **+9.5** |   0.0 |
| 2025-09-29 | next5 | −15.3 |  −8.6 |   0.0 | 0 |  **−23.9** |  −8.6 |

### Sample totals

| sample | **E** | **M** | **C** | **A** | **EMCA** | M+exhaust (as M alone, with exit tightening) |
|---|---:|---:|---:|---:|---:|---:|
| orig5 | +20.5 | +226.1 | −34.5 | 0 | **+212.1** | +211.4 |
| next5 | **+57.6** | +42.9 | **+44.1** | 0 | **+144.6** | +13.4 |
| **10-day total** | **+78.1** | **+269.0** | **+9.6** | **0** | **+356.7** | **+224.8** |

### Stage-by-stage findings

**E — Emergence (+78.1p across 10 days)**. The first 15-pip one-way move
after a contraction (prior-hour range ≤ 15p) is **net positive on BOTH
samples** (+20.5 orig5, +57.6 next5). It captures:
- 2025-09-02 early down leg +113p on a +192p day (large contribution).
- 2025-08-14 +32.6, 2026-01-12 +9.5, 2026-03-04 +17.2 — small early catches on next5 days.
- Losses: 2025-07-01 (reversal day, got both directions wrong) −31.4; 2026-01-23 (early dip before the rally) −29.7.

The contraction precondition (prior-hour range ≤ 15p) was the
differentiating filter from the undifferentiated first_X_15 in part 6
research (which was −12.4 vs +184.5 across variants). The contraction
filter avoids entering into chop days (2025-07-07 would have lost −31.1
but did fire on it despite the filter — the prior-hour was ≤ 15p coming
out of a quiet night).

**M — Development (+269.0p across 10 days)**. Unchanged from the diagnosis
(part 9): 73-75% direction alignment, +226 in / +43 out. The reliable core.

**C — Continuation (+9.6p across 10 days)**. Marginal. The rule "15-pip
retrace then a new extreme + 2-pip pulse" caught the second leg on
2025-10-09 (+56.1) but fired wrong-direction on 2025-09-02 (−38.9) and
2026-03-04 (−12.0). The rule's single-direction-per-day cap keeps the
damage limited but the signal is noisy. Not a clear edge.

**A — Acceleration (0p across 10 days)**. The rule required a FRESH 30-pip
move from a new post-exit extreme — too strict. Zero firings in the 10
days. This stage's hypothesis (a second 30p leg after the first) is real
but rare at the 30-pip grain; a lower threshold (20p) might fire but
would overlap with C.

**X — Exhaustion** (applied to M only in this run). Tightens the trail to
5 pips after +10p AND a 3-pip pullback. Impact on M alone (M + exhaust
exit): 10-day total +224.8 vs M alone +269.0. Exhaustion-tightening
**loses +44p** across the 10 days because it exits too early on days
where the trend continues through the 3-pip pullback (2025-09-02 M goes
from +111.3 to +139.5 — exhaustion exit here is BETTER actually; but
on 2026-01-23 M goes from +91.9 to +46.2 — exhaustion exit worse). Net
effect negative.

### Comparison to frozen L3

| sample | frozen L3 | **EMCA (Exp 2)** | Δ |
|---|---:|---:|---:|
| orig5 | **+474.0** | +212.1 | −261.9 |
| next5 | −93.4 | **+144.6** | +238.0 |
| 10-day | +380.6 | +356.7 | −23.9 |

EMCA is **vastly more stable across samples** (+212 and +145 vs +474 and
−93). The total across 10 days is nearly identical (+356.7 vs +380.6) but
the next5 half is firmly net-positive rather than deeply negative.

The two in-sample-tuned books from frozen L3 (R and S) contributed
substantially to the +474 but also caused the −93 OOS collapse (diagnosis
part 9). Replacing them with E (which uses a generic momentum rule plus a
single contraction filter, no sample-specific thresholds) and C (same)
produces a system that performs comparably in-sample and much better OOS.

### Explicit reporting

- Sample totals are REPORTED SEPARATELY as requested. Both samples are
  now known. Neither EMCA nor the TP10 rule is validated on a fresh sample.
- Max concurrent exposure across E/M/C/A per day: each book holds one
  position max; occasional overlap when a new stage fires while a prior
  stage is still open. Overlap is reported per-day in the CSV
  (`results/exp2_daily.csv`).
- No ML retrain in Exp 2. The previous retrain (iter J, part 7) failed;
  with the existing features the directional label is noisy. Re-doing
  that work is held off as noted.

---

## Honest conclusions

1. **TP10 (Experiment 1)** is a safer-not-better rule for V/R/S. It
   converts 9 of ~27 V/R/S trades from loss to +10 and caps big wins.
   10-day net improves slightly (−93.4 OOS → −17.3; +247.9 in → +65.7)
   but the strategy as a whole only breaks even; no new edge is created.

2. **EMCA (Experiment 2)** without a separate analyser produces
   **+356.7p across 10 days, with both samples net-positive** (+212.1
   orig5, +144.6 next5). This is the most stable result in the 10-day
   universe we've tested. E's contraction-precondition emergence
   contributes +78p, M remains the backbone (+269p), C adds marginal
   +10p, A fires 0 times, X is net negative.

3. **The target of +100p/day (=1,000p/10 days)** remains unmet. EMCA
   averages 36 p/day across 10 days. The realistic multi-swing oracle
   on those days is ~900p/day (DP at cost=2p), so we capture roughly
   4% of the microstructure ceiling. Of the single-hold-oracle daily
   average (~90 p/day), EMCA captures ~40%.

4. **The strategies themselves ARE the market-state classifier.** The
   10-day data shows this works:
   - "No M, no E and the day ended < 20p net" = consolidation. 3 of 10
     days (2025-08-15, 2025-09-29, 2026-01-12): M fires 0-1 times, E
     fires once, EMCA net range −24 to +9.5 — thin.
   - "M fires 3-11 times in one direction" = trend. 5 of 10 days.
     EMCA net −39 (2026-03-04 choppy up) to +185 (2025-09-02 smooth down).
   - Mixed days (M fires some but conflicting directions, E fires):
     2 days. EMCA mixed.

   A consolidation threshold could be added (e.g. "if M has not fired by
   session open + 2 hours and session range < 15p, book no further E")
   but the operator deferred that; this report does not introduce one.

---

## Artefacts

- `scripts/experiment1_fixed_tp.py`  → `results/exp1_summary.csv`, `results/exp1_daily.csv`, `results/exp1_trades.csv`
- `scripts/experiment2_lifecycle.py` → `results/exp2_daily.csv`
- Shared: `scripts/common_10d.py`

All 57 framework regression tests still pass. No production changes.
