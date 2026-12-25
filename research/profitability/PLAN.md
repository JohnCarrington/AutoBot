# Profitability research plan, fixed 25 December 2026 before any result below was seen

**Traded:** GBP/USD only, £1 a pip (1 pip = £1). **Data:** recorded ticks with their own bid and offer. **Fill:** first real quote at least one second after the decision.
**Costs:** the recorded spread is inside every result. A further 1 pip a round trip is shown separately. Overnight financing is not in the data; nights are counted instead.

## Periods (chosen from the market only, never from a strategy)
In each quarter, the full week whose range and net move together sit closest to that quarter's medians; the same for one month a year.
- Stage 1: the week of 13 July 2026.
- Stage 2: the 11 representative weeks (one a quarter, Q1 2024 to Q3 2026).
- Stage 3: the representative month of each year.
- Stage 4: January 2024 to September 2026, only for a rule that is positive after the extra pip in stages 2 and 3.
- Holdout: January to November 2023. Not used by any earlier study I have read. Looked at once, at the end, for a final frozen rule only.

Some 2024 to 2026 results for close relatives of these rules were already known from earlier studies, so stages 1 to 4 are not blind. Only 2023 is.

## Rules of evidence
1. One change at a time against the unchanged baseline.
2. A rule is called profitable only if it is positive after the extra pip in every year of stage 4 and in the 2023 holdout, and its average trade is at least two standard errors above zero.
3. The number of experiments tried is reported beside the best one.
4. A currency reading must beat removing the same number of trades at random.
