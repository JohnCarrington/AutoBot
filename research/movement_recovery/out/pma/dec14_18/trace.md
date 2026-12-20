# PMA trace of sequential STP decisions: dec14_18

Window 2026-12-13T22:00:00+00:00 – 2026-12-18T22:00:00+00:00; M5 bars with recorded ticks: 1301 (including the 7-day warm-up). Frozen watcher sha256 8b7f9292…, K=1.

PMA verdict for each scenario the decision rests on (P: = the plan's own scenario, M: = the movement's scenario), read before the decision's tick. **SUP** supported, **CON** contradicted, unres unresolved. Evidence tags: T tick-derived (not independently validated, validation B pending), B bar-only (no recorded ticks), C frozen watcher at the M5 close (validation C for frame legs; scenario use not validated), F foundation M5 swing structure, X hourly range reading (context). Context 1d/4h/1h = the shared observer's premise_evidence for the decision's direction (S/C/U), not part of the PMA verdict. Trace only: no STP rule is changed and nothing here counts as a trade.

## 2026-12-13

| time UTC | STP decision | dir | scenario | PMA | defining evidence | last contradicting | progress / remaining pips | 1d/4h/1h | detail |
|---|---|---|---|---|---|---|---|---|---|
| 22:05:03 | issue | SELL | P:2205-1 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 22:05:03 | issue | BUY | P:2205-2 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 23:15:03 | issue | BUY | P:2315-3 | unres (awaiti) | – | – | – / – | C/C/U |  |

Keeps (15-minute and hourly evaluations that kept a plan current), PMA verdict of the plan's own scenario at each keep:

| plan | supported | contradicted | unresolved |
|---|---|---|---|
| P:2205-1 | 0 | 2 | 1 |
| P:2205-2 | 0 | 0 | 1 |
| P:2315-3 | 1 | 0 | 0 |

## 2026-12-14

| time UTC | STP decision | dir | scenario | PMA | defining evidence | last contradicting | progress / remaining pips | 1d/4h/1h | detail |
|---|---|---|---|---|---|---|---|---|---|
| 00:00:03 | issue | SELL | P:0000-4 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 00:00:03 | issue | BUY | P:0000-5 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 00:30:03 | issue | BUY | P:0030-6 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 04:30:03 | issue | BUY | P:0430-7 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 07:02:30 | STP entry | SELL | P:0000-4 | **CON** (active) | deterioration_held_at_m5_close 06:45:00 [C] | deterioration_held_at_m5_close 06:45:00 [C] | 2.8 / 14.5 | S/S/U | at 12918.5 (STP-GBPUSD-20261214-0000-4#t1.v5) |
| 07:02:30 | STP entry | SELL | M:0000-4@070230 | unres (active) | – | – | – / – | S/S/U | at 12918.5 (STP-GBPUSD-20261214-0000-4#t1.v5) |
| 07:02:30 | movement initiated (initial selection) | SELL | P:0000-4 | **CON** (active) | deterioration_held_at_m5_close 06:45:00 [C] | deterioration_held_at_m5_close 06:45:00 [C] | 2.8 / 14.5 | S/S/U | zone ['12917.3', '12922.5'] primary 12900 break 12925.5 |
| 07:02:30 | movement initiated (initial selection) | SELL | M:0000-4@070230 | unres (active) | – | – | – / – | S/S/U | zone ['12917.3', '12922.5'] primary 12900 break 12925.5 |
| 07:27:30 | STP exit: half close | SELL | P:0000-4 | **SUP** (active) | m5_structure_aligned 07:20:00 [F] | deterioration_held_at_m5_close 06:45:00 [C] | 7.5 / 9.8 | S/S/U | 12901.9 (its projected intermediate part target (13.2 pips; 0.3333 of  |
| 07:27:30 | STP exit: half close | SELL | M:0000-4@070230 | **SUP** (active) | progress 07:25:00 [B] | – | 8.7 / 9.8 | S/S/U | 12901.9 (its projected intermediate part target (13.2 pips; 0.3333 of  |
| 07:32:30 | STP exit: close | SELL | P:0000-4 | **SUP** (active) | progress 07:30:00 [B] | deterioration_held_at_m5_close 06:45:00 [C] | 12.0 / 5.3 | S/S/U | 12901.4 (its take profit destination (18.5 pips) reached on the chart' |
| 07:32:30 | STP exit: close | SELL | M:0000-4@070230 | **SUP** (active) | progress 07:30:00 [B] | – | 13.2 / 5.3 | S/S/U | 12901.4 (its take profit destination (18.5 pips) reached on the chart' |
| 07:35:00 | at destination | down | M:0000-4@070230 | **SUP** (active) | progress 07:35:00 [B] | – | 17.1 / 1.4 | – | the origin COMPLETED (primary reached): a target, not a reversal; M co |
| 07:35:00 | at destination | down | P:0000-4 | **SUP** (active) | progress 07:35:00 [B] | deterioration_held_at_m5_close 06:45:00 [C] | 15.9 / 1.4 | – | the origin COMPLETED (primary reached): a target, not a reversal; M co |
| 12:00:03 | issue | BUY | P:1200-8 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 12:18:05 | STP entry | BUY | P:1200-8 | unres (active) | m5_structure_mixed 12:15:00 [F] | deterioration_swing 12:15:00 [F] | -0.7 / 22.1 | C/C/U | at 12869.9 (STP-GBPUSD-20261214-1200-8#t1) |
| 12:18:05 | movement concluded by terminal arrival at -1200-8 | SELL | M:0000-4@070230 | unres (active) | m5_structure_mixed 12:15:00 [F] | emerging_opposite_move 11:05:00 [F] | 49.3 / -30.8 | S/S/U | tick 12:18:05.373 |
| 12:18:05 | movement concluded by terminal arrival at -1200-8 | SELL | P:1200-8 | unres (active) | m5_structure_mixed 12:15:00 [F] | deterioration_swing 12:15:00 [F] | -0.7 / 22.1 | S/S/U | tick 12:18:05.373 |
| 12:18:05 | movement initiated (terminal arrival) | BUY | P:1200-8 | unres (active) | m5_structure_mixed 12:15:00 [F] | deterioration_swing 12:15:00 [F] | -0.7 / 22.1 | C/C/U | zone ['12861.2', '12869.9'] primary 12891.3 break 12858.2 |
| 13:52:11 | STP exit: half close | BUY | P:1200-8 | **SUP** (active) | progress 13:50:00 [T] | failed_extension 13:10:00 [F] | 14.2 / 7.2 | C/C/U | 12884.3 (its projected intermediate part target (14.2 pips; 0.3333 of  |
| 13:52:11 | STP exit: half close | BUY | M:1200-8@121805 | **SUP** (active) | progress 13:50:00 [T] | failed_extension 13:10:00 [F] | 15.7 / 7.2 | C/C/U | 12884.3 (its projected intermediate part target (14.2 pips; 0.3333 of  |
| 14:15:43 | STP exit: half close | BUY | P:1200-8 | **SUP** (active) | progress 14:15:00 [T] | failed_extension 13:10:00 [F] | 20.7 / 0.7 | C/C/U | 12891.3 (its primary part target (21.4 pips; 0.3333 of the trade)) |
| 14:15:43 | STP exit: half close | BUY | M:1200-8@121805 | **SUP** (active) | progress 14:15:00 [T] | failed_extension 13:10:00 [F] | 22.2 / 0.7 | C/C/U | 12891.3 (its primary part target (21.4 pips; 0.3333 of the trade)) |
| 14:20:00 | at destination | up | M:1200-8@121805 | unres (active) | consolidation 14:20:00 [X] | failed_extension 13:10:00 [F] | 20.1 / 2.8 | – | the origin COMPLETED (primary reached): a target, not a reversal; M co |
| 14:20:00 | at destination | up | P:1200-8 | unres (active) | consolidation 14:20:00 [X] | failed_extension 13:10:00 [F] | 18.6 / 2.8 | – | the origin COMPLETED (primary reached): a target, not a reversal; M co |
| 14:38:38 | STP exit: stopped by IG | BUY | P:1200-8 | **CON** (active) | deterioration 14:36:57 [T] | deterioration 14:36:57 [T] | -0.4 / 21.8 | C/C/U | 12869.6 (the stop at IG (trailed to 12869.9)) |
| 14:38:38 | STP exit: stopped by IG | BUY | M:1200-8@121805 | **CON** (active) | deterioration 14:36:57 [T] | deterioration 14:36:57 [T] | 1.1 / 21.8 | C/C/U | 12869.6 (the stop at IG (trailed to 12869.9)) |
| 15:45:03 | issue | SELL | P:1545-9 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 16:00:00 | break pending | BUY | M:1200-8@121805 | **CON** (active) | failed_extension 16:00:00 [F] | failed_extension 16:00:00 [F] | -10.9 / 33.8 | C/C/U | 12857.5 |
| 16:00:00 | break pending | BUY | P:1200-8 | **CON** (active) | failed_extension 16:00:00 [F] | failed_extension 16:00:00 [F] | -12.4 / 33.8 | C/C/U | 12857.5 |
| 16:00:03 | issue | SELL | P:1600-10 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 16:00:03 | issue | BUY | P:1600-11 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 19:00:00 | invalidated | BUY | M:1200-8@121805 | **CON** (active) | failed_extension 18:35:00 [F] | failed_extension 18:35:00 [F] | -18.6 / 41.5 | C/C/U | 12849.8 |
| 19:00:00 | invalidated | BUY | P:1200-8 | **CON** (active) | failed_extension 18:35:00 [F] | failed_extension 18:35:00 [F] | -20.1 / 41.5 | C/C/U | 12849.8 |
| 21:00:03 | issue | BUY | P:2100-12 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 22:05:03 | issue | BUY | P:2205-1 | unres (awaiti) | – | – | – / – | C/C/U |  |

Keeps (15-minute and hourly evaluations that kept a plan current), PMA verdict of the plan's own scenario at each keep:

| plan | supported | contradicted | unresolved |
|---|---|---|---|
| P:0000-4 | 6 | 8 | 4 |
| P:0000-5 | 0 | 0 | 1 |
| P:0030-6 | 0 | 1 | 0 |
| P:0430-7 | 0 | 0 | 1 |
| P:1200-8 | 2 | 1 | 2 |
| P:1600-10 | 0 | 0 | 1 |
| P:1600-11 | 3 | 1 | 2 |
| P:2100-12 | 0 | 0 | 1 |
| P:2205-1 | 2 | 1 | 0 |

## 2026-12-15

| time UTC | STP decision | dir | scenario | PMA | defining evidence | last contradicting | progress / remaining pips | 1d/4h/1h | detail |
|---|---|---|---|---|---|---|---|---|---|
| 00:00:03 | issue | BUY | P:0000-2 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 08:00:03 | issue | BUY | P:0800-3 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 08:30:03 | issue | BUY | P:0830-4 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 10:00:03 | issue | BUY | P:1000-5 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 11:00:03 | issue | SELL | P:1100-6 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 11:00:03 | issue | BUY | P:1100-7 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 12:00:03 | issue | BUY | P:1200-8 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 16:00:03 | issue | BUY | P:1600-9 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 18:00:03 | issue | SELL | P:1800-10 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 18:00:03 | issue | BUY | P:1800-11 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 19:00:00 | STP entry | BUY | P:1600-9 | **SUP** (active) | reclaim 19:00:00 [T] | deterioration_held_at_m5_close 18:55:00 [C] | -1.8 / 20.9 | C/C/U | at 12849.6 (STP-GBPUSD-20261215-1600-9#t1.v2) |
| 19:00:00 | movement initiated (initial selection) | BUY | P:1600-9 | **SUP** (active) | reclaim 19:00:00 [T] | deterioration_held_at_m5_close 18:55:00 [C] | -1.8 / 20.9 | C/C/U | zone ['12839.6', '12850'] primary 12852.5 break 12836.6 |
| 19:15:00 | STP exit: stopped by IG | BUY | P:1600-9 | **CON** (active) | deterioration_held_at_m5_close 19:05:00 [C] | deterioration_held_at_m5_close 19:05:00 [C] | -1.3 / 20.4 | C/C/U | 12848.6 (the stop at IG (trailed to 12849.6)) |
| 19:15:00 | STP exit: stopped by IG | BUY | M:1600-9@190000 | **SUP** (active) | progress 19:15:00 [T] | – | 0.6 / 3.8 | C/C/U | 12848.6 (the stop at IG (trailed to 12849.6)) |
| 19:19:53 | STP exit: half close | BUY | P:1600-9 | **CON** (active) | deterioration_held_at_m5_close 19:05:00 [C] | deterioration_held_at_m5_close 19:05:00 [C] | 2.4 / 16.7 | C/C/U | 12852.5 (its half-close target (the rest to its take profit)) |
| 19:19:53 | STP exit: half close | BUY | M:1600-9@190000 | **SUP** (active) | destination_reached 19:19:53 [T] | – | 4.3 / 0.1 | C/C/U | 12852.5 (its half-close target (the rest to its take profit)) |
| 19:20:00 | at destination | up | M:1600-9@190000 | **SUP** (active) | progress 19:20:00 [T] | – | 4.8 / -0.4 | – | the origin COMPLETED (primary reached): a target, not a reversal; M co |
| 19:20:00 | at destination | up | P:1600-9 | **CON** (active) | deterioration_held_at_m5_close 19:05:00 [C] | deterioration_held_at_m5_close 19:05:00 [C] | 2.9 / 16.2 | – | the origin COMPLETED (primary reached): a target, not a reversal; M co |
| 20:00:03 | issue | BUY | P:2000-12 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 22:05:03 | issue | SELL | P:2205-1 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 22:05:03 | issue | BUY | P:2205-2 | unres (awaiti) | – | – | – / – | C/C/U |  |

Keeps (15-minute and hourly evaluations that kept a plan current), PMA verdict of the plan's own scenario at each keep:

| plan | supported | contradicted | unresolved |
|---|---|---|---|
| P:0000-2 | 7 | 4 | 1 |
| P:0800-3 | 0 | 0 | 2 |
| P:0830-4 | 1 | 0 | 0 |
| P:1000-5 | 0 | 1 | 1 |
| P:1100-6 | 0 | 0 | 1 |
| P:1100-7 | 0 | 0 | 1 |
| P:1200-8 | 6 | 3 | 2 |
| P:1600-9 | 3 | 1 | 1 |
| P:1800-10 | 0 | 1 | 0 |
| P:1800-11 | 1 | 0 | 0 |
| P:2000-12 | 1 | 2 | 0 |
| P:2205-1 | 0 | 0 | 1 |
| P:2205-2 | 0 | 0 | 1 |

## 2026-12-16

| time UTC | STP decision | dir | scenario | PMA | defining evidence | last contradicting | progress / remaining pips | 1d/4h/1h | detail |
|---|---|---|---|---|---|---|---|---|---|
| 00:00:03 | issue | SELL | P:0000-3 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 00:00:03 | issue | BUY | P:0000-4 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 00:15:03 | issue | BUY | P:0015-5 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 01:00:03 | issue | BUY | P:0100-6 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 02:00:03 | issue | BUY | P:0200-7 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 04:00:03 | issue | BUY | P:0400-8 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 06:00:04 | STP entry | BUY | P:0400-8 | **CON** (active) | deterioration_held_at_m5_close 06:00:00 [C] | deterioration_held_at_m5_close 06:00:00 [C] | -1.6 / 26.5 | C/C/U | at 12813.6 (STP-GBPUSD-20261216-0400-8#t1) |
| 06:00:04 | movement initiated (initial selection) | BUY | P:0400-8 | **CON** (active) | deterioration_held_at_m5_close 06:00:00 [C] | deterioration_held_at_m5_close 06:00:00 [C] | -1.6 / 26.5 | C/C/U | zone ['12812', '12813.6'] primary 12838.5 break 12809 |
| 06:45:01 | STP exit: forced close | BUY | P:0400-8 | **CON** (active) | deterioration 06:35:00 [T] | deterioration 06:35:00 [T] | -0.1 / 25.0 | C/C/U | 12813.7 (closed 15 minutes before big news) |
| 06:45:01 | STP exit: forced close | BUY | M:0400-8@060004 | **CON** (active) | deterioration 06:35:00 [T] | deterioration 06:35:00 [T] | 1.4 / 25.0 | C/C/U | 12813.7 (closed 15 minutes before big news) |
| 07:00:00 | break pending | BUY | M:0400-8@060004 | **CON** (active) | invalidation_held_at_m5_close 07:00:00 [T] | invalidation_held_at_m5_close 07:00:00 [T] | -4.9 / 31.3 | C/C/U | 12807.2 |
| 07:00:00 | break pending | BUY | P:0400-8 | **CON** (active) | invalidation_held_at_m5_close 07:00:00 [T] | invalidation_held_at_m5_close 07:00:00 [T] | -6.4 / 31.3 | C/C/U | 12807.2 |
| 09:00:03 | issue | BUY | P:0900-9 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 10:00:00 | invalidated | BUY | M:0400-8@060004 | unres (active) | m5_structure_mixed 09:50:00 [F] | deterioration_swing 09:50:00 [F] | -31.3 / 57.7 | C/C/U | 12780.8 |
| 10:00:00 | invalidated | BUY | P:0400-8 | unres (active) | m5_structure_mixed 09:50:00 [F] | deterioration_swing 09:50:00 [F] | -32.8 / 57.7 | C/C/U | 12780.8 |
| 10:52:50 | STP entry | BUY | P:0900-9 | **CON** (active) | deterioration_held_at_m5_close 10:35:00 [C] | deterioration_held_at_m5_close 10:35:00 [C] | -3.2 / 50.1 | C/C/U | at 12762.3 (STP-GBPUSD-20261216-0900-9#t1) |
| 10:52:50 | movement initiated (initial selection) | BUY | P:0900-9 | **CON** (active) | deterioration_held_at_m5_close 10:35:00 [C] | deterioration_held_at_m5_close 10:35:00 [C] | -3.2 / 50.1 | C/C/U | zone ['12760.7', '12762.3'] primary 12811.3 break 12757.7 |
| 11:50:00 | STP exit: stopped by IG | BUY | P:0900-9 | unres (active) | m5_structure_mixed 11:35:00 [F] | emerging_opposite_move 11:20:00 [F] | -0.9 / 47.8 | C/C/U | 12754.0 (the stop at IG) |
| 11:50:00 | STP exit: stopped by IG | BUY | M:0900-9@105250 | unres (active) | m5_structure_mixed 11:35:00 [F] | emerging_opposite_move 11:20:00 [F] | 2.7 / 47.8 | C/C/U | 12754.0 (the stop at IG) |
| 12:00:01 | break pending | BUY | M:0900-9@105250 | **CON** (active) | invalidation_held_at_m5_close 11:55:00 [T] | invalidation_held_at_m5_close 11:55:00 [T] | -9.7 / 60.2 | C/C/U | 12751.1 |
| 12:00:01 | break pending | BUY | P:0900-9 | **CON** (active) | invalidation_held_at_m5_close 11:55:00 [T] | invalidation_held_at_m5_close 11:55:00 [T] | -13.3 / 60.2 | C/C/U | 12751.1 |
| 12:00:03 | issue | BUY | P:1200-10 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 13:00:00 | break restored | BUY | M:0900-9@105250 | **SUP** (active) | reclaim 13:00:00 [T] | invalidation_breach 12:57:33 [T] | 0.2 / 50.3 | C/C/U | 12761 |
| 13:00:00 | break restored | BUY | P:0900-9 | **SUP** (active) | reclaim 13:00:00 [T] | invalidation_breach 12:57:19 [T] | -3.4 / 50.3 | C/C/U | 12761 |
| 13:00:03 | issue | SELL | P:1300-11 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 16:00:00 | break pending | BUY | M:0900-9@105250 | unres (active) | consolidation 16:00:00 [X] | emerging_opposite_move 15:50:00 [F] | -21.7 / 72.2 | C/C/U | 12739.1 |
| 16:00:00 | break pending | BUY | P:0900-9 | unres (active) | consolidation 16:00:00 [X] | emerging_opposite_move 15:50:00 [F] | -25.3 / 72.2 | C/C/U | 12739.1 |
| 16:00:03 | issue | SELL | P:1600-12 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 16:15:03 | issue | BUY | P:1615-13 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 17:15:03 | issue | BUY | P:1715-14 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 19:00:00 | invalidated | BUY | M:0900-9@105250 | **CON** (active) | deterioration_held_at_m5_close 17:55:00 [C] | deterioration_held_at_m5_close 17:55:00 [C] | -18.0 / 68.5 | C/C/C | 12742.8 |
| 19:00:00 | invalidated | BUY | P:0900-9 | **CON** (active) | deterioration_held_at_m5_close 17:55:00 [C] | deterioration_held_at_m5_close 17:55:00 [C] | -21.6 / 68.5 | C/C/C | 12742.8 |
| 20:00:03 | issue | BUY | P:2000-15 | unres (awaiti) | – | – | – / – | C/C/C |  |
| 20:35:00 | issue | SELL | P:2030-16 | unres (awaiti) | – | – | – / – | U/U/U |  |
| 21:00:03 | issue | SELL | P:2100-17 | unres (awaiti) | – | – | – / – | S/S/S |  |
| 22:10:00 | issue | SELL | P:2205-1 | unres (awaiti) | – | – | – / – | U/U/U |  |
| 22:10:00 | issue | BUY | P:2205-2 | unres (awaiti) | – | – | – / – | U/U/U |  |
| 23:15:26 | issue | SELL | P:2315-3 | unres (awaiti) | – | – | – / – | S/S/S |  |
| 23:15:26 | issue | BUY | P:2315-4 | unres (awaiti) | – | – | – / – | C/C/C |  |

Keeps (15-minute and hourly evaluations that kept a plan current), PMA verdict of the plan's own scenario at each keep:

| plan | supported | contradicted | unresolved |
|---|---|---|---|
| P:0000-3 | 7 | 0 | 2 |
| P:0000-4 | 0 | 0 | 1 |
| P:0015-5 | 0 | 0 | 1 |
| P:0100-6 | 0 | 0 | 1 |
| P:0200-7 | 0 | 0 | 1 |
| P:0400-8 | 2 | 2 | 1 |
| P:0900-9 | 3 | 1 | 2 |
| P:1200-10 | 2 | 3 | 0 |
| P:1300-11 | 0 | 0 | 1 |
| P:1600-12 | 0 | 0 | 1 |
| P:1615-13 | 1 | 1 | 1 |
| P:1715-14 | 5 | 1 | 1 |
| P:2030-16 | 0 | 0 | 1 |
| P:2100-17 | 0 | 0 | 1 |
| P:2205-1 | 0 | 0 | 1 |
| P:2205-2 | 0 | 0 | 1 |
| P:2315-3 | 0 | 0 | 1 |
| P:2315-4 | 0 | 0 | 1 |

## 2026-12-17

| time UTC | STP decision | dir | scenario | PMA | defining evidence | last contradicting | progress / remaining pips | 1d/4h/1h | detail |
|---|---|---|---|---|---|---|---|---|---|
| 00:00:03 | issue | SELL | P:0000-5 | unres (awaiti) | – | – | – / – | S/S/S |  |
| 00:00:03 | issue | BUY | P:0000-6 | unres (awaiti) | – | – | – / – | C/C/C |  |
| 01:45:03 | issue | SELL | P:0145-7 | unres (awaiti) | – | – | – / – | S/S/S |  |
| 02:00:03 | issue | BUY | P:0200-8 | unres (awaiti) | – | – | – / – | C/C/S |  |
| 08:35:11 | STP entry | SELL | P:0145-7 | unres (awaiti) | – | – | 1.6 / 13.2 | S/S/C | at 12774.2 (STP-GBPUSD-20261217-0145-7#t2.v2) |
| 08:35:11 | movement initiated (initial selection) | SELL | P:0145-7 | unres (awaiti) | – | – | 1.6 / 13.2 | S/S/C | zone ['12774.2', '12776.2'] primary 12750.3 break 12779.2 |
| 08:37:55 | STP exit: stopped by IG | SELL | P:0145-7 | **CON** (active) | invalidation_breach 08:37:54 [T] | invalidation_breach 08:37:54 [T] | -5.7 / 20.5 | S/S/C | 12783.1 (the stop at IG) |
| 08:37:55 | STP exit: stopped by IG | SELL | M:0145-7@083511 | **CON** (active) | invalidation_breach 08:37:54 [T] | invalidation_breach 08:37:54 [T] | -7.2 / 31.1 | S/S/C | 12783.1 (the stop at IG) |
| 08:45:03 | issue | BUY | P:0845-9 | unres (awaiti) | – | – | – / – | C/C/S |  |
| 09:00:00 | break pending | SELL | M:0145-7@083511 | **CON** (active) | invalidation_held_at_m5_close 09:00:00 [T] | invalidation_held_at_m5_close 09:00:00 [T] | -7.0 / 30.9 | S/S/C | 12781.2 |
| 09:00:00 | break pending | SELL | P:0145-7 | **CON** (active) | invalidation_held_at_m5_close 09:00:00 [T] | invalidation_held_at_m5_close 09:00:00 [T] | -5.5 / 20.3 | S/S/C | 12781.2 |
| 09:30:03 | issue | SELL | P:0930-10 | unres (awaiti) | – | – | – / – | S/S/C |  |
| 12:00:00 | invalidated | SELL | M:0145-7@083511 | unres (active) | consolidation 12:00:00 [X] | deterioration_swing 11:55:00 [F] | -7.1 / 31.0 | S/S/C | 12781.3 |
| 12:00:00 | invalidated | SELL | P:0145-7 | unres (active) | consolidation 12:00:00 [X] | deterioration_swing 11:55:00 [F] | -5.6 / 20.4 | S/S/C | 12781.3 |
| 12:00:03 | issue | SELL | P:1200-11 | unres (awaiti) | – | – | – / – | S/S/S |  |
| 12:30:03 | issue | SELL | P:1230-12 | unres (awaiti) | – | – | – / – | S/S/S |  |
| 12:30:03 | issue | BUY | P:1230-13 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 14:30:03 | issue | SELL | P:1430-14 | unres (awaiti) | – | – | – / – | S/S/S |  |
| 14:30:03 | issue | BUY | P:1430-15 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 16:00:03 | issue | BUY | P:1600-16 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 16:45:03 | issue | BUY | P:1645-17 | unres (awaiti) | – | – | – / – | C/C/S |  |
| 20:00:03 | issue | BUY | P:2000-18 | unres (awaiti) | – | – | – / – | C/C/S |  |
| 21:00:03 | issue | BUY | P:2100-19 | unres (awaiti) | – | – | – / – | C/C/S |  |
| 22:15:00 | issue | BUY | P:2205-1 | unres (awaiti) | – | – | – / – | U/U/U |  |
| 22:45:03 | issue | SELL | P:2245-2 | unres (awaiti) | – | – | – / – | S/S/S |  |
| 22:45:03 | issue | BUY | P:2245-3 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 23:15:03 | issue | SELL | P:2315-4 | unres (awaiti) | – | – | – / – | S/S/C |  |
| 23:45:04 | issue | BUY | P:2345-5 | unres (awaiti) | – | – | – / – | C/C/S |  |

Keeps (15-minute and hourly evaluations that kept a plan current), PMA verdict of the plan's own scenario at each keep:

| plan | supported | contradicted | unresolved |
|---|---|---|---|
| P:0000-5 | 0 | 2 | 1 |
| P:0000-6 | 4 | 0 | 0 |
| P:0145-7 | 1 | 1 | 2 |
| P:0200-8 | 0 | 0 | 1 |
| P:0845-9 | 3 | 1 | 2 |
| P:0930-10 | 1 | 0 | 1 |
| P:1200-11 | 0 | 0 | 1 |
| P:1230-12 | 2 | 0 | 0 |
| P:1230-13 | 2 | 0 | 0 |
| P:1430-14 | 1 | 1 | 1 |
| P:1430-15 | 2 | 0 | 1 |
| P:1600-16 | 3 | 0 | 1 |
| P:1645-17 | 3 | 1 | 1 |
| P:2000-18 | 0 | 0 | 1 |
| P:2100-19 | 0 | 0 | 1 |
| P:2205-1 | 4 | 0 | 0 |
| P:2315-4 | 0 | 0 | 2 |

## 2026-12-18

| time UTC | STP decision | dir | scenario | PMA | defining evidence | last contradicting | progress / remaining pips | 1d/4h/1h | detail |
|---|---|---|---|---|---|---|---|---|---|
| 00:00:03 | issue | SELL | P:0000-6 | unres (awaiti) | – | – | – / – | S/S/C |  |
| 00:00:03 | issue | BUY | P:0000-7 | unres (awaiti) | – | – | – / – | C/C/S |  |
| 01:00:03 | issue | BUY | P:0100-8 | unres (awaiti) | – | – | – / – | C/C/S |  |
| 06:00:06 | issue | SELL | P:0600-9 | unres (awaiti) | – | – | – / – | S/S/C |  |
| 06:12:07 | STP entry | SELL | P:0600-9 | unres (awaiti) | – | – | 0.4 / 9.5 | S/S/C | at 12810.8 (STP-GBPUSD-20261218-0600-9#t1) |
| 06:12:07 | movement initiated (initial selection) | SELL | P:0600-9 | unres (awaiti) | – | – | 0.4 / 9.5 | S/S/C | zone ['12810.5', '12817.2'] primary 12800.6 break 12820.2 |
| 06:45:03 | issue | BUY | P:0645-10 | unres (awaiti) | – | – | – / – | C/C/S |  |
| 07:22:47 | STP exit: half close | SELL | P:0600-9 | **SUP** (active) | progress 07:20:00 [T] | deterioration 06:48:47 [T] | 9.8 / 0.1 | S/S/C | 12802.1 (its half-close target (the rest to its take profit) reached o |
| 07:22:47 | STP exit: half close | SELL | M:0600-9@061207 | **SUP** (active) | progress 07:20:00 [T] | deterioration 06:48:47 [T] | 10.1 / 0.1 | S/S/C | 12802.1 (its half-close target (the rest to its take profit) reached o |
| 07:25:00 | at destination | down | M:0600-9@061207 | **SUP** (active) | protection_held 07:25:00 [F] | deterioration 06:48:47 [T] | 12.0 / -1.8 | – | the origin COMPLETED (primary reached): a target, not a reversal; M co |
| 07:25:00 | at destination | down | P:0600-9 | **SUP** (active) | protection_held 07:25:00 [F] | deterioration 06:48:47 [T] | 11.7 / -1.8 | – | the origin COMPLETED (primary reached): a target, not a reversal; M co |
| 08:00:03 | issue | SELL | P:0800-11 | unres (awaiti) | – | – | – / – | S/S/C |  |
| 08:15:03 | issue | BUY | P:0815-12 | unres (awaiti) | – | – | – / – | C/C/S |  |
| 09:01:04 | STP entry | BUY | P:0815-12 | unres (active) | – | – | -1.3 / 33.1 | C/C/S | at 12778.7 (STP-GBPUSD-20261218-0815-12#t1) |
| 09:01:04 | completion close | SELL | P:0600-9 | unres (active) | m5_structure_mixed 08:40:00 [F] | failed_extension 08:40:00 [F] | 33.1 / -23.2 | S/S/C | 12778.7 (terminal arrival at STP-GBPUSD-20261218-0815-12) |
| 09:01:04 | completion close | SELL | M:0600-9@061207 | unres (active) | m5_structure_mixed 08:40:00 [F] | failed_extension 08:40:00 [F] | 33.4 / -23.2 | S/S/C | 12778.7 (terminal arrival at STP-GBPUSD-20261218-0815-12) |
| 09:01:04 | movement concluded by terminal arrival at 0815-12 | SELL | M:0600-9@061207 | unres (active) | m5_structure_mixed 08:40:00 [F] | failed_extension 08:40:00 [F] | 33.4 / -23.2 | S/S/C | tick 09:01:04.580 |
| 09:01:04 | movement concluded by terminal arrival at 0815-12 | SELL | P:0815-12 | unres (active) | – | – | -1.3 / 33.1 | S/S/C | tick 09:01:04.580 |
| 09:01:04 | movement initiated (terminal arrival) | BUY | P:0815-12 | unres (active) | – | – | -1.3 / 33.1 | C/C/S | zone ['12767.6', '12778.7'] primary 12810.5 break 12764.6 |
| 09:01:04 | STP exit: close | SELL | P:0600-9 | unres (active) | m5_structure_mixed 08:40:00 [F] | failed_extension 08:40:00 [F] | 33.1 / -23.2 | S/S/C | 12778.7 (completion of movement STP-GBPUSD-20261218-0600-9: terminal a |
| 09:01:04 | STP exit: close | SELL | M:0600-9@061207 | unres (ended) | m5_structure_mixed 08:40:00 [F] | failed_extension 08:40:00 [F] | 33.4 / -23.2 | S/S/C | 12778.7 (completion of movement STP-GBPUSD-20261218-0600-9: terminal a |
| 10:00:03 | issue | SELL | P:1000-13 | unres (awaiti) | – | – | – / – | S/S/C |  |
| 10:00:03 | issue | BUY | P:1000-14 | unres (awaiti) | – | – | – / – | C/C/S |  |
| 10:14:11 | STP exit: stopped by IG | BUY | P:0815-12 | **CON** (active) | deterioration 10:11:15 [T] | deterioration 10:11:15 [T] | -0.2 / 32.0 | C/C/S | 12778.6 (the stop at IG (trailed to 12778.7)) |
| 10:14:11 | STP exit: stopped by IG | BUY | M:0815-12@090104 | **CON** (active) | deterioration 10:11:15 [T] | deterioration 10:11:15 [T] | 1.3 / 32.0 | C/C/S | 12778.6 (the stop at IG (trailed to 12778.7)) |
| 14:00:00 | STP entry | SELL | P:1000-13 | **CON** (active) | emerging_opposite_move 13:55:00 [F] | emerging_opposite_move 13:55:00 [F] | -8.2 / 24.0 | S/S/C | at 12800.3 (STP-GBPUSD-20261218-1000-13#t1) |
| 14:00:00 | movement concluded by failed passage at 1000-13 | BUY | M:0815-12@090104 | **SUP** (active) | m5_structure_aligned 13:55:00 [F] | emerging_opposite_move 13:15:00 [F] | 23.0 / 10.3 | C/C/S | candle 13:00-14:00 extreme 12809.2 close 12800.2 edge 12803.2 F1=True  |
| 14:00:00 | movement concluded by failed passage at 1000-13 | BUY | P:1000-13 | **CON** (active) | emerging_opposite_move 13:55:00 [F] | emerging_opposite_move 13:55:00 [F] | -8.2 / 24.0 | C/C/S | candle 13:00-14:00 extreme 12809.2 close 12800.2 edge 12803.2 F1=True  |
| 14:00:00 | movement initiated (failed passage) | SELL | P:1000-13 | **CON** (active) | emerging_opposite_move 13:55:00 [F] | emerging_opposite_move 13:55:00 [F] | -8.2 / 24.0 | S/S/C | zone ['12792.2', '12803.2'] primary 12776.2 break 12806.2 |
| 14:38:23 | STP entry | BUY | P:0815-12 | **CON** (active) | deterioration_held_at_m5_close 14:35:00 [C] | deterioration_held_at_m5_close 14:35:00 [C] | -1.3 / 33.1 | C/C/S | at 12778.7 (STP-GBPUSD-20261218-0815-12#t2) |
| 14:38:23 | completion close | SELL | P:1000-13 | unres (active) | m5_structure_mixed 14:30:00 [F] | deterioration_swing 14:05:00 [F] | 14.6 / 1.2 | S/S/C | 12778.7 (terminal arrival at STP-GBPUSD-20261218-0815-12) |
| 14:38:23 | completion close | SELL | M:1000-13@140000 | **SUP** (active) | progress 14:35:00 [T] | deterioration_swing 14:05:00 [F] | 22.8 / 1.2 | S/S/C | 12778.7 (terminal arrival at STP-GBPUSD-20261218-0815-12) |
| 14:38:23 | movement concluded by terminal arrival at 0815-12 | SELL | M:1000-13@140000 | **SUP** (active) | progress 14:35:00 [T] | deterioration_swing 14:05:00 [F] | 22.8 / 1.2 | S/S/C | tick 14:38:23.621 |
| 14:38:23 | movement concluded by terminal arrival at 0815-12 | SELL | P:0815-12 | **CON** (active) | deterioration_held_at_m5_close 14:35:00 [C] | deterioration_held_at_m5_close 14:35:00 [C] | -1.3 / 33.1 | S/S/C | tick 14:38:23.621 |
| 14:38:23 | movement initiated (terminal arrival) | BUY | P:0815-12 | **CON** (active) | deterioration_held_at_m5_close 14:35:00 [C] | deterioration_held_at_m5_close 14:35:00 [C] | -1.3 / 33.1 | C/C/S | zone ['12767.6', '12778.7'] primary 12810.5 break 12764.6 |
| 14:38:23 | STP exit: close | SELL | P:1000-13 | unres (active) | m5_structure_mixed 14:30:00 [F] | deterioration_swing 14:05:00 [F] | 14.6 / 1.2 | S/S/C | 12778.7 (completion of movement STP-GBPUSD-20261218-1000-13: terminal  |
| 14:38:23 | STP exit: close | SELL | M:1000-13@140000 | **SUP** (ended) | progress 14:35:00 [T] | deterioration_swing 14:05:00 [F] | 22.8 / 1.2 | S/S/C | 12778.7 (completion of movement STP-GBPUSD-20261218-1000-13: terminal  |
| 14:45:03 | issue | SELL | P:1445-15 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 15:00:03 | issue | BUY | P:1500-16 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 15:45:03 | issue | BUY | P:1545-17 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 16:00:03 | issue | SELL | P:1600-18 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 20:30:00 | STP exit: forced close | BUY | P:0815-12 | **CON** (active) | deterioration_held_at_m5_close 20:20:00 [C] | deterioration_held_at_m5_close 20:20:00 [C] | 4.0 / 27.8 | C/C/C | 12782.9 (20:30 UK close) |
| 20:30:00 | STP exit: forced close | BUY | M:0815-12@143823 | **CON** (active) | deterioration_held_at_m5_close 20:20:00 [C] | deterioration_held_at_m5_close 20:20:00 [C] | 5.5 / 27.8 | C/C/C | 12782.9 (20:30 UK close) |
| 21:00:00 | break pending | BUY | M:0815-12@143823 | **CON** (active) | invalidation_held_at_m5_close 21:00:00 [T] | invalidation_held_at_m5_close 21:00:00 [T] | -13.6 / 46.9 | C/C/C | 12763.6 |
| 21:00:00 | break pending | BUY | P:0815-12 | **CON** (active) | invalidation_held_at_m5_close 21:00:00 [T] | invalidation_held_at_m5_close 21:00:00 [T] | -15.1 / 46.9 | C/C/C | 12763.6 |
| 21:00:03 | issue | SELL | P:2100-19 | unres (awaiti) | – | – | – / – | S/S/S |  |

Keeps (15-minute and hourly evaluations that kept a plan current), PMA verdict of the plan's own scenario at each keep:

| plan | supported | contradicted | unresolved |
|---|---|---|---|
| P:2245-3 | 0 | 0 | 1 |
| P:0000-6 | 7 | 1 | 1 |
| P:0000-7 | 0 | 0 | 1 |
| P:0100-8 | 1 | 0 | 2 |
| P:0600-9 | 5 | 0 | 0 |
| P:0645-10 | 1 | 0 | 0 |
| P:0800-11 | 1 | 0 | 1 |
| P:0815-12 | 2 | 2 | 1 |
| P:1000-13 | 2 | 3 | 0 |
| P:1000-14 | 3 | 0 | 0 |
| P:1445-15 | 3 | 0 | 1 |
| P:1500-16 | 3 | 1 | 1 |
| P:1600-18 | 0 | 0 | 1 |
| P:2100-19 | 0 | 0 | 1 |

## Evidence produced (all scenarios)

| kind | relation | tag | count |
|---|---|---|---|
| arrival_at_origin | unresolved | B | 7 |
| arrival_at_origin | unresolved | T | 62 |
| consolidation | unresolved | X | 227 |
| destination_reached | supporting | B | 4 |
| destination_reached | supporting | T | 27 |
| deterioration | contradicting | B | 48 |
| deterioration | contradicting | T | 1480 |
| deterioration_held_at_m5_close | contradicting | C | 810 |
| deterioration_swing | contradicting | F | 503 |
| deterioration_swing | unresolved | F | 77 |
| emerging_opposite_move | contradicting | F | 156 |
| emerging_opposite_move | unresolved | F | 28 |
| equal_swing | unresolved | F | 11 |
| failed_extension | contradicting | F | 470 |
| failed_extension | unresolved | F | 77 |
| invalidation_breach | contradicting | B | 43 |
| invalidation_breach | contradicting | T | 299 |
| invalidation_held_at_m5_close | contradicting | B | 21 |
| invalidation_held_at_m5_close | contradicting | T | 158 |
| m5_structure_aligned | supporting | F | 151 |
| m5_structure_aligned | unresolved | F | 26 |
| m5_structure_mixed | unresolved | F | 854 |
| progress | supporting | B | 39 |
| progress | supporting | T | 574 |
| progress_swing | supporting | F | 200 |
| progress_swing | unresolved | F | 106 |
| protection_held | supporting | F | 173 |
| protection_held | unresolved | F | 95 |
| reclaim | supporting | B | 44 |
| reclaim | supporting | T | 978 |
| resumption | supporting | B | 5 |
| resumption | supporting | F | 492 |
| resumption | supporting | T | 124 |
| scenario_ended | unresolved | S | 89 |

Scenarios: 89 (79 plans, 10 movements).
