# Prospective-movement record on the engine's own journal: week 14-18 December 2026

Real engine (trading/engine.py, paper mode) over the stored 5-minute candles from the week's open to 2026-12-18T22:00:00+00:00, every PROSPECTIVE_RECORD_* switch on, and the same week with every switch off. The planner's file is replayed from the approved sequential STP Build 2 replay (261 snapshots) and given to the recorder only. Switch set: tests/stp/harness.py LIVE_SWITCHES_20261124 (the live .env is never read). News: this worktree's copy of the calendar (fetch times not given, so availability is the release-time bound). PMA: bar-only (a replay of candles), structure events not connected. No result, P&L or authorisation is counted.

**Every record identical with the switches on and off once the field is taken out: yes.**

Records carrying the field: 333 (ideas and trades of the recorded strategies). Attached to a planner record: 185; no anticipated movement: 148.

| record kind / strategy | n | with a record | record PMA status (count) | with news entries |
|---|---|---|---|---|
| closed / EMA pullback | 10 | 1 | awaiting arrival 1 | 6 |
| closed / breakout | 2 | 1 | not yet observed 1 | 2 |
| closed / level reversal | 4 | 2 | awaiting arrival 1, materialising 1 | 1 |
| closed / slow grind | 8 | 4 | materialising 2, continuing 1, awaiting arrival 1 | 4 |
| idea / EMA pullback | 45 | 19 | materialising 10, awaiting arrival 6, failing 2, continuing 1 | 26 |
| idea / breakout | 14 | 11 | awaiting arrival 5, materialising 4, not yet observed 2 | 11 |
| idea / level reversal | 27 | 19 | failing 11, materialising 7, awaiting arrival 1 | 6 |
| idea / range trade | 94 | 54 | awaiting arrival 22, materialising 15, failing 14, not yet observed 3 | 54 |
| idea / slow grind | 105 | 66 | materialising 41, awaiting arrival 14, not yet observed 6, failing 4, continuing 1 | 62 |
| opened / EMA pullback | 10 | 1 | awaiting arrival 1 | 6 |
| opened / breakout | 2 | 1 | not yet observed 1 | 2 |
| opened / level reversal | 4 | 2 | awaiting arrival 1, materialising 1 | 1 |
| opened / slow grind | 8 | 4 | materialising 2, continuing 1, awaiting arrival 1 | 4 |

## Closed trades: the strategy's own scenario read by the PMA at the close

| opened | strategy | dir | record | own R:R | record R:R | record PMA at open | own scenario at close |
|---|---|---|---|---|---|---|---|
| 2026-12-14T08:45:00Z | slow grind | sell | no anticipated movement | 1.3 | None | - | continuing (progress, bar-only (no recorded ticks): order and time within the bar unknown; not independently validated) |
| 2026-12-14T11:20:00Z | EMA pullback | sell | no anticipated movement | 2.5 | None | - | materialising (progress, bar-only (no recorded ticks): order and time within the bar unknown; not independently validated) |
| 2026-12-14T12:15:00Z | slow grind | sell | no anticipated movement | 1.3 | None | - | failing (deterioration_held_at_m5_close, frozen watcher latest-swing reference at the M5 close: passed validation C (21 vendor weeks, 5m frame-leg turns); its application to a strategy scenario is not independently validated) |
| 2026-12-14T08:50:00Z | level reversal | sell | no anticipated movement | 1.0 | None | - | failing (deterioration_held_at_m5_close, frozen watcher latest-swing reference at the M5 close: passed validation C (21 vendor weeks, 5m frame-leg turns); its application to a strategy scenario is not independently validated) |
| 2026-12-14T14:30:00Z | EMA pullback | sell | no anticipated movement | 2.5 | None | - | materialising (progress, bar-only (no recorded ticks): order and time within the bar unknown; not independently validated) |
| 2026-12-14T15:25:00Z | EMA pullback | sell | no anticipated movement | 2.5 | None | - | materialising (progress, bar-only (no recorded ticks): order and time within the bar unknown; not independently validated) |
| 2026-12-14T19:35:00Z | EMA pullback | sell | no anticipated movement | 2.5 | None | - | materialising (progress, bar-only (no recorded ticks): order and time within the bar unknown; not independently validated) |
| 2026-12-15T01:00:00Z | slow grind | sell | no anticipated movement | 6.7 | None | - | materialising (progress, bar-only (no recorded ticks): order and time within the bar unknown; not independently validated) |
| 2026-12-15T15:50:00Z | slow grind | buy | STP-GBPUSD-20261215-1200-8 | 7.5 | 0.1 | continuing | materialising (progress, bar-only (no recorded ticks): order and time within the bar unknown; not independently validated) |
| 2026-12-16T06:55:00Z | EMA pullback | sell | no anticipated movement | 8.3 | None | - | not yet observed (-, -) |
| 2026-12-16T07:00:00Z | breakout | sell | no anticipated movement | 4.2 | None | - | not yet observed (-, -) |
| 2026-12-16T07:00:00Z | EMA pullback | sell | no anticipated movement | 8.3 | None | - | not yet observed (-, -) |
| 2026-12-16T03:30:00Z | slow grind | sell | STP-GBPUSD-20261216-0000-3 | 6.7 | 0.2 | materialising | materialising (progress, bar-only (no recorded ticks): order and time within the bar unknown; not independently validated) |
| 2026-12-16T09:30:00Z | EMA pullback | sell | no anticipated movement | 8.3 | None | - | not yet observed (-, -) |
| 2026-12-16T08:15:00Z | level reversal | sell | no anticipated movement | 0.9 | None | - | materialising (progress, bar-only (no recorded ticks): order and time within the bar unknown; not independently validated) |
| 2026-12-16T10:20:00Z | EMA pullback | sell | no anticipated movement | 8.3 | None | - | materialising (progress, bar-only (no recorded ticks): order and time within the bar unknown; not independently validated) |
| 2026-12-16T15:50:00Z | EMA pullback | sell | STP-GBPUSD-20261216-1300-11 | 8.3 | 0.0 | awaiting arrival | materialising (progress, bar-only (no recorded ticks): order and time within the bar unknown; not independently validated) |
| 2026-12-16T17:50:00Z | EMA pullback | sell | no anticipated movement | 8.3 | None | - | failing (deterioration_held_at_m5_close, frozen watcher latest-swing reference at the M5 close: passed validation C (21 vendor weeks, 5m frame-leg turns); its application to a strategy scenario is not independently validated) |
| 2026-12-16T17:45:00Z | slow grind | sell | no anticipated movement | 6.7 | None | - | failing (deterioration_held_at_m5_close, frozen watcher latest-swing reference at the M5 close: passed validation C (21 vendor weeks, 5m frame-leg turns); its application to a strategy scenario is not independently validated) |
| 2026-12-17T09:10:00Z | breakout | buy | STP-GBPUSD-20261217-0845-9 | 4.9 | 3.6 | not yet observed | materialising (progress, bar-only (no recorded ticks): order and time within the bar unknown; not independently validated) |
| 2026-12-18T08:20:00Z | slow grind | sell | STP-GBPUSD-20261218-0800-11 | 1.3 | 1.4 | awaiting arrival | failing (deterioration_held_at_m5_close, frozen watcher latest-swing reference at the M5 close: passed validation C (21 vendor weeks, 5m frame-leg turns); its application to a strategy scenario is not independently validated) |
| 2026-12-18T08:00:00Z | level reversal | sell | STP-GBPUSD-20261218-0800-11 | 0.7 | 1.2 | awaiting arrival | failing (deterioration_held_at_m5_close, frozen watcher latest-swing reference at the M5 close: passed validation C (21 vendor weeks, 5m frame-leg turns); its application to a strategy scenario is not independently validated) |
| 2026-12-18T14:05:00Z | level reversal | sell | STP-GBPUSD-20261218-1000-13 | 1.3 | 1.6 | materialising | materialising (progress, bar-only (no recorded ticks): order and time within the bar unknown; not independently validated) |
| 2026-12-18T15:35:00Z | slow grind | sell | STP-GBPUSD-20261218-1445-15 | 1.3 | 1.2 | materialising | materialising (progress, bar-only (no recorded ticks): order and time within the bar unknown; not independently validated) |

## One idea record's field, verbatim

```json
{
 "allowed": false,
 "direction": "buy",
 "file": "records/GBPUSD/paper/decisions.jsonl",
 "kind": "idea",
 "prospective": {
  "at": "2026-12-15T08:40:00+00:00",
  "direction": "up",
  "entry": "12843.9",
  "news": [
   {
    "direction": "in line",
    "kind": "forecast",
    "reason": "forecast 4.6 the same as previous 4.6",
    "release_utc": "2026-12-15T07:00:00+00:00",
    "releases": [
     [
      "Unemployment Rate",
      "GBP",
      "in line",
      "4.6",
      "4.6"
     ]
    ]
   },
   {
    "absent": null,
    "actual": "4.7",
    "availability": "receipt time not recorded: the release time is the earliest bound",
    "available_utc": "2026-12-15T07:00:00Z",
    "currency": "GBP",
    "event": "Unemployment Rate",
    "forecast": "4.6",
    "kind": "actual",
    "release_utc": "2026-12-15T07:00:00+00:00",
    "revision": "unknown: no later release of this name in the calendar copy",
    "surprise": "down",
    "surprise_reason": "actual 4.7 above forecast 4.6 (lower is better): bad for GBP, so GBPUSD down",
    "time_surprise": "down"
   }
  ],
  "record": "STP-GBPUSD-20261215-0830-4",
  "record_destination": "12869.1",
  "record_invalidation": "12836.6",
  "record_pma": {
   "asof": "2026-12-15T08:45:00+00:00",
   "defining": null,
   "destination_reached": false,
   "evidence_count": 1,
   "movement_status": "not yet observed",
   "observed_beyond_invalidation": false,
   "price": "12843",
   "progress_pips": "-7",
   "remaining_pips": "26.1",
   "scenario": "P:STP-GBPUSD-20261215-0830-4",
   "schema": "pma-scenario-evidence/1",
   "state": "active",
   "verdict": "unresolved"
  },
  "record_reward_to_risk": "3.5",
  "reward_to_risk": null,
  "stop": null,
  "strategy": "slow grind",
  "strategy_pma": null,
  "target": null
 },
 "reference": null,
 "strategy": "slow grind",
 "time": "2026-12-15T08:40:00Z"
}
```
