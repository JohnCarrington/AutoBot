# AutoBot v1.15 — movement admission correction: full tick replay

Baseline trading source: b75fa227c6056c7f326a86fb9dc2e151c2bcf253. Candidate trading source and tests: 8d476fabd542d655e887dd4063274b87b526432b.
Paper replay only. No production deployment or management changes. All enabled strategies evaluated in the same engine. Each day was replayed independently from its original historical warm-up and 00:00–21:00 UTC data window. The 9 December tick coverage begins 05:00 UTC, as in the reference. Tick files match the original SHA-256 hashes. All available ticks were processed; all positions closed; peak aggregate positions at most seven. The previously used deterministic accelerated replay harness was unchanged. Parallel executions interrupted by memory pressure were discarded and rerun; only complete days appear here.

## Results

| Date | Ticks | Original pips | Corrected pips | Delta | Trades before/after | Peak |
|---|---:|---:|---:|---:|---:|---:|
| 2025-12-09 | 59,354 | -81.60 | -31.50 | +50.10 | 6/4 | 3 |
| 2025-12-10 | 76,022 | -57.30 | -10.10 | +47.20 | 7/1 | 1 |
| 2025-12-11 | 71,012 | -227.20 | -11.50 | +215.70 | 16/7 | 3 |
| **holdout total** | **206,388** | **-366.10** | **-53.10** | **+313.00** | **29/12** | **3** |
| 2025-12-15 | 56,574 | -19.85 | -19.85 | +0.00 | 6/6 | 6 |
| 2025-12-16 | 97,746 | +211.60 | +211.60 | +0.00 | 21/21 | 7 |
| 2025-12-17 | 76,697 | +490.00 | +490.00 | +0.00 | 7/7 | 7 |
| 2025-12-18 | 81,709 | +69.30 | +69.30 | +0.00 | 12/12 | 7 |
| 2025-12-19 | 66,208 | +36.70 | +36.70 | +0.00 | 3/3 | 2 |
| **benchmark total** | **378,934** | **+787.75** | **+787.75** | **+0.00** | **49/49** | **7** |

## Strategy comparison (net pips)

| Strategy | 9–11 Dec baseline | 9–11 Dec corrected | 15–19 Dec baseline | 15–19 Dec corrected |
|---|---:|---:|---:|---:|
| Bollinger bounce | +0.00 | +0.00 | +0.00 | +0.00 |
| EMA pullback | -6.60 | -6.60 | +16.05 | +16.05 |
| STP structural | +0.00 | +0.00 | +0.00 | +0.00 |
| direct price movement | -271.10 | -25.00 | +530.80 | +530.80 |
| level reversal | -68.30 | -20.20 | +16.70 | +16.70 |
| range trade | +0.00 | +0.00 | +73.20 | +73.20 |
| slow grind | -20.10 | -1.30 | +151.00 | +151.00 |

## Entry-only change

- E6: Refuse slowing EMA21 continuation when only prior M5/H1 continuation evidence exists.
- E7: Refuse EMA21 continuation with no identified reward/destination or independent structural evidence.
- E8: Refuse Level Reversal with zero hourly room, no destination and only generic local progress.
- E9: Refuse late Slow Grind where hourly room is zero and the configured take profit is the only proposed reward.
- E10: Require existing 1.5R room when established H4 describes an opposing correction and only generic local evidence is available (Direct/Level Reversal). The approved H4 Williams campaign remains authoritative.
No new caps, timeouts or alterations to the management configuration. All 106 targeted entry, order-safety and management tests passed (58 + 48). The production-source diff is only trading/entry_policy.py, plus new tests.

## Management invariance

| File | SHA-256 in both versions |
|---|---|
| trade_manager/strategy_policy.py | a5b31b42fcf63fb229151075cfb5480f9ccdd0f51ad2eca5502df1ba7da8c4c3 |
| trade_manager/manager.py | 5103eeb8101aa6b882e587739cfd9ffedca08d238f40b63f2ccbf317be75ebd4 |
| trading/direct_movement.py | 3c44720787d2e6a107b1e7552c4e816ae6f5be44fdd3ff7ea8514d1f63e4bd69 |
| deploy/v115-consolidated.env.example | 893722e9d95dc9d4f08fc174abbcc6184dd63fe881ce769ba2dd193c1a5b27be |
| safety/rules.py | 650b44ddeeba56e198370a0daead52b467d3d363cc24d0d5675040ea72204a36 |
| orders/sender.py | b8ee5aa1b5080b92ab420c946bed96ef125a18b7513dc505e7ff354641cb13fe |

## Replacement trades and limitations

- 2025-12-09: 3 original entries removed, 1 new. New entries: direct price movement buy 10:17:36 UTC -25.00 pips.
- 2025-12-10: 7 original entries removed, 1 new. New entries: slow grind buy 08:33:47 UTC -10.10 pips.
- 2025-12-11: 11 original entries removed, 2 new. New entries: slow grind buy 17:12:27 UTC -10.10 pips; slow grind sell 19:00:02 UTC +18.90 pips.

The 9–11 December period was used to design the entry corrections, so this rerun is not independent validation. The 15–19 December period is a preservation benchmark, not out-of-sample evidence. Both periods are historical short-sample tests, not a forecast. The remaining losing-period result prevents a claim of universal profitability. A later EMA21 buy on 9 December was still admitted by a generic H1 emerging-range flag, and Slow Grind had replacement trades. No further changes were made during this replay.

The companion JSON records tick checksums, full original and corrected trade ledgers, refusal counts, new/removed entries, retained trade differences, and safety/closure results.
