# AutoBot v1.15 — consolidated entry and management candidate

**Status: NOT DEPLOYED.** Build in isolated branch `v115-consolidated-20261226`. Reference entry-repair evidence: `a5dc4e2c2ed4313c3c47d7d6f0e116a39b12a3c2`; consolidated trading source first committed in `b75fa227c6056c7f326a86fb9dc2e151c2bcf253`. Subsequent commits modify tests, documentation and offline acceptance only.

## Build

The previously proven policy is now one explicit settings-based control, `V115_ENTRY_POLICY`. It is off when omitted. The tested profile `deploy/v115-consolidated.env.example` enables it and the previously accepted strategy-specific management, with **TRADING=off** for reproducible isolated acceptance. No environment-variable research variants can change the active configuration. The same trading implementation applies to broker and paper orders. Native signals and tested thresholds were preserved; baseline movement/room, safety, execution and broker reconciliation remain authoritative. Entry policy exceptions refuse orders rather than sending without judgment.

* EMA Pullback B: completed adverse EMA21 close cancels, wick does not; only an actual exhaustion refusal with original native setup can defer; confirmed later movement recovery permits re-arm within original expiry, same trigger, quote age/slippage and native hourly trend qualification. Failed premise, stale setup, gap, adverse close or broker/safety refusal cannot re-arm the setup.
* STP / Hourly Bollinger: directional metadata must agree with the actual configured market calendar. The preflight checks D1/W1 boundaries and component counts; proposed repairs require exact reconstruction of every stored bid/offer OHLC and actual count from genuine 5-minute components. No missing prices fabricated. Incomplete candles stay incomplete. This cannot create eligible planner opportunities artificially.
* Exhaustion: fresh completed, opposite Major rejection outside its zone after the old exhaustion can clear that exhaustion; an older rejection, failed premise, failed passage, expired journey or daily reset cannot be used as evidence of recovery.
* Slow Grind: refuse a journey/turn whose own known Major/Moderate destination is already reached at its executable entry. Wait for valid fresh destination/continuation evidence, not a new arbitrary distance or time filter.
* Previously tested entry corrections: distinct EMA versus Direct signals, already-arrived pullback refusal, existing 1.5R usable-room test for temporary corrections, unconfirmed breakout re-cross refusal and insufficient-room uncorroborated level reversal.

| Strategy | Tested management preserved |
|---|---|
| Slow Grind | 10-pip SL, 40-pip TP, no trailing |
| Direct / EMA21 | 25-pip SL, 70-pip TP, trail activates +20, distance 20 |
| Level Reversal | 12-pip SL, no fixed TP, trail activates +20, distance 20 |
| Range Trade | 20-pip SL, 50-pip TP, no trailing |
| EMA Pullback B, STP Structural, Hourly Bollinger Bounce | Existing strategy-specific exits retained, unchanged from reference |
 
Seven-position hard aggregate cap, including all strategies and pending orders; individual strategy caps removed with the tested management profile. Common spread, warm-up, countertrend room, news, daily close, risk and broker-confirmation controls retained. Observation pairs remain observation-only.

## Directional data validation

The copied December 2025 historical store contained 14 D1/W1 count mismatches. Original metadata preflight exited 2 with those 14 proposed corrections and no structural errors; corrected historical copy exited 0. Across 48 D1 and 8 W1 rows, 8 D1 and 8 W1 remain incomplete. OHLC, actual counts, dates and all tick hashes unchanged. The live server's current candle store has not been accessible here. Do not copy this old historical archive over the current production data. Before deployment, run read-only preflight on a stable copy of the live data using its intended configuration, and repair only proven mismatches in a separate copy.

```sh
python -m acceptance.calendar_preflight --settings config/settings.toml \
  --switches deploy/v115-consolidated.env.example \
  --source /path/to/snapshot/data/candles/GBPUSD
```

If the preflight finds mismatches, create a separate corrected full input tree with the existing `acceptance.repair_calendar_metadata` command, then repeat preflight. Do not overwrite a live store in place.

## Tick replay

Historical GBPUSD executable bid/offer prices, live-shaped engine, paper broker isolation, fresh per-day warm-up, 00:00–21:00 UTC on 15–19 December 2025. Independent earlier period 9–11 December 2025 on frozen inputs; 9 December tick capture begins at 05:00 UTC, ahead of the 06:00 entry window. News archive includes assumed daily fetch times rather than actual contemporaneous receipt logs; results are historical paper fills with spread included, not confirmed broker fills or a forward profit guarantee. No retuning on the independent days. Peak count and full ledger checked; all trade-level figures in evidence JSON.

### Exact benchmark

| UTC date | Historical ticks | Trades | Net pips | Peak open | Identical reference ledger |
|---|---:|---:|---:|---:|---|
| 2025-12-15 | 56,574 | 6 | -19.85 | 6 | yes |
| 2025-12-16 | 97,746 | 21 | +211.60 | 7 | yes |
| 2025-12-17 | 76,697 | 7 | +490.00 | 7 | yes |
| 2025-12-18 | 81,709 | 12 | +69.30 | 7 | yes |
| 2025-12-19 | 66,208 | 3 | +36.70 | 2 | yes |
| **Total** | **378,934** | **49** | **+787.75** | **7** | all identical |

44 wins, 5 losses, 0 flat. Gross winnings +833.95; gross losses -46.20. Closed-trade accumulated drawdown 30.10 pips (not mark-to-market drawdown).

### Separate earlier dates

| UTC date | Historical ticks | Trades | Net pips | Peak open | Identical reference ledger |
|---|---:|---:|---:|---:|---|
| 2025-12-09 | 59,354 | 6 | -81.60 | 3 | n/a |
| 2025-12-10 | 76,022 | 7 | -57.30 | 7 | n/a |
| 2025-12-11 | 71,012 | 16 | -227.20 | 7 | n/a |
| **Total** | **206,388** | **29** | **-366.10** | **7** | not compared with another configuration |

2 wins, 27 losses, 0 flat. Gross winnings +16.50; gross losses -382.60. Closed-trade accumulated drawdown 366.10 pips (not mark-to-market drawdown).

### Strategy-level results

| Strategy | Benchmark trades | Benchmark net pips | Separate-period trades | Separate-period net pips |
|---|---:|---:|---:|---:|
| direct price movement | 23 | +530.80 | 15 | -271.10 |
| slow grind | 15 | +151.00 | 2 | -20.10 |
| range trade | 7 | +73.20 | 0 | +0.00 |
| level reversal | 1 | +16.70 | 9 | -68.30 |
| EMA pullback | 3 | +16.05 | 3 | -6.60 |
| STP structural | 0 | +0.00 | 0 | +0.00 |
| Bollinger bounce | 0 | +0.00 | 0 | +0.00 |

The benchmark reference management-only result was +621.20 pips, and the previous entry-research version +761.50. The consolidated candidate reproduces the combined result exactly, not a new backtest optimization. The +490 pips on 17 December are seven overlapping Direct positions on one movement; do not treat them as independent opportunities.

## Independent-period failure observed

Direct / EMA21 lost all 15 trades, -271.10 pips (74.0% of the independent-period net loss). On 9 December, three clustered buys at 10:01–10:02 lost -75.10 pips; on 10 December, six clustered buys at 08:12–08:13 lost -45.20 pips, closed at the news-safety gate; on 11 December, six buys between 16:37:45 and 16:44:17 at approximately 13423 lost -150.80 pips at their protective stops after reaching only 7.5–7.8 pips of favourable excursion. This is the other side of the seven overlapping successful buys on 17 December. The seven-position overall cap alone is not a control on correlated exposure to one failed movement. The priority for further research is to establish genuine independent movement/premise qualification for repeated Direct entries, not simply restore an arbitrary per-strategy trade cap. No new entry filter or change in management was tested or added to address this observed failure. Neither STP nor Hourly Bollinger traded on either period, so the directional-data repair has not yet demonstrated restored realised opportunities.

## Regression

Configuration fixtures and older assertions that conflict with the already-approved universal news/closing-time and aggregate-cap rules were migrated, not the production rules. Missing mandatory switches remain strictly rejected. Obsolete mock pair definitions no longer duplicate v1.15 currency definitions. The old scripted runner now explicitly exposes its absent planner-zone source. The test for every-tick ordering now includes the management stage. Legacy tests not yet migrated are neither disabled nor marked expected failures.

Full final suite: 4,200 passed, 226 failed, 7 setup errors, 347 skipped (4,780 collected). In the unchanged reference branch trading source with identical migrated legacy fixtures, every one of those failures/errors reproduced: 226 failure and 7 setup-error matches. **No newly failing case observed in this comparison.** This is not a clean regression pass. The failed-case list is retained in the companion evidence JSON; there are legacy scripted-engine tests without a real candle store and tests of superseded hours/planner/exit behaviour, as well as unresolved legacy behavioural assertions. They have not been waived as passing. 347 skipped cases are not accepted as passed.

The 60 focused entry and management tests passed (including the real order sender with an IG double, not a broker connection), the configuration suite 934/934, safety and common trade management 195/195, and operational integration 24/24. All are included in the full suite. The live-shaped sender test confirms the extra refusal occurs before a broker request and the admitted order carries the unchanged stop and target geometry. The new entry policy is enabled for the replay profile; legacy unit tests otherwise use default-off behaviour except targeted tests.

## Reproduction

Use the repository's `requirements.txt`, a separate input tree and a fresh output directory. After input preflight/metadata correction, run:

```sh
bash acceptance/run_consolidated_replay.sh "$CORRECTED_INPUT" "$NEW_OUTPUT" \
  2025-12-15 2025-12-16 2025-12-17 2025-12-18 2025-12-19
bash acceptance/run_consolidated_replay.sh "$HOLDOUT_INPUT" "$NEW_HOLDOUT_OUTPUT" \
  2025-12-09 2025-12-10 2025-12-11
```

Both commands require a fresh output root and read only the frozen market input tree. They force the proven profile, clear old experiment flags, use one worker, and refuse broker network connections.

## Deployment decision

Benchmark reproduced: **PASS** (exact ledger and +787.75 pips). Separate period was not profitable: -366.10 pips; no holdout retuning. Aggregate cap: PASS.
 
Deployment: **WITHHELD**. The candidate is built and checked into the separate branch; the production service, branch, .env and current market data are untouched. The remaining legacy regression cases were reproduced on the reference, not cleared; operationally significant ones require resolution or explicit acceptance. Current production data preflight and broker/demo readiness must be verified on the actual server before enabling trading. The short historical periods do not establish future profitability. No live order was sent.
