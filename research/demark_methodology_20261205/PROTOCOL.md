# DeMark analytical validation: frozen protocol

**Date:** owner's decisions, 5 December 2026.
**Status:** frozen. This file and `validate.py` were committed **before** the full run. Any change made after that commit is listed in section 6 with its reason.

**Scope:** analytical research only.
- No profitability backtest and no trading rules.
- No strategy, architecture or production change.

**Plumbing check:** before freezing, `validate.py smoke` was run on March–April 2024, only to check that the code runs and every table fills. Its numbers were not used to set any rule.

## 1. Owner's decisions

| # | Decision | How it is applied |
|---|---|---|
| 1 | Both published recycling rules, kept separate | Perl 2008 (1.0–1.618×, or 18 bars) and DeMARK Analytics' current rule (1.0–2.0×, or 22 bars). Every table shows both |
| 2 | Both TD Combo versions, kept separate | V-I (strict, Perl's recommendation). V-II is shown in two readings: **v2a** (bars 11–13 need only a close below the previous countdown close) and **v2b** (bars 11–13 need only `C ≤ L[t-2]`). The source search found secondary support for v2a and none for v2b (section 5) |
| 3 | Propulsion and TD Line objectives as exploratory | Labelled PROP and TDL in M2, with the unverified rules stated in section 5 |
| 4 | FX trading-day daily bar as primary, with daylight saving; compared with AutoBot's UK-midnight bar | **1dfx:** 17:00 to 17:00 New York, via the time-zone database, so the boundary is 22:00 UTC in winter and 21:00 UTC in US summer time. Five bars a week. **1duk:** midnight to midnight UK time, with AutoBot's short Sunday candle (`prices/calendar.py`). **1wfx:** the FX week |
| 5 | Exhaustion measured progressively through countdown stages 9–13, including progression on several timeframes at once | M1 (each stage), M2 strata (stage at the decision bar), M3 and the MTF strata |
| 6 | Authoritative sources; unverified rules not presented as definitive | Section 5, and the labels in METHOD.md |

## 2. Definitions (frozen)

### 2.1 Data and period

- **Data:** GBPUSD 5-minute chart (sell) candles, from the same sources as METHOD.md.
- **Period:** from 1 Jan 2024. The data are **cut at the 3 Dec 2026 FX close (22:00 UTC)**, so 4 December plays no part in validation: no decision, forward path or termination uses it.
- **Decision points:** from 1 Mar 2024. The earlier data are only indicator warm-up.
- **Data gaps:** a gap is a trading-day stretch of more than 12 hours with no candles (the largest is 23 days in Feb–Mar 2026).
  - A bar is used only if no gap falls within its previous 40 bars.
  - A forward path that reaches a gap before terminating is censored.
- **Timeframes:** 15m, 30m, 1h, 2h, 4h (UTC-aligned, as in the reconstruction), 1dfx, 1duk and 1wfx.
- **ATR:** the mean true range of the last 14 bars of the timeframe, known at the decision bar.

### 2.2 Termination of the active move (the measured truth)

This definition contains no DeMark rule, so it does not favour any of the tools being tested.

- **Starting point:** the decision time τ (the bar's close), the decision price p (that bar's close), and the direction of the move (down for buy-side counts, up for sell-side counts).
- **Down move:** follow the 5-minute candles after τ, keeping a running extreme that starts at p.
  - The move terminates at the first candle whose high reaches the running extreme plus R.
  - The extreme is the one before that candle, which avoids guessing the order of events inside a candle.
  - The termination price T is that extreme. The termination time is when the extreme was set, or τ if price never went beyond p.
- **Up move:** mirrored.
- **Reversal size:** R = k × ATR14 of the decision timeframe. k = **1.5** is primary; k = 1.0 and 2.5 are reported as sensitivity checks.
- **Censoring:** no termination within 100 bars of the timeframe, or before a gap or the data end, means the row is censored. Censored rows are left out and counted.
- **Remaining travel** = |p − T|, in pips and in ATR units. It is ≥ 0, and 0 means the move had already ended.
- **Remaining time** = the termination time − τ, in bars of the timeframe.

### 2.3 Stage events (M1)

- An event is the bar on which a countdown first reaches stage n, for n = 9, 10, 11, 12 and 13 (stages skipped in a Combo setup replay each count).
  - A Sequential 13 is a qualified 13 (`L13 ≤ C8`).
  - A Combo 13 is the 13th countdown bar.
- **Counters (8):**
  - SEQ-perl2008 and SEQ-da;
  - COMBO-{v1, v2a, v2b}-{perl2008, da}.
- **Sides:** both. A buy-side count goes with a down move. Sides are pooled in the main tables and also shown separately.
- **Matched control (no DeMark condition):**
  - The pool is the bars on the same timeframe and side whose close is the extreme close of the last 13 bars and beyond the close four bars earlier: a fresh extreme in an active move.
  - Matching is on **extension**: the distance from the 20-bar opposite extreme to the close, in ATR, split into the pool's quintiles.
  - Each event gets 5 random controls from its quintile (fixed seed).
- **Statistics:**
  - the median remaining travel of events and of controls;
  - the median of (event − median of its controls);
  - the share with remaining travel ≤ 0.5 ATR ("near termination"), for events and controls;
  - the median and 75th-percentile remaining time.
- **Uncertainty:** 95% intervals from 1000 resamples of whole ISO weeks.

### 2.4 Stage at a moment (M2, M3)

- The stage of a timeframe at time τ is read from the timeframe's last bar closed by τ: the active countdown's value, or 13 if a 13 completed on that bar or the two before it.
- **any** = the larger of the Sequential and Combo stages for the same recycle/Combo variant.
- **MTF score** = the number of timeframes in {1h, 2h, 4h, the decision's daily convention, 1wfx} at stage ≥ 11 on the move's side.
- **M3 "others"** = the number of the other timeframes (of 15m, 30m, 1h, 2h, 4h, 1dfx and 1wfx) at stage ≥ 11 when an event occurs.

### 2.5 TD REI state

- TD REI over 5 bars, as in METHOD.md.
- The run is the number of consecutive bars up to the decision bar beyond −45 for a down move, or +45 for an up move.
- **none:** run 0. **mild:** 1–5. **severe:** 6 or more.
- The ±40 band is reported as a sensitivity check.

### 2.6 Momentum divergence [I]

DeMark publishes no single divergence rule. Here a down move has divergence when:
- the decision or event bar's low is below the low of the setup bar 9 that started the active countdown, **and**
- TD REI (or, in a second version, TD DeMarker I with 13 bars) is higher than on that setup bar.

Up moves are mirrored.

### 2.7 Price predictors for M2

Decision bars on 1h, 4h, 1dfx and 1duk:
- **Down move:** close below the close four bars earlier. **Up move:** close above it. Equal closes give no decision.

Down side (up side mirrored):

| Code | Price | Status |
|---|---|---|
| RP | TD Range Projection: the next bar's projected low, X − H | [P] |
| B1 | The decision bar's low ("the move ends at the current extreme") | baseline |
| B2 | Classic pivot S1 = 2P − H, with P = (H+L+C)/3 | baseline (non-DeMark) |
| B3 | Close minus the median next-bar extension (C − next L) of the previous 60 bars | baseline, causal |
| PC | Next-count requirement price, described below | [P] rules; use as a price [I] |
| K2 | The deeper of RP and PC | combination [I] |
| K3 | The mean of RP and PC | combination [I] |
| PROP236 / PROP25 | Propulsion target, described in section 2.8 | exploratory [S]/[I] |
| TDL / TDLq | TD Line objective from a break in the last 3 bars, not yet reached; TDLq counts only breaks with at least one qualifier | objective [P] (Projector 1); construction details [I] |

**PC, the next-count requirement price:**
- Sequential: L[i−1] (the next bar must close at or below it). At stage 12, also C8, taking the lower of the two.
- Combo V-I: min(L[i−1], C_i, L_i, the last countdown close).
- Combo v2a at stage ≥ 10: the last countdown close. Combo v2b at stage ≥ 10: L[i−1].
- The counter with the higher stage supplies PC; on a tie, Sequential.

**Measures:**
- the absolute error |predictor − T| in ATR;
- the hit share (error ≤ 0.25 ATR);
- the paired RP − baseline difference with a week-clustered CI;
- a permutation p-value: RP's distance from the close is shuffled across rows within the stratum (500 times), testing whether RP's formula beats a level placed at RP-like distances.

**Strata (all reported, for every variant):**
- all active moves;
- own Sequential stage 9–13; own Combo stage 9–13; own any ≥ 11;
- **PAIR:** own ≥ 11 and partner ≥ 11. Partners: 1dfx/1duk ↔ 4h; 4h ↔ 1dfx; 1h ↔ 4h;
- **4DEC configuration:** own Combo ≥ 12 and partner Combo ≥ 11;
- MTF 0, 1, 2, 3+;
- own ≥ 11 crossed with REI none, mild or severe;
- own ≥ 11 with and without divergence;
- K4 = PAIR and REI not severe;
- K5 = PAIR and divergence;
- REI state across all rows.

Timing is also reported: the share of terminations within the next bar and within 3 bars, and the median.

### 2.8 Exploratory rules (not definitive DeMark methodology)

- **Propulsion (formula [S]; X/Y/Z choice [I]):**
  - Y = the most recent confirmed Level-1 TD point low. X = the highest high of the 20 bars ending at Y. Z = the highest high since Y.
  - Valid if Z − Y > 0.236 (X − Y).
  - The trigger is Z − f(X − Y). The target is Z − 2f(X − Y), with f = 0.236 or 0.25.
  - A target is used only once price has closed beyond the trigger and before it reaches the target.
- **TD Line:**
  - The line uses Level-1 points: the most recent confirmed point joined to the most recent more extreme point to its left, within 60 bars [I].
  - A break is the first close through the line.
  - The objective is Projector 1: the line value at the break minus the greatest distance from a high to the line between the two points [P].
  - Qualifiers are as in METHOD.md.

### 2.9 TD Risk Levels (M6)

- **Events:** each completed 13, with a 12-bar window, and each setup 9 perfected on its own bar, with a 4-bar window. The risk level is computed as in METHOD.md.
- **Break:** a 5-minute extreme beyond the level inside the window.
- **Measures:**
  - the break rate;
  - after a break, the further travel past the level until termination (k = 1.5, with the extreme starting at the level);
  - the share of breaks with further travel ≥ 1 ATR.
- **Control:** for each event, the 5 extension-matched control bars, each with a level at the same ATR-scaled distance from its close. Same measures.
- **Meaningful invalidation** means that a break of the TD Risk Level is followed by more further travel than a break of an equally distant control level.

## 3. Questions mapped to measurements

| Owner's measurement | Where |
|---|---|
| Remaining price travel at each countdown stage | M1 travel columns |
| Remaining time until termination | M1 bar columns; M2 timing |
| Accuracy of projected termination prices when counts approach completion | M2, stage and PAIR strata |
| Whether simultaneous exhaustion across timeframes improves accuracy | M2 MTF and PAIR strata; M3 |
| Whether momentum divergence improves the combined assessment | M2 divergence and K5; M4 |
| Whether TD REI distinguishes exhaustion from sustained trend strength | M5; M2 REI strata and K4 |
| Whether TD Risk Levels provide meaningful invalidation | M6 |
| Combined method against components and matched baselines | M2: RP alone (all moves) vs RP in mature strata vs B1–B3 vs PC/K2/K3; perm p; M1 controls |

## 4. Success criterion (frozen)

The combination "has analytical significance" for a timeframe (1dfx or 4h) only if, in one of the mature strata (own ≥ 11, PAIR, MTF 3+, 4DEC), a combined price (RP, K2 or K3) meets all of the following:
1. Its mean error is at least **10% lower than each of B1, B2 and B3**, with the week-clustered 95% CI of the paired difference below zero.
2. It is better in **each year** (2024, 2025 and 2026) separately.
3. The stratum has at least 30 rows.

Supporting evidence, not part of the criterion:
- RP's advantage over the baselines should be larger in the mature strata than in "all active moves" (the interaction).
- The permutation p-value should be below 0.05.

**Multiplicity:** about 4 strata × 6 variants × 3 predictors × 2 timeframes are examined. A single pass among them is therefore weak evidence unless it is consistent across variants and years.

For M1, M3–M6, no pass/fail is set in advance. Differences from the matched controls are reported with their CIs.

## 5. Source status after the 5 December source search

The search used primary and licensed sources only, and no pirated copies.

| Rule | Status |
|---|---|
| TD Range Projection | **[P] confirmed.** DeMark & DeMark Jr., *DeMark on Day Trading Options* (1999), ch. 9 (as reproduced online), and DeMark 1994, ch. 9 (search snippet). Same formula as used |
| TD Line Projector 1 | **[P] confirmed.** DeMark, "TD Price Projections", an excerpt of the 1994 book under his byline. The distance from the highest price above the line to the line, subtracted from the line value on the breakout day. Projectors 2 and 3 exist; DeMark prefers 1 |
| TD Line qualifiers | [P] DeMark 2007, as in METHOD.md. A licensed vendor's help page words qualifiers 1 and 2 slightly differently. Qualifiers are only used for the TDLq split |
| TD Combo start at setup bar 1, no bar-13 deferral | **[P] confirmed** (DeMARK Analytics' own script description) |
| TD Combo four-test set, and Version II | Still [S]. DeMARK Analytics' current product names its versions Standard, Conservative and Aggressive, not I/II. Perl 2008's contents confirm Version I (strict) and Version II (less strict) exist. Version II as "closes of bars 11–13 successively lower" (= v2a) has secondary support; v2b has none |
| TD Propulsion | Still [S] (multipliers and X/Y/Z unverified) |
| TD REI ±45 and the 6-bar duration | Still [S], via a licensed vendor's help page citing DeMark 1999, consistent with what is used |
| TD Risk Level formula | [P] for Sequential only (Perl ch. 1). DeMARK Analytics confirms Combo has a Risk Level but publishes no formula |
| Combining timeframes, or Range Projection with countdowns | No primary method found. The 1999 book says only that the projected range can "confirm other indicators" |

## 6. Changes after freezing

None at the time of the freeze commit.
