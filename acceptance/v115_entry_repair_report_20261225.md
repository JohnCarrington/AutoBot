# AutoBot v1.15 — four entry repairs

Research-only paper branch: `v115-entry-repair-20261225`; source commit `d9411e39f4f4665e4dcdb3afd4c987c6da12c3fb`. Parent: `538d27e52cb1823420dad54a82431cfec74701dc`. No production changes.

## Scope and method

Use the exact 761.5-pip entry-research baseline: genuine recorded GBP/USD bid/offer ticks, 15–19 December **2025**, independently warmed days, 00:00–21:00 UTC, same prior management policy, news/trading-hour gates, spread limit and seven aggregate positions. Baseline 47 trades, 41 wins and six losses. `AUTOBOT_ENTRY_RESEARCH=all` stays on in every replay. `AUTOBOT_ENTRY_REPAIR` selects the new paper-only variations. Management code and parameters were not changed. The only switch changes in the new replay profile are EMA wick cancellation off, and hourly EMA recheck at entry on.

## Independent actual-tick comparisons (completed)

| Correction | Replay day | Ticks | Earlier net pips | Repaired net pips | Delta | Earlier trades | Repaired trades |
|---|---|---:|---:|---:|---:|---:|---:|
| EMA Pullback B | 16 Dec | 97,746 | 196.5 | 211.6 | +15.1 | 19 | 21 |
| Daily/Weekly calendar metadata | 19 Dec | 66,208 | 36.7 | 36.7 | 0 | 3 | 3 |
| Fresh Major rejection recovery | 18 Dec | 81,709 | 59.1 | 59.1 | 0 | 13 | 13 |
| Slow Grind own destination guard | 18 Dec | 81,709 | 59.1 | 69.3 | +10.2 | 13 | 12 |

EMA pullback: two actual market entries, 10:40 after fresh completed-candle resumption (+9.3), 14:26 (+5.8), all earlier trades retained. Setup expiry, original entry trigger, actual quote age, 2-pip chart-side slippage and native hourly qualification stay in place. Completed adverse EMA21 close still cancels; wick does not.

Metadata: reconstructed all 14 mismatching D1/W1 candles using unique stored open-slot M5 components; actual component counts and every bid/offer OHLC match exactly. Expected parts change from 24 to 36 (Sunday daily) and 1440 to 1452 (weekly). Those twelve missing Sunday M5 slots per week remain missing; no data fabricated. Tick SHA-256 files unchanged. The shared Daily direction was unresolved across all 252 completed M5 readings on 19 December before correction, up across all 252 after. Weekly stays unresolved. STP continuations become owned instead of automatically unowned, yet no valid additional STP or Hourly Bollinger trade completed on this day. The corrected input directory is not production's candle store.

Recovery: fresh Major rejection at 13:35 confirmed by 13:40, old 11:20 down exhaustion cleared. 15 Direct and one Level Reversal attempts previously refused for stale exhaustion are reconsidered but still refuse under evidence or room. Failed premise/passage not cleared by this rule; a daily reset is not sufficient to rearm EMA. Recovery facts journalled and used when reconstructing lifecycle. Unchanged ledger on this day.

Slow Grind: 14:05:29.574 executable buy 13440.7 blocked on its own turn-trade Major 13439.5–13450 destination, previously -10.2 pips; the 12:37 and 12:52 buys retain +13.1 and +13.7. First isolation run had a new-code defect: guard used abbreviated premise labels rather than engine constants; corrected in `d9411e3` and retested with the real premise builder, then repeated all 81,709 ticks. Only the corrected replay contributes to the table.

## Complete combined actual-tick replay

All 378,934 ticks processed, peak 7 positions, 49 opened and closed trades; 44 wins, 5 losses. Profit 787.75 pips versus 761.50; delta +26.25 (+3.45%).

| UTC day | Ticks | Old trades | Old pips | New trades | New pips | Delta |
|---|---:|---:|---:|---:|---:|---:|
| 2025-12-15 | 56,574 | 5 | -20.80 | 6 | -19.85 | +0.95 |
| 2025-12-16 | 97,746 | 19 | 196.50 | 21 | 211.60 | +15.10 |
| 2025-12-17 | 76,697 | 7 | 490.00 | 7 | 490.00 | +0.00 |
| 2025-12-18 | 81,709 | 13 | 59.10 | 12 | 69.30 | +10.20 |
| 2025-12-19 | 66,208 | 3 | 36.70 | 3 | 36.70 | +0.00 |

| Strategy | Old trades | Old net pips | New trades | New net pips | Delta |
|---|---:|---:|---:|---:|---:|
| EMA pullback | 0 | 0.00 | 3 | 16.05 | +16.05 |
| slow grind | 16 | 140.80 | 15 | 151.00 | +10.20 |
| direct price movement | 23 | 530.80 | 23 | 530.80 | +0.00 |
| range trade | 7 | 73.20 | 7 | 73.20 | +0.00 |
| level reversal | 1 | 16.70 | 1 | 16.70 | +0.00 |
| STP structural | 0 | 0.00 | 0 | 0.00 | +0.00 |
| Bollinger bounce | 0 | 0.00 | 0 | 0.00 | +0.00 |

Trade-level comparison: of 47 original trades, 46 were retained with identical entry time, fill, exits, stop moves and pips. Three EMA winners added +16.05; one Slow Grind loser removed +10.20. This is the measured combined result, not the sum of individual sensitivity runs. STP and Hourly Bollinger still require genuine, eligible planner opportunities; no labels or trade directions were manufactured. An incomplete Week remains unresolved. Neither production nor the original reference branch is changed.

## Testing and reproducibility

48 focused tests passed (entry repair, previously validated entry research and strategy management). Five older functional regression modules fail collection in both the original and repaired branches (missing `closed_before_big_news` import from `strategies.common`); no clean full regression claimed. This is research on a short in-sample period, not out-of-sample evidence or a forecast. A substantially concentrated prior baseline derives 490 pips from seven positions on 17 December. Results are net bid/offer pips in the paper engine, not real-money executions.

From the branch root, set `PYTHONPATH=.` and use the environment's installed dependencies. Repair a separate input tree:

```sh
python -m acceptance.repair_calendar_metadata "$INPUTS" "$CORRECTED" \
  --settings config/settings.toml --switches deploy/rebuild_v115.env.example
```

Set `ACCEPTANCE_INPUTS` to the appropriate input tree, `ACCEPTANCE_WORKERS=1`, `ACCEPTANCE_NO_REUSE=market_structure.htf:Live.warmed`, `AUTOBOT_ENTRY_RESEARCH=all`. The new repair flags are `ema`, `resumption`, `late_grind` or `all` (use `none` for calendar-only). For EMA and combined use `ACCEPTANCE_SWITCHES=$PWD/deploy/v115-entry-repair-replay.env.example`; otherwise use original `deploy/rebuild_v115.env.example`. Use fresh distinct sandbox/output paths per run:

```sh
python -u acceptance/box.py "$BOX" "$DAY"T00:00:00Z
python -u acceptance/replay_strategy_management.py "$BOX" "$DAY"T00:00:00Z "$DAY"T21:00:00Z "$OUT" --fast --light
```

The tick counts, hashes, actual trades, reasons and per-strategy aggregate are in the evidence JSON. Do not enable these research rules on production; they explicitly require paper execution. A live deployment would require separately validating the current production candle store, acceptance and regression results.
