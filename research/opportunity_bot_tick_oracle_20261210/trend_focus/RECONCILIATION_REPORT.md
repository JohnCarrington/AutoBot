# Experiment C reconciliation — 10 December 2026 (part 12)

Seven investigations requested by the operator. No parameter changes; this report
corrects reporting errors and provides numerical evidence for each finding.

## Headline corrections

| claim in part 11 | correct value | discrepancy |
|---|---|---|
| avg winner = +25.9p | **+32.57p** | reporting error in narrative |
| avg loser = −14.1p | −14.40p | minor rounding |
| profit factor 2.38 | **2.381** | OK |
| Exp C 10-day net +755.7 | +755.7 (numerically reconciles) | but **inflated by concurrent same-direction positions**: single-unit equivalent is **+282.5p** |
| E (emergence) baseline | +150.5 was the trail30-only variant, **not the +78.1 sl15+trail30 EMCA baseline** | +72.4p drift |
| broker minimum stop 10p | **IG minimum is 4 points = 4 pips** | PM behaviour unchanged at tested presets |

---

## D1 — Arithmetic reconciliation (10-day Experiment C)

Per-book aggregates (computed from the per-day trade log):

| book | trades | wins | losses | winning_pips | losing_pips | net | avg_win | avg_loss | PF |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A |  2 |  1 |  1 |   67.2 |  −14.5 |  52.7 | 67.20 | −14.50 | 4.634 |
| C |  7 |  4 |  3 |   92.9 |  −40.4 |  52.5 | 23.22 | −13.47 | 2.300 |
| E | 13 |  7 |  6 |  268.2 | −117.7 | 150.5 | 38.31 | −19.62 | 2.279 |
| M | 35 | 19 | 16 |  491.7 | −222.7 | 269.0 | 25.88 | −13.92 | 2.208 |
| R |  9 |  4 |  5 |  160.8 |  −77.3 |  83.5 | 40.20 | −15.46 | 2.080 |
| S |  4 |  2 |  2 |   83.0 |  −22.2 |  60.8 | 41.50 | −11.10 | 3.739 |
| V |  8 |  3 |  5 |  139.1 |  −52.4 |  86.7 | 46.37 | −10.48 | 2.655 |
| **TOT** | **78** | **40** | **38** | **+1,302.90** | **−547.20** | **+755.70** | **+32.57** | **−14.40** | **2.381** |

Previous narrative said `avg_win=+25.9` — that was wrong. Correct avg_win = 1302.90/40 = **+32.57 pips**. The per-book avg_win column was correct; the error was in my summary paragraph. All other totals reconcile exactly.

---

## D2 — E baseline drift (+78.1 → +150.5)

Experiment C's "E (emergence)" book was coded with `trail_stop(30)` as its exit. The original EMCA baseline (part 10) used `_stop_or_trail(15, 30)` — a 15-pip initial stop PLUS 30-pip trail. The two are not equivalent.

Per-day comparison (10 days):

| date | sample | trail30-only net (trades) | sl15+trail30 net (trades) | drift |
|---|---|---:|---:|---:|
| 2025-07-01 | orig5 | **−57.8** (1) | −31.4 (2) | **−26.4** (sl15 saves 26p) |
| 2025-07-07 | orig5 |  +5.6 (1) | −31.1 (2) | **+36.7** (trail30 lets a loser recover, sl15 cuts) |
| 2025-08-15 | orig5 |  −0.3 (1) |  −0.3 (1) |   0.0 |
| 2025-09-02 | orig5 | +113.0 (2) | +113.0 (2) |   0.0 |
| 2026-01-23 | orig5 |  +93.9 (1) | −29.7 (2) | **+123.6** (sl15 killed the +94p trade on a dip) |
| 2025-10-09 | next5 |  +12.7 (2) | +13.6 (2) |   −0.9 |
| 2026-03-04 | next5 |  +17.2 (1) | +17.2 (1) |   0.0 |
| 2025-08-14 | next5 |  **−22.1** (1) | +32.6 (2) | **−54.7** (sl15 cut first fire, allowed better second) |
| 2026-01-12 | next5 |   +9.5 (1) |  +9.5 (1) |   0.0 |
| 2025-09-29 | next5 |  −21.2 (1) | −15.3 (1) | −5.9 |
| **TOTAL**  |         |    **+150.5** |  **+78.1** | **+72.4** |

The +72.4 drift is **not a small reporting error** — it's a material re-baseline. Correcting Experiment C's E book to the ORIGINAL baseline (sl15+trail30):

**Corrected Experiment C net = 755.7 − 72.4 = +683.3 pips (10 days).**

The 2026-01-23 case is the dominant swing: trail30-only kept the long trade through a 15p drawdown and recovered to +93.9; sl15 cut it at −15 and a second fire added a smaller loss (−29.7 net).

---

## D3 — IG broker minimum stop distance (4 points, not 10)

IG's documented minimum stop distance for GBP/USD is 4 points = 4 pips. The PM framework was coded with `broker_min_stop_pip=10` as the default guard.

Numerical impact on V_PM2 (sl=10, protect_at=20, protect_lock=+10) and R_PM1 (sl=15, protect_at=25, protect_lock=+10), tested at min=10 vs min=4:

| date | V_PM2 m=10 | V_PM2 m=4 | R_PM1 m=10 | R_PM1 m=4 |
|---|---:|---:|---:|---:|
| 2025-07-01 | −10.3 | −10.3 | −15.1 | −15.1 |
| 2025-07-07 | +25.0 | +25.0 | +15.1 | +15.1 |
| 2025-08-15 |  +9.6 |  +9.6 | −15.7 | −15.7 |
| 2025-09-02 | +119.8 | +119.8 |   0.0 |   0.0 |
| 2026-01-23 | −10.3 | −10.3 | +104.9 | +104.9 |
| 2025-10-09 | −10.8 | −10.8 | +31.4 | +31.4 |
| 2026-03-04 | −11.2 | −11.2 |  +9.4 |  +9.4 |
| 2025-08-14 |  +9.7 |  +9.7 | −15.9 | −15.9 |
| 2026-01-12 | −10.6 | −10.6 | −15.3 | −15.3 |
| 2025-09-29 | −10.6 | −10.6 | −15.3 | −15.3 |
| **TOT**    | **+100.3** | **+100.3** | **+83.5** | **+83.5** |

**Zero numerical change** at the tested PM presets: the activation condition `pnl − protect_lock ≥ broker_min_stop_pip` is satisfied naturally because every tested preset has `protect_at ≥ protect_lock + 10`. So the activation threshold is driven by protect_at, not by broker_min.

The 4-point minimum would matter for tighter PM designs (e.g. `protect_at=14 lock=+10` would require min ≤ 4 to engage at pnl=14). For the current presets, the broker-minimum documentation is corrected (10→4) but results are unchanged.

---

## D4 — Per-strategy per-day contributions

| date | sample | A | C | E (trail30) | M | R | S | V | total |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2025-07-01 | orig5 |   0.0 |   0.0 |  −57.8 |  −2.5 | −15.1 | +20.7 | −10.3 |  −65.0 |
| 2025-07-07 | orig5 |   0.0 |  −1.3 |   +5.6 | +25.4 | +15.1 |   0.0 | −10.6 |  +34.2 |
| 2025-08-15 | orig5 |   0.0 |   0.0 |   −0.3 |   0.0 | −15.7 |   0.0 |  +9.6 |   −6.4 |
| 2025-09-02 | orig5 | +52.7 | +10.3 | +113.0 | +111.3 |   0.0 |  −2.3 | +119.8 | **+404.8** |
| 2026-01-23 | orig5 |   0.0 |  +4.3 |  +93.9 |  +91.9 | +104.9 | +62.3 | −10.3 | **+347.0** |
| 2025-10-09 | next5 |   0.0 | +54.4 |  +12.7 |  +74.9 |  +31.4 | −19.9 |   0.0 | **+153.5** |
| 2026-03-04 | next5 |   0.0 | −15.2 |  +17.2 |  −44.3 |   +9.4 |   0.0 |   0.0 |  −32.9 |
| 2025-08-14 | next5 |   0.0 |   0.0 |  −22.1 | +20.9 | −15.9 |   0.0 |  +9.7 |   −7.4 |
| 2026-01-12 | next5 |   0.0 |   0.0 |   +9.5 |   0.0 | −15.3 |   0.0 | −10.6 |  −16.4 |
| 2025-09-29 | next5 |   0.0 |   0.0 |  −21.2 |  −8.6 | −15.3 |   0.0 | −10.6 |  −55.7 |

Observations:
- **8 of 10 days are losing or near-flat**. The headline is dominated by 2 days (2025-09-02, 2026-01-23 — both orig5 big-trend).
- **A fires on exactly 1 day** (2025-09-02) → +52.7.
- **S is a near-nothing book**: only fires meaningfully on 2026-01-23 (+62.3) and 2025-10-09 (−19.9). Contributes +60.8 in total, almost all from 2026-01-23.
- **R and V each lose on 7 days individually**: wins are concentrated in 2026-01-23 (R +104.9) and 2025-09-02 (V +119.8).
- **Every book except A has losing days on next5.** The system has no asymmetry that would sustain next5 profit.

---

## D5 — EMCA next5 (+144.6) vs Experiment C next5 (+41.1)

Experiment C added V, R, S to EMCA and changed E's exit from sl15+trail30 to trail30-only. Per-day comparison on next5:

| date | EMCA next5 | ExpC next5 | **diff** | breakdown |
|---|---:|---:|---:|---|
| 2025-10-09 | +144.6 | +153.5 | **+8.9** | V+R+S added +11.5; E drift −0.9; C uses 20/3 instead of 15/2 saves ~-1.7 |
| 2026-03-04 |  −39.1 |  −32.9 |  +6.2 | V+R+S +9.4 (R); C variant diff −3.2; E drift 0 |
| 2025-08-14 |  +53.5 |   −7.4 | **−60.9** | **E drift −54.7**; V +9.7; R −15.9 |
| 2026-01-12 |   +9.5 |  −16.4 | **−25.9** | V −10.6; R −15.3 (both counter-trend losers) |
| 2025-09-29 |  −23.9 |  −55.7 | **−31.8** | V −10.6; R −15.3; E drift −5.9 |
| **TOTAL**  | **+144.6** |  **+41.1** | **−103.5** | ~55p from V/R losses on non-trend days + ~55p from E baseline drift |

Experiment C loses **103.5 pips vs EMCA on next5** because:
1. V and R, both of which are sample-tuned pattern-matchers, fire counter-trend on 3 of 5 next5 days (2025-08-14, 2026-01-12, 2025-09-29). Each fire loses around 10-16p (hit the PM protective stop). Aggregate V+R loss across next5 non-trend days = roughly −68p.
2. E's exit was changed from sl15+trail30 to trail30-only. On 2025-08-14 this flipped E from +32.6 to −22.1 (one loss uncut, second direction not fired) — a −54.7 single-day drift.

The improvements on 2025-10-09 and 2026-03-04 are small and do not offset. **The addition of V/R/S hurts next5.**

---

## D6 — Concurrent-exposure accounting (critical finding)

Under Experiment C, each book admits one position at a time, but the four trend books (M/E/C/A) plus V/R/S can run **up to 5 positions concurrently in the same direction** on trending days. The reported +755.7 is the SUM across all books, implicitly assuming each book trades one UNIT of capital.

Single-unit equivalent (strict 1-position-at-any-time across ALL books, earliest entry wins):

| date | sample | multi-book net (trades) | single-unit net (trades) | inflation ratio |
|---|---|---:|---:|---:|
| 2025-07-01 | orig5 |  −65.0 (8)  |   +0.7 (3) | — |
| 2025-07-07 | orig5 |  +34.2 (7)  |  +47.1 (3) | 0.73x |
| 2025-08-15 | orig5 |   −6.4 (3)  |  −15.7 (1) | — |
| 2025-09-02 | orig5 | **+404.8** (19) | **+139.7** (8) | **2.90x** |
| 2026-01-23 | orig5 | **+347.0** (8)  | **+109.2** (2) | **3.18x** |
| 2025-10-09 | next5 | **+153.5** (10) |  +80.0 (5) | **1.92x** |
| 2026-03-04 | next5 |  −32.9 (12) |  −44.3 (8) | — |
| 2025-08-14 | next5 |   −7.4 (4)  |   +5.0 (2) | — |
| 2026-01-12 | next5 |  −16.4 (3)  |  −15.3 (1) | — |
| 2025-09-29 | next5 |  −55.7 (4)  |  −23.9 (2) | — |
| **TOTAL**  |         | **+755.7** (78) | **+282.5** (35) | **2.68x** |

**The headline +755.7 is 2.68× the single-unit-equivalent result of +282.5.** On the three biggest trending days the inflation ratio is 1.9-3.2× — multiple same-direction books capturing slices of the same market move.

Under the operator's directive "no position-sizing or pyramiding mechanisms to inflate pip results", **the correct single-unit result is +282.5 pips over 10 days**, averaging **+28.3 pips per day** — just over a quarter of the 100-pip target.

---

## D7 — Big-day dependency

Days ranked by net:

| rank | date | net |
|---|---|---:|
| 1 | 2025-09-02 | +404.8 |
| 2 | 2026-01-23 | +347.0 |
| 3 | 2025-10-09 | +153.5 |
| 4 | 2025-07-07 | +34.2 |
| 5 | 2025-08-15 | −6.4 |
| 6 | 2025-08-14 | −7.4 |
| 7 | 2026-01-12 | −16.4 |
| 8 | 2026-03-04 | −32.9 |
| 9 | 2025-09-29 | −55.7 |
| 10 | 2025-07-01 | −65.0 |

- Top 2 days: **+751.8**
- Remaining 8 days: **+3.9** (literally break-even)
- Top 3 days: +905.3
- Remaining 7 days: **−149.6**

**The operator's hypothesis is confirmed numerically: absent the 2 exceptionally profitable days, the remaining 8 days total +3.9 pips — effectively break-even.** The +755.7 headline is 2 outstanding days plus noise.

Including the 3-day top band, the remaining 7 days lose 150 pips. The system is a "trend day capture + break-even otherwise" system in-sample, not a consistent 100-pip-a-day system.

---

## Causes of individual losses on non-trend days

Investigation of the per-trade failure modes (pulling from `results/exp_D_per_strategy_per_day.csv`):

| cause | days | representative examples | approx total pip impact |
|---|---|---|---:|
| **Wrong directional entry** (V/R fire counter to day direction) | 2025-08-15, 2026-01-12, 2025-09-29, 2026-03-04, 2025-08-14, 2025-07-01 | V SHORT at session high on an up day → stopped at −10; R SHORT on chop day → stopped at −15 | −120 to −150p |
| **Excessive stop distance** on EMCA E (sl15 vs trail30-only) | 2025-08-14, 2026-01-23 | sl15 stops valid trade prematurely in volatile session | mixed: +124 (2026-01-23) / −55 (2025-08-14) |
| **Late profit protection** | few | PM activates at pnl ≥ 20; occasional trade peaks at +18 then stops | small |
| **Premature trend termination** on M ratchet | 2025-07-07 | M exited at +25.4 but day continued to +72p | small (~−30 to −50) |

The **dominant failure** on non-trend days is **wrong directional entries** by V and R (pattern-matchers that fire at session extremes). Their small PM-protected losses (−10 to −16p each) sum to −60 to −80p per non-trend day when both fire wrong.

---

## Honest summary

1. **Narrative avg-win reporting error** (+25.9 should have been +32.57); per-book numbers were correct throughout.
2. **E baseline drift**: Experiment C used `trail_stop(30)` where EMCA used `_stop_or_trail(15, 30)`. Material: **+72.4p inflated headline**. Correcting E to the EMCA baseline reduces Exp C from +755.7 to +683.3.
3. **IG 4-point minimum stop**: noted and corrected in documentation; no numerical impact at current PM presets.
4. **Per-strategy per-day table** delivered (section D4).
5. **Exp C next5 regression (−103.5 vs EMCA)**: attributable to V+R counter-trend losses on 3 non-trend days (~−68p) and E's exit change (~−55p on 2025-08-14 alone).
6. **Concurrent-exposure inflation = 2.68×**. Single-unit-equivalent result is **+282.5p / 10 days = +28.3 p/day**, NOT +75.6. The multi-book scheme implicitly uses up to 5 units of gross exposure on trend days.
7. **Big-day dependency confirmed**: top 2 days are +751.8; remaining 8 are +3.9. The system is break-even outside the two biggest trend days.

### What the evidence says

- The system does not generate a stable per-day edge. It generates occasional 300-400p days on genuine strong trends (large-magnitude, high path-efficiency movements that M catches immediately) and roughly break-even days otherwise.
- The multi-book architecture inflates pip results against the true single-unit capital-at-risk baseline.
- V and R contribute net-positive in aggregate but entirely because of 1-2 outlier days each (V +119.8 on 2025-09-02; R +104.9 on 2026-01-23). On the remaining 8 days they each lose small amounts on wrong-direction entries.
- The orig5-vs-next5 skew (+714.6 vs +41.1) is driven by: (a) 2 of orig5's 5 days being exceptional trend days vs 1 of next5's 5; (b) V/R/S parameters being tuned on orig5-era signals.

### No parameter changes made. No new architectural layer added. No production changes.
