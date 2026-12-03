# The level-rejection exit for STP-authorised trades: three ways of managing them

Owner's brief, 3 December 2026. Evidence only: nothing implemented, no production change. It ran after the
opposite-position replays had finished (their last one ended 13:52 UTC). Script and output:
`research/stp_stop_study_20261203/exit_compare.py`, `exit_compare_output.txt` and `exit_compare.json`.

## Method

**Trades.** All 16 live STP-authorised trades (Bollinger bounce 5m, 25 November – 3 December 2026), winners and
losers. Two were closed by the owner; they are simulated as the bot would have managed them.

**Identical in every version:**
* the same candles;
* the same entry time, entry price and IG fill (from the live records);
* the same 12-pip broker stop;
* the emerging-trend ladder, the 20:30 UK close and the close before news.

Entry logic and signal consumption are untouched.

**Only the exit differs:**

| Version | Exit |
|---|---|
| **V1** | Existing management (`trade_manager/manager.py` `plan`/`step`), with the level-rejection triggers rebuilt by `rejection/replay.py` |
| **V2** | V1 with the level-rejection exit off for these trades |
| **V3a** | Level-rejection exit off. Take profit at STP's **primary destination** instead of the 100 pips. Closed at the next 5m open after STP's **structural invalidation**: an hourly close at or beyond the zone-break price, or a 4-hour close at or beyond the structure-break price, as recorded on the opportunity at entry |
| **V3b** | As V3a, plus **half closed at STP's intermediate destination** and the rest at the primary |

The brief did not specify how the destinations should be used, so V3a and V3b are the two readings tested.

**Simulation check.** On the 14 bot-closed trades, V1 gives the same kind of exit as live on every trade. It totals
−2.5 pips against +3.6 live: about 0.4 pips a trade on the pessimistic side.

## Results

| | V1 existing | V2 level exit off | V3a STP primary + invalidation | V3b STP half intermediate + primary |
|---|---|---|---|---|
| Trades | 16 | 16 | 16 | 16 |
| Winners / losers / flat | 7 / 8 / 1 | 8 / 8 / 0 | 9 / 7 / 0 | 9 / 7 / 0 |
| Win rate | 43.8% | 50.0% | 56.2% | 56.2% |
| **Net pips** | **−5.1** | **−13.6** | **+15.7** | **+16.9** |
| Profit factor | 0.90 | 0.83 | 1.26 | 1.28 |
| **Max drawdown** (pips, by close time) | **12.2** | **45.1** | 22.7 | 22.7 |

## Individual trades (pips, and how each closed)

| Opened | Dir | Live | V1 existing | V2 level exit off | V3a | V3b |
|---|---|---|---|---|---|---|
| 25 Nov 17:06 | buy | +4.7 | +2.5 level close | +14.8 20:30 | **+18.4 STP primary** | +18.4 primary |
| 25 Nov 20:05 | sell | −4.4 | −5.1 20:30 | −5.1 20:30 | −5.1 20:30 | −5.1 20:30 |
| 26 Nov 06:01 | buy | +4.5 | +5.0 ladder | +5.0 ladder | +5.0 ladder | +8.1 half at intermediate, rest ladder |
| 26 Nov 06:30 | sell | −7.3 | −5.9 level close | −12.0 stop | −12.0 stop | −12.0 stop |
| 26 Nov 11:40 | buy | +14.0 | +12.6 level close | +6.1 20:30 | +6.1 20:30 | +8.4 20:30 |
| 26 Nov 12:51 | sell | −6.4 | −6.2 level close | −12.0 stop | −5.0 STP invalidation | −5.0 invalidation |
| 26 Nov 14:22 | sell | +2.1 | 0.0 level close | +4.9 20:30 | **+11.7 STP primary** | +11.7 primary |
| 27 Nov 06:55 | buy | −2.0 | −1.2 level close | −12.0 stop | −12.0 stop | −12.0 stop |
| 27 Nov 12:01 | buy | −1.4 (owner) | −7.6 level close | −12.0 stop | +2.6 STP primary | +2.6 primary |
| 27 Nov 15:11 | sell | +9.0 (owner) | +5.0 level close | +6.4 20:30 | +3.7 STP primary | +3.7 primary |
| 1 Dec 16:41 | buy | −1.7 | −6.1 level close | −2.4 20:30 | −2.4 20:30 | −2.4 20:30 |
| 2 Dec 06:22 | buy | +3.8 | +3.2 level close | +10.0 ladder | +10.0 ladder | +10.3 ladder |
| 2 Dec 09:02 | sell | −5.2 | −4.6 level close | −12.0 stop | −12.0 stop | −12.0 stop |
| 2 Dec 12:10 | sell | +8.5 | +10.3 level close | +13.7 20:30 | +8.7 STP primary | +8.7 primary |
| 3 Dec 08:14 | sell | +5.0 | +5.0 ladder | +5.0 ladder | +10.0 STP primary | +5.5 half at intermediate (+1.0), rest primary |
| 3 Dec 10:45 | sell | −12.0 | −12.0 stop | −12.0 stop | −12.0 stop | −12.0 stop |

## Does the level-rejection exit protect profitability or cut valid trades short?

**It does both.** On balance, against simply switching it off, it protects. In V1 it closed 12 of the 16 trades.
Comparing those 12 trades with V2:

* **Losers it cut short:** 6 trades, −31.6 in V1 against −62.4 without it. It **saved +30.8 pips**. Four of the six
  would otherwise have run to the full −12 stop.
* **Winners it cut short:** 6 trades, +33.6 in V1 against +55.9 without it. It **cost −22.3 pips**.
* **Net:** **+8.5 pips in its favour**, and the maximum drawdown is 12.2 against 45.1 without it.

**Switching it off on its own (V2) is the worst version:** net −13.6, drawdown 45.1.

**The STP versions (V3a/V3b) come out best on net** (+15.7 / +16.9, profit factor about 1.27), but with almost twice
V1's drawdown (22.7). Their edge comes from the **take profit at STP's destinations**, not from removing the
level-rejection exit:

* Against V2 (also without the level exit), V3a gains +29.3 pips.
* Three trades closed at the primary destination account for most of it: 25 Nov 17:06 (+18.4), 26 Nov 14:22 (+11.7)
  and 27 Nov 12:01 (+2.6).
* The structural invalidation close fired once (26 Nov 12:51, −5.0 instead of −12.0).
* V3 gives back the losses the level exit had kept small: 26 Nov 06:30, 27 Nov 06:55 and 2 Dec 09:02 all go to −12.

## Conclusions

1. **The existing level-rejection exit is not simply premature.** It cuts losers short more than it cuts winners
   short (+30.8 against −22.3 on the trades it closed), and it keeps the drawdown lowest. Removing it alone makes
   results worse.
2. **Valid structural trades are cut short in some cases.** Three trades would have reached STP's primary
   destination, worth 18.4, 11.7 and 2.6 pips, but the level exit closed them at +2.5, 0.0 and −7.6.
3. **STP's destinations as take-profit levels are the one element with a positive signal** (+20.8 against V1). The
   cost is a larger drawdown, because the level exit's loss-cutting is lost.
4. **The evidence is thin.** 16 trades, and the V3–V1 difference is about 1.3 pips a trade, which depends mainly on
   three trades. That is within what chance could produce. It is a lead for observation, not proof of an edge.

   A combination was not tested because it was not in the brief: destinations as take-profit levels **with** the
   level-rejection exit kept. These results suggest it is the obvious next comparison, if the owner wants it.

Limits:

* Small sample.
* Simulated fills inside candles, and level-rejection triggers rebuilt from candles without ticks.
* STP destinations and invalidation are taken as recorded at entry; later re-plans are not followed.
* Only the zone-break and structure-break invalidation conditions are modelled.
* The live demo remains the judge.

## Follow-up: six variants (destinations with the level-rejection exit kept)

See section 10.1 of `s3_s2_case_study_20261203.md` for the table and trade breakdown. V4a (STP primary take-profit + invalidation, level exit kept): 8W/7L/1 flat, +8.4, PF 1.21, DD 12.0. V4b (half at intermediate): +6.1, PF 1.15, DD 12.0. V4a − V1 = +13.5, of which +10.2 is the owner-closed 27 Nov 12:01 trade. Script `research/stp_stop_study_20261203/exit_compare6.py`, output `exit_compare6_output.txt`.
