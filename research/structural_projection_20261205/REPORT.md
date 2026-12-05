# Structural price projection, 4 Dec: could 12925 be projected before 06:13, and is there a reliable way to project where a trend ends?

Owner's brief, 5 December 2026. Analytical only: no trading test, no P&L, nothing in production or on the
architecture branch changed. Builds on `../trend_termination_analysis_20261204/` (REPORT.md, STOP_SELLING_REPORT.md,
METHODOLOGY_REPORT.md, reference_forecasts_register.md).

- Prices are GBPUSD sell (chart) prices unless marked. 12925 means 1.2925. UK time = UTC in December.
- Scripts: `ex_ante.py` (06:13 reconstruction, output `ex_ante_output.txt`); `hist.py` (history, output `hist_output.txt`).
- History: 2 Jan 2024 to 4 Dec 2026, 738 days, 211,826 five-minute candles. Jan 2024 to Feb 2026 are vendor
  prices close to IG, not IG's own.
- Run at nice 19 while the market was closed, single process, under 100 MB; the architecture replays were not touched.

## Forecast records recovered

No new external analyst material has reached the server since 4 Dec. The library is still the five calls in
`reference_forecasts_register.md`. For 4 Dec we hold only entry 12925, stop 12900, target 13000, issued 06:13, and the
word "exhaustion". The external analyst's own working (its pivot, its count, its reasons) is not on record, so nothing below can say
which calculation the external analyst used.

## 1. Could the two candidates be computed from information available before 06:13?

**Yes, both could. Neither uses any price after the 06:05–06:10 candle.** `ex_ante.py` reads only candles that had
ended by 06:13.

| Candidate | Inputs | Final from | Value |
|---|---|---|---|
| Daily S1/S2 midpoint | 3 Dec (UK day): H 13016.6 (00:00), L 12951.5 (09:10), C 12964.9 | 4 Dec 00:00 | 12925.6 |
| Equal leg | A 13016.6, B 12951.5 (3 Dec high and low); C 12990.5 (3 Dec 12:50, the highest high since B) | 4 Dec 00:00 (when the 3 Dec range closed) | 12990.5 − 65.1 = 12925.4 |

- At 06:13 price was 12952.6, and the low so far was 12943.1. Neither level had been reached. Price first reached
  them at 08:55–09:00, and the low was 12917.3 at 10:15.
- **Both are true projections:** they are worked out from finished movement and point to a price not yet traded.
  They are not levels made by the turn itself. Examples of levels made by the turn: the 10:15 low of 12917.3, the
  1h bullish divergence (valid only with the 10:00 candle) and the analyser's trend end at 11:35.

**But three things weaken the "two methods agree" reading.**

1. **The two candidates are not independent.** Both are built from the same two numbers, the 3 Dec UK-day high
   and low.
   - The S1/S2 midpoint reduces to L − (H − C)/2 = 12951.5 − 25.85.
   - The equal leg is C′ − (H − L) = 12990.5 − 65.1.
   - Their 0.2-pip agreement is a coincidence of the two closes involved (12964.9 and 12990.5). It is not two
     separate techniques confirming each other.
2. **The equal leg is not a structural measured move. It is the previous calendar day's range.**
   - The 13016.6 "high" is only the open of the 3 Dec 00:00 candle. The real top of that bounce was 13018.0 at
     18:30 on 2 Dec. Measured from there, the equal leg gives 12924.0.
   - No objective swing rule produces 13016.6 → 12951.5 as one leg. A 13018 swing needs a threshold of 17.6 pips
     or less, but a 13018 → 12951.5 leg needs a threshold above 24.5 pips (the 3 Dec 04:00–07:00 bounce).
   - What objective zigzags give at 06:13:

     | Zigzag threshold | Equal-leg level |
     |---|---|
     | 17.5–25 pips | 12955.4 |
     | 30–39 pips | 12849.6 |
     | 40 pips (STP's threshold) | no completed leg |

   - Counting every reasonable leg pair and ratio (0.618, 1, 1.272, 1.618), an analyst at 06:13 could form
     **33 distinct measured-move levels between 12850 and 12943: about one every 2.8 pips.** Finding one within
     0.4 pips of 12925 after the event is what chance predicts. This is a selection effect, not look-ahead.
3. **The pivot midpoint moves with the day and price definition.**

   | Day definition | Sell | Buy | Mid |
   |---|---|---|---|
   | UK/UTC midnight (the bot's) | 12925.6 | 12927.1 | 12926.4 |
   | New York close (22:00 UTC) | 12924.5 | 12929.0 | 12926.8 |

   The external analyst's feed and day definition are unknown, so "12925.6" is one point in a 4.5-pip band.

**Answer:** both levels were computable before 06:13, and both are genuine projections. As evidence of a method,
however, they count as one coincidence rather than two confirmations. The equal leg in particular was chosen
because it matched, and is not what an objective swing count gives.

## 2. Is there a reliable way to project where a trend ends? History, 2024 to 4 Dec 2026 (`hist.py`)

**Families tested.** Each family's support and resistance levels were fixed before each day began, using finished
candles only:

- the S1/S2 midpoint (candidate 1);
- S1, S2 and Camarilla L4;
- **EqDay**: the 4 Dec equal-leg construction exactly as built (candidate 2);
- **EqZZ**: a structural equal leg (zigzag at 0.4 ADR).

The parameters were fixed in advance and run once, not tuned.

**Test 1: when price reaches the level, does it turn there more often than at a nearby level?**

- Method: each level was shifted by −30 to +30 pips (negative means further in the move's direction).
- Turn rule: on first touch, a turn means 0.4 ADR back (about 30 pips) before 0.15 ADR beyond (about 11 pips),
  within 24 hours.
- If a family carries information, the turn rate should peak at offset 0.

| Family | Turn rate at the level | At levels 15–30 pips away | Stretched days, at the level |
|---|---|---|---|
| S1/S2 midpoint | 25.1% (n 386) | 27.3% | 28.3% (n 46) |
| S1 | 24.8% (602) | 27.5% | 18.9% (74) |
| S2 | 21.2% (236) | 27.6% | 27.6% (29) |
| Camarilla L4 | 25.6% (542) | 26.7% | 24.6% (61) |
| EqDay (4 Dec construction) | 27.2% (162) | 26.0% | 26.1% (23) |
| EqZZ (structural equal leg) | 27.0% (215) | 28.2% | 29.2% (24) |

- **Every profile is flat.** Reaching a projected level tells you nothing about whether the move ends there:
  about a quarter of touches turn, the same as at an arbitrary level nearby.
- This holds on the stretched days too: daily RSI ≤ 30 or ≥ 70, or 1.5 ADR beyond the daily EMA20, which is the
  06:13 condition.
- On 4 Dec, the midpoint, Camarilla L4 and EqDay were all touched at 08:55 and all count as turns. S1, touched at
  07:10, did not. 4 Dec is one of the roughly 25% of touches that turn.

**Test 2: what share of major turns (1-ADR zigzag) lies within 3 pips of the level?**

- About 10% of major turns were within 3 pips of the S1/S2 midpoint or S1 (n = 316). At shifted levels the share
  was about 4–7%.
- That is a weak concentration. It reflects where daily lows usually fall relative to yesterday's range. Test 1
  shows it carries no tendency to reverse once the level is reached.
- With 6 families × 13 offsets tested, treat it with caution.
- The two equal-leg families show no concentration.

**Test 3: does the 06:13-type context at the open make a major turn that day more likely?**

| Context at the open, in the trend's direction | Days with a major 1-ADR turn |
|---|---|
| Neither condition below | 22.2% (96/433) |
| Stretched | 28.0% (49/175) |
| Week had used ≥ 95% of its average range | 28.0% (30/107) |
| Both (as on 4 Dec) | 29.8% (14/47), 95% range 18.7–44.0% |

The direction is consistent with "stretched means a turn is nearer", but the lift is small and the intervals
overlap. This agrees with Research 6: no feature separates exhaustion from pullback at the moment it matters.

## 3. Findings

1. **No look-ahead.** Both 12925 candidates could have been calculated before 06:13, from the 3 Dec range alone,
   and both are projections, not levels derived from the turn.
2. **One coincidence, not two confirmations.** The two candidates share their inputs. The equal leg relies on a
   calendar-day anchor and was found by matching. An objective swing count gives 12955.4 or 12849.6, not 12925.
3. **No tested projection family is reliable.** Pivots, Camarilla, the 4 Dec equal-leg construction and structural
   equal legs: price turns no more often at these levels than at levels 15–30 pips away, whether or not the market
   is stretched.
4. **Approaching exhaustion is visible only as a weak context.** A stretched daily chart plus a used-up weekly
   range raises the chance of a major turn that day from about 22% to about 30%. It does not say where or when.
5. **What would settle the external analyst's method:** its own timestamped forecasts, with its stated pivot and reasons, enough
   of them (20 or more) to fix a method on half and score it blind on the rest. Five calls, with no reasons on
   record for 4 Dec, cannot distinguish skill from chance.

Nothing is recommended for building. No restriction, threshold or architecture change is proposed.
