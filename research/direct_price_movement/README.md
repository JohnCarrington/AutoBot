# Direct EMA movement strategy — standalone functional prototype

Owner brief, 22 December 2026: **either an EMA pullback, or a price cross of
the 21 EMA opening in the opposite direction**. Take account of the hourly
Bollinger band, RSI and MACD; use H1/H4/D1/W1 structure. Avoid chasing the
end of an extended candle. No new Market Analyser, entry-distance trigger,
configuration switch, recording-only mechanism or change to another strategy.

## What runs

- M5 bid-price crosses the **M5 21 EMA** from one side to the other: upward
  crossing is BUY; downward crossing is SELL. Equality is a touch, not a
  crossing. Updating the EMA at a candle close does not generate a signal.
  A quote gap cannot generate an assumed crossing.
- Alternatively the existing EmaPullback class handles the existing intrabar
  EMA8 touch, five-completed-bar high/low + 3 pips, and its setup lifetime.
  Its existing hourly trend reader and approved pullback settings are retained.
- Both triggers pass through the same hourly opportunity assessment. An
  EMA21 crossing is an **entry signal only**; it never automatically closes
  an existing position or schedules a reversal. Hold while the movement
  remains intact. The existing prototype's single-position model is unchanged;
  no position is stacked or displaced by a new entry signal.
- Native H1 Bollinger(20,2), RSI(3, 70/30), MACD(35,45,30) as configured.
  Forming-hour values update with price; previous completed indicator seeds
  are unchanged by ticks. Native calculations seed the hour (the RSI gain
  and loss recurrence is required because its native API exposes only RSI).
  Indicator parity tests compare to the existing functions with the forming
  candle appended. No file reads or full-history indicator calculation per
  tick. H1 reads are updated on the H1 close.
- Existing shared Market Intelligence structure supplies the H1 range,
  M5 protection and directional structure of 4h, 1d and 1w. A genuine range
  rotation has its opposite edge as its destination; reaching it closes the
  rotation. Positions leave at a stop, mandatory end-of-day/news close,
  or a failed/broken M5 structure accompanied by both
  hourly indicators weakening. The rules are symmetric for buys and sells.
- The replay uses the original broker tick log and completed candles; no
  alternate market data or synthetic fill prices. Entry and exit signals fill
  on the following quote at the executable side. An EMA21 cross cannot queue
  an exit or automatic reverse entry. The original historical spread is paid. No
  attempt is made to represent IG order confirmation latency/fees/slippage
  beyond next-quote fills; a simulated protective stop uses that same fill
  convention. Unclosed end-of-span positions are reported, not booked as profit.

## Explicit provisional interpretations, not approved production rules

- Use M5 for the 21 EMA crossing, because this is the native EMA Pullback
  execution timeframe. Crossings are intrabar, not completed-candle crosses.
- "Near the band" reuses the existing market-states 1-pip near-band setting.
  The executable entry must leave at least that much room on the chart.
- An extended candle is a directional M5 body longer than **every** body in
  the previous 20 completed M5 candles, with price near its extreme. The
  just-ended stretched candle cannot be chased at the start of the next bar
  without a sufficient retreat. This is a first definition for testing, not
  a validated estimate of exhaustion or a separate elapsed-time filter.
- When none of the four higher frames opposes the entry, improving H1 RSI
  **or** MACD histogram corroborates it. If any opposes, both must improve.
  A stretched RSI that is already turning against the entry refuses it.
  Daily/weekly reads are the existing **unvalidated** structure reads; they
  are not absolute directional vetoes. This rule is a provisional use of that
  context, not a proven trading edge.
- Stop distance is an explicit replay argument; no production stop or hours
  changed. Entry hours are loaded from the existing .env configuration, with
  the existing mandatory close time. No calendar lookahead: supply the
  existing point-in-time mandatory windows yourself. The replay tests the
  strategy, not full broker/safety/order-manager integration.

## Run locally on a copy of approved data

    python -m unittest research.direct_price_movement.test_strategy -v

14 focused tests passed here: trigger/exit symmetry, native pullback, H1
indicator parity, all higher frames, range destination, stretch, hours,
safety input, and bid/ask replay fills with positions retained across an EMA21 cross. Prices in these tests
are made up; the runner test stubs the structural observer and hourly reading.

    python -m research.direct_price_movement.replay --settings config/settings.toml \
      --env /path/to/validated.env --store /path/to/candles/GBPUSD \
      --tick-folder /path/to/tick-log-parent \
      --start 2026-12-22T06:00:00Z --end 2026-12-22T20:35:00Z \
      --news-windows /path/to/point-in-time-windows.json --stop-pips <approved-distance>

The JSON input is a list of the existing news window fields
close_open_trades_at, no_new_trades_from, release_utc and
no_new_trades_until (UTC ISO timestamps). Use [] only for a verified no-news
span. Full matching H1 and M5 history plus D1/W1 and broker ticks are required;
the runner rejects absent M5 candles or M5 intervals without ticks. This
coverage check does not certify the entire historical day as CLEAN.

**Status:** functional offline prototype only. No real-day result claimed:
the private original matching candle/tick store and point-in-time news file
are not present in this workspace. No live engine integration, deployment,
new switch, shadow running or full regression suite. Existing AutoBot files
are untouched. Do not infer a profitable strategy from the targeted tests.
