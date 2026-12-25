# EMA Pullback B — why valid entries are stopped
Read-only diagnostic on 37 distinct quote/direction entry events (48 native setups, 11 additional same-quote duplicates) from EMA_BLUE_SKY.md. Three Dec 2025 weeks, genuine bid/ask archive. Original 15-pip trail results unchanged. Count 24 losing distinct quote/direction events.
 
For each entry, measure actual executable-side future excursion after its recorded trail stop, separately until native hourly EMA qualification first ceases, confirmed opposite hourly qualification, and end of that sample week. Actual native HourlyTrendReader on each completed H1 candle with 600 completed H1 rolling history. No hindsight labels influence entry or exit. The opposite trend and weekly maxima are hindsight observations, not achievable profit. Qualification ceasing may be an ordinary pause; opposite confirmed direction is not equivalent to causal reversal of a higher-scale campaign.
 
| Horizon after stop | Losers later reached +10 | +20 | +30 | +50 |
|---|---:|---:|---:|---:|
| Before same H1 qualification ceases | 7 | 7 | 6 | 3 |
| Before confirmed opposite H1 qualification | 11 | 10 | 10 | 8 |
| Before week mark | 16 | 16 | 16 | 12 |
 
Examples (entry/stop UTC, pips measured from actual entry):
- Dec3 06:15 buy closed 08:25 -3.4, peak before stop +11.6. Later same continuously qualified H1 trend +112.8 at 21:50, worst excursion to that peak -3.8. H1 lost qualification Dec4 01:00; later +144.2 before opposite H1 confirmation. This proves the immediately ratcheting 15-pip trail stopped a directionally valid entry.
- Dec3 07:00 buy closed 08:25 -7.9, later +108.3 before first loss of qualification, worst excursion -8.1.
- Dec10 15:02 buy closed 15:23 -14.7, later +55.7 before H1 loses qualification, worst excursion -21.4; before confirmed opposite +102.1. Not evidence that every stop should be widened.
- Dec10 17:13 buy closed 18:58 -10.3, later +49.1 before H1 loses qualification, worst -16.1.
- Dec16 13:30 buy closed 13:34 -6.3, subsequent maximum only +0.8 before opposite, adverse excursion -36.1 by time before opposite; a wider stop is not generally a solution.
 
Current actual native input: H1 EMA8/13/20 strict order and last-hour slope sign; three-hour slope >=0.16 pips/hour each; gaps >=0.25 and >=0.20 pips; H1 confirmation on touch and recheck at open. M5 touch EMA8; 3 pips beyond five completed candles' extreme; expires after 20m; EMA21 cross switch on (cancels on adverse tick, not close, despite owner earlier describing completed-close rule). H1 gap thresholds are not strong fan separation by themselves; no independent Bollinger-to-stack check. No extra operational or currency rules. Immediate trail starts from entry and moves on every higher executable quote, regardless of movement maturity. These are source facts, not evidence of P&L impact of changing thresholds or cancellation. Proposed future isolated test: use existing structural invalidation of governing movement, initial protection tied to pullback premise, trail behind confirmed higher-scale structural progress rather than immediate tick high-water. No blanket wider stop, no forced two weekly trends, no deployment.
