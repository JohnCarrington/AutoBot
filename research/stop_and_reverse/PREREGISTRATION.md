# Stop-and-reverse comparison: rules fixed before any result was seen (22 December 2026)

Research only. Nothing here reads or changes the live bot.

## Data
- **22 December 2026 and 14-21 December 2026:** the broker's own bid/ask ticks recorded by the live bot (private read-only copy).
- **2024 and 2025:** the archived ticks, clock corrected only by the frozen manifest `3e51faf` (636 CLEAN days, no offset
  recalculated). These are vendor quotes, so the vendor's own (narrower) spread is not used: bid/ask = tick mid +/- half the
  broker's typical spread for that half hour of the week, rounded outward (the existing method of `research/ticks.py`).
- 2026 archive days are not used (their clock correction is disputed).

## Split
- **22 December:** first comparison and explanation. Not used to choose settings.
- **2024 (CLEAN days): development.** One setting per mechanism is chosen here, by highest mean net pips per day.
- **2025 (CLEAN days): holdout.** Only the settings chosen on 2024 are judged. Read once.
- **14-21 December 2026 broker ticks:** second holdout, real broker spreads.

## Trading rules, common to every mechanism
- Signals on the mid price. Fill on the NEXT tick after the deciding tick: buy at the ask, sell at the bid.
- Always one position, reversed on the opposite signal. No target, no break-even, no strategy permissions, no other filter.
- Trading day 00:00 to 20:30 UK time (the daily close used in the earlier trend-only research). The mechanism itself runs continuously, so it
  is warm at the start of the day.
- Start of day (**primary**): open in the direction the mechanism already has ("prevailing").
  Sensitivities: wait for the first new signal of the day ("fresh"); never close at the end of the day ("hold").

## Mechanisms and settings (all are run; none is added after seeing 22 December)
1. **DC(theta)**: reverse when the mid has moved theta pips back from the extreme since the last reversal.
   theta 5 8 10 12 15 20 25 30 40 50.
2. **Williams hierarchy**: the existing `market_structure/swing_ledger.py` (ranks 1-3) on completed 5m/15m/1h mid bars.
   `confirm`: up when a rank-r low is confirmed, down when a rank-r high is confirmed.
   `break`: reverse when the mid crosses the latest confirmed rank-r swing against the position.
3. **DC + Williams**: reverse only when DC(theta) has turned AND the mid is beyond the latest confirmed rank-r swing.
   theta 8 10 15 20 30 with 5m r1 r2 r3, 15m r1 r2, 1h r1.
4. **ATR trail**: extreme since entry minus k x ATR14 (Wilder), ratcheting, touched on ticks. 5m 15m 1h, k 2 3 4 6 8.
5. **Supertrend**: ATR10, multiplier 2 3 4 6, on 5m 15m 1h, flips on completed bars.
6. **Parabolic SAR**: step 0.01 0.02 0.03, maximum 0.2, on 5m 15m 1h, touched on ticks.

**Standard setting of each, declared in advance for the 22 December table:** DC 15; Williams confirm 5m rank 2;
DC 15 + Williams 5m rank 2; ATR 15m x3; Supertrend 15m 10/3; Parabolic SAR 15m 0.02/0.2.

## Hindsight yardstick (never a trading input)
- Dominant movements: zigzag on the mid with a 30-pip reversal, inside the trading day.
- **Captured %** of a movement = pips held in its direction less pips held against it, during it, divided by its size.
- **False reversal** = a reversal into a direction that is not the direction of the dominant movement in progress.
- **Pullback test**: when price is x pips back from the running extreme, how often does it go on to 30 (a genuine
  reversal) before making a new extreme? With no information the answer is x/30.

## Addendum: refinements, written after the 2024 base results and before 2025 was opened
All 94 settings lost on 2024 with the primary rules. Refinements tried, on 2024 only:
- **Hours:** 07:00-20:30 and 07:00-17:00 UK as well as 00:00-20:30.
- **Start of day:** "prevailing" and "fresh" are both eligible.
- **Volatility-scaled threshold (DC only):** theta = k x daily ATR14 known at the time, k 0.10 0.15 0.20 0.30 0.40 0.50.
The one setting + hours + start per mechanism with the highest 2024 net per day is frozen (`frozen.json`) and judged on 2025.
Pass = positive net pips on 2025 after spread. The whole 2025 table is also published, but only the frozen six are judged.

## Corrections to the best 22 December mechanism (written before they were run)
Best on 22 December: Williams 15m rank-2 swing break (the DC + Williams 15m r2 settings give the same trades). Its two costly decisions: the 06:50 turn
recognised about 25 pips late; the 13:27 turn never recognised. Corrections, each tied to one decision (`engine.c: run2`):
- **cap**: also reverse after giving back 20 / 25 / 30 / 35 pips from the extreme (stale swing after a fast rise).
- **mat**: once the movement is 30 / 45 / 60 pips long, the finer 5m rank-2 swing protects it too (late exit of a mature move).
- **fail**: return to the old direction when price passes the extreme the reversal started from (false reversal held).
- **retest**: the old position closes at once, the new one opens only after price comes back 5 / 10 pips (entry at the worst price).
- **hours / start**: as in the first addendum (direction taken from overnight drift; evening give-back).
- **opening move**: direction set by the first 20 / 30 pips from the 07:00 price (the one early sign that held in both years of the
  11 November day-type research; that research read 2024 and 2025, so 2025 is not wholly unseen for this rule).
Bases: 15m r2 break, and DC 15 + 15m r1 (best DC + Williams of 2024). All combinations run on 2024; the best is
frozen and judged on 2025 and on the December broker ticks. Not repeated, because already failed: K-bar swing break, pivots and
zones as turning points, exhaustion / DeMark counts, Fibonacci, break-even ladders.

## Frozen before 2025 was opened
- Six mechanisms: `frozen.json` (written by `freeze.py` from 2024 only).
- Corrected mechanism (primary test): **DC 15 + Williams 15m r1 | cap 0 | mat 45 | fail 0 | retest 10 | 07:00-17:00 prevailing**
  (2024: +3.76 a day, 2.6 trades, PF 1.27).
- Secondary test, less exposed to picking the best of 1,450: the average of ALL combinations with that base and retest 10.
- Opening move: the best of 2024 (40 pips, 07:00-17:00) is reported only, it lost on 2024.

## Last correction: judge each pullback on everything known (written after the corrections failed on 2025, before this was run)
Base = DC 30. When price first comes x pips (10 or 15) back from the extreme, a model gives the chance that it goes on to 30 (genuine)
rather than to a new extreme. If the chance is at least c, reverse at once instead of waiting for 30; if price then makes a new extreme, go
back. Inputs, all known at that tick: movement size and age, minutes since the extreme, UK time, range of the last 1h / 4h / 24h, position in
the 24h range, the 15 and 60 minutes before the extreme, size of the previous movement, whether the 5m r1, 5m r2 and 15m r2 swings are broken.
Models: logistic regression and gradient-boosted trees, default settings. Trained January-June 2024; x, model and c (0.35 to 0.70) chosen
on July-December 2024 by net pips a day; judged on 2025. 2025 has been seen for the other rules but was not used here.
