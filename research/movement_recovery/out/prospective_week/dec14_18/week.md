# Prospective-movement record on the engine's own journal: week 14-18 December 2026

Real engine (trading/engine.py, paper mode) over the stored 5-minute candles from the week's open to 2026-12-18T22:00:00+00:00, every PROSPECTIVE_RECORD_* switch on, against the same week with every switch off. The planner's file is replayed from the approved sequential STP Build 2 replay (261 snapshots), read by the recorder only. Switch set: tests/stp/harness.py LIVE_SWITCHES_20261124 (the live .env is never read). News: this worktree's copy of the calendar (fetch times not given: availability is the release-time bound). PMA: bar-only (a replay of candles), structure events not connected. Momentum and LSR do not run in a replay of candles (tick strategies): their engine path is shown by the functional tests. No result, P&L or authorisation is counted.

**Decision identity: 5 record files, 1796 rows, 18412 fields compared field by field with the field taken out: 0 differ, 0 rows missing on either side (identical).**

Records carrying the field: 333.

## Membership of each idea (owner, 20 December 2026, review item 1)

| strategy | reason | ideas |
|---|---|---|
| EMA pullback | belongs | 17 |
| EMA pullback | destination already reached | 1 |
| EMA pullback | no anticipated movement | 26 |
| EMA pullback | not yet active | 1 |
| breakout | belongs | 9 |
| breakout | no anticipated movement | 3 |
| breakout | not yet active | 2 |
| level reversal | belongs | 18 |
| level reversal | no anticipated movement | 8 |
| level reversal | not yet active | 1 |
| range trade | belongs | 47 |
| range trade | beyond invalidation | 4 |
| range trade | direction only | 3 |
| range trade | no anticipated movement | 40 |
| slow grind | belongs | 62 |
| slow grind | destination already reached | 1 |
| slow grind | no anticipated movement | 39 |
| slow grind | not yet active | 3 |

## Forward R:R state at each idea (review item 3)

| strategy | state | ideas |
|---|---|---|
| EMA pullback | None | 26 |
| EMA pullback | available | 17 |
| EMA pullback | destination reached | 1 |
| EMA pullback | not yet active | 1 |
| breakout | None | 3 |
| breakout | available | 9 |
| breakout | not yet active | 2 |
| level reversal | None | 8 |
| level reversal | available | 18 |
| level reversal | not yet active | 1 |
| range trade | None | 40 |
| range trade | available | 50 |
| range trade | beyond invalidation | 4 |
| slow grind | None | 39 |
| slow grind | available | 62 |
| slow grind | destination reached | 1 |
| slow grind | not yet active | 3 |

## The anticipate-first sequence as recorded, per strategy

One traded idea per strategy (its open record), preferring one that belongs to a movement; then one idea that does not belong, with its reason.

### breakout

**2026-12-17T09:10:00Z breakout buy** (entry 12780.9, allowed None)

1. Structure: dominant_direction BEARISH, condition CORRECTION_ACTIVE, h4_direction BEARISH, daily_structure lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3
2. Anticipated movement: STP-GBPUSD-20261217-0845-9 (belongs) countertrend reversal: DOWN into support, then UP; turning locations 12810.5 structural, 12792.2 structural, 12841.9 structural, 12890.9 structural, 13057.3 structural, 13123.2 structural, 13171.9 structural, 12861.2 structural; projection 12793.7 projection: fibonacci, 12798.9 projection: reversal_extent, 12809.5 projection: fibonacci
3. News: forecast 12-17T12:00 up; actual Interest Rate - vs 4.25: surprise unresolved, available - (scheduled after as_of), absent: not yet released
4. Entry 12780.9, movement invalidation 12772.7, destination 12810.5; R:R planned 11.6, available 3.6 (available); own stop 12770.4, target 12832.4, own R:R 4.9; stop beyond invalidation target beyond destination
5. PMA on the movement: not yet observed (-)
6. Execution and management: opened AB261217091000-2d0f1110, own scenario at the close materialising (progress)

**2026-12-17T12:30:00Z breakout sell** (entry 12747.8, allowed False)

1. Structure: dominant_direction BEARISH, condition CORRECTION_ACTIVE, h4_direction BEARISH, daily_structure lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3
2. Anticipated movement: STP-GBPUSD-20261217-1230-12 (not yet active) corrective reversal: UP into resistance, then DOWN; turning locations 12734.8 structural, 12711.6 structural, 12600 structural, 12660.5 structural; projection -
3. News: forecast 12-17T12:00 up; actual Interest Rate 4 vs 4.25: surprise down, available 2026-12-17T12:00:00Z (receipt time not recorded: the release time is the earliest bound)
4. Entry 12747.8, movement invalidation 12753.3, destination 12734.8; R:R planned 4.6, available None (not yet active); own stop None, target None, own R:R None;  
5. PMA on the movement: awaiting arrival (-)
6. Execution and management: no trade from this idea record

### slow grind

**2026-12-16T03:30:00Z slow grind sell** (entry 12821, allowed None)

1. Structure: dominant_direction BEARISH, condition CORRECTION_ACTIVE, h4_direction BEARISH, daily_structure lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3
2. Anticipated movement: STP-GBPUSD-20261216-0000-3 (belongs) corrective reversal: UP into resistance, then DOWN; turning locations 12813.6 structural, 12831.6 projection, 12810.5 structural, 12750 structural, 12707.1 structural; projection 12831.6 projection: fibonacci+reversal_extent+td_risk, 12823.0 projection: fibonacci, 12817.0 projection: fibonacci+tdst
3. News: forecast 12-16T07:00 up; actual Core Inflation Rate MoM - vs -0.1: surprise unresolved, available - (scheduled after as_of), absent: not yet released; actual Inflation Rate YoY - vs 3.7: surprise unresolved, available - (scheduled after as_of), absent: not yet released
4. Entry 12821, movement invalidation 12852, destination 12813.6; R:R planned 1.8, available 0.2 (available); own stop 12836, target 12721, own R:R 6.7; stop inside invalidation target beyond destination
5. PMA on the movement: materialising (progress)
6. Execution and management: opened AB261216033000-e7b3eb83, own scenario at the close materialising (progress)

**2026-12-15T15:50:00Z slow grind buy** (entry 12837.2, allowed True)

1. Structure: dominant_direction BEARISH, condition CONTINUATION, h4_direction BEARISH, daily_structure lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3
2. Anticipated movement: STP-GBPUSD-20261215-1200-8 (destination already reached) countertrend reversal: DOWN into support, then UP; turning locations 12839.6 structural, 12869.1 structural, 12891.3 structural, 12912.4 structural, 12950 structural, 12984.2 structural, 13010.1 structural, 13057.3 structural; projection -
3. News: forecast 12-15T07:00 in line; actual Unemployment Rate 4.7 vs 4.6: surprise down, available 2026-12-15T07:00:00Z (receipt time not recorded: the release time is the earliest bound)
4. Entry 12837.2, movement invalidation 12810.6, destination 12839.6; R:R planned 3.1, available None (destination reached); own stop None, target None, own R:R None;  
5. PMA on the movement: continuing (progress)
6. Execution and management: no trade from this idea record

### level reversal

**2026-12-18T14:05:00Z level reversal sell** (entry 12794.8, allowed None)

1. Structure: dominant_direction BEARISH, condition CORRECTION_ACTIVE, h4_direction BEARISH, daily_structure lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3
2. Anticipated movement: STP-GBPUSD-20261218-1000-13 (belongs) corrective reversal: UP into resistance, then DOWN; turning locations 12776.2 structural, 12750 structural, 12760.9 structural, 12734.8 structural, 12715.5 structural, 12707.1 structural, 12650 structural; projection -
3. News: none in the calendar copy for that UK day
4. Entry 12794.8, movement invalidation 12806.2, destination 12776.2; R:R planned 1.1, available 1.6 (available); own stop 12810.7, target 12774.8, own R:R 1.3; stop beyond invalidation target beyond destination
5. PMA on the movement: materialising (reclaim)
6. Execution and management: opened AB261218140500-4328ff08, own scenario at the close materialising (progress)

**2026-12-18T08:00:00Z level reversal sell** (entry 12780.3, allowed True)

1. Structure: dominant_direction BEARISH, condition CORRECTION_ACTIVE, h4_direction BEARISH, daily_structure lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3
2. Anticipated movement: STP-GBPUSD-20261218-0800-11 (not yet active) corrective reversal: UP into resistance, then DOWN; turning locations 12750 structural, 12776.2 structural, 12760.9 structural, 12734.8 structural, 12715.5 structural, 12707.1 structural, 12650 structural; projection 12776.9 projection: fibonacci+reversal_extent, 12767.8 projection: fibonacci+tdst, 12751.7 projection: fibonacci
3. News: none in the calendar copy for that UK day
4. Entry 12780.3, movement invalidation 12806.2, destination 12750; R:R planned 3.0, available None (not yet active); own stop None, target None, own R:R None;  
5. PMA on the movement: awaiting arrival (-)
6. Execution and management: no trade from this idea record

### range trade

**2026-12-14T00:55:00Z range trade buy** (entry 12915.6, allowed False)

1. Structure: dominant_direction BEARISH, condition INDETERMINATE, h4_direction BEARISH, daily_structure lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3
2. Anticipated movement: STP-GBPUSD-20261214-0030-6 (direction only) countertrend reversal: DOWN into support, then UP; turning locations 12950 structural, 12965.3 structural, 12990.5 structural, 13035.6 structural, 13062.8 structural, 12976.6 structural, 13005.7 structural, 13018.0 structural; projection 12926.8 projection: reversal_extent+tdst, 12945.0 projection: fibonacci
3. News: none in the calendar copy for that UK day
4. Entry 12915.6, movement invalidation 12914.3, destination 12950; R:R planned 3.4, available 26.5 (available); own stop None, target None, own R:R None;  
5. PMA on the movement: materialising (reclaim)
6. Execution and management: no trade from this idea record

### Momentum

No record in this replay.

### LSR

No record in this replay.

### EMA pullback

**2026-12-16T15:50:00Z EMA pullback sell** (entry 12750.8, allowed None)

1. Structure: dominant_direction BEARISH, condition CONTINUATION, h4_direction BEARISH, daily_structure lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3
2. Anticipated movement: STP-GBPUSD-20261216-1300-11 (belongs) healthy-trend pullback: UP into resistance, then DOWN; turning locations 12750.3 structural, 12810.5 structural, 12766.1 structural, 12734.8 structural, 12707.1 structural; projection -
3. News: forecast 12-16T07:00 up; actual Core Inflation Rate MoM -0.2 vs -0.1: surprise down, available 2026-12-16T07:00:00Z (receipt time not recorded: the release time is the earliest bound); actual Inflation Rate YoY 3.6 vs 3.7: surprise down, available 2026-12-16T07:00:00Z (receipt time not recorded: the release time is the earliest bound)
4. Entry 12750.8, movement invalidation 12816.6, destination 12750.3; R:R planned 21.1, available 0.0 (available); own stop 12762.8, target 12650.8, own R:R 8.3; stop inside invalidation target beyond destination
5. PMA on the movement: awaiting arrival (-)
6. Execution and management: opened AB261216155000-9d743018, own scenario at the close materialising (progress)

**2026-12-14T00:00:00Z EMA pullback sell** (entry 12912.7, allowed False)

1. Structure: dominant_direction BEARISH, condition INDETERMINATE, h4_direction BEARISH, daily_structure lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3
2. Anticipated movement: STP-GBPUSD-20261214-0000-4 (not yet active) countertrend reversal: UP into resistance, then DOWN; turning locations 12900 structural, 12913.8 structural, 12852.5 structural, 12800 structural; projection -
3. News: none in the calendar copy for that UK day
4. Entry 12912.7, movement invalidation 12925.5, destination 12900; R:R planned 7.5, available None (not yet active); own stop None, target None, own R:R None;  
5. PMA on the movement: awaiting arrival (-)
6. Execution and management: no trade from this idea record

### STP structural

No record in this replay.

