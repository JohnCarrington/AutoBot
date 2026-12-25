# Movement-based multi-currency build, version 1.3 (specification of 25 December 2026)

Continues `dev/movement-multicurrency-20261224`. **Replay only: not deployed, not activated, no broker login.** The v1.15 baseline and the
version 1.0 profiles (`config/profiles/*.toml`) keep their files, keys and hashes; v1.15 itself failed its own acceptance (109 of 118
checks) and is not presented as passed. The version 1.3 profiles are in `config/profiles/v13/` (`schema = 2`).

| Part | Where |
|---|---|
| One switch a pair: seven dollar pairs on, 21 crosses off; a held pair is quoted until flat | `[collection.pair_enabled]`, `prices/collector.py`, `prices/service.py`, the profile's `[pair_enabled]` |
| Each scale on its own; the H1 and H4 movements with identity, origin, phase, protection; Fix B's hourly room with the Bollinger band | `market_structure/context_assessment.py` |
| Admission, phases, countertrend room, protection, management, failed-movement lock | `trading/movement_campaign.py` on `trading/portfolio_runtime.py` |
| Dollar breadth of the six other pairs; the original EUR/USD and USD/JPY comparison | `financial/seven/market.py Dollar` |
| Seven-pair data, native entries on real ticks, one shared account | `financial/seven/` |

## What decides a trade

1. A native entry fires on a real tick: the original slow grind, or the EMA pullback in the D1S1 research version (A, a81e9ce) or the
   v1.15 one (B, efc7754). No hourly channel, no two-close wait, no 24-hour rearm.
2. The movement it follows: the hourly one that way if it is confirmed, in a pullback or resumed; else the 4-hour campaign that way.
   Developing only, exhausted, failed or none: refused, with that reason. Its age and size are recorded and refuse nothing.
3. Its own 5-minute leg must go that way and not be stopped by the approved lifecycle.
4. Against the Daily or the 4-hour direction: the approved Fix B, 1.5 times the trade's own first stop to the nearest of the hourly
   Bollinger band, hourly structural level and hourly swing; unknown refuses. Otherwise 1.0 (campaign) or 0.5 (intraday) to known hourly structure. Weekly
   opposition alone is recorded only.
5. The stop is the nearest confirmed hourly swing that protects the movement, else the 4-hour protected level, one pip beyond, at the
   price that closes the trade.
6. It ends when that level is closed through on its own scale, when an opposite movement at the governing scale is newly confirmed, at
   the broker's stop, before big news, or before the weekend. A correction, exhaustion, a weaker currency, or a larger direction that was
   opposed all along ends nothing. Nothing is reversed by itself.

`alignment = "all"` exists only in profiles marked `comparison_only`, to run the previous aligned-only rule on the same data and risk.

## Phases, from events the structure already gives

| Phase | H1 (the operational hourly classifier) | H4 (Williams C1) |
|---|---|---|
| DEVELOPING | emerging trend, developing reversal | - |
| CONFIRMED | established trend | a campaign |
| PULLBACK | temporary correction | the hourly movement is the other way or correcting |
| RESUMED | the trend resumed; established again from the same start after a range | a close beyond its furthest price |
| EXHAUSTED | a failed extension, range rejection or failed passage at its furthest price | the same |
| FAILED | its protecting swing broken; a breakout that did not hold | a four-hour close beyond its origin |

A movement is named by its direction and the swing it started from, so a pause in a range does not make it another one.

## Restrictions of the first build that version 1.3 removes

The hourly-channel entry and rearm; Weekly/Daily/4-hour agreement; the three-second life of a native trigger (the specification limits the
quote's age, not the wait for the next quote); the wait for 24 whole hours after a missing hour.

## Data and its limits

HistData.com tick files (bid and offer), January 2023 to October 2026 whole months, one source for all seven pairs. The source's clock is
London less five hours, changing on the Monday; measured in every file, with three kinds of October exception (`ticks.py`). It is not the
broker's own feed: GBP/USD agrees with the broker's candles to a median 0.4 pips over 4,320 candles. Its spreads are narrower than the
broker's on some pairs, so the 1.5x spread stress matters. Financing is not known: nights are counted and an assumed cost is a stress. The
news calendar marks no New Zealand release as important and almost no Swiss one: those currencies' own news is not covered. The
planner's zones are not worked out over the archive, so they are not among the levels of Fix B here. `LONG_RANK` needs the crosses: blocked.

Not done here: financing from the broker, the broker's own market details for the six other pairs (the smallest stake, stop distance and
margin are the bot's GBP/USD ones or estimates).

## Running it

    python financial/seven/ticks.py ROOT PAIR:YYYYMM ... ; python financial/seven/candles.py ROOT PAIR
    python -m financial.seven.market store PAIR
    python -m financial.seven.assess OUT/assess PAIR START WEEKS ; python -m financial.seven.triggers OUT/triggers PAIR START WEEKS
    python -m financial.seven.feed OUT PAIR ; python -m financial.seven.replay OUT PROFILE.COST ... ; python -m financial.seven.results OUT
    python -I financial/seven/audit.py RUN.json RAW YYYYMM ...        every fill again from the source's own files
    python -m financial.seven.plain OUT DATE PROFILE ...              quote by quote against the fast replay
    python -m financial.seven.control STUDY OUT PAIR YEAR             the hourly ATR reference

`financial/seven/runs.txt` is the list of runs, fixed before the first full result. Every process writes only to its own folders:
`market.isolate()` renames the live folders in the settings and `acceptance/guard.py` refuses the rest.
