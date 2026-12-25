# EMA Pullback B — initial SL12, trailing activation +20
25 Dec 2026. Owner-specified exit policy only. Native B entries unchanged from prior verified November and December experiments. 91 frozen fills, 2,071,418 actual GBPUSD bid/ask quotes, 17 Nov to 19 Dec 2025, verified against original 15-pip trail ledger exit time and P&L for all 91 entries. All overlapping setups retained, no position cap or news/currency/regime/time/TP/other exit overlays. Carry positions across the weeks and through December end, no artificial closures. All 91 closed on their configured stops at the optimum.
 
Initial executable-side stop is 12 pips from actual next-quote entry, locked until executable unrealised gain reaches +20 pips. Then trail distance behind best executable quote, ratchet only, never loosen original stop; no separate break-even rule and no additional trailing step. Stop triggered/fills at actually observed bid (long)/ask (short), including adverse gaps. Actual spread included, extra slippage and financing not included. Research simulation, not a broker-order test. 1-100 whole pips plus 120/150/200 (103 alternatives).
 
| Distance | November pips | December pips | Combined pips |
|---:|---:|---:|---:|
|10|-140.3|138.3|-2.0|
|12|-161.0|202.9|41.9|
|15|-194.2|231.2|37.0|
|20|-203.8|214.2|10.4|
|25|-252.6|303.0|50.4|
|26|-230.2|283.5|53.3|
|27|-244.4|375.0|130.6|
|28|-259.4|356.7|97.3|
|29|-272.4|318.3|45.9|
|30|-219.8|310.5|90.7|
|40|-284.7|97.5|-187.2|
 
27 pips is highest aggregate, highest December alone and highest distinct-entry aggregate within this grid. 91 closed, 31 wins, 60 losses; 35 reached +20, 56 stopped before activation. 66 distinct timestamp/direction entries, +31.6 pips when counting one per distinct timestamp/direction (diagnostic only, not removed from trading results). Gross +833.5 / -702.9 = PF 1.186; worst loss -13.1 due to quote gap, best +95.1. With a 27-pip trail activating at +20, stop initially moves from -12 to -7 (not break-even). Dec3 06:15 original buy reached +20 at 08:56, eventually exited +95.1 after +122.4 MFE. No trend-ending recognition.
 
| Entry week | Entries | 27-pip trail realised |
|---|---:|---:|
|Nov17|27|-168.8|
|Nov24|16|-75.6|
|Dec1|22|400.2|
|Dec8|16|24.8|
|Dec15|10|-50.0|
 
No trail distance positive in both November and December. Optimised on already inspected sample, not a verified profitable live strategy. December-selected 27 loses in November. No new entry or management changes. No production edits. Reproduce using prior native entry results and same archive (see EMA_PURE_TRAILING.md), then python -m research.failure_modes.ema_12sl_20activation. 364 independent chronological replay checks passed (91 trades at each of 12, 20, 27 and 30 pip trails). Published matrix includes all 103 distances; published 27-pip ledger includes all original entries. 
