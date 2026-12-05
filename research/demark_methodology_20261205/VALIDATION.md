# DeMark analytical validation: findings for review

**Date:** owner's decisions, 5 December 2026.
**Rules:** frozen in `PROTOCOL.md` (commit 1dc1fb0) before the full run.
**Run:** one full run, `validate.py`, 4 min 46 s under a memory cap. The full tables are in `validation_output.txt` and every measured row is in `validation_rows.csv.gz`.
**Data:** January 2024 to the 3 Dec 2026 FX close. **4 December 2026 is excluded.**
**Scope:** analytical only. No trading rule, strategy, architecture or production change.

## 1. Answer to the primary question

**Combining projected termination prices with multi-timeframe exhaustion counts did not give a more accurate estimate of where a move ends, in any variant tested.**

- **No pass:** no combination met the frozen success criterion (PROTOCOL 4). This holds for:
  - every recycling rule and every Combo version;
  - 4h, and daily wherever the sample allowed.
- **The Range Projection's small edge does not grow with maturity:**
  - It is closer to the actual termination than the current bar's extreme by about 0.06–0.09 ATR.
  - That advantage is the same in "all active moves" as in the mature strata.
  - It matches the classic pivot S1/R1 (identical by construction on down-close bars), and is no more accurate than a level placed at a similar distance from the close. Permutation p is 0.30–0.95 in most main strata. The exceptions are 4h MTF 3+ (0.10) and 1h PAIR (0.03): one nominal pass among 13 tests, not repeated in the 4h or daily PAIR strata.
- **None of the components separate exhaustion from continuation:**
  - countdown stage 9–13;
  - several timeframes at stage ≥ 11 together;
  - REI or DeMarker divergence;
  - TD REI mild or severe;
  - TD Risk Levels.

  Each was compared with extension-matched controls. Almost every difference sits inside its 95% interval, and the few that fall outside appear in one cell or year and are not repeated across variants.

4 December fits this picture.
- The FX-day Range Projection missed the 4 Dec low by 7 pips, about 0.1 ATR.
- Over 393 FX days with an active move, the projection's mean error was **1.07 daily ATR, about 90 pips**. Only **21%** of days came within 0.25 ATR (about 21 pips).
- A projection landing this close happens on about one day in five. On the history, nothing in the count state tells you beforehand which days those will be.

## 2. The owner's measurements

### 2.1 Remaining travel at each countdown stage (M1)

- **Measure:** the median remaining travel from the close of the bar where a countdown reaches stage n, until the move terminates (a reversal of 1.5 × ATR14, PROTOCOL 2.2).
- **Comparison:** extension-matched fresh-extreme bars that carry no DeMark condition.

| Timeframe | Stage 9 (event / control) | Stage 11 | Stage 13 | Pattern across 9→13 |
|---|---|---|---|---|
| 15m, SEQ-perl2008 | 0.91 / 0.98 ATR | 0.96 / 0.98 | 0.99 / 1.01 | flat; every difference inside its CI |
| 30m, SEQ-perl2008 | 0.88 / 0.89 | 0.95 / 0.96 | 0.96 / 0.95 | flat |
| 1h, SEQ-perl2008 | 1.07 / 0.98 | 1.17 / 1.00 | 1.12 / 1.13 | flat |
| 1h, COMBO-v1-perl2008 | 1.08 / 1.01 | 1.03 / 0.95 | 1.23 / 1.05 | flat or rising |
| 4h, SEQ-perl2008 | 0.74 / 1.10 | 0.92 / 1.21 | 1.46 / 1.02 | rising (n 33–49) |
| 4h, COMBO-v1-perl2008 | 1.72 / 1.20 | 0.81 / 1.24 | 1.10 / 1.07 | no trend (n 18–38) |
| Daily (1dfx / 1duk) | 4–9 events per stage | | | too few to judge |
| Weekly | no usable events | | | |

- **Remaining travel does not shrink as the count advances.** A 13 leaves as much travel as a 9, and as much as a matched non-DeMark bar: about 1 ATR (median about 6 pips on 15m, 14 on 1h, 30–40 on 4h).
- The share of events already within 0.5 ATR of the end is about 0.30 at every stage, the same as the controls.
- The other recycling rule (SEQ-da) and the other Combo versions (v2a, v2b) look the same. Every row is in `validation_output.txt` (M1).

### 2.2 Remaining time (M1, M2 timing)

- The median remaining time to the termination extreme is 1–2 bars on intraday timeframes at every stage. That matches the controls, and it does not shorten from 9 to 13.
- In M2, mature strata do terminate sooner on 1h:
  - next-bar termination is 49% under PAIR and 51% under MTF 3+, against 38% for all moves;
  - the 21 1h cases matching the 4 December configuration terminated on the next bar 71% of the time.
- This timing comparison is **not extension-matched**. The matched M3 comparison of the same events found no difference in remaining travel or in "near termination".
- On 4h and daily, mature strata terminate later, not sooner. For example, 4h PAIR has a median of 3.9 bars, against 2.2 for all moves.

### 2.3 Projected-price accuracy when counts approach completion (M2)

- **Measure:** mean absolute error in ATR between each price and the actual termination, with the share within 0.25 ATR in brackets.
- **Variant:** perl2008/v1. All six variants are in the output.

| Stratum (n) | RP | B1 current extreme | B2 classic pivot | B3 typical extension | PC count price | K2 deeper | K3 mean |
|---|---|---|---|---|---|---|---|
| **4h all active moves** (3771) | 1.18 (24%) | 1.25 | 1.18 | 1.20 | 1.36 | 1.21 | 1.21 |
| 4h own ≥ 11 (431) | 1.20 (25%) | 1.28 | 1.21 | 1.20 | 1.42 | 1.27 | 1.23 |
| 4h PAIR, 4h ≥ 11 and daily ≥ 11 (58) | 1.64 (24%) | 1.73 | 1.65 | 1.64 | 1.63 | 1.50 | 1.60 |
| 4h MTF 3+ (48) | 1.02 (29%) | 1.13 | 1.04 | 1.07 | 1.29 | 1.05 | 1.10 |
| **Daily FX all active moves** (393) | 1.07 (21%) | 1.16 | 1.09 | 1.10 | 1.17 | 1.02 | 1.03 |
| Daily own ≥ 11 (40) | 0.94 (17%) | 1.04 | 0.97 | 0.96 | 1.23 | 0.97 | 1.07 |
| Daily PAIR, daily ≥ 11 and 4h ≥ 11 (8) | 0.78 | 0.74 | 0.72 | 0.68 | 1.05 | 0.81 | 0.89 |
| Daily 4 Dec configuration, daily Combo ≥ 12 and 4h Combo ≥ 11 (3) | 0.67 | 0.74 | 0.63 | 0.57 | 1.72 | 1.27 | 1.50 |
| **1h all active moves** (15988) | 1.20 (23%) | 1.26 | 1.20 | 1.21 | 1.37 | 1.22 | 1.21 |
| 1h PAIR, 1h ≥ 11 and 4h ≥ 11 (169) | 0.84 (26%) | 0.93 | 0.83 | 0.88 | 1.24 | 1.03 | 0.93 |

- **Errors are about one ATR for every price, in every stratum.** On the daily chart that is about 90 pips.
- In some mature strata errors are lower for **every** predictor, including the non-DeMark baselines. These strata pick out moves that end with smaller follow-through, which flatters every price equally, so the lower errors are not evidence that RP itself becomes more accurate.
- RP never beats B2 and B3 by the required 10%.
- The count-requirement price (PC), and combinations that use it (K2, K3), are usually worse than RP.
- **Termination-scale sensitivity:** the same ranking holds at k = 1.0 and k = 2.5.
- **By year:** RP's small lead over B1 holds in 2024, 2025 and 2026. Its relationship to B2 and B3 does not change in mature strata.

### 2.4 Simultaneous exhaustion across timeframes (M3, MTF and PAIR strata)

- **M3:** events at stage ≥ 11 with 0, 1, or 2+ other timeframes also at ≥ 11 have the same remaining travel as their matched controls.
  - SEQ-perl2008: diff +0.14, −0.00 and −0.09 ATR.
  - COMBO-v1-perl2008: +0.01, −0.00 and −0.01.
  - The 2+ intervals all include zero.
  - The only interval that excludes zero is SEQ "oth=0", which shows *more* remaining travel (+0.14 [0.01, 0.28]). That is the expected direction, but the effect is small.
- **M2:** the MTF and PAIR strata do not improve RP relative to the baselines (2.3).

### 2.5 Momentum divergence (M4; definition [I], PROTOCOL 2.6)

- With and without REI divergence:
  - SEQ-perl2008: diff +0.01 vs 0.00.
  - COMBO-v1: −0.01 vs −0.00.
- With TD DeMarker divergence: the same result.
- In M2, "own ≥ 11 and divergence" and K5 (PAIR and divergence) do not improve on the strata without divergence.

### 2.6 TD REI: exhaustion vs sustained trend (M5)

- At stage ≥ 11, remaining travel by REI state (none, mild, severe):
  - SEQ-perl2008: 0.97, 1.00, 0.85 ATR, against controls 1.00, 0.97, 1.03.
  - COMBO-v1: 0.98, 1.00, 0.94.
- **"Severe" (6+ bars beyond ±45, DeMark's trend-strength warning) does not leave more travel.** If anything it leaves slightly less, with intervals including zero. The ±40 band gives the same.
- DeMark's duration rule therefore does not separate exhaustion from continuation here.
- Severe readings at stage ≥ 11 are rare: 87 of 3,512 SEQ events.

### 2.7 TD Risk Levels (M6)

- **Measure:** the further travel past the level after a break, in ATR, for TD Risk Levels and for equally distant control levels.

| Group, all timeframes pooled | n | Broken within the window | Further travel after a break | Share ≥ 1 ATR further |
|---|---|---|---|---|
| SEQ-perl2008 13 | 1040 | 31% (control 32%) | 0.97 (control 0.82), CI of the difference [−0.20, 0.11] | 49% (44%) |
| COMBO-v1-perl2008 13 | 509 | 46% (46%) | 0.66 (0.89), [−0.25, 0.04] | 41% (46%) |
| Perfected setup 9, perl2008 | 2476 | 24% (26%) | 0.86 (0.94), [−0.28, 0.00] | 45% (48%) |

- A TD Risk Level breaks as often as a level the same distance away chosen without DeMark rules.
- After a break, the move goes about as far, or slightly less far, than after a control-level break.
- **On this evidence the Risk Level is not a special invalidation price.** It works as a distance-based stop, not as a confirmed signal that the exhaustion has failed.

### 2.8 Exploratory tools (unverified rules)

- **Propulsion (both 23.6/47.2 and 25/50):**
  - Its error is close to RP's overall (4h 1.13 vs 1.18).
  - It is sometimes lower in small strata, for example 4h "13 within 2 bars": 0.61 with n small and coverage partial.
  - It is only defined when a swing structure exists, and its X/Y/Z selection is my interpretation.
- **TD Line objective (Projector 1, primary-confirmed formula):** consistently the least accurate price, at 1.6–2.0 ATR.
- Neither changes the conclusion.

## 3. Daily-candle conventions (owner's decision 4)

- **1dfx** (17:00 New York, with daylight saving) and **1duk** (AutoBot's UK-midnight bar with its Sunday candle) give the same picture:
  - all active moves: RP 1.07 vs 1.16 ATR;
  - B1: 1.16 vs 1.24;
  - neither shows a maturity effect.
- The UK-midnight bar produces more, smaller bars (Sunday). Its stage counts differ, but not its conclusions.

## 4. Limitations

1. **The daily and weekly samples are very small.**
   - Over the whole period, daily Sequential 13s number 6 on 1dfx and 8 on 1duk; Combo 13s number 4 and 3.
   - The frozen data-gap rule (no gap in the previous 40 bars) removed many more daily rows. Gaps include the 23-day hole in Feb–Mar 2026, the frequent 2026 outages, and the Christmas and New Year holiday sessions (14–24 hours), which the rule also counts as gaps.
   - As a result, **no FX-day decisions from 2026 survive** (1duk: 9). The weekly timeframe had 21 usable bars and no events.
   - The daily conclusion therefore rests on 2024–2025 and on small mature strata (own ≥ 11: n = 40; PAIR: 8; 4 Dec configuration: 3), and is weak.
   - The 4h and intraday conclusions rest on hundreds to thousands of rows.
   - Relaxing the gap rule would add perhaps a dozen mature daily rows. That would be a post-freeze change, so it was not done.
2. **Overlapping rows.** Rows within a week are correlated. The intervals resample whole weeks, but the stage 9–13 rows of one countdown are not independent of each other.
3. **Termination is a definition.** A reversal of k × ATR is one reasonable definition. The conclusions are the same at k = 1.0, 1.5 and 2.5.
4. **Intraday timeframes are UTC-aligned.** The 4h bars are not New York-aligned.
5. **Source status (PROTOCOL 5):**
   - Range Projection and TD Line Projector 1 are now primary-confirmed.
   - Combo's four-test set, Version II, Propulsion, the REI duration rule and the Combo Risk Level are still secondary.
   - The results do not depend on which Combo version or recycling rule is used, so the open source questions do not change the answer.

## 5. What this means for the trend termination investigation

- **Measuring maturity (A):** DeMark countdown stage, on one timeframe or several, does not indicate how much travel is left. A 13 is no closer to the end than a 9, or than a non-DeMark fresh extreme of the same extension.
- **Termination price (B):** TD Range Projection is a reasonable next-bar range estimate. It is marginally better than "the current extreme" and equivalent to the classic pivot. It does not become a termination-price tool when counts mature.
- **Confirmation (C):** TD Risk Levels and TD REI duration do not separate genuine exhaustion from continuation.

4 December is consistent with this. The 12924.5 projection was one of the roughly one-in-five days on which the Range Projection lands within about 20 pips. The count state that evening was not a reliable way to know that beforehand.

**Recommendation:** close DeMark as a candidate termination methodology for AutoBot. The 4 December fit is not evidence on its own, because the validation found nothing that would have picked that day out in advance.

## 6. Decisions for the owner

1. Accept the result, or ask for a stated post-freeze sensitivity. The most useful would be the relaxed gap rule, which adds 2026 daily rows; it is small and would be labelled post-freeze.
2. Whether to obtain Perl's chapters 2–9 anyway, for the record. They would settle the remaining secondary rules, but on this evidence they would not change the answer.
3. Whether the trend termination investigation continues with another methodology, or stays suspended.
