# level_reversal

**What it does:** Design 3.6 (owner, 8 November 2026). Takes the triggers of the strategies' own rejection watcher (the same setups as the Bollinger bounce, design 3.3) only at round numbers ending in 00, S2 and R2 (`level_reversal.level_types`, `level_reversal.round_numbers_every_pips`), and only when price went no more than its allowance past the level from the piercing candle to the confirmation candle: 12 pips at R2 and S2, 5 pips at round numbers (`level_reversal.allowance_pips_r2`, `allowance_pips_s2`, `allowance_pips_round_number`; owner, 8 November 2026). Entry when price breaks past the confirmation candle. Its stop is 6 pips beyond that furthest point (`level_reversal.stop_beyond_furthest_pips`; the idea's context `stop_price`, read with `strategies.common.stop_price`), take profit 20 pips (`level_reversal.take_profit_pips`). In every state except consolidation, either way, with no direction rule; new trades 06:00 to 20:30 UK, not in big-news windows, closed 15 minutes before big news and at 20:30 UK; one at a time; no close on a rejection at a level. The choices the rules leave open are listed in `strategy.py`.

**Recovery switches (owner, 20 December 2026; each off if left out; `docs/SETTINGS.md`):**
- `LEVEL_REVERSAL_HOURLY_STRUCTURE`: no 5-minute state table in any regime (L1(a)); rule 3's "against the trend" from the Market Context hourly layer's movement direction (L2(a); `strategies/common.py` `level_reversal_hourly_movement`).
- `LEVEL_REVERSAL_SIDE_CHECK`: the 16 November 2026 side check (51e1960) restored: a level counts for a sell only if the piercing candle opened at or below it, for a buy only if at or above it; opening on the level counts both ways.
- `LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE`: in an hourly range whose latest edge event is not at its boundary, its own level's zone is positioned by the A-2 band instead of being refused (`analyser/regime.py` `own_level_band`); its refusals carry the limit `LEVEL_REVERSAL_CHASE_LIMIT_KEPT` keeps.
- `LEVEL_REVERSAL_OWN_LEVEL_REACH` (not yet approved): only with the switch above, RT-3's reach rule for the own level's zone.

The level set stays S2, R2 and 00 (the 13 November pivot, two-at-once and pivot take profit were withdrawn on 15 November, b5ca37a). No trigger expiry and no distance limit.

**What it must never do:** Never send orders itself; its ideas go through the checks in `strategies/common.py` first.
