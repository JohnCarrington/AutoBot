# How does the external analyst identify where a trend will end? (first findings, 4 Dec 2026)

Owner's brief, 4 December 2026. Research only: nothing was implemented or changed. The rest of the research queue is suspended, and the Step 3 replay scheduler was stopped before it started.

| File | What it holds |
|---|---|
| `reference_forecasts_register.md` | the library on record |
| `external_analyst_public_research.md` | public sources, every claim with its URL |
| `at0613.py`, `history.py` | today's reconstruction |
| `families.py`, `chance.py`, `past.py` | technique tests |
| `accuracy.py` | turning-level accuracy |

Prices are on the sell price. 12925 means 1.2925. UK time is UTC.

## Answer so far

**The method cannot be reverse-engineered from the material we hold.**

- **Only five forecasts are on record.** Three have an entry; the rest come from the owner's description or one screenshot. There are no original forecast texts or screenshots on the server.
- **What the external analyst says it uses** (its own published ideas, 2019–2024):
  - Elliott five-wave counts;
  - Fibonacci retracements (50 / 61.8 / 78.6%) and extensions (261.8%);
  - "bespoke" support and resistance;
  - "previous resistance becomes support";
  - divergence;
  - an "exhaustion count" quoted per timeframe (intraday, daily, weekly).

  None of these is defined publicly.
- **Testing the twelve recorded levels against those techniques:**
  - only round numbers (multiples of 25 pips) lie closer than chance;
  - pivots are borderline;
  - Fibonacci retracements, Fibonacci extensions and measured moves, and historical swings do no better than chance.
- **Accuracy on record:**
  - one sustained reversal: today, +88 pips after the touch, and the target was hit;
  - one 34-pip reaction, but the trade was stopped first (20 Nov);
  - two levels that gave no reaction (11 Nov and 23 Nov, 4–5 pips);
  - one level never reached (17 Nov).

  Five cases cannot support "remarkably accurate", and cannot rule it out either.
- **Item 7 (reproducing unseen forecasts blind) cannot be done.** There is no candidate method to test, and too few forecasts.

**To go further, the library is needed.** That means the forecasts the owner has collected since October, in their original wording, with timestamps. The other source is the publisher's data feed (section 1).

## 1. The forecast library

**Recovered**

| # | Issued (UK) | Call | Entry / stop / target | Source |
|---|---|---|---|---|
| 1 | 11 Nov (time of issue not recorded) | weekly "pivot" 13295, down then bounce | none | owner's chat, 11 Nov |
| 2 | 17 Nov 07:32 | corrective rally to "bespoke resistance" 13245; "declining bearish momentum" | none | owner's chat |
| 3 | 20 Nov 08:57 | SELL | 13111.4 / 13116.1 / 13078 (extended 12981) | screenshot described in GitHub issue #3 |
| 4 | 23 Nov ~09:11 | BUY; "bullish divergence and weakening bearish momentum" | 13081 / 13029 / 13222 | owner's chat; issue #4 |
| 5 | 4 Dec 06:13 | BUY; "exhaustion" | 12925 / 12900 / 13000 | owner's brief |

**Searched without result:**
- all 57 Claude Code transcripts;
- every branch of the repository;
- the research sandboxes;
- the server's files (no external analyst images or texts);
- the artifacts list;
- the GitHub issues.

Gmail and Google Drive are not connected to this session. IG has no API for signals (`docs/research/management_and_targets_20261111.md`).

**What the publisher's documentation adds**

These come from the publisher's API documentation; the current publisher has owned the service since March 2021.
- About 40 ideas a day, mostly published 06:00–08:00 UK.
- All ideas are intraday and expire at 21:00 UK.
- Entry, stop and target never change after publication.
- Statuses: Buy/Sell Limit, Buy/Sell Stop, Live, Expired, Closed Profit, Closed Loss.
- "Confidence" is based on trend strength across timeframes, news sentiment and the analysts' recent accuracy.
- There are manual and automated ideas. Which kind IG shows is not known.

A paid feed from the publisher is the only complete, timestamped source of their history. Taking one up is the owner's decision.

## 2. What is public about the organisation and method

The details and URLs are in `external_analyst_public_research.md`.

**The organisation:**
- The service was founded around 2010 and renamed in Nov 2018. It is regulated by the FCA, and its current publisher acquired it in 2021.
- Staff named in public sources: an MSTA managing director and a CFTe/MSTA technical analyst who joined in Dec 2021 (names withheld).
- No public interview or paper explains how levels are chosen.

**How the ideas are worded:**
- 2019–20: "We look to Buy at 1.2490 (stop at 1.2450)". The reasons include "A 5 wave bearish count has been completed", "Bespoke support is located at …", Fibonacci 50 / 61.8 / 78.6% retracements and 261.8% extensions, and "Our profit targets will be X and Y".
- 2022–24: stock lines such as "stalling negative momentum indicates a turnaround is possible", "Preferred trade is to buy on dips", "Previous resistance at 1.2700 now becomes support" and "Bullish divergence is expected to support prices".

**The "exhaustion count":**
- Used as "close to an exhaustion count" or "has posted an exhaustion count", always for one timeframe.
- Never defined, and DeMark is never named.
- Our TD Sequential test found no standard count near 06:13 today.

**Levels in the GBPUSD sample from 2019–24** (an inference, not stated anywhere):
- the entry is the "bespoke" level, usually a limit order on a pullback;
- stops are 30–45 pips;
- target 1 is about 2.5 times the stop.

Today's 25-pip stop and 75-pip target (3:1) fit that pattern.

## 3. Today's 1.2925, rebuilt from what was known before 06:13

Details are in `REPORT.md` sections 1 and 4.

**The market:**
- a fresh 20-month low just under the previous day's low;
- daily and 4h RSI at 28;
- price 2 ADR below the daily EMA20;
- the selling had slowed from 7.2 to 2.7 pips an hour;
- the week was near its average range.

**What could explain 12925, one candidate per technique:**

| Technique | Nearest candidate | Comment |
|---|---|---|
| Pivots | daily S1/S2 midpoint 12925.6; daily Camarilla L4 12929.1; weekly S2/S3 midpoint 12918.2 | close, but a random level gets as close 18–20% of the time |
| Measured move | the 3 Dec fall of 65.1 pips from the 12990.5 lower high gives 12925.4 | one of many possible leg pairs |
| Elliott wave | five waves down from 13092.4: 13000.4, 13035.6, 12951.5, 12990.5, then wave 5. The rules allow a wave-5 end anywhere from about 12903 to 12934 (wave 5 = 0.618 of wave 1 is 12933.6; = wave 3 is 12906.4; = 0.618 of waves 1–3 is 12903.3) | a valid count exists, but it spans 30 pips and other counts are possible. It cannot be tested without the external analyst's own count |
| Fibonacci retracement / extension | nearest extension 3.5 pips away; no retracement nearby | no better than chance |
| Historical support | 12907.0 (Oct 2024), 12887.3 (Mar 2025) | 18+ pips away and old |
| Round numbers | 12925 is a quarter figure; stop 12900 and target 13000 are big figures | |

## 4. Can one technique explain the levels? (`families.py`)

- **Method.** Each recorded level was compared with candidate levels from each technique family, using only data known before the forecast:
  - all 12 levels: entries, stops, targets and named supports;
  - 6 families, each set up in advance (pivot formulas D/W/M; Fibonacci retracements and extensions of 20/40/100-pip zigzags on 1h/4h/daily; historical daily swings; multiples of 25; day and week highs and lows).
- **Chance.** Each match is set against random levels at a similar distance from price.
- **Reading the shares below.** 50% means no better than chance; lower is closer than chance.

| Family | Mean chance share (12 levels) |
|---|---|
| Round numbers (multiples of 25) | **23%** |
| Pivot formulas | 41% |
| Day / week high and low | 61% |
| Fibonacci extensions / AB=CD | 62% |
| Historical daily swings | 72% |
| Fibonacci retracements | 83% |

- **No single family explains entry, stop and target together.**
- **The only consistent features:**
  - round-number levels, including stops beyond big figures and targets on them;
  - entries placed 11–52 pips away from price as limit orders;
  - stops 25–52 pips;
  - reward to risk of about 2.5–3:1.
- **These are features of how a trade is built, not of how a turning level is found.**

## 5. Accuracy of the predicted turning levels (`accuracy.py`)

Each level is measured from its first touch until the 21:00 expiry, on the sell price.

| Forecast | Reached? | Reaction in the external analyst's direction | Went beyond | Result |
|---|---|---|---|---|
| 4 Dec BUY 12925 | 09:00 | **87.7** | 7.7 | target first, 13:30: **sustained reversal** |
| 20 Nov SELL 13111.4 | 09:40 | 33.8 | 17.2 | stop first, 09:45 (its stop is only 4.7 pips): temporary reaction, trade lost |
| 23 Nov BUY 13081 | 12:45 | 5.3 | 70.9 | stop first, 15:50 (−52): failed |
| 11 Nov "pivot" 13295 (bounce expected) | 13:35 | 4.3 | 29.4 | no bounce: failed |
| 17 Nov resistance 13245 | no (17.1 short) | | | not reached |

**On record: 1 sustained reversal, 1 temporary reaction, 2 failures, 1 level not reached.** The 4 Dec call was excellent. The record we hold does not show the consistent accuracy the brief describes. The owner's wider collection may well show it, which is why it is needed.

## 6. Answer to the research question, as far as the evidence goes

How the external analyst identifies where a trend will end, before price gets there:

1. **It does not wait for a reversal.** It publishes a limit order at a level in the early morning, valid until 21:00. The "advance" is built into the product.
2. **It chooses the level with techniques it names but does not define.** These are Elliott counts with Fibonacci projections, "bespoke" support and resistance, and an exhaustion count per timeframe. The levels end up on or near quarter figures. Its own wording ("stalling negative momentum", "bullish divergence") shows it uses a stretched or oversold context as the reason to buy dips rather than sell.
3. **No objective version of these techniques reproduces its levels better than chance** on the twelve levels we hold. The judgement step, which count and which "bespoke" level, is not visible from outside.

## What is needed to continue

- **The library from the owner:** every external analyst forecast since October, ideally the screenshots or copied text with date and time. The fields needed are entry, stop, targets, any "confirmation" or "pivot" level, and the reason text, especially any "exhaustion count" wording and its timeframe.
- **Optionally, the publisher's data feed:** this gives the complete, timestamped history, including expired ideas. It is a paid decision for the owner.
- **With 20 or more forecasts:** fix a candidate method on half of them (for example, Elliott and Fibonacci with quarter-figure rounding, or pivot and round-number confluence), then score it blind on the other half, as item 7 asks.
