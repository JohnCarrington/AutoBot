# Opportunity-first: separate movement engines and the recognition bottleneck

10 December 2026 — research only. No strategy passed. No live changes.

## Data and methodology

Continuation of 4cf7da1. Recovered the same 627 historical files and also
the **211 daily live OHLC files** on the same archived reports branch at
bfe8713. Source directories:
- `host46_july_autobot_handoff_20261001/data/candles_GBPUSD_archive_ext_v2`
- `host46_july_autobot_handoff_20261001/data/candles_GBPUSD_live`

Repo: https://github.com/JohnCarrington/autobot_reports/tree/handoff/host46-july-autobot-20261001

Require an exact 5m grid of 175 completed closes from 06:00 to 20:30
Europe/London, weekdays only; retain up to 120m pre-session history.
Missing warm-up produces no unavailable-window signal. 637 complete
sessions: 254 in 2024, 255 in 2025, 128 in 2026. The new comparison is
91 sessions in Jan/Feb/Apr/May/Jun/Aug 2026 (months outside the
previous experiments' March/July/September coverage; no claim that
every individual day has never been inspected by another research
project). Remaining 37 2026 dates reported separately.

All prices are in pips. Charge a modelled 0.9 pip round trip; historical
archive bid OHLC and live series have no observed spread. Entry and exit
at completed closes are optimistic; sensitivity tests impose one bar
additional delay or 2-pip costs. No actual tick stops, slippage, margin,
or broker fills modelled. No existing strategies, NMS, STP or news
admission restrictions used. No position sizing or capital forecasts.

## Experiment A: three price movement engines

Separate signal conditions, no universal state classification:
- Grind: 60m displacement, directional efficiency >=45%, no single bar
  dominating the move, break of prior 15m closing extreme.
- Fast: 5m displacement >= threshold and >=2.5 times prior hour's median
  absolute 5m change.
- Reversal: 120m path containing a directional excursion to a fresh
  extreme in the last 30m, followed by retreat >=5 pips and a confirming
  same-direction close.

Each uses its own excursion/trailing exit and time limit (research
parameters, not recommended deployment parameters). 18 pre-comparison
combinations per family, chosen by total net pips on 2024 only. Selected
(grind: threshold 12, trail/initial loss 24, 360m maximum; fast: 14,
14, 60m; reversal: 35, 20, 180m). Signals fire on transition into the
condition, one position per engine, no same-close re-entry, close by
20:30. Combined variant allows one shared position, fast > reversal >
grind on simultaneous signals, with no preemption. Combined rules were
set before measuring comparison results.

| Net pips (trade count) | 2024 development | 2025 comparison | 91 later 2026 sessions | Other 37 2026 sessions |
|---|---:|---:|---:|---:|
| Grind | +398.9 (666) | -1408.4 (763) | -166.8 (220) | -469.4 (100) |
| Fast | -60.5 (178) | -139.8 (251) | -115.1 (56) | -115.4 (31) |
| Reversal | +333.8 (306) | -360.5 (455) | -314.0 (95) | +78.8 (47) |
| Combined | +108.3 (784) | -719.8 (901) | -237.4 (249) | -501.3 (119) |
| Directional-change benchmark | +139.2 (699) | -968.9 (879) | -351.0 (227) | not tested |

The independent benchmark starts flat, detects directional change from
running extremes, reverses at a fixed counter-move, pays two round-trip
charges across successive closed trades, and closes by session end.
Threshold 24 pips chosen from nine values (4,6,8,10,12,16,20,24,30)
on 2024 only. It also failed later. These are chronological comparisons,
not untouched validation because the opportunity distribution was known
from prior research. The 2026 comparison strengthens the negative result.
All variants report zero 199-pip days. Combined average -2.82 and -2.61
pips/day in the 2025 and 91-session comparisons; 9 and 0 100-pip days.
Delay and cost sensitivity for each individual family plus benchmark is
in the machine-readable results; no robust positive comparison.

## Experiment B: how much opportunity are we actually recognising?

Four-position oracle constrained to actual observed timestamps and
directions of the selected signals (can skip false signals and select
perfect exits). Still hindsight, not realised performance.

| Mean pips per session | 2024 | 2025 | 91 later 2026 |
|---|---:|---:|---:|
| Unrestricted oracle | 150.21 | 171.04 | 135.53 |
| Grind candidate entry oracle | 62.89 | 73.66 | 51.86 |
| Fast candidate entry oracle | 19.82 | 25.29 | 14.43 |
| Reversal candidate entry oracle | 31.89 | 49.19 | 22.72 |
| Combined candidate entry oracle | 79.91 | 99.56 | 66.12 |

Individual ceilings overlap and cannot be added. 2025 combines 58.2% of
unrestricted opportunity even with perfect rejection and exits; later
2026 only 48.8%. Thus changing exit management alone cannot make
these entry conditions capture the original opportunity target.

Across the 902 >=20-pip oracle legs in 2025, union detected 227 within
15 minutes, 269 within 30, and 789 at any time before the extreme.
Earliest matched signal leaves 22,636.6 / 41,621.7 = 54.4% of major-leg
pips even if the exits are perfect. This attribution uses hindsight
directions and omits other losing/false trades. It is not a replay.

An overlapping descriptive classification finds 2025:
| Hindsight movement | Legs | Share of >=20-pip leg pips | Detected in 30m |
|---|---:|---:|---:|
| Fast reversal | 252 | 30.7% | 136 |
| Fast other | 80 | 9.9% | 26 |
| Slow reversal | 324 | 33.5% | 88 |
| Slow other | 246 | 25.9% | 19 |

Fast = >=10 pips within the first 15 minutes of the oracle leg (or at its
earlier end). Reversal = prior in-session 60m net movement >=10 pips in
the opposite direction. Early session legs without 60m history counted
as "other" (not proven continuations). This illustrates speed and
direction change are distinct dimensions, not a validated taxonomy.

### Recognition latency

If directions and endpoints were supplied by an oracle, entry after
5/15/30 minutes retains 90.0/79.2/68.8% of major-leg pips in 2025;
waiting until 2/5/10/15 pips of favourable progress from the known
extreme retains 87.5/81.6/70.9/59.9%. Those are counterfactuals,
not feasible signal thresholds (the exact start is known retrospectively).
The 2026 later comparison sees similar degradation.

## Experiment C: opportunity under protection constraints

Four-position oracle with maximum permitted within-position retreat
from most favourable completed close, entry at any observed quote OR
restricted to the combined candidate signals. Compare 2025:

| Maximum retracement | Any entry (avg pips) | Signal entries only (avg pips) |
|---|---:|---:|
| 4 | 123.12 | 49.68 |
| 8 | 145.61 | 66.00 |
| 12 | 159.19 | 77.75 |
| 16 | 165.98 | 87.12 |
| 24 | 170.17 | 95.95 |
| No cap | 171.04 | 99.56 |

This constrains permissible movements, not actual trailing-stop orders.
Retreat measured on closes, not intrabar extremes. A separate initial
adverse-excursion cap of four pips leaves unrestricted oracle unchanged
because hindsight can choose the favourable extrema. Under selected
signal entries that cap leaves 82.59 pips/day (vs 49.68 for a continuous
4-pip peak-based constraint). This does not establish a safe stop size:
it separates the entry quality issue from premature exits.

## Experiment D: unchanged news reaction rule

Expanded live OHLC with previous calendar and unchanged five-minute
reaction rule, modelled spread. 8 complete BIG dates / 10 timestamps;
five-minute rule 10 trades, -6.9 pips overall. July dates are repeats,
16/17 Sept overlap previous actual-quote test; do not pool duplicates.
Additional dates not covered by previous experiment:
25 March -17.5; 4 Sept -15.6; 11 Sept -13.2 = -46.3 pips.
Together with previous nine-day experiment's +39.7, the mixed-source
12-day 14-trade result is -6.6 pips (small retrospective sample).
The positive prior news result has not held up. No new live policy.

## Implications

The opportunity is real in hindsight, but none of these four causal
strategies provides evidence of a robust net edge. This research
identifies a concrete bottleneck: early recognition of slow changes,
especially slow reversals, while filtering false lookalikes. Greater
trailing tolerance can preserve a larger retrospective opportunity, but
does not itself solve causal entries or exits. The next experiment should
focus on what was observable **before** major legs began and compare
those observations with matched failed lookalikes, using higher
resolution bid/ask and point-in-time news/structural context. The 713-day
tick archive still has not been retrieved; necessary for credible
fast/news execution and intrabar stop modelling. No recommendation to
deploy or expectation of 199 pips per day.

## Reproduce

Run from this directory with NumPy and scikit-learn (existing
`broad_research` imports). Paths refer to the two archive folders above.

    python movement_engines.py --archive "$ARCHIVE" --live "$LIVE" --output movement_results.json
    python movement_attribution.py --archive "$ARCHIVE" --live "$LIVE" --selected movement_results.json --output attribution_results.json
    python protection_ceiling.py --archive "$ARCHIVE" --live "$LIVE" --selected movement_results.json --output protection_results.json
    python expanded_news.py --live "$LIVE" --output expanded_news_results.json
    python test_movement_engines.py

Four direct tests passed: prefix invariance, restricted oracle, delay
and spread accounting, initial versus trailing constraint. All machine
readable results and standalone strategy trade logs are saved under
`results_20261210_movement/`. No production files modified.
