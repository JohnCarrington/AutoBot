# Opportunity-first: recovered 2024–25 archive and news alternatives

10 December 2026. Research only; no change to live trading. None of the
causal strategies tested here passes the performance objective.

## Recovered data

The user was correct: the full 5m archive is saved on an old GitHub branch:
[handoff/host46-july-autobot-20261001](https://github.com/JohnCarrington/autobot_reports/tree/handoff/host46-july-autobot-20261001/host46_july_autobot_handoff_20261001/data/candles_GBPUSD_archive_ext_v2).
All 627 daily GBPUSD files were recovered, spanning 2024-01-01 to
2025-12-31. They are bid-side OHLC, as documented in the archive audit;
the replay assumes ask=bid+0.9 pips, not observed bid/ask quotes. 509
complete 06:00–20:30 Europe/London sessions (175 unique completed 5m
quotes) were selected. Remaining partial/weekend sessions excluded.
Also recovered 25 July 2026 midpoint OHLC files from
[second handoff](https://github.com/JohnCarrington/autobot_reports/tree/handoff/host46-july-autobot-handoff2-20261001/host46_july_handoff2_20261001/data/candles/GBPUSD)
for additional news research. No claim that the raw tick cache has been
recovered; that still requires access to AutoBot 161.

## Opportunity ceiling

Dynamic program finds the optimal hindsight non-overlapping positions
using completed five-minute bid prices and an assumed 0.9-pip spread.
It counts both flat and open periods, allows closing/reopening at the
same quote, and is a descriptive upper bound, not an actionable strategy.

| Maximum positions/day | Average available pips | Median | Days >=100 | Days >=199 |
|---:|---:|---:|---:|---:|
| 1 | 72.9 | 66.6 | 84 | 2 |
| 2 | 112.2 | 105.2 | 287 | 17 |
| 3 | 139.2 | 130.1 | 399 | 62 |
| 4 | 160.6 | 150.3 | 462 | 102 |
| 6 | 193.9 | 182.7 | 495 | 199 |
| 8 | 220.1 | 208.4 | 505 | 294 |

254 complete sessions in 2024 (four-trade mean 150.2) and 255 in 2025
(mean 171.0). 199 pips on four trades is possible in hindsight on 20.0%
of these days; 100 pips on 90.8%. More frequent trading increases the
upper bound but gives no evidence of an attainable net return.

1,711 oracle legs in the four-trade optimum earned at least 20 pips.
- Median duration 170 minutes.
- 778 (45.5%) had less than three pips first-five-minute favourable change.
- 1,026 (60.0%) experienced at least 8 pips of within-leg counter movement.
- 606 (35.4%) experienced at least 12; 269 (15.7%) at least 16.
- Start counts 06–10: 696; 10–14: 492; 14–20:30: 523. Mean leg pips
  45.5, 47.8, 40.8 respectively. These are selected oracle movements,
  not signals available at those times.

## Alternative causal research

The first model learns to imitate the oracle position at each timestamp,
using only prior observed price path at inference (5m–4h change,
distance to extremes, directional persistence, overnight and prior full
trading-session context, time). No existing runtime filters, fixed trade
quota, or old strategy code. Gradient boosting used as a diagnostic for
whether broad price-path information could identify opportunity; not a
claim that a complex model is the required production design.

The second model predicts actual forward price change (60m, 180m or
remaining session) rather than oracle positions, avoiding an oracle
direction target at inference. Both trained on 2024 only, selected
entry/exit settings on Jan–Mar 2025, measured on Apr–Dec 2025. The second
experiment was developed after inspecting the first model's results, so
the same holdout is a chronological comparison, not a fresh blind test.
The classification calibration selected best of 24 predeclared
combinations; regression selected best of five thresholds separately
for each predeclared horizon. Position sizing constant. Simulated
entries/exits at bar closes, not broker-confirmed fills. No tick stops,
slippage, real spread or news restrictions in these experiments.

| Method | Development 254 days, pips | Calibration 60 days | Later 195 days |
|---|---:|---:|---:|
| Oracle imitation | +3,922.9 | -76.7 | -1,712.2 |
| Forward 60m | +2,833.7 | +73.0 | -680.2 |
| Forward 180m | +4,053.7 | -150.1 | -442.9 |

Later daily averages -8.78 / -3.49 / -2.27. Later trades 1,204 / 223 /
249 respectively. No 100-pip day in any of the three later-period results.
Zero-spread sensitivity net later -642.9 / -389.7 / +20.8, respectively.
This is strong evidence these approaches do not capture a robust edge;
further tuning on this same evaluation period would not constitute
validation. Raw price-path information alone has not given the requested
results in these experiments.

## News block treated as variable

Historical release records extracted from
[archived event report](https://github.com/JohnCarrington/autobot_reports/blob/main/news_rest_break_event_study_20261007.md)
for March, July and September 2026, 742 event rows. Deduplicate BIG
release timestamps. Use dates with complete data and at least one BIG
within session: 4 March days, 3 July, 2 September (12 unique release
times overall). March/July midpoint files have modelled 0.9 spread;
September uses actual bid/ask. No use of revised figures or hindsight
release outcomes for signals.

| BIG blackout (minutes before/after) | March 4 days | July 3 days | Sept 2 days | Total |
|---|---:|---:|---:|---:|
| 15/30 | 801.0 | 469.3 | 199.0 | 1,469.3 |
| 5/5 | 829.6 | 472.3 | 234.0 | 1,535.9 |
| 0/5 | 829.6 | 472.3 | 234.6 | 1,536.5 |
| 0/15 | 818.9 | 472.3 | 227.7 | 1,518.9 |
| None | 872.1 | 528.6 | 318.5 | 1,719.2 |

Four-trade hindsight ceilings, not actual fills. The 15/30 rule excludes
249.9 potential pips across these nine days relative to unrestricted;
a 5/5 restriction recovers 66.6 of this amount. No restriction is not
a recommendation: news spikes can widen spread, trigger stops and
produce slippage, which the assumed-spread archive cannot reproduce.

An exploratory event strategy enters in the direction observed after
BIG release, if price has moved >=2 pips from the pre-release reference,
and closes on 12-pip retracement, next release or two hours/session end.
One open position, no forecast direction or forced entry before release.
No broad day-trading strategy combined with it.

| Post-release observation | Trades | March | July | Sept | All net pips |
|---|---:|---:|---:|---:|---:|
| 5 minutes | 11 | +0.9 | -10.6 | +49.4 | +39.7 |
| 15 minutes | 11 | -25.5 | -29.8 | +35.7 | -19.6 |
| 30 minutes | 9 | +11.6 | -21.5 | -9.1 | -19.0 |

Very small retrospective exploration. Five-minute news direction is a
hypothesis worth testing on unseen actual tick data, not a proven
strategy or reason to switch off live safeguards.

## Reproduction

From research/opportunity_first with NumPy/scikit-learn in research env:

    export OPPORTUNITY_ARCHIVE=/path/to/627/archive/csvs
    export OPPORTUNITY_DATA=/path/to/September/bidask
    export OPPORTUNITY_HOLDOUT=/path/to/March/ohlc
    export OPPORTUNITY_JULY=/path/to/July/ohlc
    export OPPORTUNITY_CALENDAR=news_march_july_sept.json
    python archive_census.py
    python broad_research.py
    python forward_value.py
    python news_policy_research.py

Three direct calculation/prefix/blackout tests passed. No production
changes. The remaining raw tick cache, including point-in-time spreads
and intra-minute turns, is still needed to validate fast-response and
news execution rather than assuming fills.
