# AutoBot v1.15: the movement-led replacement

Built from `AutoBot_Clean_Rebuild_Functional_and_Technical_Specification_20261223.md` (version 1.15) on branch
`rebuild/v1.15-20261224`, starting from `0756653`. **Not deployed.** Results are in the reports repository
(`rebuild_v115_*_20261224.md`); this page says what the code does and where.

## The path every order takes

| Step | Where | What it does |
|---|---|---|
| 1. Market recognition | `market_structure/htf.py`, `h4_direction.py`, `channel.py`, `cross.py` | One five-scale structure, the accepted 4-hour direction, the hourly channel break, the two dollar pairs as evidence |
| 2. Movement assessment | `market_structure/dominant.py`, `lifecycle.py`, `pma/direction.py` | Dominant direction, the immediate movement, and whether a direction is stopped (exhausted or failed) |
| 3. Opportunity | `pma/opportunity.py`, `pma/room.py` | Reward to the nearest real obstacle or target, at least 0.5 of the stop; counter-trend room, at least 1.5 times the stop |
| 4. Native strategy | `strategies/`, `trading/direct_movement.py`, `trading/stp_zone_entry.py` | Each strategy's own trigger. The direct strategy's flat-market guard is `strategies/flat_guard.py` |
| 5. Execution | `trading/authority.py`, asked by `orders/sender.py` on the quote the order gets; `safety/rules.py` | The one decision "may this order go?". No strategy goes round it and it has no switch |
| 6. Management | `trade_manager/manager.py`, `trading/movement_management.py`, `trading/direct_movement.py` | Native exits, movement exits, broker-confirmed closes with retries |

The same objects run live and in the replay. Anything the decision needs and does not have is "not ready": no order.

## Strategies and switches

On: EMA pullback, direct price movement, range trade, slow grind, STP structural, hourly Bollinger bounce (planner zones),
level reversal (planner zones). Everything else is off. The candidate's settings are `deploy/rebuild_v115.env.example`.

The four A/B switches are off when absent and on in the candidate: `STP_FIRST_DIRECTION_ONLY`,
`BOLLINGER_BOUNCE_PLANNER_ZONES`, `LEVEL_REVERSAL_PLANNER_ZONES`, `COUNTER_TREND_ROOM_CHECK`.

Common to all, without exemption: entries 06:00 to 20:30 UK, everything closed at 20:30, no trade from 15 minutes before to 30
minutes after big news, spread of 3 pips at most, seven trades at most including unsettled ones, a stop and a take profit on
every order.

## Policies that need the owner's approval (section 10.3)

Each is one isolated function, built as the specification recommends.

| | Rule as built | Where |
|---|---|---|
| P1 | Weekly is the parent. A Daily direction the other way is a correction until Weekly's own protection is broken. With only one directional, that one is used; with neither, nothing is guessed | `market_structure/dominant.py` |
| P2 | The Williams hierarchy gives direction: F1 warns, F2 changes. An early direction needs an hourly channel break, an edge rejection or a 5-minute break or reclaim with price going on. For STP, reaching the zone is not enough: the last finished 5-minute candle must have touched it and closed the trade's way, with price past that close | `h4_direction.py`, `trading/authority.py` |
| P3 | An exhausted or failed movement may not be continued until a 5-minute close beyond the failed price, a new leg, a reclaim, a rejection at the other edge or an hourly channel break. The daily close ends exhaustion only | `market_structure/lifecycle.py` |
| P4 | A slow grind trade is closed when the 5-minute movement it joined is broken by the structure's own rule after it opened. No other strategy is affected | `trading/movement_management.py` |

## The acceptance test (`acceptance/`)

`run.py` replays every recorded tick of eleven fixed days through the real price service, engine and trade manager, and judges
them against expectations frozen in `criteria_frozen.json`. It stops itself at 600 seconds; the target is 300.

| File | Use |
|---|---|
| `freeze.py` | Copies the recorded market once. `--archive` makes the 2025 days again |
| `aligned.py` | Refuses a day whose candles and ticks are not on one clock |
| `keep.py` | Works out what depends only on the recorded market and the calculating code. Needed after a change to that code; **not in the timed run** |
| `run.py` | The timed test and its report |
| `reconcile.py` | Every losing production trade of 22 and 23 December against the rebuild's answer at the same tick |
| `examples.py` | The owner's R1 and 200 EMA examples of 22 December |
| `restart_check.py` | A restart in mid-day against the day that never stopped |

An answer used again is checked against the real function at regular intervals; a difference stops that day and starts it again
without reuse.

## Known limits

- EUR/USD and USD/JPY have no stored history here, and their market codes in `config/pairs.py` have not been checked with the
  broker. Their evidence reads "unresolved"; it neither permits nor refuses a trade.
- News receipt times were not recorded in 2025: the calendar is taken as known at the start of each of those days.
- The reports say whether the results are profitable. Passing a functional requirement says nothing about that.
