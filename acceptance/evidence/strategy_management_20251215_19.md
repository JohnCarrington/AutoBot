# AutoBot v1.15 strategy-specific trade management — acceptance evidence

**Build status:** candidate only. **Historical tick replay:** PASS, 621.2 pips reproduced exactly. **Deployment gate:** BLOCKED (existing full-suite failures and real IG demo execution validation outstanding).

Code commit: `47df220531d76e9619a5994434b53db26bbaf087`; untouched baseline: `85a21ebddde7df8e31f00571c0b0d216ee757423`.

## Exact replay

GBPUSD, 15–19 December 2025, 00:00–21:00 UTC each day. All original bid/offer ticks fed to the accelerated full-engine paper replay with the same historical candle warm-up and calendar inputs. No live broker orders or amendments were sent. Source tick hashes and byte-identical trade-ledger hashes are in the companion JSON.

| UTC date | Ticks | Trades | Wins | Losses | Net pips | Peak open | Matched reference |
|---|---:|---:|---:|---:|---:|---:|---|
| 2025-12-15 | 56,574 | 5 | 2 | 3 | -20.8 | 5 | Exact |
| 2025-12-16 | 97,746 | 22 | 19 | 3 | +166.2 | 7 | Exact |
| 2025-12-17 | 76,697 | 8 | 7 | 1 | +480.0 | 7 | Exact |
| 2025-12-18 | 81,709 | 23 | 16 | 7 | -41.2 | 7 | Exact |
| 2025-12-19 | 66,208 | 4 | 3 | 1 | +37.0 | 3 | Exact |
| **Total** | **378,934** | **62** | **47** | **15** | **+621.2** | **7** | **Exact** |

All 62 trade records (entry and closure timestamps, fills, reasons, realised pips, best pips, and stop-move counts) matched the previous research result byte for byte. Safety refusals, opened and closed order events, and all 1,730 paper stop amendment events also matched. Every trade closed.

| Strategy | Trades | Net pips | Wins | Losses |
|---|---:|---:|---:|---:|
| slow grind | 18 | +129.5 | 11 | 7 |
| EMA pullback | 2 | -5.3 | 0 | 2 |
| direct price movement | 34 | +413.1 | 29 | 5 |
| range trade | 6 | +79.2 | 6 | 0 |
| level reversal | 2 | +4.7 | 1 | 1 |

The remaining enabled strategies did not open positions in this sample; this is not independent profitability proof for them.

## Implemented configuration

| Strategy | Initial stop (pips) | Target (pips) | Trail |
|---|---:|---:|---|
| Slow Grind | 10 | 40 | None |
| Direct Movement / EMA21 crossover | 25 | 70 | +20 activation; 20-pip gap |
| Range Trade | 20 | 50 | None |
| Level Reversal | 12 | None | +20 activation; 20-pip gap |
| EMA Pullback B, Hourly Bollinger Bounce, STP Structural | Existing | Existing | Existing |

One rollout switch: `STRATEGY_SPECIFIC_MANAGEMENT=on` in the v1.15 candidate environment; default off for existing environments. New order recovery metadata pins `strategy-specific-v1` per applicable position. A flat, reconciled account is required for activation/rollback; legacy and existing policy positions retain their own management on restart.

No signal, indicator, market assessment, trend direction, structural-room, exhaustion, session, news, spread or entry pattern rule was rewritten. The intended position concurrency change removes individual strategy caps (including the direct-movement single slot), keeping the existing aggregate limit at seven and existing risk checks using the new stop/target geometry. Strategy, analyser, market structure, PMA and planner source directories match the unchanged baseline.

## Tests and limitations

- Focused new-management test suite: **18/18 passed** after the final implementation; broker requests were tested against a broker double, not actual IG.
- Affected legacy suite: baseline and candidate both 914 passed, 45 failed, 235 errors.
- Full baseline suite: 18 collection errors; when forced to continue, 2,173 passed, 370 failed, 1,492 errors, 239 skipped. Candidate run while live-only safeguards were being completed: 2,172 passed, 371 failed, 1,492 errors, 239 skipped. The sole additional failure was a source-inspection assertion; rerunning it against the finished candidate and baseline passed in both. There is no claim that the full regression suite is green.
- Paper-path logic was fixed before the replay runs; later edits during the early runs were live-only recovery and execution safeguards that did not alter paper trade behaviour. A fresh replay of the immutable deployment commit on the target host is required as part of release sign-off.
- Same existing historical bid/ask dataset as the original result, converted using the prior research's timestamp convention; reconstructed historic news events/fetch timestamps, not independently authenticated news history. No guarantee of live execution or future profitability.
- Paper recorded 1,730 instant stop amendments (1,668 on 17 December alone). Live amendments are broker-confirmed and coalesced at the existing 30-second order retry cadence, with software protection at the ideal trailing level and persistent high-water/retry state. Broker latency, stop clamping, gaps, network failure, rate limits and actual slippage may reduce realised pips.
- No entry strategy modifications to repair pre-existing tests; no deployment or production change. Before release: full clean regression on target v1.15 installation, fresh immutable-commit replay with the exact inputs, and actual IG demo confirmation/restart/stop and close throughput test; activate only with a flat reconciled book.

## Reproduce

Use the original input tree (tick, candle and calendar layouts) with `ACCEPTANCE_INPUTS`, one worker, and a new sandbox/output for each calendar date.

```bash
export ACCEPTANCE_INPUTS=/path/to/original/inputs
export ACCEPTANCE_WORKERS=1
for day in 15 16 17 18 19; do
  python acceptance/box.py "/tmp/v115-management-box-$day" "2025-12-${day}T00:00:00Z"
  python acceptance/replay_strategy_management.py "/tmp/v115-management-box-$day" \
    "2025-12-${day}T00:00:00Z" "2025-12-${day}T21:00:00Z" \
    "/tmp/v115-management-out-$day" --fast --light
done
```

Do not run more than two warm-up workers concurrently on a memory-constrained host. The accelerated harness still feeds every genuine historical tick; it does not substitute candles for tick exits.
