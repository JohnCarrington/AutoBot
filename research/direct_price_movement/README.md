# Direct EMA price movement — operational IG DEMO integration

Owner direction, 22 December 2026: run alongside existing strategies on
GBPUSD IG DEMO. No new switch, shadow mode or recording-only alternative.

- Two entry mechanisms only: the original native EMA Pullback detector
  (EMA8 touch, five-bar high/low plus its existing three-pip trigger and
  existing setup rules), or a genuine M5 price crossing of EMA21.
- Existing shared W1/D1/H4/H1 structure and M5 protection give the movement
  context. Higher-timeframe opposition is not an automatic entry refusal.
  W1/D1 retain their existing unvalidated status.
- Forming H1 Bollinger, RSI and MACD use native chart settings; M5 RSI/MACD
  use the same configured periods. Reuse the existing near-band setting
  and existing spike rule (range > 3 times the last 20 average ranges).
  Do not chase the extreme of a spike in the direction of entry. The
  MACD histogram's contraction from its peak is a watch, not itself a
  close or an entry. No arbitrary multi-indicator agreement gate.
- Once open, hold through an adverse EMA21 cross. Close on a reached
  hourly rotation destination, confirmed loss of a protected M5 swing,
  or an attempted passage of a significant level which extends less than
  10 pips and closes back through it on a reversing M5 candle. All are
  symmetric for BUY and SELL. Significant levels are published daily
  pivots, previous and turning highs/lows, MI Major zone edges, hourly
  range edges and M5 EMA200; the EMA level is captured when crossed.
- Existing .env trading hours, size, STOP_LOSS_PIPS, quote freshness,
  safety checks (including the existing opposite-position rule), mandatory
  news / end-of-day close and broker confirmation still apply. No fixed
  take-profit is attached to this strategy. The other strategies retain
  their configured rules. Direct movement uses the existing per-strategy
  and account-wide position limits; legacy strategy-specific management
  paths do not take over these trades.
- Existing manager persists passage and protected-swing state together
  with its open-trade state. The destination is in the existing order
  recovery journal. No additional record file. Existing shared structure
  must be ready and the completed candle inputs current before new entries.

Implementation: strategies/direct_movement.py, trading/direct_movement.py
and the limited native engine, feed, order safety and manager integration.

Focused checks:
    python -m unittest research.direct_price_movement.test_strategy -q

The replay remains available for actual historical ticks (replay.py).
The tests use synthetic inputs and an injected sender; they do not prove
profitability or end-to-end broker execution. The server's real candle
and tick data was not available in this workspace. Integrate the operational
commit on top of the actual live server HEAD, not by checking out an older
production base. Run the focused checks and confirm IG DEMO on restart.
