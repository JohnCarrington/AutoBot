# STP-authorised trades: stop placement, signal consumption and refused re-entries

Owner's brief, 3 December 2026, following the case study `s3_s2_case_study_20261203.md` section 8. Evidence only:
nothing implemented, nothing in production touched, the opposite-position research not interrupted. Data runs to
12:30 UTC on 3 December. Scripts and outputs are in `research/stp_stop_study_20261203/` (they read
`/opt/autobot/data` and the bot's own code, and change nothing).

**Scope.** Every live trade STP authorised under Stage B: **16 trades, all Bollinger bounce 5m**.
* Stage B was on 25–27 November and again from 1 December 15:59.
* Winners and losers are both included.
* 2 of the 16 were closed by the owner. They are left out of live bot results but simulated like the others.

**Method.** All hypothetical results come from the bot's own exit code, `trade_manager/manager.py` (`plan`/`step`), run
on stored 5m candles. That covers:
* the stop at IG;
* the take profit;
* the trade manager's close on a confirmed rejection at a level, with the triggers rebuilt by `rejection/replay.py`
  over 25 Nov – 3 Dec;
* the emerging-trend ladder;
* the 20:30 UK close and the close before news.

**Validation on the 16 real trades.** The simulation gives the same kind of exit as live on all 14 bot-closed
trades. Pips differ by 0–4.4, from fills and prices inside the candle. Over those 14 it totals −2.5 pips against
+3.6 live, so it is about 0.4 pips a trade on the pessimistic side.

## Q1. Was the broker stop inside the authorising STP entry zone?

| Stop position (zone as it stood at authorisation) | Trades |
|---|---|
| Beyond the zone's far edge | 11 |
| **Inside the zone** | **3**: 27 Nov 15:11 (owner-closed), 1 Dec 16:41, 3 Dec 10:45 |
| Short of the zone entirely (entry 13 pips away from the zone, so the stop never reached it) | 2: 25 Nov 17:06, 3 Dec 08:14 |

Relative to STP's invalidation price (the zone-break close level), **10 of 16 stops sat short of it** and 6 beyond it.
Every stop was the strategy's flat 12 pips from the fill. None was placed from the zone.

## Q2. How many were stopped out while the recommendation was still valid?

* **Hit the original broker stop: 1 of 16.** That was 3 December 10:45, −12.0, with the recommendation still live.
* Lost by any exit while the recommendation was still valid (not broken, invalidated or completed): **5 bot trades,
  −27.4 pips**:

  | Trade | Pips | Exit |
  |---|---|---|
  | 25 Nov 20:05 | −4.4 | 20:30 UK close |
  | 26 Nov 06:30 | −7.3 | level close |
  | 27 Nov 06:55 | −2.0 | level close |
  | 1 Dec 16:41 | −1.7 | level close |
  | 3 Dec 10:45 | −12.0 | broker stop |

  The owner also closed one (27 Nov 12:01, −1.4).
* Most losses do not come from the stop. The trade manager's **level-rejection close ended 10 of the 14 bot-closed
  trades**, usually within a few pips of entry.

## Q3. How many reached STP's intermediate or primary destination?

Checked on chart prices from entry until the recommendation ended (or 24 hours), for all 16:

* **Intermediate destination reached: 7 of 16.** Those trades made +4.7, +4.5, +14.0, −1.4 (owner), −1.7, +3.8 and
  +5.0.
* **Primary destination reached: 2 of 16.**
* STP itself recorded "completed" (primary reached after the zone) for the opportunities behind 5 of the 16.
* Of the 8 losers, 2 saw the intermediate destination reached after the trade closed (27 Nov 12:01 owner-closed, and
  1 Dec 16:41). 1 saw the primary reached (27 Nov 12:01).
* Today's 10:45 SELL: neither destination reached so far (12964.5 / 12956.7; low since 12970.9).

Even when a destination was reached, it was rarely reached while the trade was still open. The level-rejection close
usually came first.

## Q4. How many later setups were refused because the STP signal was already used?

* **145** refusal records came after an STP authorisation with "same signal already traded" (rule 11, OD-32 key
  `<opportunity>#t<test>`).
* 7 were the same moment as the trade that used the key: a level reversal on the same rejection candle as the bounce.
* That leaves **85 distinct later setups** (counted once per key and minute).
* **42 were refused only by rule 11.** The other 43 also hit another limit, such as one open trade per strategy each
  way. 41 of the 42 came after the trade that used the key had closed.
* They come from 6 keys. Most are repeated triggers in the same area over the following hours, for example 21 buy
  setups on `STP-GBPUSD-20261202-0000-85#t1` across 2 December.

## Q5. Would those setups have been profitable under the existing rules?

Simulated with the existing execution and management (12-pip stop, take profit, level-rejection close, ladder,
20:30 close). 39 of the 42 are finished; today's three (11:56, 12:05, 12:15 sells) are still open in the simulation.

| Refused setups (simulated) | n | wins | losses | net pips | £ at £10/pip |
|---|---|---|---|---|---|
| Each taken on its own | 39 | 8 | 31 | **−111.8** | −1,118 |
| One at a time per strategy and direction (the existing limit) | 18 | 4 | 14 | **−45.5** | −455 |

Average win +3.3 to +4.6 pips, average loss −4.5. Only one setup reached the broker stop. The rest ended on the
level-rejection close or the 20:30 close.

Today's three open simulated sells, at 12:30 (price 12975.8): 11:56 at 12979.7 is +3.9; 12:05 at 12974.6 is −1.2;
12:15 at 12972.2 is −3.6. They are not counted above.

**In this sample, the one-trade-per-STP-test rule prevented losses.** Re-entries after the key was used would have
lost money under the current management.

## Wider stops: risk and effect

Two variants of the stop were tested, each never tighter than 12 pips:
* **Edge:** 2 pips beyond the zone's far edge.
* **Invalidation:** 2 pips beyond STP's invalidation price.

| | 12-pip stop | Edge stop | Invalidation stop |
|---|---|---|---|
| Average risk per trade, the 16 trades | 12.0 | **14.8** (+23%) | **16.6** (+38%) |
| Simulated net, the 16 trades | −5.1 | −5.4 | −5.4 |
| Average risk, the 39 refused setups | 12.0 | 16.6 (+38%) | 19.0 (+58%) |
| Simulated net, the 39 refused setups | −111.8 | −111.8 | −108.0 |
| Largest single risk | 12.0 | 27.1 | 30.1 |

* **Wider stops change almost nothing in this sample, because the broker stop is rarely what ends these trades.** The
  level-rejection close ends them first.
* Today's 10:45 SELL is the clearest case. With either wider stop, the trade manager would still have closed it at
  −12.3: a buy rejection at a level fired at 11:05, the same candle that hit the real stop.
* The wider stops add 23–58% more risk per trade for no measured benefit. A trade that does run to its stop would lose
  up to 27–30 pips instead of 12.

## Conclusions

1. **Few stops were inside the zone (3 of 16), and stop placement is not the main disconnect.** The trade manager's
   level-rejection close ends most STP-authorised trades within a few pips, whatever the stop. It runs regardless of
   STP's plan, and usually fires before STP's destinations are reached.
2. **Only 1 of 16 trades was taken out by its broker stop while the recommendation stood (today).** For that trade,
   a wider stop would have been closed by the trade manager at the same loss.
3. **Refused re-entries (42 setups, 6 keys) would have lost** −45.5 pips one at a time, −111.8 if each were taken.
   **The current signal-consumption rule was protective in this sample.**
4. **The evidence does not support wider stops or repeated entries on the current management.** If STP's structure
   is to guide the trades it authorises, the evidence points first at the exit side: the level-rejection close and
   STP's destinations act independently.

Limits:

* Small sample: 16 trades over about 4 trading days of Stage B.
* Simulated fills are taken at the idea price.
* One refused level reversal setup uses a 12-pip stop, because its own stop is not recorded.
* Rejection triggers are rebuilt from candles, without ticks.
* Hypothetical results are evidence for discussion, not a verdict. The live demo remains the judge.
