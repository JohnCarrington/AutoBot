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

## Tick execution diagnostic (10 December 2026)

Two real IG bid/ask recordings were recovered from
`JohnCarrington/AutoBot_161`, branch `feat/144-market-journey` (commit
`b56932850a49c52e6e2dd32d2d0355ef6be836d7`):

- `tests/fixtures/ig_day_bars/GBPUSD_ticks_2026-10-22_uk_day.csv.gz` (57,588 quotes)
- `tests/fixtures/ig_day_bars/GBPUSD_ticks_2026-10-23_to_1258.csv.gz` (26,994 quotes)

These are UTC epoch seconds and IG point prices, unlike daily vendor NPY
files. Save local copies as 2026-10-22.csv.gz and 2026-10-23.csv.gz.
A 1,246-second outage on 22 October required truncation at 19:45 UK.
23 October ends at 13:55 UK for replay. Both are partial-session tests,
not whole-day statistics. No forward-filling across missing intervals.

```
python test_tick_replay.py
python tick_replay.py --archive /path/to/archive_candles \
  --ticks /path/to/tick_csv_gz --out /path/to/results.json
```

The new harness retains the original 5m hypothesis/score cadence (model
retrained identically on the same first-half 2024 archive), but fills on
the next observed tick after decision and evaluates stops/rotation
targets on every tick with actual bid/ask. Structural management remains
on completed 5m observations. Session closure uses the first quote at or
after the boundary. No guaranteed fills, latency, actual broker slippage,
or genuinely tick-speed entry hypotheses have been validated. The fixed
partial-day end is a retrospective data-quality cutoff and not a proposed
live rule. Two additional regression tests passed, including a stop between
sampled closes which would otherwise have been missed.

| UK session | Quotes analysed | Hindsight minimum positions for 100 pips | Hindsight pips at that count | Frozen score-filtered tick net | Unfiltered tick net |
|---|---:|---:|---:|---:|---:|
| 22 Oct 06:00–19:45 | 43,799 | 2 | 113.7 | 0 | +37.9 |
| 23 Oct 06:00–13:55 | 16,944 | 6 | 102.3 | -4.5 | -4.8 |

These are retrospective ceilings and limited replay diagnostics; no strategy
has been validated. For example unfiltered expansion on 22 October changes
from +8.7 sampled pips to -35.9 with tick execution. The complete trade
ledgers and baseline comparison are in `results/tick_fixture_replay.json`.

The much larger historical archive has NOT been recovered. Prior audit
`docs/research/tick_archive_check_20261111.md` documents 704 daily vendor
files and 53,008,350 quotes through March 2026. It says those data were not
committed at that time. All current branch trees in AutoBot, AutoBot_161
and autobot_reports were checked for likely tick files; only these two raw
tick fixtures were identified. The vendor archive requires its documented
timezone correction and a realistic IG spread model before replay.
