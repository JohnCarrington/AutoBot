# Minute and news opportunity study — 10 December 2026

Research only. No runtime files, strategy, configuration or service changed.

## Access and provenance

- The only complete actual GBPUSD one-minute bid/ask day found in the
  connected repositories is [25 September](https://github.com/JohnCarrington/autobot_reports/blob/main/2026-09-27_bb_scalp_2wk/data/GBPUSD/2026-09-25_minute_bidask.csv).
  Its 871 completed minute closing quotes from 06:00 to 20:30 UK are used.
- The [9 November archive audit](https://github.com/JohnCarrington/autobot_reports/blob/main/candle_archive_for_new_bot_20261109.md)
  records 713 daily tick arrays (2024-01-01 through 2026-04-10) on AutoBot 161
  at `/opt/tradingbot/data/tick_cache_daily/GBPUSD/`, of shape (N,3)
  float64 epoch_ns,bid,ask, decimal prices. They are not present in the
  connected workspace/Git tree. The direct Dukascopy feed returned HTTP 429
  on attempted retrieval; no chargeable download was attempted. The archive
  study therefore cannot truthfully claim completion on those 713 days.
- The historical [news event study](https://github.com/JohnCarrington/autobot_reports/blob/main/news_rest_break_event_study_20261007.md)
  contains the full archived release table. Its nine September days yield 70
  records, extracted as `september_news_excerpt.json`. Release timestamps
  and tier only are used in the calculations. This is retrospective archive
  coverage, not a guarantee of what the calendar knew before each release.
  The extract preserves first-print direction when explicitly verified in
  the source, but it is not used as a signal. No later price-derived fields
  or revised actuals are included.

## Actual one-minute analysis

Hindsight non-overlapping trading, charging the recorded bid/ask spread:
three trades 108.5 pips, four 129.6, eight 171.1, twelve 207.1.
These are oracle ceilings, not trading results or forecasts.

| Leg | UK start | UK end | Available pips | Peak-to-trough counter move within leg |
|---|---|---|---:|---:|
| Buy | 06:01 | 14:09 | 48.2 | 10.6 |
| Sell | 14:09 | 16:52 | 30.2 | 10.2 |
| Buy | 16:52 | 17:13 | 30.1 | 3.0 |
| Sell | 17:13 | 17:49 | 21.1 | 5.4 |
| Total | | | 129.6 | |

The morning buy had made only 1.2 executable pips in five minutes and
1.8 in ten. The 16:52 buy had made 21.1 in ten minutes.
In this day two qualitatively different scales of price movement coexist.
The completed H4 structure was up at 14:09 and 17:13, nevertheless both
subsequent sell legs were available. H4 is not necessarily the intraday
direction. D1 and sufficient pre-06 H4 history are unavailable in this file;
no missing context was invented.

If the oracle selections are shifted afterwards, entry and exit together:

| Delay | Total of four trades |
|---|---:|
| 0 min | 129.6 |
| 1 min | 123.7 |
| 3 min | 105.8 |
| 5 min | 96.2 |
| 10 min | 41.3 |

This is a timing-sensitivity calculation with directions still supplied by
hindsight; it is not a causal strategy or a guarantee of real fills.

Causal local-turn observations: a threshold crossing away from an extreme
within the trailing ten minutes after an opposite excursion. Count whether
the observation subsequently reaches +20 before -8 within six hours or day
end. No future data is used to generate observations; the outcome label
does use future data.

| Threshold | Successes / observations | Oracle legs detected within 5m |
|---|---:|---:|
| 1 pip | 31/133 | 2/4 |
| 2 pips | 23/87 | 3/4 |
| 3 pips | 9/42 | 1/4 |
| 4 pips | 4/16 | 0/4 |

Increasing the simple threshold did not make the observations reliably more
selective. This is one day already examined, not independent validation.
No new entry threshold is recommended.

## News constraint

Using the current documented policy (no positions 15 minutes before through
30 minutes after BIG news), with an optimistic scheduled close at the start
and reopening at the end, the four-trade hindsight ceiling changes:

| Day | Unrestricted | Blackout enforced |
|---|---:|---:|
| 14 Sep | 126.5 | 126.5 |
| 15 Sep | 86.6 | 86.6 |
| 16 Sep | 146.9 | 76.4 |
| 17 Sep | 171.6 | 122.6 |
| 18 Sep | 113.4 | 113.4 |
| 21 Sep | 76.1 | 76.1 |
| 22 Sep | 156.9 | 156.9 |
| 23 Sep | 166.8 | 166.8 |
| Mean | 130.6 | 115.7 |

16 September: archived UK CPI at 07:00 UK, Fed rate announcement at 19:00
and press conference at 19:30. 17 September: Bank Rate and minutes at
12:00 UK; the theoretical 12:00–12:20 sell is in the blackout. These times
are recovered from the user's archived historical report. The analysis
explains why the unrestricted oracle cannot be used as an acceptance target
for a strategy that must comply with these restrictions. It does not
recommend relaxing risk controls.

## Broader archive runner

`archive_study.py` reads the archived actual bid/ask tick arrays (no pickle,
checks shape, chronological order, finite uncrossed quotes) and constructs
actual minute closing quotes without filling gaps. It calculates the four-
trade hindsight ceiling, blackout-adjusted ceiling if calendar events are
known for that day, completed H4/D1 context (only full prior candles;
source times included), per-leg path statistics and local-turn lookalike
outcomes. Each batch is at most 31 days, with a warm-up. A partial day is
reported as incomplete, not zero. Calendar-absent days have no news-adjusted
ceiling rather than a false assertion of no releases.

Example read-only command from the research directory, on a separate
research machine or copy of the archive:

    python archive_study.py --ticks /path/to/copied/tick_cache_daily/GBPUSD \
      --start 2026-03-01 --end 2026-03-31 \
      --news-report /path/to/autobot_reports/news_rest_break_event_study_20261007.md \
      > march_minute_opportunities.jsonl

Existing archive format documented at the path above. NumPy required; no
broker or production service is contacted. The optional calendar report
uses only event times and tiers. Read-only minute CSV reproduction:

    python archive_study.py --minute-csv /path/to/2026-09-25_minute_bidask.csv \
      --start 2026-09-25 --end 2026-09-25 \
      --news-json september_news_excerpt.json

Four direct test functions in test_archive_study.py passed: simultaneous
quote handling, missing-minute handling, prior-only completed H4 context,
blackout segmentation, and safe release-table parsing. The recorded minute
file was exercised end-to-end. The raw NPY loader was exercised against a
synthetic format fixture, not the unavailable production archive.

**Conclusion:** separate slow trend persistence and early fast-turn
recognition remain hypotheses, not established profitable strategies.
A larger out-of-sample study using the existing archive is prepared but
not yet executed. No deployment or production changes.
