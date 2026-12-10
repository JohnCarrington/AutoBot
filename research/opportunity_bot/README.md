# Opportunity Bot — research prototype v0.1

10 December 2026. Standalone offline prototype. Nothing imports AutoBot's
runtime, strategies, state machine, trade manager, news gates or broker.
No live orders, services, deployment, accounts or credentials. **It is not
profitable on the later comparison data and is not ready for demo/live.**

## Implemented

- **Data adapter:** complete 06:00–20:30 London quote sessions, up to 120m
  contiguous warmup, no missing-price interpolation, explicit modelled or
  recorded bid/ask costs. Recorded OHLC quote files and daily NPY tick
  arrays supported; NPY adapter samples the actual last quote per minute.
- **Structure and observation:** rolling hour direction/range, directional
  extremes, independent long/short watch conditions; no global regime gate.
- **Three opportunity hypotheses:** transition after opposing drive, expansion
  from compression, rotation to the opposite observed range edge. All
  proposed independently. Expansion and rotation may arise from the same
  observed compression, but have distinct exit premises.
- **Opportunity evaluation:** supervised estimate of isolated simulated
  candidate net pips under its own exit behaviour. Fit Jan–Jun 2024;
  chosen cutoff using Jul–Dec 2024 only. Competing same-time candidates
  ranked by estimated value, no lookahead at decision time.
- **Execution:** next sampled executable bid/ask, one net position,
  no fixed trade quota, no existing news restrictions; no forced trading to
  achieve 100 pips. Revalidate premise and target at the fill.
- **Management:** initial structural premise stop, never widened. Transition
  and expansion ratchet after confirmed favorable swings; expansion also
  exits after failed acceptance; rotation targets the opposing observed
  range edge. Exit at current executable quote when stop/target detected,
  not at an assumed ideal stop price. Close remaining positions by session
  end. This is close-sampled research, not actual broker stop simulation.
- **Research ledger:** each day's actual net pips, trade count, unrestricted
  sampled-quote oracle, minimum-position 100-pip oracle sequence, candidate
  and eligible counts, every oracle leg's early-recognition and overlapping
  exposure attribution, plus actual strategy trade logs. Overlap is not
  equivalent to capture; no realized trade pips assigned twice to legs.

Parameter assumptions: previous research's opposing drive >=10 pips over
60 minutes within 5 of adverse extreme; crossing 5 pips within 15m; compression
<=15 pips, crossing 2 within 30m. Initial buffer max(1 pip, half median 5m
absolute change, half spread). Confirmed two-sample swing management and
5-pip score cutoff are research parameters, not production requirements.
The model estimates outcome under the current management, not the chance of
a hindsight-perfect trade. All scoring cutoffs in {0,1,2,3,5,8} failed
calibration; 5 was the least negative, retained purely for comparison.

## First baseline

637 modelled-spread complete sessions (254 in 2024, 255 in 2025, 128 in
2026), plus eight recorded 5m bid/ask sessions and one recorded 1m session
reported separately because dates overlap and resolution differs.
Archive bid-side +0.9 pip ask, live series midpoint +/-0.45. 36,317
strategy candidates. Models train only on 2024 first half. The 2025–26
sets are chronological comparisons; previously seen opportunity
census and research make them not fresh blind validation.

| Period | Sessions | Trades | Net pips | Days >=100 |
|---|---:|---:|---:|---:|
| Train Jan–Jun 2024 | 125 | 74 | +2360.5 | 1 |
| Calibrate Jul–Dec 2024 | 129 | 86 | -183.6 | 0 |
| 2025 | 255 | 205 | -858.6 | 0 |
| 2026 | 128 | 62 | -277.15 | 0 |
| Recorded 5m comparison | 8 | 1 | -2.4 | 0 |
| Recorded 1m comparison | 1 | 0 | 0 | 0 |

The one-minute check applies a 5m-trained model to a different sampling
resolution; it is a diagnostic only. No tick archive has been loaded.

Independent unfiltered variants (do not sum; positions overlap):
| Strategy | 2025 | 2026 |
|---|---:|---:|
| Transition | -1312.5 (1235) | -612.35 (437) |
| Expansion | -895.5 (1791) | -1609.2 (962) |
| Rotation | -945.5 (2195) | -1021.75 (1139) |

All failed. The joint learned evaluator selected no rotations at the
common 5-pip estimated value cutoff. Unfiltered multi-strategy benchmark
has deterministic tie-breaking and is not a balanced portfolio; individual
results isolate each behaviour. No strategy is validated or recommended
to deploy. The summary includes cost and delay sensitivity, profit
factor and daily equity drawdown.

In 2025 the 612 retrospective target legs: 97 had no early matching
candidate; 460 had an early candidate but none over the evaluator cutoff;
4 had eligible candidates but no overlapping execution; 51 had some
overlapping trade (not necessarily full capture). In 2026, corresponding
447 legs: 64 / 362 / 2 / 19. This reinforces the selectivity problem.

## Run

Use Python 3.12+ and the pinned Python packages in an independent research
environment. No runtime dependencies or external API calls.

From this directory:

    python -m pip install -r requirements.txt
    python test_prototype.py
    python research.py --archive /path/to/candles_GBPUSD_archive_ext_v2 \
      --live /path/to/candles_GBPUSD_live --output /path/to/results

Optional: `--bidask /path/to/5m-only-csvs`,
`--minute-bidask /path/to/1m-only-csvs`,
`--ticks /path/to/GBPUSD-NPY-directory`. Separate folders by granularity.
Tick format: daily YYYY-MM-DD.npy of shape (N,3) containing epoch_ns,
bid, ask (decimal rates). Reader validates order and uncrossed finite
quotes; synthetic format test passed. Actual tick arrival and fill
simulation, slippage, and continuous intrabar stop monitoring remain
unimplemented. A further tick-native replay is needed before claiming
execution realism. Model retrains deterministically on supplied archives.

Seven direct tests passed: no future-input leakage, correct bid/ask cost
and delay, structural exit / failed expansion, single-position scheduler,
hindsight DP, complete-grid check, and synthetic NPY quote adapter.

Baseline output: results/summary.json; results/replay_logs.zip contains
daily, per-trade and per-leg attribution CSVs. All code and results are
contained here; no production file changes.

## Required next input

The previously documented 713-day GBPUSD raw bid/ask archive from
AutoBot 161: `/opt/tradingbot/data/tick_cache_daily/GBPUSD/`, or a
read-only copy on an accessible research workspace. The old Git archive
provides only candles; no server credentials are needed for a copied
archive. We can continue from copied daily NPY files in bounded batches.
No claim that availability of higher-resolution data will solve the edge
problem. The next research focus is separating genuine turns from failed
lookalikes, and testing execution/management on observed tick paths
rather than sampled closes.
