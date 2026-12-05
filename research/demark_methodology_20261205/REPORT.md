# DeMark as a method for trend exhaustion and termination price: 4 December reconstruction

**Brief:** owner's brief, 5 December 2026.

**Scope:** analytical only. Nothing here is a profitability backtest, a strategy, or an architectural or production change. **Historical validation has not started.** This report sets out the methodology and its calculations for the owner's review first, as instructed.

**Files:**
- `METHOD.md`: the rules, each labelled [P] published, [S] secondary or [I] my interpretation.
- `SOURCES.md`: the source notes with citations.
- `PRIOR_WORK.md`: the earlier AutoBot DeMark work and its gaps.
- The scripts listed in METHOD.md section 5. Every figure below comes from one of their `*_output.txt` files.

**Conventions:**
- Prices are GBPUSD on the chart (sell) price, in the bot's units: 12925 means 1.2925, and 1 unit is 1 pip.
- Times are UTC, which is UK time in December.
- "Known" means the bar had closed by then.

## Summary

1. **What has been tested before.** Earlier AutoBot work tested Setup 9 and Countdown 13 **as isolated signals** (Research 6), and read setup, countdown and one Combo variant as **maturity numbers** (5 Dec). Neither study used:
   - TD Combo as published;
   - deferral or the qualification prices;
   - the recycling and cancellation variants;
   - risk levels as invalidation prices;
   - TD Propulsion, TD Lines, Range Projection or Relative Retracement;
   - TD REI or TD DeMarker with DeMark's duration rule;
   - the timeframes read together;
   - any separation of maturity, price and confirmation.

   The 5 Dec study also carried a defect: a stale 4h "13" from 18 Nov.
2. **The primary sources settle TD Sequential, but not the rest.** TD Sequential is fully specified by Perl (2008) and DeMARK Analytics, with two recycling versions (Perl 2008 and DeMARK Analytics' current rule). Several parts rest only on secondary sources or are proprietary:
   - the TD Combo detail, including the Version II rule;
   - the TD Propulsion formula;
   - TD Line construction and objectives;
   - TD D-Wave;
   - the oscillator thresholds.

   Perl's chapters 2–9 would settle most of these. They were not accessible.
3. **Maturity: yes, at more than one degree, before the low.** By 06:13 on 4 Dec, several counts were close to completion (section 4.2):
   - the **daily** Combo stood at 12 of 13 from the 3 Dec close;
   - the 4h Combo was at 11 (Version I) or 12 (Version II);
   - a 30m Sequential 13 had completed at 01:00, and the 30m Combo was at 11;
   - the 2h setup was at 7, with its countdown at 8.

   This is a convergence of maturity across timeframes. Two things argued the other way:
   - the 4h REI had been oversold for 7 bars, which DeMark's duration rule reads as trend strength;
   - every lower-timeframe 13 that completed before the low was **invalidated** when price broke its risk level (30m 13 at 07:20, 30m Combo 13 at 09:40, 1h 13 at 08:55).
4. **Termination price: a published DeMark rule gave 12924.5 the evening before, but it is not a termination projection.** DeMark's TD Range Projection, applied to the 3 Dec FX trading day, projected **4 Dec's low at 12924.5**. It was known at 3 Dec 22:00, when price was about 12964, 39 pips above it. Price first traded below it at 09:35 on 4 Dec. The actual low, 12917.3 at 10:15, was 7.2 pips beyond it.
   - The same formula on the 4h bar closed at 08:00 projected the next 4h low at 12919.6; the actual low was 12917.3.
   - Two non-published DeMark tools also landed in 12916–12924, both known by 01:00–06:00 on 4 Dec:
     - the TD Line break objectives (secondary formula), at 12915.7–12922.9 on 15m–2h;
     - the TD Propulsion target, at 12917.2–12924.0, but only when the swing is anchored at 13092–13107. Nearer anchors give 12950–12959.
5. **But this is not an independent discovery, and it cannot be called a validated projection.**
   - **It is the same level as before.** On a day that closes below its open, the TD Range Projection low is algebraically the **S1/S2 pivot midpoint**. That is the level the 5 Dec structural study already found (12925.6 on the bot's UK day). The same study found that level turned price no more often than nearby offsets: 25.1% against 27.3%.
   - **It is not an exhaustion tool.** DeMark defines it as the next bar's range estimate. Nothing in DeMark's rules picks it out as the end of the move.
   - **It is one input counted many times.** The line objectives, the Propulsion target and the Range Projection all use the 3 Dec low (12951.5).
   - **Other tools disagree, with no rule to choose.** Relative-retracement extensions and nearer Propulsion anchors give 12927–12965, and DeMark gives no rule for choosing among them.
6. **Confirmation lagged and was noisy without a count.**
   - Read alone, DeMark's entry readings (flip, Trap, Clop and others) fired **29 times on 15m before the low, all false**.
   - The first confirmations after the low, all while the 2h setup 9 and the 4h Combo (Version II) were still intact:
     - 15m price flip at 10:30, close 12930.3;
     - 30m flip at 11:00, close 12930.7;
     - 1h flip plus TD Reference Close at 12:00, close 12946.0;
     - 1h REI "mild" exit, 5 bars, at 10:00, just before the low.
7. **Answer to the brief.**
   - **Approaching exhaustion: the full method could have flagged it** at several degrees from 3 Dec 22:00 onward, most clearly the daily Combo at 12 and the 2h setup completing at 10:00. But the lower-timeframe counts that completed early failed on their own risk levels.
   - **A termination price near 12925: it could have been computed in advance**, but only through tools that either do not measure exhaustion (Range Projection) or rest on secondary or interpreted rules (Propulsion, Line objectives). They share one input, and the history test of the equivalent pivot level was null.
   - On this one case, DeMark adds a better-specified framework, not evidence of skill.
8. **Recommendation.** Validate the method as three separate questions on frozen rules (section 8), before any further use. Owner decisions are needed first (section 9).

## 1. Earlier AutoBot DeMark research (detail: `PRIOR_WORK.md`)

| Study | DeMark use | Result |
|---|---|---|
| Research 6 extension, 4 Dec | Setup 9 and countdown 13 on 15m, 1h and 4h, each as a stand-alone signal: accuracy at matched pullback, advance warning, fades | No edge. The 4h 13 fade (27 trades) was kept for reference only |
| Termination methodology, 5 Dec | Setup, countdown and Combo (one variant) recorded as maturity readings, compared with the move left | No reading changed the move left. Defects: a stale 4h 13; Combo not cancelled by TDST |
| Structural projection, 5 Dec | None by name. Its "S1/S2 midpoint" equals the TD Range Projection low on down-close days | Turn rate at the level 25.1%, against 27.3% at offsets |

**Not investigated until now:**
- Combo as published, with both versions;
- deferral and qualification prices;
- the recycle variants;
- risk levels as invalidation prices;
- Propulsion, TD Lines, Range Projection and Relative Retracement;
- REI and DeMarker with duration;
- 30m, 2h, daily and weekly counts, and all timeframes read together;
- confirmation readings;
- the A/B/C separation.

## 2. The methodology (rules: `METHOD.md`)

Every DeMark tool is assigned to one of three questions:

- **A. Maturity:** how far through its exhaustion sequence the move is, on each timeframe.
  - Setup count and perfection.
  - Sequential countdown and its deferral.
  - Combo countdown, Version I and Version II.
  - REI and DeMarker level and duration.
  - The state on 15m, 30m, 1h, 2h, 4h, daily and weekly, read as a matrix. There is no combined score: DeMark publishes no mechanical rule for combining timeframes, only Perl's judgement that the daily matters most.
- **B. Termination price:**
  - TD Range Projection;
  - TD Line objectives, with DeMark's three qualifiers;
  - TD Propulsion target;
  - Relative Retracement and Magnet;
  - qualification prices (what a count still needs to complete).

  TD Risk Levels and TDST are **invalidation** prices.
- **C. Confirmation:**
  - price flip;
  - TD Reference Close;
  - Camouflage, Clop, Clopwin, Open and Trap;
  - a mild REI exit;
  - the risk level holding.

**Published versus interpreted** (full labels in METHOD.md):

| Firmly published | Secondary only | My choices |
|---|---|---|
| Sequential setup, perfection, TDST, countdown, the bar-13 qualifier and deferral, cancellation by true low beyond TDST, Perl's recycling (1.0–1.618×, 18 bars) and DeMARK Analytics' (1.0–2.0×, 22 bars), risk levels (Perl), Combo starting at setup bar 1 with no deferral, response windows, REI formula, Range Projection formula, line qualifiers, Relative Retracement and Magnet, the entry readings | The exact Combo four-test set, the Combo Version II rule, DeMarker, Propulsion, TD Line construction and objective, D-Wave | FX trading day for daily bars; TDST over bars 1–9; recycling outside the published bands (countdown continues); X/Y/Z for Propulsion (every candidate shown); TD lines limited to a 3-day span; treating one qualifier as enough; a 5-minute low below a risk level as a break; Relative Retracement beyond 100% |

**Sensitivity of the counts to the published variants** (`recon_counts_output.txt`):

| Timeframe | Variant | Effect |
|---|---|---|
| 2h | Perl recycling | The 30 Nov countdown recycled at the 18-bar extension and stood at 10 at the low |
| 2h | No recycling, or DeMARK Analytics' version | It completes **13 at 3 Dec 04:00** instead |
| 4h | Combo Version I | Combo stops at 12 |
| 4h | Combo Version II (either reading) | Combo completes **13 at 4 Dec 08:00** (risk 12901.8) |
| 15m | Recycling changes | Combo moves to 4 Dec 05:45 |
| 30m | Combo Version II | Combo 13 at 07:00 instead of 07:30 |
| 1h | DeMARK Analytics' recycling | The 3 Dec 13 moves to 2 Dec 14:00 |

These variants are all published, and they change which counts exist on the day.

## 3. The move

- **The larger decline:**
  - 13503.1 (3 Nov), then 13134.7 (27 Nov), then 13092.4 (1 Dec).
  - Lows of 13013.9 (30 Nov), 13000.4 (2 Dec) and 12951.5 (3 Dec 09:10).
  - A bounce to 12990.5 (3 Dec 12:00).
- **4 Dec:**
  - 12955.8 by 00:30;
  - 12943.1 at 05:00;
  - 12931.8 at 07:00;
  - 12925.1 at 08:00;
  - 12922.5 at 09:30;
  - **low 12917.3 at 10:15**;
  - then up to 13000 by 13:30, and a day high of 13012.7.

## 4. Reconstruction with only the information available at each point

### 4.1 Background known before 4 Dec

| Timeframe | Completed count | Known | Risk level (status) |
|---|---|---|---|
| Daily | Sequential 13 buy | 12 Nov | 12997.4. Broken; the countdown since then is not valid |
| Daily | Setup 9 buy, perfected | 20 Nov | TDST 13458.6. Its Combo recycled (size ratio 1.61, just inside Perl's 1.618) |
| Daily | Combo buy at **12 of 13** | from the 3 Dec close | Last countdown close 12964.1 |
| 4h | Setup 9 buy, perfected | 30 Nov 20:00 | 12964.8. Countdown from it: 5 at 3 Dec 20:00 |
| 2h | Setup 9 buy, perfected | 3 Dec 10:00 | 12927.1. The countdown (recycled 30 Nov) was at 7 |
| 1h | Combo 13 / Sequential 13 buy | 3 Dec 03:00 / 14:00 | 12963.3 / 12930.1 |
| 1h | Setup 9 buy, perfected | 3 Dec 22:00 | 12942.3. A new countdown started from it |
| 30m | Combo 13 buy; setup 9 | 3 Dec 04:00; 3 Dec 05:00 | 12962.8; 12948.5 |
| 15m | Sequential 13 buy | 3 Dec 14:30 | 12936.8 |

### 4.2 The state at each decision point (buy side: the down move's count)

Notation: setup / countdown (+ deferred bars) / Combo Version I (Version II). REI is TD REI(5), with the number of consecutive bars below −45 in brackets.

| Point (price) | Daily | 4h | 2h | 1h | 30m | 15m |
|---|---|---|---|---|---|---|
| 3 Dec 22:00 (12963) | setup 4, cd 6, **Combo 12** | setup 0, cd 5, Combo 10; REI −86 (5) | 3 / 7 / 7 | **setup 9** / cd 1 | cd 11, Combo 7 | sell setup 2 |
| 4 Dec 01:00 (12956) | same | cd 5, Combo 10 (11); REI (6) | 4 / 7 / 7 | setup 12 / cd 2 | **Sequential 13 at 01:00**; Combo 9 | setup 5 |
| 06:13 (12952.7) | same | cd 6, Combo 11 (12); REI (7) | 7 / 8 / 8 | 1 / 4 / 4 | Combo 11 | 2 |
| 08:00 (12937) | same | cd 7, Combo 12 (**Version II 13**, risk 12901.8); REI (8) | 8 / 9 / 9 | 3 / 6 / 6 | **Combo 13 at 07:30** (risk 12923.8) | 5 |
| 10:00 (12925) | same | same | **setup 9, perfected** (risk 12892.1) / cd 10 / 10; REI (6) | 5 / 8 / 8; REI back above −45 after 5 bars | setup 3 | 5 |
| 12:00 (12946) | same | cd 8, Combo 12; REI −90 (9) | setup 10 / cd 10 | **sell flip** | sell setup 3 | sell setup 7 |

**Qualification prices** (what each count still needed; `recon_counts_output.txt`):
- At 08:00, the 2h setup needed a low ≤ 12943.1 for perfection. That was met within bar 8 and confirmed at bar 9.
- The 1h countdown needed closes ≤ the low two bars earlier: 12941.8 at 08:00, 12931.8 at 09:00.
- The daily Combo's 13 needed a daily close below 12964.1, together with a low below 12951.5 and a close at or below the low two days before. 4 Dec made the low but closed at 12982.7, so the daily Combo **stayed at 12** under Version I.
  - Under Version II reading (b), close at or below the low two bars earlier, it completes at the 4 Dec close. That is after the fact.

**Risk-level breaks** (`confirm_output.txt`). Each of these is an invalidated exhaustion call:

| Count | Risk level | Broken |
|---|---|---|
| 30m Sequential 13 (01:00) | 12936.8 | 07:20 |
| 1h setup 9 (3 Dec 22:00) | 12942.3 | 06:55 |
| 1h Sequential 13 (3 Dec 14:00) | 12930.1 | 08:55 |
| 30m Combo 13 (07:30) | 12923.8 | 09:40 |
| 2h setup 9 (3 Dec 10:00) | 12927.1 | 08:55 |

**Still intact at the low:**
- the 2h setup 9 completed at 10:00 (risk 12892.1);
- the 4h Combo 13, under Version II only (risk 12901.8);
- the daily Combo at 12;
- the 2h countdown at 10;
- the 1h countdown at 8.

### 4.3 Price projections known before the low (`projections_output.txt`)

| Tool | Status | Known | Value | Distance from the low 12917.3 |
|---|---|---|---|---|
| **TD Range Projection**, 3 Dec FX day (O 13002.7, H 13018.0, L 12951.5, C 12964.1; C < O) | [P] | 3 Dec 22:00 | **projected 4 Dec low 12924.5**; projected high 12991.0 (the actual high, 13012.7, came after the low) | +7.2 |
| Same formula on the bot's UK-midnight day | [P] formula, other day definition | 4 Dec 00:00 | 12925.6 (= the S1/S2 midpoint of the 5 Dec study) | +8.3 |
| TD Range Projection, 4h bar 04:00–08:00 | [P] | 08:00 | next 4h low 12919.6 (traded through at 10:05) | +2.3 |
| TD Range Projection, earlier 4h bars | [P] | 00:00, 04:00 | 12954.7, 12952.2 (the 04:00 one was broken by 21 pips) | n/a |
| TD Line objective, demand line 12951.5 (3 Dec 09:00) to 12958.6 (3 Dec 22:00), on 1h/30m/15m | [S] objective, [P] qualifiers | 00:45–01:00 | 12922.3–12922.9. **Disqualified** on all three qualifiers | +5.0 to +5.6 |
| TD Line objective, line 12951.5 to 12955.5 (4 Dec 01:00), on 1h/2h/30m | [S] | 04:30–06:00 | 12918.1–12918.5. Disqualified on 1h/2h; the 30m break passed qualifier 3 | +0.8 to +1.2 |
| TD Line objective, line 12951.5 to 12954.1, 15m | [S] | 05:45 | 12915.7 (qualifiers 1 and 3) | −1.6 |
| Other line objectives on the day | [S] | various | 12941–12963 (short lines, each reached and passed) | n/a |
| TD Propulsion Down: Y 12951.5, Z 12990.5, X = 13092.4 (1 Dec) | [S]; X is [I] | 3 Dec 18:00 | trigger 12957.2 (broken 00:50), **target 12924.0**; 25/50% version: 12955.3 / 12920.0 | +6.7 / +2.7 |
| Same with X = 13101.6 or 13106.9 | [S] / [I] | same | targets 12919.7, 12917.2 | +2.4, −0.1 |
| Same with X = 13035.6, 13030.6 or 13018.0 (nearer swing highs) | [S] / [I] | same | targets 12950.8, 12953.2, 12959.1 (all passed by 05:00) | n/a |
| Same with X = 13134.7 (27 Nov high) | [S] | same | no propulsion: the bounce was 21% of the swing, under 23.6% | n/a |
| Relative Retracement extensions, 1.382 and 1.618 | 0.382 and 0.618 [P]; extensions [I] | before 4 Dec | 12909.0 (13503.1 high), 12928.5 (13142.1), 12933.1 (13134.7), 12936.5 (13129.2), 12927.4 (12990.5), and 12960–12996 | various |
| TD Risk Levels of the active countdowns (invalidation, not targets) | [P] | 06:13 | 1h 12926.7, 2h 12924.4, 4h 12913.1, daily 12885.0 | n/a |

### 4.4 Confirmation (`confirm_output.txt`)

- **Before the low, read without a count**, the entry readings fired constantly:
  - **15m: 29 readings from 3 Dec 20:45 to 4 Dec 10:00**, including 8 price flips and 5 mild REI exits. In every case price went lower afterwards.
  - 30m: 17 readings; 1h: 9 readings. All false.
- **After the low:**
  - 15m flip and Trap at 10:30 (close 12930.3);
  - 15m mild REI exit (3 bars) at 10:45;
  - 30m flip at 11:00 (12930.7);
  - 1h flip plus a close above the TD Reference Close at 12:00 (12946.0);
  - 30m Reference Close at 13:00 (12955.3).
- **Just before the low:** the 1h REI came back above −45 at the 10:00 close after 5 bars, which is "mild" by duration. That was 15 minutes before the low and 7.6 pips above it.
- **The 2h and 4h REI ran 6 and 9 bars**, which is "severe". By DeMark's duration rule, the 2h and 4h degrees were still strong at the low.

## 5. Could the method have identified approaching exhaustion?

**Partly, and with a contradiction.**

**For:**
- From the 3 Dec close, counts were mature at four degrees:
  - daily Combo 12/13;
  - 4h Combo 10–12;
  - 2h countdown 7–10, with the setup completing at 10:00, 15 minutes before the low;
  - 30m and 1h 13s already complete.
- By Perl's guidance, the daily count matters most, and higher-degree exhaustion should reinforce lower-degree signals. Here it did.

**Against:**
- The lower-degree 13s completed **too early**: 30m at 01:00, 30m Combo at 07:30, 1h 13 the day before. Each was invalidated by its own risk level before the low.
- A user following DeMark's risk-level rule would have been stopped out of each one.
- The 4h REI's 7–9 bars oversold said "severe": do not fade.
- The count that completed at the right time (2h setup 9 at 10:00) is a setup, not a countdown. DeMark expects only a 1–4 bar reaction from a setup.

**Variant sensitivity:**
- Under Combo Version II, the 4h Combo completes at 08:00, 2 hours before the low, with a risk level (12901.8) that held. That is the strongest maturity reading on the day, but it exists only under a disputed rule.
- Under Version I it does not exist.

## 6. Could it have projected a termination price near 12925?

**A number near 12925 was available in advance; a DeMark termination projection was not.**

- **The published Range Projection gave 12924.5** at 3 Dec 22:00, and the 08:00 4h version gave 12919.6. Three things limit this:
  1. DeMark defines it as the next bar's expected range. It says nothing about where a trend ends, and it projects a low every day.
  2. On down-close days it is the S1/S2 pivot midpoint. The 5 Dec history test found that level turned price 25.1% of the time, against 27.3% at offset levels. On up-close days the formula differs (projected low = (L + C)/2), and that half has not been tested.
  3. It shares the 3 Dec low with every other candidate.
- **The TD Line objectives (12915.7–12922.9)** were computable from 00:45 to 05:45. The construction and the objective formula are secondary, and DeMark's own qualifiers **disqualified** most of the breaks. By his reading, those breaks should have failed, yet price followed them to the objective.
- **The TD Propulsion target (12917–12924)** needs the swing anchored at 13092–13107. Nearer TD point highs give 12950–12959, which price had already passed by 05:00. No source read defines the swing mechanically, and choosing the anchor after the fact is the same degree problem as in the 5 Dec wave review.
- **The candidates within 15 pips of the low, all computable in advance, are:**
  - Range Projection: 12924.5 and 12919.6;
  - line objectives: 12922.3–12922.9, 12918.1–12918.5 and 12915.7;
  - Propulsion: 12924.0, 12919.7 and 12917.2;
  - Relative Retracement extensions: 12927.4 and 12928.5.

  Other candidates lay at 12933–12965 and at 12909. DeMark has no rule for choosing among them, so a forecaster would have had a zone of about 12909–12965, not a price.

## 7. What DeMark adds, and its risks

**What it adds over the earlier work:**
- **A complete, mostly published count framework** with explicit invalidation (risk levels) and response windows (1–4 bars, 12 bars).
- **Qualification prices:** known minimum prices a count must reach to complete.
- **A defined way to state maturity on several timeframes at once.**

**Risks:**
1. **Many published variants:** recycling (two versions) and Combo (two versions, one disputed). Section 2 shows they change which 13s exist on 4 Dec. Unless a version is fixed before testing, the search can always find a variant that fits.
2. **Too many signals intraday:** on 15m–1h, setups, 13s and entry readings occur many times a day; 29 false 15m readings before this low alone. The risk levels did their job: they invalidated the early calls.
3. **Shared inputs:** the projections recycle the same few prices (the 3 Dec high and low), so apparent agreement overstates the evidence.
4. **One case:** the 4 Dec agreement is a reconstruction of one event. The 5 Dec validation showed how a good-looking single case can fail on history (wave method: 27.6 pips median error against a 12.3-pip baseline).
5. **Proprietary drift:** DeMARK Analytics' current rules (22-bar recycle, its Combo versions, its risk-level formula, its timeframe aggregation) are not fully published. Any test is of the published method, not of what commercial DeMark users see today.

## 8. Recommended methodology for historical validation (not started)

Run **three separate questions** on frozen rules, with no profitability, no trade simulation and no tuning after the run. Each question has its own outcome and baseline.

**A. Maturity:** does a mature state predict that the move is nearer its end?
- **States.** Fix in advance which states count as mature. Proposal:
  - a daily or 4h countdown or Combo at ≥ 12 of 13, or completed with its risk level intact;
  - plus at least one lower timeframe (2h, 1h or 30m) completed with its risk level intact.
- **Outcome.** The move left before a 1 ADR reversal, in ADR units. This is the 5 Dec outcome, so the results are comparable.
- **Comparison.** The same outcome at decisions matched on pullback depth and move size, without the state.
- **Report:**
  - the variant results side by side (Perl versus DeMARK Analytics recycling; Combo Version I versus Version II);
  - the duration rule (severe 4h REI) as its own split.

**B. Termination price:** are DeMark projections closer to the actual end than simple baselines?
- **Tools.** Range Projection on the FX day and on 4h. TD Line objectives, with qualified and disqualified breaks reported separately. Propulsion with a frozen swing rule: X = the highest TD point high (Level 1) since the move's start, as defined by the 5 Dec move identification.
- **Errors.** At each decision, the error from the projection to the move's actual end.
- **Baselines.** The same baselines as 5 Dec: median remaining move, and nearest round level. Plus shuffled-offset levels.
- **Up-close days.** Report the Range Projection separately on up-close days, the half the pivot test did not cover.
- **Multiple tests.** Count every tool, timeframe and variant as one test, and apply a correction.

**C. Confirmation:** after a mature state and with price inside a projection zone, does a DeMark confirmation separate turns from continuations?
- **Readings.** Flip, Reference Close and the mild REI exit, each with the risk level holding.
- **Outcome.** A turn of 1 ADR against continuation beyond the extreme, matched against the same readings with no mature state.

**Data and schedule.**
- Data: 2024–25 as the main sample and 2026 as a hold-out, as on 5 Dec.
- Order: freeze the code, commit, then a single run.
- Cost: offline candle work. About 10 seconds for the 4 Dec reconstruction; the history run is estimated at under 30 minutes under the usual memory cap, outside market hours.

## 9. Decisions needed from the owner before validation

1. **Recycling version:** Perl 2008 (1.0–1.618×, 18 bars) or DeMARK Analytics' current version (1.0–2.0×, 22 bars). Or both, reported side by side.
2. **Combo version:** Version I only, as Perl recommends, or also Version II. The Version II rule for bars 11–13 is disputed among secondary sources.
3. **Secondary tools:** whether to include TD Propulsion and the TD Line objectives at all, given their secondary formulas. If yes, approve the frozen swing rule for Propulsion.
4. **Daily bar:** the FX day (22:00 UTC) or the bot's UK-midnight candle.
5. **The mature-state definition** in 8A, and the A/B/C validation design.
6. **Sources:** whether to obtain Perl's chapters 2–9 (library or purchase) before validation, to remove most of the [S] labels.
