# Four-strategy failure-mode investigation — 25 December 2026
Research branch only. Base: 820a85ffe8cbde123bd4e4105f79430983835486 (v1.15 extension). Native EMA B source SHA d872dc66f99416cee53c7524060bb75a00860442, identical to efc7754. Slow Grind is the native class; ATR x8 is the original 22 December C signal engine at b4fe6b8cbda72805c7c159ab49dd702fb273fb20; longer swing is the original H1Channel and swing_steps/follow source. No live code or settings changed.

## Method and limitations
- Recorded GBPUSD bid/offer from JohnCarrington/AutoBot_161 branch research-data/gbpusd-ticks, research-data/GBPUSD/ticks/2025. Daily gzip files 2 November–19 December 2025 against manifest SHA-256; 2,770,644 accepted ticks. +5h for this winter interval, not an extrapolation to other seasons.
- 8–12 December diagnostic week (600 completed H1 at session open); 15–19 December the next chronological check (720 completed H1), evaluated after freezing the EMA late-extension condition. Historical diagnostic samples, not independently unseen market data.
- Native triggers, completed-candle state, recorded spreads, next quote >= 1 second after decision. EMA stop/target 12/30, SG 15/20 and original 15/10 profit lock; static normal targets across matched rows (no big-news/trend-day TP100 variation). Original research simulator: 06:00–20:30, Friday cutoff 20:00, spread cap 3, past-trigger tolerance 2, one trade per strategy at a time, EOD close. News JSON from base commit: closes 15 minutes before and refuses entries 15 minutes before to 30 minutes after. Archived research convention, not full live-policy parity. ATR/swing retain original separate follow method and close/hold settings; news correction is isolated. No cross-pair history, portfolio orders, financing or production trade manager.
- The strict earlier M5 outer-band contact is diagnostic only, not part of original EMA B. The user's description of moving toward a band does not specify a proximity threshold. Do not substitute strict band contact for native setup.

## Results (net pips after recorded bid/ask)
| Method | Dec 8–12 | Dec 15–19 | Sum |
|---|---:|---:|---:|
| EMA B confirmed trend | -11.0 | +5.8 | -5.2 |
| EMA B own M5 lifecycle + Fix B | +6.0 | -12.0 | -6.0 |
| EMA B plus late-extension trial | +30.0 | -12.1 | +17.9 |
| Slow Grind native | -25.7 | -38.4 | -64.1 |
| Slow Grind historical D1 confirmed trend / matching direction | -20.4 | +47.5 | +27.1 |
| Slow Grind D1 + existing own lifecycle / Fix B | -28.6 | +47.3 | +18.7 |
| Slow Grind own lifecycle / Fix B + late-extension trial (no D1) | -34.8 | +9.4 | -25.4 |
| ATR8 day original | -2.1 | -96.3 | -98.4 |
| ATR8 day with existing governing movement | +15.1 | -96.3 | -81.2 |
| ATR8 day with existing news policy | -17.2 | +1.4 | -15.8 |
| Original swing, marked equity change | +38.9 | -138.5 | -99.6 |
| Swing early-reversal late veto, close old then flat | +38.9 | -65.5 | -26.6 |
| Original slow-only swing reference, marked equity change | +38.9 | +7.5 | +46.4 |

Swing rows include unrealised mark-to-market and are not comparable to closed intraday ledgers; position carried from 3 Dec, no financing. Slow-only had a -269.1-pip closed position 4 Nov–3 Dec in this same recovered history (initialisation limited to 2 Nov); its two-week equity change is not a recommendation. ATR held original marked equity changes -130.7 and -312.2.
EMA final candidate: 2 trades total, +17.9, +15.9 after extra 1 pip per trade; SG D1 + lifecycle/Fix B: 9 trades, +18.7, +9.7 after extra 1 pip/trade. Separate strategy results, not portfolio profit.

## Failure modes and disposition
1. EMA B accepts a technically correct trend entry late in a movement. 10 Dec 15:02 and 11 Dec 14:37 both bought after crossing the live hourly upper band while last completed M5 MACD histogram was contracting in the buy direction. Both -12.0. The trial late_extension uses those two existing facts, no fitted distance/age threshold or new trigger. It retained the +30-pip 11 Dec 11:55 entry. However 15 Dec the veto removed a -12.0 trade and made room for another -12.1 trade. It is not a proven remedy. Existing exhaustion refused the profitable 16 Dec 10:36 native buy (+17.8 under baseline) while correctly applying its specified failed-extension rule; do not silently loosen with hindsight.
2. SG current admission table permits every direction in all states. Historical D1 confirmed-trend same-direction admission improves two-week result but loses the diagnostic week. Applying Fix B to countertrend signals and own M5 lifecycle still gives positive aggregate only. No weekly/daily/H4 alignment requirement. Simple consolidation ban or indiscriminate late veto does not solve it.
3. ATR8 reverses after large price travel; on 17 Dec 07:03 and 18 Dec 13:30 it entered near/on major releases: -39.1 and -50.1. Existing news policy refuses those and closes 16 Dec at +1.4, but also removes a +15.1 winner on 10 Dec. Two-week result still negative. No separate protective stop exists in reference follower; not broker-risk-ready. Governing-movement comparison permits genuine confirmed H1 countertrend, not blanket H4 alignment, and failed second week.
4. Swing reverses a slow campaign on temporary early confirmation. On 17 Dec 09:00 it sold into lower hourly band with M5 contracting, despite up H4 campaign and confirmed hourly downward correction. Reversed back at 16:00, losing 73 pips on short. Same late-extension trial only on early replacement entry keeps original closing event but waits flat; avoids 73 loss, still negative that week. Original slow-only reference avoids that whipsaw but earlier large loss demonstrates why removing early reversals cannot be accepted. Original follower labels explicit flat event DAY_END; inserted news/early-entry veto events use that label, not actual end of day.

## Reproduce in an isolated development worktree
From repository root (not /opt/autobot), Python 3.12, numpy and gcc:
- Get manifest-verified daily GBPUSD CSV.gz files 2 Nov–19 Dec 2025 (combine split parts and verify SHA). Set FAILURE_RAW_TICKS to directory.
- Prepare writes local_settings.toml with live paths replaced and long_candles/ in working directory; never uses live broker/service.
  python -m research.failure_modes.prepare
- Run both weeks (FAILURE_TEST_START=2025-12-08 and 2025-12-15):
  python -m research.failure_modes.audit
  python -m research.failure_modes.compare
- ATR needs pinned stop-and-reverse source: extract sar.py and engine.c from b4fe6b8cbda72805c7c159ab49dd702fb273fb20 into research/stop_and_reverse/ in isolated worktree only. Original trend follower imported with only server-dependent batch import redirected to sim.
  python -m research.failure_modes.trend_replay
- python -m unittest research.failure_modes.test_admission -v (8 tests passed, including real recorded observations).
- Week logs/ledgers preserved here. Scratch snapshot and audit files regenerated by audit. Published wrappers parameterise dates and raw folder, preserving tested rules; parameterised compare rerun, full audit was run using the date-specific wrappers.

## Release decision
No strategy earns production activation from these samples. Candidate code isolated; approved native triggers untouched. EMA and historical SG trend admission merit further short independent tests; ATR news admission should be corrected in any future candidate but insufficient to make ATR profitable; swing needs better evidence, not unconditional slow-only. Six-currency intelligence cannot be independently replayed without six historical series. No claim of sustained profitability, no live orders.
