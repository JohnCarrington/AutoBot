# Architecture coherence: implementation and verification report (not deployed)

**Status, 5 December 2026: implementation preserved, not activated.** The owner recorded the decisions in `IMPLEMENTATION_REPORT.md` section 7. All four switches stay off, further architectural implementation and testing are suspended, and production remains on 6e50e66. No deployment is authorised.

Branch `impl/architecture-coherence`, built on 6e50e66. Implementation commit 3ea6416. Four switches, all **off if left out**:
- `STP_TREND_PHASE`
- `STP_TURNING_AREAS`
- `STP_PHASE_ADMISSION`
- `TREND_DAY_FOLLOWS_PHASE`

No production deployment, restart or `.env` change has been made.

## 1. Verification

| Check | Result |
|---|---|
| Full regression suite (3ea6416) | **2935 passed, 0 failed, 8 skipped** (5 of the skips are the switches-on replay tests, which need `ARCH_FULL_REPLAY=1`) |
| Unit tests (`tests/technical/test_architecture_coherence.py`) | 45 passed |
| Real-data acceptance tests, 3–4 Dec (`tests/functional/test_architecture_coherence_real_data.py`) | 14 passed. On 6e50e66: 13 fail and 1 passes (FA-27, failing first) |
| **FA-26 switches-off identity**: engine replays of 6e50e66 and 3ea6416, weeks to Fri 27 Nov and Fri 4 Dec | **Identical** decision, trade, order and Trade Manager records. The only difference is the random part of each deal reference (`AB<time>-xxxxxxxx`), which is new on every run by design |
| Switches-on whole-bot replay, week to 4 Dec (`tests/functional/test_architecture_coherence_replay.py`) | **3 passed, 2 failed**: FA-08, FA-11 and FA-19 pass; **FA-09 and FA-03/05 fail** (section 3) |
| Independent review | Seven defects (R1–R7), all with the switches on. Each fixed, with a test. Switches-off path: no differences found. No new thresholds or gates |

## 2. FA-02 and FA-03 expected values

These were resolved before the implementation; see `FA_RESOLUTION.md`.
- **FA-02:** the phase is CORRECTING, as the plan said, but the evidence was wrong. The held destination was 12964.5 (daily S3, Minor), reached by the 04:15 candle on 3 Dec, not 12960.3. There was no 1-hour exhaustion at 22:00 or 23:00.
- **FA-03:** confirmed (room 5.8 pips to 12950, refused per trade).
- **FA-07:** a wording fix only.

## 3. Interaction review (the owner's revised brief): material conflicts (decided 5 December 2026, section 7)

The four switches let each change be judged separately. The trade changes below come from the switches-on replay against the switches-off replay, week to 4 Dec. The switches-off replay matches the live trades.

### C-1. Turning areas and the existing C2 rule refuse healthy with-trend continuation (C-3 with C2)

- **What happens.** With `STP_TURNING_AREAS` on, STP publishes counter-trend BUY opportunities beyond the last 4-hour swing low, as approved. The approved C2 rule then refuses any sell whose entry reaches or passes that live opposing zone. The turning area is meant to allow a counter-trend bounce; through C2 it also blocks the trend.
- **The zones.** From 3 Dec 20:00, BUY zones sit at or just below price: 12948.8/12951.5–12960.3, then 12938.7–12950 from 06:00. With the switch off there are none.
- **Refused by C2 on 4 Dec, with the live result of the same trade:**

  | Time | Strategy | Live result |
  |---|---|---|
  | 01:05 | slow grind sell | +8.7 |
  | 07:10 | Asian range breakout sell | +5.0 |
  | 07:40 | EMA pullback sell | −12.0 |
  | 07:45 | slow grind sell | −15.0 |

- **Knock-on effect.** Without the 01:05 slow grind sell the **trend day never starts**: its start rule needs that trade to be in profit at 06:00. That is why FA-09 fails. The 08:50 EMA pullback sell (live −12.0) is also replaced: EMA pullback sells open at 08:00 and 09:15 instead.
- **Against the design.** DESIGN section 6 (the 4 Dec walkthrough) expected 07:40, 07:45 and 08:50 to be admitted (HEALTHY). Section 4 says only that C2 "now has turning areas to work with".
- **A test gap.** The real-data FA-04 test checked the phase admission alone and missed this. It is found only by the whole-bot replay.
- **Decision needed:** whether turning-area opportunities should count as opposing zones for the C2 rule.
- **Also seen.** The turning-area bounce BUYs authorised at 10:30 (FA-08) were then refused by safety rule 12, the live Option A rule, because the new 09:15 EMA pullback sell was open.

### C-2. The per-trade room check against the closed remaining-travel decision (C-5 part 2)

- **The conflict.** The remaining-travel research (4 Dec) tested this kind of restriction. Its "STP intermediate destination < own stop" reference refused 22 baseline trades: 15 winners (+178.9) and 7 losers (−48.4). No cut-off on any of eight measures improved the book.
- **The owner's decision there:** "The existing rules are kept. No remaining-travel or room restriction is added."
- **The approved design (D-3 D, CL-2)** adds one. The measure differs: the destination is held per impulse and lies beyond the impulse extreme. It is still a travel-versus-own-stop cut-off, and it has not been measured on that research's samples.
- **Replay effect:** the 09:25 slow grind sell is refused (room 12.7 pips; live −15.0). With the 01:05 trade already gone through C-1, the room check refused no other trade that week.

### C-3. Phase suspension against the market-phase and exhaustion research (C-5 part 1, CL-1)

- **The research.**
  - The 18 Nov market-phase research recommended "no phase gating; phases descriptive at most".
  - Research 6 (4 Dec) found that trend-end and exhaustion calls are no better than chance at a matched pullback.
  - The phase suspension uses those readings (tiring and new extremes, 1h and 4h exhaustion) to stop with-trend entries.
- **Replay:** the **3 Dec 03:40 slow grind sell is refused under APPROACHING_EXHAUSTION**. Live it was the 03:42 sell, +14.6.
- **CL-1 on 3 Dec.** A Minor daily S3 was reached 15 minutes after it was projected. With-trend entries were then suspended from 05:00 to about 17:55, apart from CORRECTING spells, during a trend that continued to 12912 on 4 Dec. That day changed no live trade, because the with-trend trades in that window were Stage B authorised (see C-4).

### C-4. A design ambiguity I resolved without asking: Stage B authorised ideas skip the phase check

- **What the code does.** An idea that Stage B authorised returns before the phase check, as it already does for C2 (`stp/alignment.py` `check`).
- **What the design says.** DESIGN section 4 says the phase is "the same for every strategy", and does not mention Stage B.
- **Effect of the literal reading.** The 3 Dec 08:14 (+5.0) and 16:15 (−0.3) STP-authorised bounce 5m sells would also be suspended.
- **Decision needed.**

### C-5. CORRECTING outranks DESTINATION_REACHED but does not suspend

- **What happens.** After a destination is reached, a correction (4h CORRECTION_ACTIVE, or the analyser ending the trend) lifts the CL-1 suspension; only the room check remains. Example: the 4 Dec 01:08 refusal was a room refusal under CORRECTING.
- **Source.** This follows the approved precedence (section 5). Whether it matches the intent of CL-1 is for the owner.

### C-6. The trend-day exemption follows the phase (C-6, D-5)

- **Not shown in the replay.** The exemption's lapse could not be observed, because C-1 stopped the trend day from starting (FA-09).
- **Unit tests** cover the lapse and return, the caught-up phase and fail-open.

### Changes with no conflict found

- **C-1, C-2, C-7:** the published assessment, the destination journal, the decision records and the STP tab. They report only; nothing is refused by `STP_TREND_PHASE` alone.
- **C-4:** the forecaster's targets. The forecaster is observe-only.

## 4. Other trades that change with the switches on (paper replay, listed without totals)

- **New:**
  - Bollinger bounce 5m: buy 3 Dec 09:30, sell 3 Dec 14:05, buys 4 Dec 06:00 and 12:40;
  - session sweep: buy 4 Dec 11:55;
  - EMA pullback: sells 4 Dec 08:00 and 09:15.
- **Gone without a direct refusal (path changes):** Bollinger bounce 5m sell 3 Dec 11:55.
- **Unchanged:** 30 Nov to 2 Dec.

## 5. Outstanding risks

1. **C-3 with C2 restricts healthy continuation.** It refused 4 of the 7 with-trend sells on 4 Dec and stopped the trend day starting. This is the largest effect of the change and was not foreseen in the design.
2. **C-5 is a room restriction of the kind the owner declined on 4 Dec.**
3. **The phase suspension rests on readings the research found to have no forecasting edge.** It refused a +14.6 winner on 3 Dec.
4. **Counter-trend bounce entries increase** (four new bounce 5m trades). That is the family that lost most in the 25 November review.
5. **Running time.** The hourly planner run does a second level-map build. This has not been measured on the live host.
6. **Load on the shared 4 GB host.** Each switches-on replay ran under a 2.5 GB memory cap and took about 25 minutes.

## 6. Rollback and what is in production

- Production is unchanged (6e50e66).
- The branch is safe with every switch off: proven by the FA-26 identity on two weeks.
- Nothing is merged.

## 7. Decision (owner, 5 December 2026)

1. **Do not activate the expanded turning-area functionality** (conflict C-1).
2. **Retain the existing decision against remaining-travel restrictions** (conflict C-2).
3. **Do not activate phase-based admission restrictions** (conflicts C-3 and C-6).
4. **Preserve existing Stage B behaviour** (conflict C-4).
5. **Defer changes to phase precedence and continuation permissions** (conflict C-5).

- **Switches:** all four stay off (`STP_TREND_PHASE`, `STP_TURNING_AREAS`, `STP_PHASE_ADMISSION`, `TREND_DAY_FOLLOWS_PHASE`).
- **Preserved:** the implementation, verification results and documentation, on `impl/architecture-coherence`.
- **Suspended:** further architectural implementation and testing. No additional replays are required.
- **Production:** unchanged on 6e50e66. No deployment is authorised.
- **Revisit:** the outstanding architectural decisions will be revisited once the separate investigation into trend termination price projection and exhaustion measurement has established a credible analytical methodology.

The decisions are also recorded in `DECISION_REGISTER.md` (PD-1 to PD-5).
