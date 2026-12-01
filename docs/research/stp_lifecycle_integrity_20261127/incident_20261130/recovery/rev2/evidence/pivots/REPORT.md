# D-5 evidence: Monday pivots under three conventions (read-only, 1 Dec 2026)

This report describes the data only. It makes no recommendation, sets no completeness threshold and gives no profitability
verdict. The Monday convention is the owner's decision (OR-4).

**Inputs:**
- The production store `data/candles/GBPUSD/1d`, sell side, 1 pip = 1 point.
  - 7 Nov 2024 – 24 Oct 2026: IG's own daily candles from the long-history fill. Their part counts are unknown.
  - From 25 Oct 2026: dailies the bot built itself, with part counts.
  - This is not the vendor-tick "161" history.
- Scripts: `pivots.py` and `sunday_hours.py`. Outputs: `monday_pivots.csv` (one row per Monday), `daily_completeness.csv`,
  `summary.txt` (every statistic) and `sunday_hours.txt`.
- Nothing in `/opt/autobot` was written and IG was not contacted.

## 1. Current convention in code (A)

- **Day boundary:** 00:00 to 00:00 UK (`config/settings.toml:606-608`, `prices/calendar.py:137-141`). The docstring at
  `prices/calendar.py:15` still says "22:00 to 22:00", which is out of date.
- **Sunday daily:** labelled 00:00 UK. It holds only the Sunday 21:00–24:00 session, 36 five-minute parts
  (`settings.toml:611-614`, commit 29e9c3a).
- **Which daily Monday uses:** `levels/current.py:60-69` takes the last day the market was open, so **Monday uses the
  Sunday daily**. With no Sunday candle (Easter, for example) it falls back to Friday.
- **Incomplete candles** are used as stored, with only a warning (`levels/current.py:97-99`).
- **Formula:** classic floor pivots on the sell price (`levels/rules.py:75-91`). Monday's previous-day high and low also
  come from the Sunday daily (`rules.py:96-98`).
- **Weekly pivots:** the weekly candle starts Sunday 00:00 UK, so it includes the Sunday session (`planner/zones.py:107-121`).
- **Consumers:**
  - Analyser direction (`analyser/direction.py:50-61`); no pivot gives NONE.
  - Every strategy's gate (`strategies/common.py:377-381,451-454`).
  - Entry filters (`strategies/entry_filters.py:174-177,275-289`).
  - Level reversal S2/R2.
  - STP planner (`planner/zones.py:80-85`, `planner/assess.py:601-643`).
  - Market state and the ready alerts.

**Earlier research and decisions:**
- The rule "Monday from the Sunday daily, as IG's chart does" dates from Stage 5 (c803d53, 6 Nov; `docs/LEVELS.md:30-35`,
  `docs/DESIGN.md:289`).
- No record verifies which daily IG's own chart uses on a Monday. The one IG-chart comparison is still marked "not yet
  explained" (`docs/LEVELS.md:112-113`).
- No earlier study compares the conventions with numbers.

## 2. Conventions compared

- **A:** current, the Sunday daily.
- **B:** Friday's daily only.
- **C:** Friday and Sunday combined: high = max, low = min, close = Sunday's close.

105 Mondays have Friday, Sunday and Monday candles (99 IG history, 6 bot-built). Three are left out: 6 Apr and 20 Jul 2026
have no Sunday, so production used Friday; 22 Jun has no Friday.

## 3. How far apart the levels are (pips)

| Level | A vs B, median / p90 / max | A vs C, median / p90 / max | B vs C, median / p90 / max |
|---|---|---|---|
| P | 12.2 / 42.1 / 122.0 | 11.8 / 33.2 / 68.4 | 3.4 / 18.7 / 72.3 |
| R1 | 29.2 / 66.2 / 136.3 | 26.2 / 59.7 / 136.7 | 6.6 / 24.9 / 62.5 |
| S1 | 25.9 / 56.2 / 121.8 | 23.0 / 50.8 / 114.5 | 6.7 / 29.5 / 144.7 |
| R2 | 53.6 / 117.6 / 254.0 | 52.4 / 119.3 / 273.5 | 4.0 / 19.5 / 56.4 |
| S2 | 41.2 / 95.2 / 215.1 | 45.9 / 101.6 / 229.1 | 3.6 / 28.3 / 191.0 |

**Width of the level set**, median (p90):

| | A | B | C |
|---|---|---|---|
| S1–R1 width | 24.4 (46.1) | 74.5 (133.4) | 78.3 (140.8) |
| S3–R3 width | 73.2 (138.4) | 223.5 (400.2) | 234.9 (422.3) |

Monday's own range has a median of 73.4 pips (p90 141.7). Under A, the S3–R3 band was narrower than Monday's range on
59 of 105 Mondays, and all 7 levels fell inside Monday's range on 8. Neither ever happened under B or C.

## 4. The Sunday session

- **Range:** median 24.4 pips (p90 46.1, max 94.2). Friday's range has a median of 74.5.
- **Spread:** median 19.0 pips at the open (max 26), 1.5 at the close.
- **Buy vs sell:** the two sides' ranges differ by a median of 8.7 pips (p90 15.5). The wide opening spread skews the
  sell low.
- **When the low is set:** of 17 Sundays with hourly data, the sell low came in the 21:00 hour on 12.
- **Inside Friday:** Sunday stayed inside Friday's range on 61 of 105 weeks, which is why B and C are usually close.
- **Weekend gap** (Sunday open vs Friday close): median 5.1 pips, p90 23.1, max 107.4.

## 5. How Monday's price met each level set (description only)

| | A | B | C |
|---|---|---|---|
| Monday reached R1 | 86% | 54% | 50% |
| Monday reached S1 | 67% | 37% | 34% |
| Reached R1 or S1 | 99% | 81% | 76% |
| Reached R2 / S2 | 72% / 45% | 19% / 14% | 15% / 11% |
| P within 2 pips of Monday's range | 90% | 80% | 84% |
| Levels (of 7) inside Monday's range, mean | 4.5 | 2.1 | 2.0 |

- Under A, levels are hit more often largely because the band is about a third as wide. This is a consequence of the
  narrow Sunday session, not evidence of better levels.
- Monday's open lay on the same side of P under A and B on 61% of Mondays, and under A and C on 54%. The analyser's
  direction rule reads which side of P price is on. So the convention changes Monday's direction input on 39–46% of
  Mondays.
- **Variant D**, Sunday folded into Monday's daily instead (which affects Tuesday): Tuesday's pivots would change on 44 of
  104 weeks, by a median of 0 and at most 15.6 pips.

## 6. Completeness of the bot-built dailies

This informs a threshold but does not choose one.

| Day | Parts per day (25 Oct onwards) |
|---|---|
| Sunday | 36, 34, 32, 30, 32, 28 of 36. All the missing parts are in the 21:00 opening hour. |
| Monday | 288 ×5, then **274** (30 Nov incident) |
| Tuesday–Thursday | all 288/288 |
| Friday | all complete (252 or 264 expected) |

- Of 32 dailies, 26 are complete, 27 are ≥95%, 28 are ≥90% and 31 are ≥80%.
- An 80% rule would have refused 29 Nov even after recovery (28/36 = 78%).
- A 90% rule would also have refused 8, 15 and 22 Nov (Sunday, 30–32/36).
- Any completeness rule therefore mostly acts on Sundays, which are routinely short because IG publishes few candles in the
  opening hour.

## 7. Other platforms (general knowledge, not checked)

- The common New York 17:00 close puts Sunday inside Monday's daily, so Monday's pivots come from Friday (B).
- Platforms that keep a separate Sunday daily usually offer to merge it into Friday (C) or Monday, or to ignore it.
- Which daily IG's own pivot indicator uses on Mondays has not been verified. The owner can check on the IG chart; no API
  call is needed.
