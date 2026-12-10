# Opportunity-first research — 10 December 2026

**Research only. No strategy in this experiment meets the performance target. No
production changes or recommendation to deploy.** This work begins with
historical price opportunity, not the previous AutoBot strategy catalogue.

## Data and procedure

Data from the reports repository:
- [September recorded GBPUSD bid/ask](https://github.com/JohnCarrington/autobot_reports/tree/main/2026-09-27_bb_scalp_2wk/data/GBPUSD).
  Use 14–18 September as development and 21–23 as an internal comparison
  (their hindsight opportunities had already been examined in the prior turn).
  25 September is separate one-minute bid/ask data not used in initial
  development; aggregate complete five-minute samples for comparability.
- [March OHLC](https://github.com/JohnCarrington/autobot_reports/tree/main/2026-09-27_bb_reversal_census/data/fill/GBPUSD).
  Twelve complete 06:00–20:30 UK sessions were used. No quote-side data there:
  a hypothetical 0.9-pip spread is imposed around close, so these are
  sensitivity results, not broker-quote replay. Short/incomplete days omitted.

All entry decisions use only completed bars, and charges use both sides of
the quote. Intrabar order sequence, news calendar, actual broker slippage,
and true H4/D1 trend structure are not modelled. Stops in these research
trials act at closing quotes, not real broker stops. This is not an executable
trade-management implementation. The scripts and dependencies are isolated
from runtime.

## What the backwards analysis found

A four-trade oracle is a hindsight dynamic program over consecutive closing
quotes, allowing same-time exit/re-entry on the correct bid/ask. It is an
opportunity ceiling, not deployable logic. On the first eight September days
the oracle average is 130.6 pips/day. Of the 32 selected legs, 23 earned at
least 20 pips. Their median duration was 220 minutes; 12 moved less than
3 pips in the favourable direction in the first five minutes, 12 had an
internal adverse retracement of at least 8 pips, six at least 12, and two
at least 16 (midpoint, completed closes). In March, 30/45 large legs had
an 8-pip or larger retracement.

22 September case: the 06:00 sell (hindsight +53.8) followed an overnight
rise, not an established downtrend. The midpoint was up 12 pips over two
hours at 06:00, at the overnight/rolling four-hour high. By 06:15 it was
down 2.3 pips and by 06:40 down 5.7 pips. A sell at 06:40 rather than at
06:00 would still have retained approximately 48 pips to the 09:35 low,
assuming a hindsight exit. The subsequent reversal made 22.8 pips
in ten minutes; the 11:00 sell lasted until 17:25. A single uniform
confirmation delay is inappropriate.

### Successful versus failed candidate observations

Success means +20 pips before -8, at **future executable closing quotes**
within six hours or session end. Labels are calculated retrospectively and
are not inputs to the causal price-event trials. These observations overlap;
they are not independent trades or probabilities calibrated for deployment.

| Candidate | Dev success / observations | Sep comparison | 25 Sep | March sensitivity |
|---|---:|---:|---:|---:|
| All directions/times | 382/1740 | 211/1044 | 79/348 | 930/4176 |
| Fresh 30-minute breakout | 59/274 | 40/178 | 10/46 | 176/774 |
| Reversal from a recent extreme | 7/43 | 6/17 | 2/13 | 22/99 |
| Single 5-minute impulse >=6 pips | 14/42 | 6/29 | 1/11 | 82/316 |

The union detects 9/15 major dev legs and 5/8 comparison legs in the first
0–15 minutes, but produces large numbers of false signals. Neither a single
impulse nor breakout is sufficient. A simple structural-proximity test also
fails as a discriminator: 14/23 September large legs start within 3 pips of
a mapped level, but the base success rate near a level is 317/1466 (21.6%)
versus 276/1318 (20.9%) elsewhere. In March, 26/45 were near a mapped level,
with 293/1402 (20.9%) versus 637/2774 (23.0%) opportunity observations.
Levels include overnight H/L, trailing 4h H/L and prior complete available
day H/L and conventional pivots. This is not a rejection of structural
analysis, only of simple proximity as an entry filter.

## Causal trials

Totals are net simulated closed pips (trades in parentheses). No frequency
cap was applied to the core trials. Excursion and multi-horizon settings
were selected from a small development grid; the shallow tree learned
only from 14–18 September with +20/-8 future labels, and is a diagnostic
for potential simple decision boundaries, not a proposal to use ML live.

| Variant | Dev 5 days | Comparator 3 days | Independent 25 Sep | March 12 days |
|---|---:|---:|---:|---:|
| Impulse | +21.9 (25) | +3.8 (15) | -52.2 (8) | -190.4 (181) |
| All three price events | -50.9 (42) | -55.6 (31) | -45.2 (10) | -318.9 (212) |
| Excursion 8/16 | +50.5 (20) | -33.1 (15) | -30.0 (6) | -211.5 (124) |
| Multi-horizon 10/12 | -1.1 (28) | -20.4 (19) | -39.0 (8) | -124.9 (174) |
| Decision tree | +44.0 (6) | -71.5 (8) | +14.3 (1) | -89.5 (61) |

A separate exploratory opening-drive/fast-shock variant was tried **after**
these results were inspected; thus its results are not independent validation:
-27.9 (17), -77.2 (13), +31.6 (3), -17.2 (75) respectively.

## Design implications

The evidence supports investigating distinct handling for slow developing
turns and sharp displacements, context-sensitive protection, and differentiation
of structural rejection from a continuation. It does *not* establish a
profitable strategy. Simple session breakouts and a mechanical trailing stop
also fail. A next research stage needs broader unseen actual 1m/tick bid/ask
history (with prior H4/D1 candles and historical point-in-time news) to compare
the observable path before individual major turns with failed lookalikes.
No thresholds from this experiment should be promoted to production, and no
claim that 100 or 199 pips/day is achievable in live trading follows from it.

## Reproduce

Copy the eight September five-minute CSVs to one directory and the 25 September
minute CSV plus March CSVs to another. Install NumPy and scikit-learn in a
research environment (not runtime). From this directory:
    
    export OPPORTUNITY_DATA=/path/to/september
    export OPPORTUNITY_HOLDOUT=/path/to/holdout
    python opportunity_research.py
    python validate_opportunity.py
    python structural_audit.py
    python session_research.py

Three small direct unit checks in test_research.py passed; pytest was not
installed in this research environment, so the functions were invoked directly.
