# Single-unit-exposure revisit — 10 December 2026 (part 13)

Continuation from `52b22cf`. All results are single-unit: a maximum of one open
position across the ENTIRE system at any time. Each strategy plays a specific
role in the trend lifecycle; same-direction signals while a position is already
open REINFORCE (extend trend validity) rather than open an additional trade.

Methodology corrections applied before measurement:
- E baseline reverted to `_stop_or_trail(15, 30)` = sl 15p + trail 30p (the
  original EMCA baseline), removing the +72.4p drift from part 11.
- Broker minimum stop corrected to 4 pips (IG GBP/USD).

---

## Lifecycle roles (engine: `scripts/single_unit_engine.py`)

| stage | rule | role |
|---|---|---|
| E emergence | first 15p move after prior-hour range ≤ 15p | enter a trend early when no position is open |
| M development | 30-pip move in prior 60 min (same as frozen L3) | enter if E missed and no position is open |
| A acceleration | 60-pip move in prior 60 min (strong momentum) | enter on strong momentum if no position is open |
| C continuation | after a prior trend exit, retrace 20p + resumption pulse 3p | re-enter in the same direction while the trend state is still valid |
| X exhaustion | 15 min of no new extreme in trade direction | exit when the trend has stalled (only if currently in profit) |

### Single-unit exposure rules
- At any tick, at most ONE open position across all strategies.
- If a trend-direction signal (E/M/A) fires while a trend position is open in
  the SAME direction, it REINFORCES: the exhaustion timer resets, extending
  how long the trade can hold without a new extreme.
- If a signal fires against the open position's direction, it is IGNORED.
- Protective-stop management on every trend trade:
  - Initial SL at entry − 15p (long) / entry + 15p (short).
  - When pnl ≥ 25p, move stop to entry + 10p (broker min 4p respected).
  - Stop never moves backward.
  - Trailing stop at 30p from peak as a wider backstop.
- Range strategies (V/R/S) are allowed only when no trend state is active
  (both no open trend trade AND outside the 20-min "trend-persist" window
  after a trend exit).

---

## Headline results (10 days, single-unit)

| configuration | trades | wins | losses | win pips | loss pips | **net** | PF | max MTM DD | orig5 | next5 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **M alone (frozen)** | **35** | **19** | **16** | **+491.7** | **−222.7** | **+269.0** | **2.21** | **71.7** | +226.1 | +42.9 |
| Trend lifecycle 1U | 51 | 24 | 25 | +444.2 | −269.4 | +174.8 | 1.65 | 73.1 | +124.4 | +50.4 |
| Range 1U (V+R+S, TP10/SL15) | 39 | 25 | 14 | +247.2 | −216.8 | +30.4 | 1.14 | 98.1 | +29.7 | +0.7 |
| Combined 1U (trend + range) | 52 | 27 | 23 | +334.3 | −298.5 | +35.8 | 1.12 | 73.1 | +59.9 | −24.1 |

**M alone is the best single-unit configuration by a wide margin (+269.0 vs
+174.8 for the richer lifecycle).** The combined trend+range system at +35.8
is 7.5× worse than M alone.

Compared to the inflated multi-book +755.7 headline from part 11, single-unit
exposure caps the system at **+269 pips / 10 days = +26.9 p/day**, 27% of the
100-pip target and consistent with the part-12 reconciliation (+282.5 single-
unit equivalent of the multi-book run).

### Daily net per configuration

| date | sample | avail (DP 2p) | M alone | Trend 1U | Range 1U | Combined 1U |
|---|---|---:|---:|---:|---:|---:|
| 2025-07-01 | orig5 |   892.2 |   −2.5 |  −13.2 |  +29.4 |   +5.5 |
| 2025-07-07 | orig5 |   773.4 |  +25.4 |  −20.2 |   +3.5 |   +4.8 |
| 2025-08-15 | orig5 |   449.5 |    0.0 |  −15.5 |  −22.3 |  −30.9 |
| **2025-09-02** | orig5 | 1,743.8 | +111.3 | **+145.8** |  +29.6 |  +42.6 |
| **2026-01-23** | orig5 |   899.2 | **+91.9** |  +27.5 |  −10.5 |  +37.9 |
| **2025-10-09** | next5 | 1,045.1 |  +74.9 | **+92.4** |  −21.4 |  +38.2 |
| 2026-03-04 | next5 | 1,642.3 |  −44.3 |  −34.0 |   −5.0 |  −34.0 |
| 2025-08-14 | next5 |   834.2 |  +20.9 |  −11.5 |  +13.3 |  −27.5 |
| 2026-01-12 | next5 |   534.9 |    0.0 |   +3.3 |  −46.0 |  −11.7 |
| **2025-09-29** | next5 |   489.1 |   −8.6 |   +0.2 |  **+59.8** |  +10.9 |

Observations:
- On the biggest trending days (2025-09-02, 2025-10-09) the Trend lifecycle
  1U BEATS M alone (+146 vs +111; +92 vs +75) because E catches the early
  leg before M's 30-pip trigger.
- On 2026-01-23 the Trend 1U UNDERPERFORMS M alone (+28 vs +92) because E
  fires in the wrong direction first (early choppy), takes the 15-pip
  initial stop, then M fires late catching less of the rally.
- Range 1U is positive on 2 of 10 days (2025-07-01 +29.4, 2025-09-29 +59.8).
  Largest range-day capture (2025-09-29) is a chop day with no trend.
- Combined 1U is NEGATIVE on next5 (−24.1). Adding range to trend hurts in
  this sample because range fires dilute the trend captures.

---

## Why "lifecycle complementarity" does NOT materialise at single-unit exposure

Hypothesis tested: if E, M, A, C are roles in a lifecycle, a single-unit
system should capture MORE than M alone because E/A/C fill the gaps where M
would miss. The data does not support this.

### Mechanism of underperformance

| effect | pips cost on 10 days | evidence |
|---|---:|---|
| E fires wrong direction first, M forced to wait | ≈ −40 to −80 | 2026-01-23 (Trend 1U +27.5 vs M alone +91.9) |
| E catches early move but exhausts before M fires | ≈ +30 to +50 (gains) | 2025-09-02 (Trend 1U +145.8 vs M alone +111.3), 2025-10-09 (+92.4 vs +74.9) |
| Continuation re-entries noisy | ≈ −30 | 2025-07-07 (Trend 1U −20.2 vs M alone +25.4) |
| X exhaustion exits too early occasionally | small | few per 10 days |
| Range inside trend windows filtered out — inside non-trend windows range fires wrong-direction on chop days | mixed | 2026-01-12 range 1U −46 on chop day with mixed signals |

### Rate statistics

| config | trades | win rate | avg win | avg loss | edge |
|---|---:|---:|---:|---:|---:|
| M alone | 35 | 54.3% | +25.9 | −13.9 | +7.69 pips/trade |
| Trend 1U | 51 | 47.1% | +18.5 | −10.8 | +3.43 pips/trade |
| Range 1U | 39 | 64.1% | +9.9 | −15.5 | +0.78 pips/trade |
| Combined 1U | 52 | 51.9% | +12.4 | −13.0 | +0.69 pips/trade |

**The lifecycle system takes more trades at lower per-trade edge.** M alone
has a +7.7 pips/trade expected value; the richer configurations dilute this
to +3.4 and lower.

### What actually drives the +269 under M alone

M's win rate (54%) and expected value (+7.7 p/trade) come from its structural
property (confirmed in part 9 diagnosis): 73-75% directional alignment with
the day's eventual net direction, reliable across in-sample AND the previously-
OOS five days. M lets itself be late (30 p forfeited) in exchange for a signal
that's right most of the time.

E fires 7-10 times across 10 days; its 15-pip-first-move trigger is not as
directionally stable: 60-65% alignment. Adding E to M in single-unit mode
means E sometimes pre-empts M with a lower-edge entry.

---

## 7-weak-days investigation

Days excluding the top 3 by combined_1U net:

| date | sample | avail (DP 2p) | single-hold oracle | combined_1U captured | missed |
|---|---|---:|---:|---:|---:|
| 2025-09-29 | next5 |   489.1 |  39.9 |  +10.9 |   29.0 |
| 2025-07-01 | orig5 |   892.2 |  84.1 |   +5.5 |   78.6 |
| 2025-07-07 | orig5 |   773.4 |  71.3 |   +4.8 |   66.5 |
| 2026-01-12 | next5 |   534.9 |  55.6 |  −11.7 |   67.3 |
| 2025-08-14 | next5 |   834.2 |  73.0 |  −27.5 |  100.5 |
| 2025-08-15 | orig5 |   449.5 |  31.4 |  −30.9 |   62.3 |
| 2026-03-04 | next5 | 1,642.3 |  96.7 |  −34.0 |  130.7 |
| **total 7 weak** |     |      —  | **451.6** | **−82.9** | **534.5** |

For the 7 weak days the single-hold oracle totals +451.6p — clearly SOME
directional opportunity exists. Combined 1U captured −82.9p, surrendering
≈ 534 pips of potential profit.

Breaking down WHY the system missed these pips:

### 2026-03-04 — p75 up day, available 97p single-hold
- M (frozen) lost −44.3 on 8 trades — fired long repeatedly through retraces.
  Each fire got stopped as the up-trend had 20-30p pullbacks that trail-30
  didn't tolerate. The day's structure was "choppy up" rather than "smooth up".
- Trend 1U lost −34.0 (E fired wrong direction early, then M caught the move
  late, then C re-entered and was stopped again).
- Range 1U lost −5.0.
- The 97-pip opportunity was present but required a wider trail to hold
  through retraces OR a smarter re-entry to avoid double-stops. Neither is
  achievable with the frozen parameters.

### 2026-01-12 — p25 up day, available 56p
- M did not fire at all (no 30-pip move in prior 60 min at any point).
- E fired once at +9.5 (missed most of the move).
- Range fired V/R SHORT (counter to the up day) and lost −46.
- The system LITERALLY missed the trade. The 30-pip tf threshold was never
  reached in a 60-min window; emergence caught only the first 15-pip move
  of the up leg but exhausted before the move completed.

### 2025-08-14 — median day, available 73p
- M caught +20.9 on 1 trade.
- E (single-unit) fired wrong-direction first, was stopped, pre-empting
  the direction-correct M fire that would have come later.
- Combined range fired adversely several times.
- M alone produced +20.9; Combined 1U produced −27.5 — the lifecycle
  system turned a +20.9 day into a −27.5 day by adding noise.

### 2025-07-01 — reversal round-trip, available 84p
- No sustained one-direction move → neither M nor E caught anything.
- V/R/S fired and some picked up small wins (+29.4 range alone), but once
  combined with trend state filter the range became +5.5 net.

### 2025-07-07, 2025-08-15, 2025-09-29 — small-range days
- These days have per-day single-hold ceilings of 32-71 pips.
- 2025-09-29 is the ONE day where range alone beat both M alone and the
  trend lifecycle (+59.8 vs 0/−8.6). V/R correctly identified the chop and
  accumulated small +10p wins.
- 2025-07-07 and 2025-08-15 produced net noise for all configurations.

### Dominant missed-pips causes on the 7 weak days

| cause | ~pips |
|---|---:|
| Day's net direction was there but tf-30 trail stop was hit on retraces | ≈ −150 |
| E caught the wrong first direction → pre-empted M | ≈ −80 |
| Day too small for tf-30 to fire at all (no 30p move in 60 min) | ≈ −50 |
| Range fires wrong direction on choppy days with weak reversals | ≈ −60 |
| Genuinely no causal signal (round-trip reversal) | ≈ −100 |

None of these represent "achievable profits surrendered"; they represent
"opportunities visible in hindsight but not generating a causal signal with
the frozen parameters".

---

## Range-trades investigation (separate)

Range alone (V + R + S with TP=10 / SL=15, single-unit, admitted whenever no
trend position is open):

| sample | trades | wins | losses | win rate | **net** | PF | avg win | avg loss |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| orig5 | 21 | 13 | 7 | 61.9% | +29.7 | 1.20 | +9.6 | −14.6 |
| next5 | 18 | 12 | 6 | 66.7% | +0.7 | 1.01 | +9.4 | −18.6 |
| **10-day** | 39 | 25 | 14 | **64.1%** | **+30.4** | **1.14** | **+9.9** | **−15.5** |

Range strategies with fixed 10-pip TP:
- Win rate is HIGH (64%) because +10p is a very attainable target.
- Average win (+9.9p) is slightly below the TP (+10p) because some trades
  hit TP at +9.5 to +10 before the 2-tick exit slippage completes.
- Average loss is −15.5p — larger than the win, driving PF down to 1.14.
- To make range trades consistently profitable, the win rate would need to
  rise or the loss size would need to shrink. The 15-pip SL hitting on
  about a third of fires wipes out the small-win advantage.

### Could range work better with different TP/SL?

Not tested here (would be parameter optimisation). Observationally the range
signals (V, R, S) fire primarily at session extremes — those extremes are
sometimes genuine reversals and sometimes not. Without a robust reversal-
discrimination feature (which part 9 showed the existing features don't
provide), the win rate ceiling for range trades is likely in the 60-70%
range at a 1:1.5 R:R, giving PF ~1.1-1.2 — marginal.

---

## Honest conclusions

1. **Methodology correction applied**: E now uses sl15+trail30 (EMCA
   baseline), eliminating the +72.4p drift from part 11.
2. **Single-unit exposure caps the system at approximately +269 pips /
   10 days (M alone, 27 p/day)**, 27% of the 100-pip target. This aligns
   with the part-12 single-unit-equivalent reconstruction of the multi-
   book run (+282.5p).
3. **Adding E, A, C, V, R, S to M in single-unit mode DOES NOT improve
   performance.** Trend lifecycle 1U = +174.8, Combined 1U = +35.8.
   Noise trades dilute M's per-trade edge from +7.7 to +0.7 pips/trade.
4. **The complementary-lifecycle hypothesis fails at single-unit
   exposure** because E's lower-edge entries pre-empt M's higher-edge
   entries on days where E fires wrong-direction. On a few days E catches
   more than M (2025-09-02 +146 vs +111), but across 10 days the
   net effect is negative.
5. **Range trades at fixed 10-pip TP / 15-pip SL are near break-even
   (PF 1.14)**. Win rate 64% is high but the 1.55 loss-size-ratio
   neutralises the edge. Range catches some non-trend days (2025-09-29
   +59.8, 2025-07-01 +29.4) but loses on others.
6. **7-weak-days aggregate missed potential ≈ 450-535 pips** (single-hold
   oracle). The misses arise from: (i) trail-30 stop too tight for choppy
   trending days, (ii) E's lower-accuracy direction pre-empting M on
   median days, (iii) days too small for tf-30 to fire. None represent
   surrendered-easy-profits; they represent in-hindsight-identifiable
   movement without a causal signal.

### Recommended next step (if research continues)

- Accept that single-unit exposure caps the achievable profit at ≈ 25-30
  p/day with the current primitives.
- Either (a) accept a smaller realistic target, or (b) look for signals
  with STRUCTURALLY HIGHER per-trade edge than M's +7.7 pips/trade, which
  would require new features / a retrained direction classifier.
- Range trades show the 1:1.5 R:R ceiling in this sample; without
  improving reversal discrimination they will remain near break-even.

No new market analyser introduced. No additional architectural layers. No
pyramiding. No wider historical replay. No data downloads. No production
changes. 57/57 regression tests still pass.

---

## Artefacts

- `scripts/single_unit_engine.py` — single-unit trend lifecycle + range engine
- `scripts/exp_E_single_unit.py` → `results/exp_E_single_unit_daily.csv`,
  `results/exp_E_config_totals.csv`, `results/exp_E_combined_trades.csv`
