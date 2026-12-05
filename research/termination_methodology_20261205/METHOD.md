# Trend termination methodology: rules fixed before the 4 Dec reconstruction

Owner's brief, 5 December 2026. These rules were written before any calculation for 4 Dec or for the history. They
are applied unchanged everywhere: the 06:13 reconstruction, every historical move and every decision point. Any later
change gets a new version number, and the results of both versions are reported.

- Prices: GBPUSD sell (chart) prices, 5-minute candles.
- Days: UK days; Sunday evening joins Monday.
- ADR = mean range of the 20 previous days. AWR = mean range of the 10 previous Monday–Friday weeks.
- Every quantity uses only candles that had finished at the decision time.

## Three functions, kept apart

| Function | Question | Uses | Timing |
|---|---|---|---|
| A. Projection | Where will the move end? | the move's own legs, the higher-degree move, the day's and week's range | before price gets there |
| B. Exhaustion | How far through the move are we? | wave position, TD counts, range use, momentum, volatility, displacement | at the decision time |
| C. Confirmation | Is it ending now? | rejection, structure break, momentum turn | only after price reaches the zone; never counted as a prediction |

## 1. Identifying the active move

**The move.** At each decision time, the move starts at the last swing confirmed on a **1 ADR zigzag** of 5-minute
highs and lows (the "primary" degree), and runs away from that swing.

- Its origin is that swing point.
- Its extreme is the furthest price since the origin.

**The higher-degree move** is defined the same way on a **2 ADR zigzag**. It is used only when it runs in the same
direction.

**Waves inside the move.** These follow a fixed rule, with no counts chosen by hand. For a down move (an up move is
the mirror):

- An impulse leg runs from its start to the lowest low since that start.
- A rise from that low becomes a **correction** when it retraces at least 23.6% of the impulse leg and is at least
  0.2 ADR.
- The correction is complete when price makes a new low beyond the impulse low. A new impulse then starts from the
  correction's high.
- A smaller rise is part of the impulse.

At the decision time this gives:

- the completed waves: impulse 1, correction 2, impulse 3, and so on;
- the wave in progress, which is either an impulse or a correction already counted.

**Elliott checks** (recorded, not used to choose a count):

- wave 3 is not the shortest of 1, 3 and 5;
- wave 4 does not enter wave 1's price territory (this flags an overlapping, diagonal-type structure);
- the number of waves completed.

**Reading the position:**

| Position | Meaning |
|---|---|
| In impulse 1 | young |
| In impulse 3 | developing |
| In impulse 5 | mature |
| In impulse 7 or later | extended: the structure is beyond a simple five |
| In a correction | paused; the projection is for the next impulse |

## 2. A. Projecting the termination price

Each family projects the end of the **current or next impulse**, beyond the current extreme. Only these ratios are
used: they are the textbook guideline for each position.

| Family | When | Projections (down move; mirror for up) |
|---|---|---|
| **Wave** (Elliott guideline) | in impulse 3 | W3 = 1.618 × W1 and 2.618 × W1, from the end of W2 |
| | in impulse 5 | W5 = 0.618 × W1, 1.0 × W1, and 0.618 × (start of W1 to end of W3), from the end of W4 |
| | in impulse 7+ | same as impulse 5, using the last three impulses as 1, 3, 5 |
| **Proportional** (ABCD on the last two impulses) | from impulse 3 on | CD = 1.0, 1.272 and 1.618 × the previous impulse, from the last correction's end |
| **Correction extension** | from impulse 3 on | 1.272 and 1.618 extensions of the last correction, from its end |
| **Higher degree** | when the 2 ADR move runs the same way and has a completed correction | the Wave and Proportional rules applied to the higher-degree move |
| **Range** | always | today's high − ADR; the week's high − AWR (lows + ADR / + AWR for up moves) |

A projection counts only if it lies beyond the current extreme and within 1.5 ADR of it.

**The termination zone:**

1. A window 0.2 ADR wide (±0.1 ADR) is slid along the projections.
2. The zone is the window holding the most different families. Ties go to the window nearest the current price.
3. A zone needs at least two families. Otherwise the result is "no confluence", and the nearest Wave projection is
   reported as the single projection.
4. The projected termination price is the mean of the projections inside the zone.

**Independence.** Range is fully independent of the wave families. Higher degree shares price history with Wave but
uses different legs. Wave, Proportional and Correction extension all come from the move's own legs, so a zone made
only of these counts as **one structural source, not three**.

## 3. B. Exhaustion measurement at the decision time (recorded, not combined into one number)

1. Wave position (above).
2. **TD Sequential** on 1h and 4h, as in Research 6 (`td_core.td`): the latest setup and countdown in the move's
   direction, with bar numbers.
3. **TD Combo** on 1h and 4h. The countdown starts with bar 1 of a setup that completes. A buy countdown bar needs
   all four:
   - close ≤ the low two bars earlier;
   - low < the previous bar's low;
   - close < the previous close;
   - close < the previous countdown bar's close.

   Combo completes at 13. It is cancelled by an opposite setup.
4. **Range use:** today's range as a share of ADR; this week's range as a share of AWR; the move's size in ADR.
5. **Momentum deceleration:** the speed (pips per hour) and size of each completed impulse, and whether the last is
   slower or smaller than the one before.
6. **Divergence:** 1h RSI14, and 1h MACD (12, 26, 9) histogram, at the current extreme compared with the previous
   impulse extreme.
7. **Volatility:** 1h ATR14 now compared with at the previous impulse extreme (contraction while price extends).
8. **EMA displacement:** distance from the 1h EMA50, in 1h ATR, and from the daily EMA20, in ADR.
9. **Bollinger:** 1h closes outside the lower band (upper for up moves) during the current impulse, and whether the
   latest 1h close is back inside.

## 4. C. Confirmation (scored only after price reaches the zone)

| Confirmation | Rule (down move) |
|---|---|
| Rejection | a 15-minute close back above the zone's top after trading inside it |
| Structure | price above the high of the last 0.25 ADR zigzag swing down |
| Momentum | 1h RSI14 back above 30 after being below, or the 1h MACD histogram turning up |

The first time each one happens is recorded.

**Invalidation:** a 15-minute close beyond the zone's far edge by more than 0.1 ADR. The projection is then marked
FAILED, and continuation remains viable.

## 5. History (section 6 of the brief)

**Moves.** Every primary-degree move (1 ADR zigzag) from Jan 2024 to 4 Dec 2026 whose end is known.

**Decision points** are the moments the wave count changes. These are the first 5-minute candle beyond the previous
impulse extreme after a counted correction, which is when a new impulse is confirmed. On 4 Dec that is 05:35, the
break of 12951.5, before 06:13.

**For each decision**, the zone and projected price are recorded. After the move's end is known:

- **error** = actual end − projected price, in ADR (positive means the move went further);
- **zone hit**: whether the actual end lay inside the zone;
- **baselines:**
  1. the move ends at the current extreme;
  2. the current extreme plus the median remaining extension seen at the same wave position (leave-one-year-out);
- results by wave position and by the exhaustion readings.

This measures how far off the projected **end of the move** is. It does not ask whether price reacts at a level more
than at nearby prices.
