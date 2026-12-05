# Trend termination methodology: can the end of an active move be projected in advance?

> **Status (owner, 5 Dec 2026): investigation open.** These results show that this implementation (absolute zigzag thresholds) does not project termination prices reliably. They do not show that termination prices cannot be calculated. The wave method is being reviewed in `WAVE_REVIEW.md` before any further historical testing.

Owner's brief, 5 December 2026. This is analytical discovery: no trading test, no P&L, no restriction proposed,
nothing in production changed.

- Worktree branch: `research/trend-termination-methodology-20261205` (from 6e50e66).
- Prices are GBPUSD sell (chart) prices; 12925 means 1.2925; UK time = UTC.
- History runs from 2 Jan 2024 to 4 Dec 2026. Jan 2024 to Feb 2026 are vendor prices close to IG.

| File | What it holds |
|---|---|
| `METHOD.md` | the rules, written **before** any 4 Dec or historical calculation |
| `tm.py` | the implementation |
| `case_20261204.py` | the 06:13 reconstruction (outputs `case_20261204_output.txt` and `_v2_output.txt`) |
| `td_timing.py` | when the TD counts completed |
| `history.py`, `analyse.py` | the history test (`history_decisions*.csv`, `analyse*_output.txt`) |

## Answer

**No coherent, rule-fixed combination of these methods projects 12925 in advance, and none projects the end of moves
better than a simple baseline.**

- Applied at 06:13 with rules fixed beforehand, the combined method projects a termination zone of **12936 (12928–12944)**.
  - It is a genuine independent confluence: wave or proportional projections, the higher-degree move and the week's
    range (week high − AWR) all agree.
  - The move ended at **12917.3** (10:15), 19 pips (0.24 ADR) beyond the projection. The invalidation rule marked the
    projection failed at 10:10, five minutes before the low.
- **12925 is not selected by any fixed rule.** Single projections near it exist: W5 = W1 at 12929.2, the 1.618
  correction extension at 12927.4, and the higher-degree 1.618 ABCD at 12921.1 (v2).
  - But 7–13 projections fall within 1.5 ADR of the extreme, so some projection lies near any price.
  - Picking the one nearest 12925 would be exactly the retrospective selection the brief rules out.
- **Over 308 historical moves (1,271 decision points), the projected end is no more accurate than chance:**
  - The actual end lies within ±0.1 ADR of the projection **16.4%** of the time. A zone placed at a randomly drawn
    distance from the same wave stage achieves **17.8%**.
  - The median error is **0.50 ADR**, against **0.49 ADR** for "extreme + median remaining extension".
  - Requiring independent sources, 4+ families, or all three sources does not help (12–16%).
  - A second wave-rule version (v2) gives the same result.
- **No exhaustion measurement tells how much of the move is left.**
  - The median remaining extension is about 0.65 ADR whatever the reading: wave position, TD setup, Sequential and
    Combo counts, ADR and AWR use, leg deceleration, RSI and MACD divergence, ATR contraction, EMA displacement and
    Bollinger closes.
  - When all seven maturity readings agree, the move had *more* left (median 1.25 ADR, n = 15).
- **Confirmation comes late or misleads.** Once price reaches a projected zone, the move ends inside it 18% of the
  time, and the zone is broken by 0.1 ADR on a 15-minute close 68% of the time.

## 1. Prior AutoBot work recovered (not repeated)

| Method | Earlier result | New here |
|---|---|---|
| TD Sequential (setup, countdown, cancellation, recycling) | Research 6: no better than ordinary bars at matched pullback; runs 26–30 pips further after a count | used as a maturity reading; timing on 4 Dec |
| MACD/RSI/Bollinger "exhaustion" (STP condition, rule 3 tiring) | at chance (STP market phase +2.1 points; validation 8/1,396 plans) | divergence between successive impulse extremes |
| Pivots, Camarilla, equal legs as levels | turn rates flat against nearby levels (structural projection, 5 Dec) | not repeated |
| Fibonacci retracements and extensions, zigzag measured moves | the external analyst's 12 levels no better than chance | 1.272 and 1.618 extensions inside the combined projection |
| Elliott wave | one hand count for 4 Dec only, never tested | objective wave segmentation, wave-5 and wave-3 projections, history |
| TD Combo, ATR, leg-speed deceleration, historical divergence, AWR as a projection | **never examined** | all included |

## 2. The methodology tested (`METHOD.md`, summary)

**Three functions are kept apart:**

| Function | Question | Inputs |
|---|---|---|
| A. Projection | where will the move end? | the move's own legs, the higher-degree move, the day's and week's range |
| B. Exhaustion | how far through the move are we? | readings only, never a projection |
| C. Confirmation | is it ending now? | scored only after price reaches the zone, never as a prediction |

**The active move** runs from the last swing on a 1 ADR zigzag. The higher-degree move is defined the same way on a
2 ADR zigzag.

**Waves.** A counter-move counts as a correction when it retraces at least 23.6% of the impulse and is at least 0.2
ADR (v1). v2, a sensitivity version defined after v1's results, uses the next zigzag degree down, 0.5 ADR. Neither
version was set from 4 Dec.

**Projections** (textbook ratios only):

| Position | Projections |
|---|---|
| In wave 3 | 1.618 and 2.618 × W1 |
| In wave 5 | 0.618 and 1.0 × W1, and 0.618 × W1–W3 |
| ABCD | 1.0, 1.272 and 1.618 × the previous impulse |
| Correction extension | 1.272 and 1.618 |
| Higher degree | the same rules on the higher-degree move |
| Range | day high − ADR; week high − AWR |

**Zone.** The 0.2 ADR window that holds the most different families. "Independent" means it draws on at least two of
three sources: structure, the higher degree and range.

## 3. 4 December, reconstructed with information before 06:13

**Move.** The last 1 ADR swing is the 13134.7 high (27 Nov 12:15). The 13013.9 → 13092.4 bounce was 78.5 pips
against an ADR of 79.0, so it **missed being a primary swing by 0.5 pip**. The higher-degree move runs from 13503.1
(4 Nov). Context: a 560-pip decline over four weeks, at the year's low.

**Waves, v2** (corrections of at least 0.5 ADR):

| Wave | From → to | Size | Time | Relation |
|---|---|---|---|---|
| 1 | 13134.7 → 13013.9 | 120.8 | 74.8 h | |
| 2 | → 13092.4 | 78.5 | | retraces 65.0% of wave 1 |
| 3 (in progress) | 13092.4 → 12943.1 | 149.3 so far | 67.2 h | 1.236 × wave 1 |

Position: wave 3, "developing", not mature.

**Waves, v1** (corrections of at least 0.2 ADR): the same move splits into 10 impulses.

- The last three: 61.3 pips in 10.2 h; 29.7 pips in 1.5 h; 47.4 pips in 16.8 h. The last is 0.77 × the third-last.
- Corrections of 40% and 131% between them.
- Position: "wave 7+", beyond a simple five. Wave 3 is not the longest, and wave 4 overlaps wave 1, which marks a
  diagonal-type structure.

**The two counts disagree about maturity.** Only the choice of wave degree changes between them. A hand count picks
one; a fixed rule cannot.

**Projections kept** (beyond 12943.1, within 1.5 ADR):

| Source | v1 | v2 |
|---|---|---|
| Wave | W5 = 1.0 × W1: 12929.2 | W3 = 1.618 × W1: 12896.9 |
| ABCD | 1.618: 12942.4 | 1.272: 12938.7; 1.618: 12896.9 |
| Correction extension | 1.272: 12940.9; 1.618: 12927.4 | – |
| Higher degree | correction extension 1.618: 12933.1 | correction extension 1.618: 12933.1; ABCD 1.618: 12921.1 |
| Range | week high − AWR 12935.9; day high − ADR 12888.8 | same |
| **Zone** | **12936.3 (12928.4–12944.2)**, 5 families, independent | **12935.9 (12928.0–12943.8)**, 3 families, independent |

**Exhaustion readings at 06:13 (v1):**

- **Range use:** the week had used 96% of AWR; the day 31% of ADR; the move was 2.4 ADR.
- **Momentum:** the last impulse was slower than the one before (2.8 pips/h against 19.8); MACD histogram divergence
  (−0.09 against −2.37); no RSI divergence yet (34.4 against 36.6); ATR contracting (12.2 against 13.2).
- **Displacement:** −3.0 ATR from the 1h EMA50; −2.1 ADR from the daily EMA20.
- **TD counts:**
  - 1h Sequential 13 completed 3 Dec 13:00 at 12970.9. Price fell another 54 pips after it.
  - 4h Sequential 13 completed on **18 Nov at 13148**. It was stale, 230 pips earlier.
  - 4h Combo countdown stood at 11 of 13; 1h setup at 1.

  Most readings said "mature", but section 4 shows these readings carry no information about how much is left.

**After the fact** (not part of the prediction):

| Time | Event |
|---|---|
| 06:30 | price first touched the zone |
| 06:40 | 15-minute rejection |
| 10:10 | invalidated (a 15-minute close at 12919.7) |
| 10:15 | the move ended at 12917.3 |
| 10:55 | momentum turn |
| 12:10 | structure break |

So even here the confirmations came either too early (06:40) or after the turn.

**Could 12925 have been projected?** Not by these rules. The rules point to 12936 and were wrong by 19 pips. The
earlier report's hand count also had its points out of order: 13035.6 came *before* 13000.4.

## 4. History: does the method explain other moves without changing its rules?

Each decision point is the moment a move is identified and each moment a new impulse is confirmed. Error is the
actual end minus the projection, in ADR; positive means the move went further.

| v1 | n | Median abs. error | Ended in zone | Went further | Stopped short |
|---|---|---|---|---|---|
| All with a zone | 1,262 | 0.50 | 16.4% | 69% | 15% |
| In wave 5 | 145 | 0.48 | 13.8% | 72% | 14% |
| Independent sources | 735 | 0.45 | 15.5% | 69% | 16% |
| All three sources | 189 | 0.43 | 12.2% | 66% | 22% |

| Baselines (same decisions) | Median abs. error | Within ±0.1 ADR |
|---|---|---|
| Move ends at the current extreme | 0.64 | 15.1% |
| Extreme + median remaining (other years) | 0.49 | 8.6% |
| Zone at a randomly drawn distance (same stage) | – | 17.8% (16.1–19.3%) |

- v2: 565 zones, ended in the zone 12.2% against 13.5% shuffled. Median error 0.55 against 0.47 for the baseline.
- **Moves usually run through the projected zone** (58–72%). That is what happened on 4 Dec.

**Exhaustion against the move left** (v1; v2 is similar):

- The median left is 0.64 ADR overall.
- Readings that should mean "nearly done" show the same or more:

| Reading | Median left (ADR) |
|---|---|
| Wave 5 | 0.57 (v2: 0.76, more than wave 3's 0.48) |
| Week ≥ 95% of AWR | 0.83 |
| 1h TD setup ≥ 9 | 0.78 |
| 4h Combo ≥ 10 | 0.72 |
| MACD divergence | 0.66 |
| Leg slower | 0.60 |
| All 7 maturity readings | 1.25 (n = 15) |

## 5. Findings

1. **Termination price.** With rules fixed in advance, wave structure, Fibonacci or ABCD proportions, the higher
   degree and range give a projected end no more accurate than a randomly placed zone or a median-remaining baseline.
   This holds for a move that is already extended, and with genuinely independent confluence.
2. **Elliott wave cannot be made objective without choosing a degree.** On 4 Dec, a 0.5-pip difference in one bounce
   changes the origin, and the degree rule changes the count from "wave 3" to "wave 7+". A human count resolves this
   by judgement, and that judgement is the part that cannot be reproduced or checked in advance.
3. **Exhaustion measurement.** None of 17 readings, alone or counted together, changes how much of the move remains.
   Mature-looking moves often run furthest. This extends Research 6 and the TD study to Combo, ATR, deceleration,
   divergence and AWR.
4. **Confirmation** is a separate function and comes after the turn (10:55 and 12:10 on 4 Dec), or gives false early
   signals (06:40). It is not an advance prediction.
5. **12925** was not computable by any coherent fixed combination. The nearby single projections are three of a dozen.

## 6. The ten required outputs for 4 Dec 06:13, as the method gives them

| # | Output | 4 Dec 06:13 |
|---|---|---|
| 1 | Move | down from 13134.7 (27 Nov); higher degree from 13503.1 |
| 2 | Progression | v1 wave 7+ (extended, diagonal-type); v2 wave 3. Degree-dependent |
| 3 | Projected price | 12936.3 |
| 4 | Zone | 12928.4–12944.2 |
| 5 | Calculations | section 3 |
| 6 | Exhaustion readings | AWR 96%, leg slowing, MACD divergence, ATR contracting, −3 ATR displacement; 1h TD 13 the day before; 4h Combo at 11 |
| 7 | For the projection | five families agree, including range and the higher degree |
| 8 | Against the projection, and invalidation | history shows such zones are usually run through; a 15-minute close below 12920.5 invalidates it (happened 10:10) |
| 9 | Confirmation | rejection 06:40 (false), momentum 10:55, structure 12:10 |
| 10 | Continuation viable? | yes, until confirmation; after invalidation at 10:10 the method says continuation, and the low came at 10:15 |

## 7. Unresolved questions for the owner

1. **Wave degree.** Is there a degree rule the owner or the external analyst uses (for example, the 4-hour chart's
   swings) that can be fixed in advance? Without one, Elliott counts stay a judgement step.
2. **The external analyst's library.** A blind test needs its forecasts with timestamps (20 or more) to check whether
   its judgement beats these objective projections. Five are on record.
3. **A distribution, not a point.** The data supports only a statement like "median 0.65 ADR left, about one in three
   moves more than 1 ADR". Should that, rather than a projected price, be the form of any future termination output?
   (This is a question, not a proposal to build.)
4. **TD details:** stale countdowns (the 4h 13 from 18 Nov still "complete" on 4 Dec) and the Combo variant used
   (the four-condition version). The owner may prefer a different published variant.

Nothing is recommended for implementation.
