# EMA Pullback B — trailing stops only (25 Dec 2026)
Owner correction: no market recognition exit, no take-profit, no extra rules. A single continuously ratcheting price trailing stop, from entry, is the only exit. No position cap or forced session/weekend closure. Original native B signals with H1 qualification at touch and trigger, unchanged. Genuine archived GBPUSD bid/ask, actual entry and exiting quote sides, adverse gaps recorded, no extra slippage or financing. Separate simultaneous setups retained, not a risk-adjusted portfolio. Frozen entries in previously examined December weeks; held across week boundaries until stop or final archive quote. 15-pip control matches every prior December trade result and exit timestamp (asserted).
 
| Stop | Dec 1 entries | Dec 8 entries | Dec 15 entries | Combined realised | Distinct events |
|--:|--:|--:|--:|--:|--:|
|5|-35.7|-51.7|-14.8|-102.2|-82.5|
|10|-2.0|-71.3|-28.4|-101.7|-117.0|
|15|-88.2|130.7|30.4|72.9|-4.6|
|20|35.5|49.8|-17.3|68.0|-29.4|
|25|315.0|19.8|-64.4|270.4|72.0|
|30|361.1|-57.8|-115.1|188.2|-20.2|
|40|137.3|36.1|-213.8|-40.4|-131.6|
 
Weekly numbers above for 5–30 match continuous (no positions open at week end for these distances). Complete all-distance results in matrix, including differences vs independent weekly resets for larger distances; all 48 positions closed by sample end for every distance. 25-pip stop 21 wins, 27 losses. Dec3 06:15 buy +87.8 vs -3.4 at 15; Dec16 10:36 buy +15.4 vs prior structural exit -5.6. No trend-reversal exit required.
 
## Additional two weeks, locked 25 (December-selected) vs 15 benchmark
Native detector executed again on real archived ticks with original warm-up, 17 and 24 November 2025. Neither week used to choose the 25-pip distance; not claimed previously unseen by all historical research. Same pure trailing exits; no forced closing, open marked on final observed quote. 
| Entry week | Entries | 15 pips | 25 pips |
|---|---:|---:|---:|
| Nov17 | 27 | -122.2 | -164.2 |
| Nov24 | 16 | -63.8 | -168.1 |
| Total | 43 | -186.0 | -332.3 |
25: -296.9 realised, -35.4 on two still open. Across separately tested Nov and Dec periods: 25 trail -61.9 marked, -26.5 realised; 15 trail -113.1 realised. No demonstrated profitable configuration. Distinct events (same time/direction collapse diagnostic, not execution rule): 25 November -156.1, December +72.0. Native B confirmed trend settings checked: H1 8/13/20 stacked and sloping, minimum gaps 0.25/0.20 pips and signed slope >=0.16 pips/hour over three hourly candles. H1 recheck explicitly enabled in both tests; no additional market-analysis gating. No Bollinger-band leg confirmation in native entry module. This is a code observation, not a tested new rule.
 
Reproduce prior native entries with EMA_BLUE_SKY.md instructions, then python -m research.failure_modes.ema_pure_trailing and python -m research.failure_modes.ema_pure_trailing_november. All ledger entries and matrix are published. November replay script contains unused inherited experimental helper functions, but only original native B and fixed stops 15 and 25 are executed.
