# AutoBot v1.15 — pullback recovery and planner sequence entry research

Baseline: 2b9b9b35fcdb2ff72a0716e1a09abe02dcf3aaca. Tested final candidate code: 6cae46b0c89d6f2134adade0e222cfd073f8e578. Research only; no production deployment.
Previous eight-day baseline: +1,111.98 pips over 585,322 genuine recorded bid/offer ticks on 9–11 and 15–19 December 2025. The complete eight-day replay of the final candidate is now finished.

## Full-engine reproducibility

The harness uses prices.service._feed, prices.service._start_trading, and prices.service._tick_hook; every recorded bid/offer tick and the contemporaneous completed 5-minute candles flow through the normal v1.15 trading engine. All seven strategies are enabled together and compete for the hard seven-position aggregate limit. The order sender, paper execution, movement authority, planner, news and safety filters, and existing position manager run in the same engine. The planner is executed at the historical completed-candle time plus three seconds; recorded news is loaded as of the replay clock. No broker calls occur. Actual live broker latency, fills, slippage, account conditions, live data feed and persistent service state have not been validated. The candidate deployment .env example and the replay switches are identical except that TRADING is off; settings paths are redirected to the isolated sandbox. Each date is independently warmed and restarted, as in the prior benchmark. The fast replay uses same-input calculation caches with spot checks; no independently optimised exits or per-strategy profit aggregation.

## Entry-only changes

- Admit an hourly Bollinger reversal towards the known parent direction when reversing a directional H1 correction, while keeping STP ownership and Daily/H4 countertrend risk classification unchanged. Native rejection and confirmation, exact planner zone, and pre-pierce and current plan validity still apply.
- Separately allow the planner to publish a new same-direction correction-reversal recommendation after a completed pierce but before entry, only when an opposite recommendation held the identical zone at the pierce and the new plan is live at entry. No tolerance, future plan, or newly invented zone is accepted.
- Preserve refused real-tick native EMA setups only for the original movement stop, including failed premise, passage and range rejection. Rearm only after fresh structural recovery, retaining original expiry, trigger, cancellation, slippage and same-candle safeguards. A newer movement failure cancels the setup. The opposing protection break must originate after the failed movement; a completed confirmation must occur after deferral, not necessarily the pre-break baseline close. This fixes a mistaken loss of genuine two-close recovery evidence.
- Refuse an EMA continuation trigger that has exhausted its hourly Bollinger room, has no fresh directional facts and has less than one initial stop of identified remaining structural room. No general same-direction room threshold or strategy cap is introduced.

## Full-day targeted results — first experiment

| Date (2025) | Prior pips | Experiment pips | Prior/new trades | Prior/new winners | Ticks |
|---|---:|---:|---:|---:|---:|
| 2025-12-10 | +6.03 | +18.03 | 7/6 | 3/3 | 76,022 |
| 2025-12-17 | +486.80 | +486.80 | 9/12 | 7/7 | 76,697 |
| 2025-12-19 | +36.70 | +36.70 | 3/3 | 2/2 | 66,208 |

17 December admitted three real hourly bounces at the correct planner zone, but the trade manager moved to break-even after adverse movement assessment. All three closed at zero; crossover winners were retained. The 19 December sequence remained refused because the new BUY plan was published only after the pierce. The 10 December losing EMA was removed, but the held setup did not rearm under the first recovery definition. The superseded 9 December attempt was stopped during warm-up, excluded.

## Full eight-day integration replay — final candidate

| Date (2025) | Prior pips | Candidate pips | Prior/new trades | Prior/new winners | Peak | Ticks |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2025-12-09 | +8.40 | +8.40 | 8/8 | 6/6 | 5 | 59,354 |
| 2025-12-10 | +6.03 | +28.03 | 7/7 | 3/4 | 4 | 76,022 |
| 2025-12-11 | +308.60 | +308.60 | 12/12 | 8/8 | 7 | 71,012 |
| 2025-12-15 | -11.85 | -11.85 | 12/12 | 8/8 | 7 | 56,574 |
| 2025-12-16 | +198.90 | +198.90 | 20/20 | 19/19 | 7 | 97,746 |
| 2025-12-17 | +486.80 | +486.80 | 9/12 | 7/7 | 7 | 76,697 |
| 2025-12-18 | +78.40 | +78.40 | 16/16 | 15/15 | 7 | 81,709 |
| 2025-12-19 | +36.70 | +37.55 | 3/4 | 2/3 | 3 | 66,208 |

Complete eight-day total: +1111.98 → +1134.83, improvement +22.85; 585,322 ticks.

## Exact new winning trades

- 2025-12-10 **EMA pullback buy** at 2025-12-10 16:30:01.758000+00:00 at 13330.60000, closed 2025-12-10 17:20:00+00:00, +10.00 pips: the profit lock: back to 10 pips up after 15 up.
- 2025-12-19 **Bollinger bounce buy** at 2025-12-19 16:10:00.921000+00:00 at 13369.60000, closed 2025-12-19 16:52:02.626000+00:00, +0.85 pips: the stop at IG (trailed to 13369.60000).

The 10 December rearmed EMA trade opened at 16:30:01.758 within the original expiry and 2-pip chart-side slippage allowance. It made +10 pips using the existing profit lock; the previous -12-pip late entry was prevented. All other strategy totals on 10 December are identical.

## Regression and code invariance

86 focused tests pass. The extended 472-test suite has 447 passes and 25 legacy failures; the same 25 failure names reproduce on the previous candidate (435 passes, same 25 failures). No new failures. This is not full suite acceptance or production certification. All completed replay days must have identical input-tick hashes and tick counts, all recorded positions closed, aggregate peak ≤7, and zero assessment exceptions.

The following files are byte-identical to the previous eight-day candidate:

- trade_manager/manager.py: SHA-256 5103eeb8101aa6b882e587739cfd9ffedca08d238f40b63f2ccbf317be75ebd4
- trade_manager/strategy_policy.py: SHA-256 a5b31b42fcf63fb229151075cfb5480f9ccdd0f51ad2eca5502df1ba7da8c4c3
- trading/movement_management.py: SHA-256 a814551bac03727222f690df4be57b596a0e9c69f2fc45b3336184670b2ee260
- market_structure/lifecycle.py: SHA-256 bbe4ef29369b88e5efb0933787473232bc8e853da7f5fa2596e4b812409afb08
- orders/sender.py: SHA-256 b8ee5aa1b5080b92ab420c946bed96ef125a18b7513dc505e7ff354641cb13fe
- safety/rules.py: SHA-256 650b44ddeeba56e198370a0daead52b467d3d363cc24d0d5675040ea72204a36
- config/settings.toml: SHA-256 60b1617cea65640ba40206d20b638c1820388d4ece9a29c707b52eb86e4fa85c
- deploy/v115-consolidated.env.example: SHA-256 893722e9d95dc9d4f08fc174abbcc6184dd63fe881ce769ba2dd193c1a5b27be
- acceptance/replay_strategy_management.py: SHA-256 715d559614f0e5132e4eb2165b5c5f50f7ae57f1e291892ebb9410c3770d51a9

The revised admission results are in-sample. The final candidate is not the repository main branch and has not been deployed. The live service commit and configuration must be independently verified; the full eight-date replay has completed, but live deployment compatibility must still be checked. No claim is made that realised future returns will reproduce historical pips.

## Final portfolio and execution reconciliation

| 2025 period | Previous pips | Candidate pips | Change | Ticks |
|---|---:|---:|---:|---:|
| 9–11 December | +323.03 | +345.03 | +22.00 | 206,388 |
| 15–19 December | +788.95 | +789.80 | +0.85 | 378,934 |
| Combined | +1,111.98 | +1,134.83 | +22.85 | 585,322 |

| Strategy | Trades | Wins | Losses | Flat | Prior pips | Candidate pips |
|---|---:|---:|---:|---:|---:|---:|
| direct price movement | 33 | 33 | 0 | 0 | +832.10 | +832.10 |
| slow grind | 18 | 12 | 6 | 0 | +142.20 | +142.20 |
| range trade | 7 | 6 | 1 | 0 | +73.20 | +73.20 |
| level reversal | 23 | 13 | 9 | 1 | +43.20 | +43.20 |
| EMA pullback | 4 | 4 | 0 | 0 | +4.05 | +26.05 |
| STP structural | 2 | 1 | 1 | 0 | +17.23 | +17.23 |
| Bollinger bounce | 4 | 1 | 0 | 3 | +0.00 | +0.85 |


Every one of the 91 entries was checked against the recorded executable-side quote at the exact millisecond. Independent reconstruction from the paper order journal agrees with the reported size-weighted pips for all 91 trades, including partial closes. Every opened size was fully reconciled with its closed size. Maximum observed concurrent positions: seven; all 91 closed, no movement-assessment exceptions. No other strategy's trading outcome changed from the preceding baseline.

**Important execution qualification:** paper produced 3,298 successful stop amendments (1,465 on 11 December, 1,671 on 17 December). Paper amendments are immediate; live code coalesces amendments under its shared REST budget and retains the ideal trailing stop in software. Actual exits require IG confirmations, and slippage, minimum stop distances, delayed/rejected amendments, available margin and software-exit latency may reduce results. This is particularly material to the 33/33 crossover winners. The replay uses a £20,000 simulated available balance. No change has been made to management. The archive contains genuine recorded quotes, but calendar fetch receipts are unavailable and were reconstructed as daily schedule availability. Historical dates were independently warmed and restarted, and the replay uses checked calculation reuse; the full result has not independently been repeated with acceleration disabled. The result is an in-sample historical replay, not future-profit evidence.

## Reproduction gate and running-service verification

297 checked runtime/configuration and replay files matched GitHub source 6cae46b exactly; omitted docs, research material and locally adapted test fixtures are not included in this source claim. The checked configuration has 490 effective values (excluding only TRADING mode). Both frozen archives have 421 checked files including all bid/offer ticks, candles and news inputs. The gate intentionally reported failure when a single EMA stop value was changed. These checks use the actual production rule files; they do not inspect the currently running live server.

The following read-only manifest and script in this branch contain the SHA-256 checks and effective settings fingerprints:
- acceptance/v115_pullback_bounce_reproduction_20261226.json
- acceptance/verify_v115_pullback_bounce_reproduction.py

In a dedicated candidate checkout, before running replay:
```bash
python acceptance/verify_v115_pullback_bounce_reproduction.py \
  --manifest acceptance/v115_pullback_bounce_reproduction_20261226.json \
  --code . --settings config/settings.toml --env deploy/v115-consolidated.env.example \
  --period-a-inputs /path/to/candidate_holdout_inputs \
  --period-b-inputs /path/to/entry_repair_calendar_inputs
bash acceptance/run_consolidated_replay.sh /path/to/candidate_holdout_inputs /path/to/new-output-a 2025-12-09 2025-12-10 2025-12-11
bash acceptance/run_consolidated_replay.sh /path/to/entry_repair_calendar_inputs /path/to/new-output-b 2025-12-15 2025-12-16 2025-12-17 2025-12-18 2025-12-19
```

Run the verifier against the prospective host checkout, actual effective settings and actual service .env (without printing values), then separately verify the running service points to the verified checkout and has the intended settings paths. The script does not restart or alter services, set TRADING, touch credentials or place orders. Archive paths must refer to copies matching the manifest, not a live feed. A mismatch is a blocker. A complete real-broker execution validation, resolution of the existing legacy suite failures or explicit acceptance of them, and owner deployment approval remain required.
