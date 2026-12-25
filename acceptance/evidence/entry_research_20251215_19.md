# AutoBot v1.15 — entry failure audit and isolated replay research

**Status:** paper-only entry experiment; not deployment approval. Existing management configuration, aggregate seven-position cap, entry risk/room checks, session, news and spread limits retained. All baseline refusals remain authoritative for E1–E5. Original management candidate/evidence: `60c32b27fd1becd083f6ad62c75130f5cece72c8`. Entry code: `656f3abbfbc0298ea41f865a2c721d8b8ca73828`.

## Full five-day genuine tick portfolio result — E1–E5

**+761.5 net pips vs +621.2**, an increase of **140.3 pips (22.6%)**. 378,934 historical GBPUSD bid/offer ticks, 15–19 December 2025, daily 00:00–21:00 UTC. Tick hashes and reference ledgers agree exactly with the earlier management acceptance evidence.

| Date UTC | Original pips | Entry research pips | New trades | Peak open |
|---|---:|---:|---:|---:|
| 2025-12-15 | -20.8 | -20.8 | 5 | 5 |
| 2025-12-16 | +166.2 | +196.5 | 19 | 7 |
| 2025-12-17 | +480.0 | +490.0 | 7 | 7 |
| 2025-12-18 | -41.2 | +59.1 | 13 | 7 |
| 2025-12-19 | +37.0 | +36.7 | 3 | 2 |
| **Total** | **+621.2** | **+761.5** | **47** | **7** |

Trades 62 → 47, wins 47 → 41, losses 15 → 6, win rate 75.8% → 87.2%, gross winning pips 825.5 → 817.9, gross losing pips 204.3 → 56.4. All positions closed. All 46 retained entries had identical exit times, prices, outcomes, reasons and stop-move counts. Sixteen original trades removed (10 losses, 6 wins, combined -146.3 pips); one added range trade lost 6 pips. No result from incomplete 18 Dec E6 experiment is included.

| Strategy | Original trades / net pips | Entry research trades / net pips |
|---|---:|---:|
| slow grind | 18 / +129.5 | 16 / +140.8 |
| direct price movement | 34 / +413.1 | 23 / +530.8 |
| EMA pullback | 2 / -5.3 | 0 / +0.0 |
| range trade | 6 / +79.2 | 7 / +73.2 |
| level reversal | 2 / +4.7 | 1 / +16.7 |
| STP structural | 0 / +0.0 | 0 / +0.0 |
| hourly Bollinger bounce | 0 / +0.0 | 0 / +0.0 |

The 19 Dec E4 rejection cost 0.3 pips on the same baseline position. The E1–E5 result is a combined, in-sample test, not five independently optimised variants. No holdout replay has been completed.

## Entry defects and corrections

| Rule | Mechanism | Evidence |
|---|---|---|
| E1 distinct EMA | Direct Movement/EMA21 cannot resubmit the embedded native EMA Pullback signal. | 16 Dec 14:50:08.502, both strategies opened BUY at 13440.1; Direct lost 25 pips. |
| E2 arrived pullback | Use the same causal journey premise that would be recorded at entry; refuse when its structural destination was already arrived. | Both EMA Pullback positions on 16 Dec; management premise already marked arrival at Major 13438–13448.8. Combined loss 5.3 pips. |
| E3 correction room | Slow Grind and Direct Movement, only when the shared state says temporary correction: use the existing 1.5R hourly-room criterion; refuse insufficient or unknown room. | 17 Dec 16:20 BUY (2.8 pips of room vs 15 required); 18 Dec 08:34 three Direct buys in the same correction lost 75.3 pips. |
| E4 failed breakout recross | A first EMA21 break-basis recross back inside the originating range with no independent directional evidence is refused. | 18 Dec 07:14 BUY lost 25 pips. |
| E5 weak level reversal | If native rejection is uncorroborated, against an intact established H1 trend, and less than 1.5R usable room, refuse. | 18 Dec 07:53 BUY lost 12 pips, 1.6 pips room. The supported 12:35 reversal remained admitted. |

No generic no-reentry cap: seven profitable entries on 17 December shared the same confirmed reversal evidence, each earned 70 pips; imposing a blind one-entry-per-movement cap would remove 420 of those 490 pips. This also makes that weekly result highly concentrated and not evidence of seven independent opportunities. The seven-position risk limit is retained, not increased.

## Remaining entry failures (not silently changed)

- **EMA Pullback B:** in the acceptance input configuration, immediate adverse EMA21 intrabar cancellation is ON and trend-at-trigger recheck is OFF. The close-only cancellation plus recheck variant of the native signal detector, using the same historical ticks and as-of hourly candles, yields 23 raw triggers (16 unique tick-time/direction episodes), versus 10 raw triggers (9 episodes). Duplicate simultaneous setups are included; this is an isolated native detector diagnostic, not trade admission or actual P&L. At 10:36 on 16 Dec a valid native trigger was refused for exhaustion since 10:20. At 10:39 a new native trigger above the prior extreme was consumed by the one-try-per-candle marker; exhaustion correctly remained stopped until the 10:40 completed close, which did clear it. No later candidate was generated from that setup. Test retaining/re-arming the setup at a confirmed new movement, with its original expiry, price, spread and slippage safeguards and never after arrival; do not simply bypass the completed-close resumption rule or the one-candle retry safety. No management or EMA settings are changed by E1–E5. Restore the user's close-only wick rule and test with recheck enabled while retaining intrabar touch and 3-pip/5-bar trigger, quote freshness/slippage and shared assessment. Do not claim EMA Pullback is profitable simply because the two bad entries were blocked.
- **STP Structural & Hourly Bollinger Bounce:** none opened in the original five days. Planner ownership uses Weekly/Daily shared directional reading; all were unresolved. The input tree's Sunday open coverage starts 22:00 UTC whereas the configured calendar begins 21:00 UTC. In the actual historical candles used on 18 Dec, seven D1 and six W1 rows were rejected for discrepant expected parts (24 vs 36, 1440 vs 1452 on respective affected rows). In a separate copy, recomputing expected part counts from the configured calendar for matching-boundary D1/W1 rows (14 rows in the complete input tree), preserving actual parts and price values and never fabricating missing bars, restored feed acceptance. Independent provider diagnostics: original 13 rejections and 1 accepted weekly bar on 19 Dec start; corrected zero rejected and 7 accepted weekly, 46 accepted daily, selected D1 up / W1 genuinely unresolved. On 15–18 Dec the provider still unresolved in the strict pre-midnight calculation. This is a data-provenance issue as well as limited warm-up; actual broker history with complete calendar-compatible bars required. No fallback to H4, no forced direction, no change to ownership rules. Full corrected-input portfolio replay remains necessary to validate those two strategies.
- **Slow Grind:** losses on 15 Dec were preceded by 10.9–28 pips of favourable excursion; the fixed 10/40 management's eventual loss is not itself proof of a bad entry. The 18 Dec 14:05 buy started after a major advance at the next weekly-R1 zone and lost 10.2 pips, an unresolved late-entry failure. A blanket zero-room test would also have killed multiple profitable buys on 16 Dec, because the room calculation can measure a zone containing the price. Correct destination selection, not a blanket filter.
- **Range Trade:** the six original trades all won; leave native conditions unchanged. A freed slot can permit a new Range Trade, so portfolio P&L, not simply blocked-loss totals, is the criterion.
- **Missed entries:** 157 unique refused strategy/direction/M5 episodes were screened with genuine subsequent bid/offer ticks and known strategy management. These are independent hypothetical paths and cannot be added to actual portfolio profits. The same screen reproduces 60 admitted trades' policy exits exactly. Exhaustion refusal alone contains both winners and losers (30 vs 26 plus one flat, isolated +12.2); removing all lifecycle refusals is unjustified. A confirmed new Major-zone rejection after old exhaustion was implemented on separate branch `v115-entry-rejection-experiment-20261225` (`b12e7050c4355f58c9ba9888e9ba90ba27322e83`), with its focused test passing, but the day-18 full replay was killed by memory pressure at 13:45 UTC before the 14:25 rejection; no profit result, never part of E1–E5 until full revalidation. It does not waive countertrend room or failed-premise safeguards. Other independent screen categories in evidence JSON.
- **Exposure:** all 62 baseline trades were BUY. A profitable five-day result concentrated in one correlated cluster is not out-of-sample evidence. Actual IG demo and independent short replay, after data repair, remain outstanding.

## Reproduction

Use the exact original strategy-management acceptance inputs, prior report and recorded tick hashes. In the paper-only research branch:

```bash
export ACCEPTANCE_INPUTS=/path/to/original/inputs
export ACCEPTANCE_WORKERS=1
export AUTOBOT_ENTRY_RESEARCH=all
# On constrained memory, disable only the parallel warm-up accelerator:
export ACCEPTANCE_NO_REUSE=market_structure.htf:Live.warmed
python acceptance/box.py /tmp/entry19 2025-12-19T00:00:00Z
python acceptance/replay_strategy_management.py /tmp/entry19 2025-12-19T00:00:00Z 2025-12-19T21:00:00Z /tmp/result19 --fast --light
```

Repeat with a fresh box and output for each day 15–19. Without `AUTOBOT_ENTRY_RESEARCH` the baseline entry authority is unchanged. The experiment explicitly asserts paper execution. No live rollout; source-string routing of E1 should be hardened on the already explicit native trigger/basis, and verified again before deployment. Existing full-suite failures are documented in management acceptance; 11 new entry tests + 18 management tests passed together. Original data provenance and reconstructed news-calendar limitations still apply; account return cannot be inferred from net pips. No long-period optimisation or entry rule change outside the five tested corrections.
