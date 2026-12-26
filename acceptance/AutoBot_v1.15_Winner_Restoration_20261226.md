# AutoBot v1.15 — winning-entry restoration and late-entry correction

Prior full-replay baseline: a71b702c1b4e84e60a1482dcfe37c9de12307155 (evidence d455542fd2dab42a4d85838b998d05f23e880063). Candidate: c4a6adfbf4c880a055dbd5510e5bf1606f66136e.
Research only. No production deployment, no changes to the trade manager or stops, no relaxed news/spread gate, no strategy position cap; aggregate cap seven.
Status: interim: only completed dates below qualify as results.
Independently restarted each date with the same original warm-up, configuration, real recorded bid/offer ticks and replay engine as baseline, 00:00–21:00 UTC. 9 December recorded ticks begin at 05:00 UTC. Tick counts and hashes checked against existing input files.

| 2025 date | Ticks | Prior pips | New pips | Delta | Prior/new trades | Prior/new winners | Peak positions |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2025-12-09 | 59,354 | -31.50 | +8.40 | +39.90 | 4/8 | 1/6 | 5 |
| 2025-12-10 | 76,022 | -31.60 | +6.03 | +37.63 | 5/7 | 1/3 | 3 |
| 2025-12-11 | 71,012 | +255.15 | +308.60 | +53.45 | 15/12 | 8/8 | 7 |
| 2025-12-15 | 56,574 | -19.95 | -11.85 | +8.10 | 9/12 | 4/8 | 7 |
| 2025-12-17 | 76,697 | +490.00 | +486.80 | -3.20 | 7/9 | 7/7 | 7 |
| **holdout (3/3)** | **206,388** | **+192.05** | **+323.03** | **+130.98** | **24/27** | **10/17** | **7** |
| **benchmark (2/5)** | **133,271** | **+470.05** | **+474.95** | **+4.90** | **16/21** | **11/15** | **7** |

## Strategy results (net pips, completed dates only)

| Strategy | 9–11 old/new | 15–19 old/new |
|---|---:|---:|
| Bollinger bounce | +0.00 / +0.00 | +0.00 / +0.00 |
| EMA pullback | -21.65 / -12.00 | +0.95 / +0.95 |
| STP structural | +0.00 / +17.63 | +0.00 / +0.00 |
| direct price movement | +267.50 / +292.50 | +490.00 / +490.00 |
| level reversal | -32.20 / +21.70 | -0.10 / +4.80 |
| range trade | +0.00 / +0.00 | +0.00 / +0.00 |
| slow grind | -21.60 / +3.20 | -20.80 / -20.80 |

## Changes and observed winners

1. When Weekly and Daily providers have readings but both are directionally unresolved, the ready, confirmed Williams H4 direction supplies local STP plan ownership only; known parent direction always prevails. No change to the actual Daily/H4 countertrend definition or 1.5R room test. This is an experimental fallback to address missing ownership, not a claim that the short available Weekly/Daily history is sufficient.
2. A stopped movement may only admit a new native entry when the completed M5 structure has independently established a new leg after the stop or held an opposing protection break on two completed closes, with the current price still through it. Lifecycle stops remain untouched for open positions.
3. Ordinary Level Reversal candidates carry pierce_utc rather than rejection_candle; the authority now recognizes this native confirmed-rejection provenance after exhaustion or range rejection. A range rejection is superseded only with a fresh native rejection after the old event, at a different price origin with the existing half-stop room. Failed premises still require independent movement evidence.
4. EMA21 crossover: a generic emerging H1 label plus a slowing leg, without independent extension and with little hourly room, is not an early breakout. Slow Grind: when the hourly band is already reached, require 1.5R remaining to a known structural target. The 1.5R late-entry criterion is a tested new proposal, not a global room requirement for same-direction trades.
5. No changes to native signal generators or to entry risk/sizing, broker protection, stops, trailing, exits, forced close, or lifecycle management.

## Added winning trades by date

- 2025-12-09: 5 newly admitted wins, +14.90 pips. Overlapping trades on one move are not independent opportunities.
  - level reversal buy at 06:26:50 UTC, +4.80 pips, strategy policy trailing stop.
  - level reversal buy at 07:54:13 UTC, +4.00 pips, strategy policy trailing stop.
  - level reversal buy at 08:01:06 UTC, +2.70 pips, strategy policy trailing stop.
  - level reversal buy at 08:25:05 UTC, +3.30 pips, strategy policy trailing stop.
  - level reversal buy at 08:30:04 UTC, +0.10 pips, strategy policy trailing stop.
- 2025-12-10: 2 newly admitted wins, +22.13 pips. Overlapping trades on one move are not independent opportunities.
  - STP structural buy at 16:10:00 UTC, +17.63 pips, closed 15 minutes before big news.
  - slow grind buy at 16:42:34 UTC, +4.50 pips, closed 15 minutes before big news.
- 2025-12-11: 1 newly admitted wins, +43.80 pips. Overlapping trades on one move are not independent opportunities.
  - level reversal buy at 10:02:10 UTC, +43.80 pips, strategy policy trailing stop.
- 2025-12-15: 4 newly admitted wins, +17.70 pips. Overlapping trades on one move are not independent opportunities.
  - level reversal buy at 18:05:00 UTC, +0.40 pips, 20:30 UK close.
  - level reversal buy at 18:55:20 UTC, +7.40 pips, 20:30 UK close.
  - level reversal buy at 19:36:40 UTC, +5.40 pips, 20:30 UK close.
  - level reversal buy at 19:40:12 UTC, +4.50 pips, 20:30 UK close.
- 2025-12-17: 0 newly admitted wins, +0.00 pips. Overlapping trades on one move are not independent opportunities.

## Invariance and limitations

303 relevant technical tests passed. One legacy architecture-enforcement test failed identically on the previous baseline; it does not reflect a new regression. All 73 core candidate tests including the unchanged strategy-specific management tests passed. No assessment exceptions; closed and opened position counts match for every completed day.
The following files are byte-identical to the prior candidate:

- `trade_manager/strategy_policy.py`: `a5b31b42fcf63fb229151075cfb5480f9ccdd0f51ad2eca5502df1ba7da8c4c3`
- `trade_manager/manager.py`: `5103eeb8101aa6b882e587739cfd9ffedca08d238f40b63f2ccbf317be75ebd4`
- `trading/movement_management.py`: `a814551bac03727222f690df4be57b596a0e9c69f2fc45b3336184670b2ee260`
- `market_structure/lifecycle.py`: `bbe4ef29369b88e5efb0933787473232bc8e853da7f5fa2596e4b812409afb08`
- `trading/direct_movement.py`: `3c44720787d2e6a107b1e7552c4e816ae6f5be44fdd3ff7ea8514d1f63e4bd69`
- `deploy/v115-consolidated.env.example`: `893722e9d95dc9d4f08fc174abbcc6184dd63fe881ce769ba2dd193c1a5b27be`
- `safety/rules.py`: `650b44ddeeba56e198370a0daead52b467d3d363cc24d0d5675040ea72204a36`
- `orders/sender.py`: `b8ee5aa1b5080b92ab420c946bed96ef125a18b7513dc505e7ff354641cb13fe`

The dates are diagnostic/in-sample; an increase in pips does not establish a future profitable edge. The initial history contains only six Weekly and around forty Daily candles. The archived midpoint-only or different-date history was not substituted for genuine source history. No live trading or deployment.
