# Owner-authorised trailing-only and fixed 30/20 comparison
25 December 2026. GBPUSD, two separate weeks 8–12 and 15–19 Dec 2025 (350,904 and 397,475 real archived bid/ask ticks). Same original native B/SG/ATR/H1-swing entries as unmanaged diagnostic (second week generated with identical native code). Both weeks previously examined; neither independent holdout. No production changes.
 
No admission overlays, sessions, limits on simultaneous trades, lifecycle gates, news, currency gates, extra profit lock, expiry of open positions, or forced closing. Original EMA setup expiry/cancel and H1 trend check still intrinsic. Native ATR/H1 swing reversals remain; when stopped do not re-enter until next native signal. Open positions marked on last quote in each independent weekly experiment, not closed or rolled into next week. No fees/financing or extra execution latency; actual recorded bid/ask, next quote entry, adverse gaps at quote price, 30-pip target filled at limit. Software stop model, not an IG execution test. Separate strategy results with unrestricted simultaneous entries, **not portfolio returns**.
 
## Stop tests
- Fixed trailing from entry, ratchet high-water executable price, initial distance 5/10/15/20/25/30/40/50/60/80/100 pips.
- ATR14 from last completed M5 or H1 mid-price bar, 1/2/3/4/6/8 multiples; monotonic stop, no loosening.
- Last three completed M5 or H1 candles' executable-side extreme, ratchet only, no additional activation/entry filter. Structural level already crossed means immediately stopped in diagnostic; not a broker-order validation.
- Nontrend: original standalone Range Trade and Level Reversal watcher real tick triggers; native hourly Bollinger Bounce next-candle first quote decision; exact 30 target / 20 stop. No additional regime or live planner gates. STP and planner-zone-specific routes NOT TESTED: no historical live planner recommendation stream. Disabled strategies not included; no stand-in detector.
 
All counts and P&L in trailing_only_matrix.csv; selected per-trade ledgers in trailing_only_selected_trades.csv. Seven focused numerical tests of fixed/ATR ratcheting, buy/sell, adverse gap, target and open mark passed. No full broker integration or production parity claimed.
 
## Findings (marked pips, sum of two independent weeks)
| Strategy | Stop | Dec 8 | Dec 15 | Total | Realised | Open marked |
|---|---|---:|---:|---:|---:|---:|
| EMA B | fixed 15 | 130.7 | 30.4 | 161.1 | 161.1 | 0 |
| SG | fixed 20 | -296.2 | 952.2 | 656.0 | 677.0 | -21.0 |
| SG | fixed 40 | 185.7 | 231.0 | 416.7 | 553.7 | -137.0 |
| SG | H1 ATR14 x3 | 186.5 | 54.6 | 241.1 | 378.1 | -137.0 |
| ATR8 | M5 3-candle structure | -7.6 | 17.9 | 10.3 | 10.3 | 0 |
| ATR8 | M5 ATR14 x1 | 2.7 | 3.5 | 6.2 | 6.2 | 0 |
| Original H1 swing | fixed 80 | 31.4 | 7.9 | 39.3 | 39.3 | 0 |
| Hourly BB bounce | fixed TP30/SL20 | 99.3 | 225.3 | 324.6 | 294.7 | 29.9 |
| Level reversal | fixed TP30/SL20 | 329.1 | -21.7 | 307.4 | 306.8 | 0.6 |
| Range trade | fixed TP30/SL20 | -256.6 | -691.9 | -948.5 | -976.9 | 28.4 |
 
All 25 trailing configurations per trend strategy published; only 15 fixed EMA positive both weeks, only SG fixed40 and H1 ATR x3 positive both, only ATR8 M5 ATR x1 positive both, only H1 swing 80 fixed positive both. EMA 26 closed entries (11 wins/15 losses), peak 8 simultaneous. SG20 peak 13, 823.4 pips attributable to entries on Dec17; SG40 peak 34, 38 still open across two separate weekly marks; no claim of repeatable profit or feasible seven-position portfolio. Nontrend BB bounce 51 entries, 47 closed, 25 wins/22 losses, 4 open; level reversal 78 entries, 77 closed; range 225 entries, 200 closed. Longer swing only 2 trades, not sufficient to infer optimal stop. All results sample-specific, no live deployment.
 
Reproduce with README archive instructions and original SAR source; run TEST_WEEK=2025-12-08 or 2025-12-15 python -m research.failure_modes.native_unmanaged_week then same week python -m research.failure_modes.trailing_only_week. Default dates 15 December. Source wrappers and complete matrix are research only.
