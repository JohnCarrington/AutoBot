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

## The decision sequence per acted plan (roadmap 7.1 steps 1-6)

Step 1-2 and 4 are the planner's own published fields copied into the shared record (planner/prospective.py, producer C3); step 3 is the existing news/calendar.py expected direction, a forecast only; step 5 is the PMA movement status of the plan's own scenario at each STP decision; step 6 is STP's own execution and management (approved Build 2 rules, unchanged).

### STP-GBPUSD-20261214-0000-4

1. Structure: dominant BEARISH, condition INDETERMINATE, 4h BEARISH; daily: lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3.
2. Anticipated: down (countertrend reversal: UP into resistance, then DOWN); origin 12922.5 (daily R1); zone 12917.3-12922.5 Major; destinations intermediate 12913.8, primary 12900, extended None; turning locations 12900 (structural), 12913.8 (structural), 12852.5 (structural), 12800 (structural); credibility NEAR.
3. News (forecast only): no big release in the window: unresolved.
4. Entry zone 12917.3-12922.5, invalidation (hourly close) 12925.5, structure break 12975.4, destination 12900; reward to invalidation 7.5, TDST reward to risk 3.08 (existing calculations, no threshold).
5-6. PMA status at each STP decision:

   - 12-14T07:02:30 STP entry: **failing** (deterioration_held_at_m5_close 06:45:00)
   - 12-14T07:02:30 movement initiated (initial selection): **failing** (deterioration_held_at_m5_close 06:45:00)
   - 12-14T07:27:30 STP exit: half close: **continuing** (m5_structure_aligned 07:20:00)
   - 12-14T07:32:30 STP exit: close: **continuing** (progress 07:30:00)
   - 12-14T07:35:00 at destination: **continuing** (progress 07:35:00)

### STP-GBPUSD-20261214-1200-8

1. Structure: dominant BEARISH, condition CONTINUATION, 4h BEARISH; daily: lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3.
2. Anticipated: up (countertrend reversal: DOWN into support, then UP); origin 12861.2 (historical daily swing low); zone 12861.2-12869.9 Moderate; destinations intermediate 12891.3, primary 12891.3, extended 12917.3; turning locations 12891.3 (structural), 12917.3 (structural), 12950 (structural), 12990.5 (structural), 13057.3 (structural), 12905 (structural); projection candidates 12884.1 (projection: reversal_extent); credibility NEAR.
3. News (forecast only): no big release in the window: unresolved.
4. Entry zone 12861.2-12869.9, invalidation (hourly close) 12858.2, structure break 12866.1, destination 12891.3; reward to invalidation 10.0, TDST reward to risk None (existing calculations, no threshold).
5-6. PMA status at each STP decision:

   - 12-14T12:18:05 STP entry: **unresolved** (m5_structure_mixed 12:15:00)
   - 12-14T12:18:05 movement concluded by terminal arrival at -1200-8: **unresolved** (m5_structure_mixed 12:15:00)
   - 12-14T12:18:05 movement initiated (terminal arrival): **unresolved** (m5_structure_mixed 12:15:00)
   - 12-14T13:52:11 STP exit: half close: **continuing** (progress 13:50:00)
   - 12-14T14:15:43 STP exit: half close: **continuing** (progress 14:15:00)
   - 12-14T14:20:00 at destination: **unresolved** (consolidation 14:20:00)
   - 12-14T14:38:38 STP exit: stopped by IG: **failing** (deterioration 14:36:57)
   - 12-14T16:00:00 break pending: **failing** (failed_extension 16:00:00)
   - 12-14T19:00:00 invalidated: **failing** (failed_extension 18:35:00)

### STP-GBPUSD-20261215-1600-9

1. Structure: dominant BEARISH, condition CORRECTION_ACTIVE, 4h BEARISH; daily: lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3.
2. Anticipated: up (countertrend reversal: DOWN into support, then UP); origin 12839.6 (previous day low); zone 12839.6-12850 Major; destinations intermediate 12852.5, primary 12869.1, extended 12891.3; turning locations 12869.1 (structural), 12852.5 (structural), 12891.3 (structural), 12917.3 (structural), 12949.4 (structural), 12984.2 (structural); projection candidates 12853.1 (projection: fibonacci+td_risk), 12863.8 (projection: fibonacci); credibility NEAR.
3. News (forecast only): no big release in the window: unresolved.
4. Entry zone 12839.6-12850, invalidation (hourly close) 12836.6, structure break 12809, destination 12869.1; reward to invalidation 9.8, TDST reward to risk None (existing calculations, no threshold).
5-6. PMA status at each STP decision:

   - 12-15T19:00:00 STP entry: **continuing** (reclaim 19:00:00)
   - 12-15T19:00:00 movement initiated (initial selection): **continuing** (reclaim 19:00:00)
   - 12-15T19:15:00 STP exit: stopped by IG: **failing** (deterioration_held_at_m5_close 19:05:00)
   - 12-15T19:19:53 STP exit: half close: **failing** (deterioration_held_at_m5_close 19:05:00)
   - 12-15T19:20:00 at destination: **failing** (deterioration_held_at_m5_close 19:05:00)

### STP-GBPUSD-20261216-0400-8

1. Structure: dominant BEARISH, condition CORRECTION_ACTIVE, 4h BEARISH; daily: lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3.
2. Anticipated: up (countertrend reversal: DOWN into support, then UP); origin 12813.6 (daily S1); zone 12812-12813.6 Major; destinations intermediate 12838.5, primary 12838.5, extended 12850; turning locations 12838.5 (structural), 12850 (structural), 12863.3 (structural), 12889.8 (structural), 12916.2 (structural), 12950 (structural); projection candidates 12830.2 (projection: reversal_extent); credibility PLAUSIBLE.
3. News (forecast only): 12-16T07:00 up (the big releases disagree; the headline release decides (headline CPI: Inflation).
4. Entry zone 12812-12813.6, invalidation (hourly close) 12809, structure break 12809, destination 12838.5; reward to invalidation 5.4, TDST reward to risk None (existing calculations, no threshold).
5-6. PMA status at each STP decision:

   - 12-16T06:00:04 STP entry: **failing** (deterioration_held_at_m5_close 06:00:00)
   - 12-16T06:00:04 movement initiated (initial selection): **failing** (deterioration_held_at_m5_close 06:00:00)
   - 12-16T06:45:01 STP exit: forced close: **failing** (deterioration 06:35:00)
   - 12-16T07:00:00 break pending: **failing** (invalidation_held_at_m5_close 07:00:00)
   - 12-16T10:00:00 invalidated: **unresolved** (m5_structure_mixed 09:50:00)

### STP-GBPUSD-20261216-0900-9

1. Structure: dominant BEARISH, condition CONTINUATION, 4h BEARISH; daily: lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3.
2. Anticipated: up (countertrend reversal: DOWN into support, then UP); origin 12762.3 (daily S3); zone 12762.3-12764.4 Moderate; destinations intermediate 12787.2, primary 12811.3, extended 12838.5; turning locations 12800 (structural), 12811.3 (structural), 12838.5 (structural), 12850 (structural), 12863.3 (structural), 12889.8 (structural); projection candidates 12791.1 (projection: reversal_extent); credibility PLAUSIBLE.
3. News (forecast only): no big release in the window: unresolved.
4. Entry zone 12762.3-12764.4, invalidation (hourly close) 12759.3, structure break 12761.4, destination 12811.3; reward to invalidation 16.3, TDST reward to risk None (existing calculations, no threshold).
5-6. PMA status at each STP decision:

   - 12-16T10:52:50 STP entry: **failing** (deterioration_held_at_m5_close 10:35:00)
   - 12-16T10:52:50 movement initiated (initial selection): **failing** (deterioration_held_at_m5_close 10:35:00)
   - 12-16T11:50:00 STP exit: stopped by IG: **unresolved** (m5_structure_mixed 11:35:00)
   - 12-16T12:00:01 break pending: **failing** (invalidation_held_at_m5_close 11:55:00)
   - 12-16T13:00:00 break restored: **continuing** (reclaim 13:00:00)
   - 12-16T16:00:00 break pending: **unresolved** (consolidation 16:00:00)
   - 12-16T19:00:00 invalidated: **failing** (deterioration_held_at_m5_close 17:55:00)

### STP-GBPUSD-20261217-0145-7

1. Structure: dominant BEARISH, condition CONTINUATION, 4h BEARISH; daily: lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3.
2. Anticipated: down (healthy-trend pullback: UP into resistance, then DOWN); origin 12775.7 (daily pivot); zone 12775.7-12776.2 Major; destinations intermediate 12760.9, primary 12760.9, extended 12734.8; turning locations 12760.9 (structural), 12734.8 (structural), 12709.4 (structural), 12768.1 (projection), 12660.5 (structural), 12596.8 (structural); projection candidates 12768.1 (projection: fibonacci+td_risk); credibility PLAUSIBLE.
3. News (forecast only): 12-17T12:00 up (forecast 4.25 above previous 4 (higher is better): good for GBP, so GBPUSD up).
4. Entry zone 12775.7-12776.2, invalidation (hourly close) 12779.2, structure break 12866.3, destination 12760.9; reward to invalidation 4.2, TDST reward to risk None (existing calculations, no threshold).
5-6. PMA status at each STP decision:

   - 12-17T08:35:11 STP entry: **awaiting arrival** (None )
   - 12-17T08:35:11 movement initiated (initial selection): **awaiting arrival** (None )
   - 12-17T08:37:55 STP exit: stopped by IG: **failing** (invalidation_breach 08:37:54)
   - 12-17T09:00:00 break pending: **failing** (invalidation_held_at_m5_close 09:00:00)
   - 12-17T12:00:00 invalidated: **unresolved** (consolidation 12:00:00)

### STP-GBPUSD-20261218-0600-9

1. Structure: dominant BEARISH, condition CORRECTION_ACTIVE, 4h BEARISH; daily: lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3.
2. Anticipated: down (corrective reversal: UP into resistance, then DOWN); origin 12810.5 (historical daily swing high); zone 12810.5-12817.2 Major; destinations intermediate 12800.6, primary 12800.6, extended 12750; turning locations 12800.6 (structural), 12750 (structural), 12734.8 (structural), 12715.5 (structural), 12809.5 (projection), 12776.2 (structural); projection candidates 12809.5 (projection: fibonacci+td_risk); credibility PLAUSIBLE.
3. News (forecast only): no big release in the window: unresolved.
4. Entry zone 12810.5-12817.2, invalidation (hourly close) 12820.2, structure break 12866.3, destination 12800.6; reward to invalidation 1.0, TDST reward to risk None (existing calculations, no threshold).
5-6. PMA status at each STP decision:

   - 12-18T06:12:07 STP entry: **awaiting arrival** (None )
   - 12-18T06:12:07 movement initiated (initial selection): **awaiting arrival** (None )
   - 12-18T07:22:47 STP exit: half close: **materialising** (progress 07:20:00)
   - 12-18T07:25:00 at destination: **continuing** (protection_held 07:25:00)
   - 12-18T09:01:04 completion close: **unresolved** (m5_structure_mixed 08:40:00)
   - 12-18T09:01:04 STP exit: close: **unresolved** (m5_structure_mixed 08:40:00)

### STP-GBPUSD-20261218-0815-12

1. Structure: dominant BEARISH, condition CORRECTION_ACTIVE, 4h BEARISH; daily: lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3.
2. Anticipated: up (countertrend reversal: DOWN into support, then UP); origin 12767.6 (daily pivot); zone 12767.6-12778.7 Major; destinations intermediate 12792.0, primary 12810.5, extended 12849; turning locations 12810.5 (structural), 12792.0 (structural), 12849 (structural), 12861.2 (structural), 12891.3 (structural), 12912.5 (structural); credibility PLAUSIBLE.
3. News (forecast only): no big release in the window: unresolved.
4. Entry zone 12767.6-12778.7, invalidation (hourly close) 12764.6, structure break 12708.6, destination 12810.5; reward to invalidation 14.3, TDST reward to risk None (existing calculations, no threshold).
5-6. PMA status at each STP decision:

   - 12-18T09:01:04 STP entry: **not yet observed** (None )
   - 12-18T09:01:04 movement concluded by terminal arrival at 0815-12: **not yet observed** (None )
   - 12-18T09:01:04 movement initiated (terminal arrival): **not yet observed** (None )
   - 12-18T10:14:11 STP exit: stopped by IG: **failing** (deterioration 10:11:15)
   - 12-18T14:38:23 STP entry: **failing** (deterioration_held_at_m5_close 14:35:00)
   - 12-18T14:38:23 movement concluded by terminal arrival at 0815-12: **failing** (deterioration_held_at_m5_close 14:35:00)
   - 12-18T14:38:23 movement initiated (terminal arrival): **failing** (deterioration_held_at_m5_close 14:35:00)
   - 12-18T20:30:00 STP exit: forced close: **failing** (deterioration_held_at_m5_close 20:20:00)
   - 12-18T21:00:00 break pending: **failing** (invalidation_held_at_m5_close 21:00:00)

### STP-GBPUSD-20261218-1000-13

1. Structure: dominant BEARISH, condition CORRECTION_ACTIVE, 4h BEARISH; daily: lower highs and lower lows: swing highs 13134.7 then 13062.8, swing lows 13010.1 then 12917.3.
2. Anticipated: down (corrective reversal: UP into resistance, then DOWN); origin 12792.2 (weekly S2); zone 12792.0-12803.2 Major; destinations intermediate 12776.2, primary 12776.2, extended 12750; turning locations 12776.2 (structural), 12750 (structural), 12760.9 (structural), 12734.8 (structural), 12715.5 (structural), 12707.1 (structural); credibility NEAR.
3. News (forecast only): no big release in the window: unresolved.
4. Entry zone 12792.0-12803.2, invalidation (hourly close) 12806.2, structure break 12866.3, destination 12776.2; reward to invalidation 1.1, TDST reward to risk None (existing calculations, no threshold).
5-6. PMA status at each STP decision:

   - 12-18T14:00:00 STP entry: **reversing** (emerging_opposite_move 13:55:00)
   - 12-18T14:00:00 movement concluded by failed passage at 1000-13: **reversing** (emerging_opposite_move 13:55:00)
   - 12-18T14:00:00 movement initiated (failed passage): **reversing** (emerging_opposite_move 13:55:00)
   - 12-18T14:38:23 completion close: **unresolved** (m5_structure_mixed 14:30:00)
   - 12-18T14:38:23 STP exit: close: **unresolved** (m5_structure_mixed 14:30:00)

## Releases: forecast (news/calendar.py) beside the PMA-observed response

Forecast = the existing expected direction (forecast vs previous, headline precedence). Price before = last chart-side price before the release; after = at the end of the existing big-news no-new-trades window. The stored calendar is a later snapshot: forecast revisions and the actual's availability time are not recorded there, so point-in-time availability of the forecast is not proven (actual and surprise: news build).

| release | forecast | price before | after | actual move | forecast vs move | plan | plan dir | forecast vs plan | PMA before | PMA after | response evidence |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-15T07:00 | in line | 12831.6 | 12826.7 | down | – | P:2205-1 | up | no direction | reversing | reversing | 07:20:00 deterioration_swing |
| 12-15T07:00 | in line | 12831.6 | 12826.7 | down | – | P:0000-2 | up | no direction | reversing | reversing | 07:20:00 deterioration_swing |
| 12-15T07:00 | in line | 12831.6 | 12826.7 | down | – | I:12-15T00:48:15Z | down | no direction | continuing | None | 07:00:00 progress, 07:05:00 progress |
| 12-16T07:00 | up | 12807.2 | 12786.9 | down | different | P:2205-1 | down | forecast against the anticipated movement | continuing | continuing | 07:00:00 progress, 07:05:00 progress, 07:15:00 protection_held, 07:20:00 progress_swing |
| 12-16T07:00 | up | 12807.2 | 12786.9 | down | different | P:2205-2 | up | forecast with the anticipated movement | failing | failing | 07:00:00 deterioration_held_at_m5_close, 07:15:00 failed_extension, 07:20:00 deterioration_swing, 07:29:03 deterioration |
| 12-16T07:00 | up | 12807.2 | 12786.9 | down | different | P:0000-3 | down | forecast against the anticipated movement | continuing | continuing | 07:00:00 progress, 07:05:00 progress, 07:15:00 protection_held, 07:20:00 progress_swing |
| 12-16T07:00 | up | 12807.2 | 12786.9 | down | different | P:0000-4 | up | forecast with the anticipated movement | failing | failing | 07:00:00 deterioration_held_at_m5_close, 07:15:00 failed_extension, 07:20:00 deterioration_swing, 07:29:03 deterioration |
| 12-16T07:00 | up | 12807.2 | 12786.9 | down | different | P:0015-5 | up | forecast with the anticipated movement | failing | failing | 07:00:00 deterioration_held_at_m5_close, 07:15:00 failed_extension, 07:20:00 deterioration_swing, 07:29:03 deterioration |
| 12-16T07:00 | up | 12807.2 | 12786.9 | down | different | P:0100-6 | up | forecast with the anticipated movement | failing | failing | 07:00:00 deterioration_held_at_m5_close, 07:15:00 failed_extension, 07:20:00 deterioration_swing, 07:29:03 deterioration |
| 12-16T07:00 | up | 12807.2 | 12786.9 | down | different | P:0200-7 | up | forecast with the anticipated movement | failing | failing | 07:00:00 deterioration_held_at_m5_close, 07:00:00 invalidation_held_at_m5_close, 07:15:00 failed_extension, 07:20:00 deterioration_swing |
| 12-16T07:00 | up | 12807.2 | 12786.9 | down | different | P:0400-8 | up | forecast with the anticipated movement | failing | failing | 07:00:00 deterioration_held_at_m5_close, 07:00:00 invalidation_held_at_m5_close, 07:15:00 failed_extension, 07:20:00 deterioration_swing |
| 12-16T07:00 | up | 12807.2 | 12786.9 | down | different | M:0400-8@060004 | up | forecast with the anticipated movement | failing | failing | 07:00:00 deterioration_held_at_m5_close, 07:00:00 invalidation_held_at_m5_close, 07:15:00 failed_extension, 07:20:00 deterioration_swing |
| 12-17T12:00 | up | 12781.3 | 12747.6 | down | different | P:2205-1 | down | forecast against the anticipated movement | unresolved | continuing | 12:00:00 consolidation, 12:00:02 destination_reached, 12:05:00 reclaim, 12:05:00 resumption |
| 12-17T12:00 | up | 12781.3 | 12747.6 | down | different | P:2205-2 | up | forecast with the anticipated movement | awaiting arrival | materialising | 12:00:03 invalidation_breach, 12:05:00 reclaim, 12:05:00 resumption, 12:10:00 progress |
| 12-17T12:00 | up | 12781.3 | 12747.6 | down | different | P:2315-3 | down | forecast against the anticipated movement | unresolved | unresolved | 12:00:00 consolidation, 12:00:01 destination_reached, 12:05:00 resumption, 12:20:00 progress_swing |
| 12-17T12:00 | up | 12781.3 | 12747.6 | down | different | P:2315-4 | up | forecast with the anticipated movement | awaiting arrival | materialising | 12:00:01 invalidation_breach, 12:05:00 invalidation_held_at_m5_close, 12:20:00 deterioration_swing, 12:20:00 m5_structure_mixed |
| 12-17T12:00 | up | 12781.3 | 12747.6 | down | different | P:0000-5 | down | forecast against the anticipated movement | unresolved | unresolved | 12:00:00 consolidation, 12:00:02 destination_reached, 12:05:00 reclaim, 12:05:00 resumption |
| 12-17T12:00 | up | 12781.3 | 12747.6 | down | different | P:0000-6 | up | forecast with the anticipated movement | unresolved | continuing | 12:00:00 deterioration_held_at_m5_close, 12:00:00 consolidation, 12:00:01 invalidation_breach, 12:05:00 invalidation_held_at_m5_close |
| 12-17T12:00 | up | 12781.3 | 12747.6 | down | different | P:0200-8 | up | forecast with the anticipated movement | awaiting arrival | materialising | 12:00:02 invalidation_breach, 12:05:00 invalidation_held_at_m5_close, 12:10:00 reclaim, 12:10:07 invalidation_breach |
| 12-17T12:00 | up | 12781.3 | 12747.6 | down | different | P:0845-9 | up | forecast with the anticipated movement | unresolved | unresolved | 12:00:00 deterioration_held_at_m5_close, 12:00:00 consolidation, 12:00:00 invalidation_breach, 12:05:00 invalidation_held_at_m5_close |
| 12-17T12:00 | up | 12781.3 | 12747.6 | down | different | P:0930-10 | down | forecast against the anticipated movement | unresolved | unresolved | 12:00:00 consolidation, 12:05:00 resumption, 12:20:00 progress_swing, 12:20:00 m5_structure_mixed |
| 12-17T12:00 | up | 12781.3 | 12747.6 | down | different | I:12-17T10:21:47Z | down | forecast against the anticipated movement | unresolved | None | 12:00:00 consolidation |

## Other active strategies: their live ideas attached to the shared record (recording only)

Live ideas of 14-18 Dec (production journal, read only) attached to the sequential STP Build 2 plan current in the idea's direction at that moment (or 'no anticipated movement'); the record's PMA status at the idea; for ideas that traded, the strategy's own stop/take profit, reward to risk by the existing formula, and the PMA status of the idea's own scenario when its trade closed. No behaviour is changed.

| strategy | ideas | no anticipated movement | record status at idea |
|---|---|---|---|
| EMA pullback | 59 | 38 | awaiting arrival 6, unresolved 5, continuing 5, materialising 2, failing 2, record, no scenario 1 |
| LSR | 28 | 15 | awaiting arrival 6, materialising 3, failing 2, continuing 2 |
| Momentum | 103 | 63 | awaiting arrival 31, materialising 4, failing 1, record, no scenario 1, not yet observed 1, continuing 1, unresolved 1 |
| breakout | 25 | 2 | continuing 11, awaiting arrival 4, materialising 2, not yet observed 2, unresolved 2, reversing 2 |
| level reversal | 45 | 15 | unresolved 12, failing 7, continuing 7, reversing 2, awaiting arrival 1, record, no scenario 1 |
| range trade | 147 | 60 | awaiting arrival 37, materialising 14, failing 13, continuing 9, unresolved 7, reversing 5, record, no scenario 1, not yet observed 1 |
| slow grind | 132 | 53 | continuing 41, awaiting arrival 11, unresolved 9, materialising 6, not yet observed 4, failing 4, record, no scenario 3, reversing 1 |

| time | strategy | dir | record | entry | stop | target | R:R own | R:R vs record | record PMA at idea | own PMA at close |
|---|---|---|---|---|---|---|---|---|---|---|
| 12-14T06:15:02 | range trade | buy | none | 12911.1 | 12900.6 | 13012.6 | 9.7 | – | – | reversing (deterioration_held_at_m5_close) |
| 12-14T07:45:01 | range trade | buy | none | 12902.7 | 12891.5 | 13003.5 | 9.0 | – | – | materialising (progress) |
| 12-14T07:45:00 | range trade | buy | none | 12902.7 | 12891.5 | 13003.5 | 9.0 | – | – | materialising (progress) |
| 12-14T08:46:20 | slow grind | sell | none | 12889.6 | 12905.6 | 12870.6 | 1.2 | – | – | continuing (progress) |
| 12-14T08:47:24 | EMA pullback | sell | none | 12888.9 | 12900.8 | 12858.8 | 2.5 | – | – | continuing (destination_reached) |
| 12-14T08:51:11 | level reversal | sell | none | 12888.4 | 12906.5 | 12866.4 | 1.2 | – | – | continuing (destination_reached) |
| 12-14T09:35:01 | LSR | buy | none | 12883.5 | 12865.5 | – | – | – | – | failing (deterioration_held_at_m5_close) |
| 12-14T11:21:17 | EMA pullback | sell | none | 12883 | 12895.6 | 12853.6 | 2.3 | – | – | continuing (destination_reached) |
| 12-14T11:45:29 | EMA pullback | sell | none | 12874.1 | 12886.1 | 12844.1 | 2.5 | – | – | reversing (deterioration_held_at_m5_close) |
| 12-14T11:45:00 | EMA pullback | sell | none | 12874.1 | 12886.1 | 12844.1 | 2.5 | – | – | reversing (deterioration_held_at_m5_close) |
| 12-14T12:18:04 | slow grind | sell | none | 12869.2 | 12884.1 | 12849.1 | 1.3 | – | – | reversing (deterioration_held_at_m5_close) |
| 12-14T14:30:02 | EMA pullback | sell | none | 12878.9 | 12890.9 | 12848.9 | 2.5 | – | – | continuing (progress) |
| 12-14T14:30:02 | range trade | sell | none | 12878.9 | 12890.1 | 12778.1 | 9.0 | – | – | failing (deterioration_swing) |
| 12-14T14:30:00 | EMA pullback | sell | none | 12878.5 | 12890.9 | 12848.9 | 2.4 | – | – | continuing (progress) |
| 12-14T14:53:41 | Momentum | sell | none | 12861.3 | 12891.4 | – | – | – | – | unresolved (consolidation) |
| 12-14T15:06:12 | LSR | buy | none | 12870.8 | 12852.8 | – | – | – | – | failing (deterioration_held_at_m5_close) |
| 12-14T15:26:07 | EMA pullback | sell | none | 12857.9 | 12869.4 | 12827.4 | 2.7 | – | – | failing (deterioration) |
| 12-14T17:12:07 | breakout | sell | none | 12848 | 12859.9 | 12797.9 | 4.2 | – | – | continuing (reclaim) |
| 12-14T17:33:02 | LSR | buy | P:1600-11 | 12846.8 | 12828.8 | – | – | 222.5 | failing | failing (deterioration_held_at_m5_close) |
| 12-14T19:38:01 | EMA pullback | sell | none | 12844.8 | 12856.5 | 12814.5 | 2.6 | – | – | continuing (reclaim) |
| 12-15T00:48:15 | slow grind | sell | none | 12839.3 | 12854.2 | 12739.2 | 6.7 | – | – | continuing (progress) |
| 12-15T07:00:12 | Momentum | sell | none | 12817.8 | 12848.2 | – | – | – | – | failing (deterioration_held_at_m5_close) |
| 12-15T07:38:03 | LSR | sell | none | 12829.6 | 12847.6 | – | – | – | – | failing (deterioration_held_at_m5_close) |
| 12-15T08:59:00 | LSR | sell | none | 12834.9 | 12852.9 | – | – | – | – | materialising (progress) |
| 12-15T12:57:32 | LSR | sell | none | 12825.2 | 12843.2 | – | – | – | – | failing (deterioration) |
| 12-15T15:00:05 | range trade | sell | none | 12830.7 | 12842.7 | 12730.7 | 8.3 | – | – | continuing (reclaim) |
| 12-15T16:10:16 | LSR | sell | none | 12839.1 | 12857.1 | – | – | – | – | failing (deterioration_held_at_m5_close) |
| 12-17T06:28:52 | range trade | sell | P:0145-7 | 12767.2 | 12779.6 | 12667.6 | 8.0 | 0.5 | awaiting arrival | reversing (emerging_opposite_move) |
| 12-17T07:10:21 | LSR | buy | P:0200-8 | 12769.7 | 12751.7 | – | – | 0.2 | awaiting arrival | failing (deterioration) |
| 12-17T07:20:21 | breakout | buy | P:0200-8 | 12771.6 | 12760.6 | 12822.6 | 4.6 | 0.1 | awaiting arrival | failing (deterioration_held_at_m5_close) |
| 12-17T07:20:00 | breakout | buy | P:0200-8 | 12771.6 | 12760.6 | 12822.6 | 4.6 | 0.1 | awaiting arrival | failing (deterioration_held_at_m5_close) |
| 12-17T10:21:47 | LSR | sell | none | 12781 | 12799.0 | – | – | – | – | unresolved (consolidation) |
| 12-17T12:30:17 | Momentum | buy | P:1230-13 | 12749.4 | 12718.0 | – | – | 2.2 | not yet observed | failing (deterioration_held_at_m5_close) |
| 12-17T13:30:04 | Momentum | buy | none | 12784.9 | 12742.8 | – | – | – | – | unresolved (consolidation) |
| 12-17T14:00:21 | Momentum | sell | none | 12750.4 | 12780.3 | – | – | – | – | materialising (progress) |
| 12-17T15:46:16 | LSR | buy | P:1430-15 | 12731.4 | 12713.4 | – | – | 5.8 | materialising | continuing (progress) |
| 12-17T15:53:56 | Momentum | buy | P:1430-15 | 12752.4 | 12720.1 | – | – | 0.8 | materialising | continuing (progress) |
| 12-17T19:11:27 | breakout | buy | P:1645-17 | 12778.7 | 12769.2 | 12831.2 | 5.5 | 4.4 | continuing | failing (deterioration) |
| 12-18T06:10:03 | breakout | buy | P:0100-8 | 12808.1 | 12797.6 | 12859.6 | 4.9 | 2.2 | continuing | failing (deterioration) |
| 12-18T06:10:03 | level reversal | buy | P:0100-8 | 12807.5 | 12794.7 | 12829.5 | 1.7 | 2.3 | continuing | failing (failed_extension) |
| 12-18T06:10:00 | breakout | buy | P:0100-8 | 12807.5 | 12797.6 | 12859.6 | 5.3 | 2.3 | continuing | failing (deterioration) |
| 12-18T06:10:00 | level reversal | buy | P:0100-8 | 12807.5 | 12794.7 | 12829.5 | 1.7 | 2.3 | continuing | failing (failed_extension) |
| 12-18T07:40:59 | Momentum | sell | P:0000-6 | 12787.7 | 12817.7 | – | – | 2.4 | continuing | failing (deterioration) |
| 12-18T08:03:36 | level reversal | sell | P:0800-11 | 12780.3 | 12809.2 | 12760.2 | 0.7 | 1.2 | awaiting arrival | failing (deterioration_held_at_m5_close) |
| 12-18T08:10:03 | range trade | sell | P:0800-11 | 12785.8 | 12797.7 | 12685.7 | 8.4 | 1.8 | awaiting arrival | continuing (progress) |
| 12-18T08:10:00 | range trade | sell | P:0800-11 | 12787 | 12797.7 | 12685.7 | 9.5 | 1.9 | awaiting arrival | continuing (progress) |
| 12-18T08:21:17 | slow grind | sell | P:0800-11 | 12782.5 | 12797.5 | 12762.5 | 1.3 | 1.4 | awaiting arrival | failing (deterioration_held_at_m5_close) |
| 12-18T08:35:36 | LSR | sell | P:0800-11 | 12785.9 | 12803.8 | – | – | 1.8 | materialising | failing (deterioration) |
| 12-18T09:40:03 | range trade | sell | P:0000-6 | 12787.1 | 12799.2 | 12687.2 | 8.3 | 2.2 | failing | materialising (resumption) |
| 12-18T09:40:00 | range trade | sell | P:0000-6 | 12787.1 | 12799.2 | 12687.2 | 8.3 | 2.2 | failing | materialising (resumption) |
| 12-18T12:01:12 | level reversal | sell | P:1000-13 | 12792.6 | 12807.9 | 12772.5 | 1.3 | 1.2 | failing | unresolved (m5_structure_mixed) |
| 12-18T13:29:46 | LSR | sell | P:1000-13 | 12800.4 | 12818.4 | – | – | 4.2 | continuing | failing (deterioration_swing) |
| 12-18T14:35:33 | Momentum | sell | P:1000-13 | 12778.9 | 12809.1 | – | – | 0.1 | unresolved | failing (deterioration_swing) |
| 12-18T15:36:42 | slow grind | sell | P:1445-15 | 12766 | 12781.0 | 12746.0 | 1.3 | 1.2 | failing | continuing (m5_structure_aligned) |

## Evidence produced (all scenarios)

| kind | relation | tag | count |
|---|---|---|---|
| arrival_at_origin | unresolved | B | 7 |
| arrival_at_origin | unresolved | T | 62 |
| consolidation | unresolved | X | 251 |
| destination_reached | supporting | B | 4 |
| destination_reached | supporting | T | 33 |
| deterioration | contradicting | B | 49 |
| deterioration | contradicting | T | 1668 |
| deterioration_held_at_m5_close | contradicting | C | 882 |
| deterioration_swing | contradicting | F | 575 |
| deterioration_swing | unresolved | F | 77 |
| emerging_opposite_move | contradicting | F | 182 |
| emerging_opposite_move | unresolved | F | 28 |
| equal_swing | unresolved | F | 11 |
| failed_extension | contradicting | F | 534 |
| failed_extension | unresolved | F | 77 |
| invalidation_breach | contradicting | B | 43 |
| invalidation_breach | contradicting | T | 299 |
| invalidation_held_at_m5_close | contradicting | B | 21 |
| invalidation_held_at_m5_close | contradicting | T | 158 |
| m5_structure_aligned | supporting | F | 174 |
| m5_structure_aligned | unresolved | F | 26 |
| m5_structure_mixed | unresolved | F | 968 |
| progress | supporting | B | 45 |
| progress | supporting | T | 810 |
| progress_swing | supporting | F | 252 |
| progress_swing | unresolved | F | 106 |
| protection_held | supporting | F | 211 |
| protection_held | unresolved | F | 95 |
| reclaim | supporting | B | 44 |
| reclaim | supporting | T | 1079 |
| resumption | supporting | B | 6 |
| resumption | supporting | F | 529 |
| resumption | supporting | T | 164 |
| scenario_ended | unresolved | S | 143 |

Scenarios: 143 (79 plans, 10 movements).
