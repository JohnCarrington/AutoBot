# PMA trace of sequential STP decisions: dec07_11_bars

Window 2026-12-06T22:00:00+00:00 – 2026-12-11T22:00:00+00:00; M5 bars with recorded ticks: 0 (including the 7-day warm-up). Frozen watcher sha256 8b7f9292…, K=1.

PMA verdict for each scenario the decision rests on (P: = the plan's own scenario, M: = the movement's scenario), read before the decision's tick. **SUP** supported, **CON** contradicted, unres unresolved. Evidence tags: T tick-derived (not independently validated, validation B pending), B bar-only (no recorded ticks), C frozen watcher at the M5 close (validation C for frame legs; scenario use not validated), F foundation M5 swing structure, X hourly range reading (context). Context 1d/4h/1h = the shared observer's premise_evidence for the decision's direction (S/C/U), not part of the PMA verdict. Trace only: no STP rule is changed and nothing here counts as a trade.

## 2026-12-06

| time UTC | STP decision | dir | scenario | PMA | defining evidence | last contradicting | progress / remaining pips | 1d/4h/1h | detail |
|---|---|---|---|---|---|---|---|---|---|
| 22:05:03 | issue | BUY | P:2205-1 | unres (awaiti) | – | – | – / – | C/C/U |  |

Keeps (15-minute and hourly evaluations that kept a plan current), PMA verdict of the plan's own scenario at each keep:

| plan | supported | contradicted | unresolved |
|---|---|---|---|
| P:2205-1 | 0 | 0 | 3 |

## 2026-12-07

| time UTC | STP decision | dir | scenario | PMA | defining evidence | last contradicting | progress / remaining pips | 1d/4h/1h | detail |
|---|---|---|---|---|---|---|---|---|---|
| 00:00:03 | issue | BUY | P:0000-2 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 01:15:03 | issue | BUY | P:0115-3 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 02:00:03 | issue | BUY | P:0200-4 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 03:30:03 | issue | SELL | P:0330-5 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 06:30:03 | issue | BUY | P:0630-6 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 08:15:03 | issue | SELL | P:0815-7 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 08:30:03 | issue | BUY | P:0830-8 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 10:00:03 | issue | SELL | P:1000-9 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 10:00:03 | issue | BUY | P:1000-10 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 11:15:03 | issue | SELL | P:1115-11 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 11:57:30 | STP entry | BUY | P:1000-10 | **SUP** (active) | protection_held 11:55:00 [F] | emerging_opposite_move 10:50:00 [F] | -0.3 / 26.9 | C/C/U | at 12996.6 (STP-GBPUSD-20261207-1000-10#t1.v2) |
| 11:57:30 | STP entry | BUY | M:1000-10@115730 | unres (active) | – | – | – / – | C/C/U | at 12996.6 (STP-GBPUSD-20261207-1000-10#t1.v2) |
| 11:57:30 | movement initiated (initial selection) | BUY | P:1000-10 | **SUP** (active) | protection_held 11:55:00 [F] | emerging_opposite_move 10:50:00 [F] | -0.3 / 26.9 | C/C/U | zone ['12989.3', '13000.5'] primary 13027.1 break 12986.3 |
| 11:57:30 | movement initiated (initial selection) | BUY | M:1000-10@115730 | unres (active) | – | – | – / – | C/C/U | zone ['12989.3', '13000.5'] primary 13027.1 break 12986.3 |
| 12:00:03 | issue | SELL | P:1200-12 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 12:00:03 | issue | BUY | P:1200-13 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 13:00:00 | break pending | BUY | M:1000-10@115730 | **CON** (active) | invalidation_held_at_m5_close 13:00:00 [B] | invalidation_held_at_m5_close 13:00:00 [B] | -12.1 / 44.1 | C/C/U | 12983 |
| 13:00:00 | break pending | BUY | P:1000-10 | **CON** (active) | invalidation_held_at_m5_close 13:00:00 [B] | invalidation_held_at_m5_close 13:00:00 [B] | -17.5 / 44.1 | C/C/U | 12983 |
| 13:00:03 | issue | BUY | P:1300-14 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 13:15:03 | issue | SELL | P:1315-15 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 14:00:00 | break restored | BUY | M:1000-10@115730 | **CON** (active) | failed_extension 14:00:00 [F] | failed_extension 14:00:00 [F] | -5.1 / 37.1 | C/C/U | 12990 |
| 14:00:00 | break restored | BUY | P:1000-10 | **CON** (active) | failed_extension 14:00:00 [F] | failed_extension 14:00:00 [F] | -10.5 / 37.1 | C/C/U | 12990 |
| 16:00:03 | issue | SELL | P:1600-16 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 18:30:03 | issue | SELL | P:1830-17 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 20:30:00 | STP exit: forced close | BUY | P:1000-10 | **SUP** (active) | resumption 20:00:00 [F] | deterioration_held_at_m5_close 19:40:00 [C] | -1.7 / 28.3 | C/C/U | 12998.4 (20:30 UK close) |
| 20:30:00 | STP exit: forced close | BUY | M:1000-10@115730 | **SUP** (active) | resumption 20:00:00 [F] | deterioration_held_at_m5_close 19:40:00 [C] | 3.7 / 28.3 | C/C/U | 12998.4 (20:30 UK close) |
| 22:05:03 | issue | SELL | P:2205-1 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 22:05:03 | issue | BUY | P:2205-2 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 22:45:03 | issue | BUY | P:2245-3 | unres (awaiti) | – | – | – / – | C/C/U |  |

Keeps (15-minute and hourly evaluations that kept a plan current), PMA verdict of the plan's own scenario at each keep:

| plan | supported | contradicted | unresolved |
|---|---|---|---|
| P:0000-2 | 2 | 0 | 0 |
| P:0115-3 | 1 | 0 | 0 |
| P:0200-4 | 2 | 3 | 3 |
| P:0330-5 | 0 | 0 | 1 |
| P:0630-6 | 3 | 0 | 0 |
| P:0815-7 | 2 | 0 | 2 |
| P:0830-8 | 1 | 1 | 2 |
| P:1000-10 | 9 | 1 | 3 |
| P:1000-9 | 0 | 0 | 1 |
| P:1115-11 | 1 | 0 | 0 |
| P:1200-12 | 0 | 0 | 1 |
| P:1200-13 | 4 | 1 | 2 |
| P:1300-14 | 2 | 1 | 1 |
| P:1315-15 | 1 | 0 | 0 |
| P:1600-16 | 3 | 6 | 5 |
| P:1830-17 | 1 | 1 | 0 |
| P:2205-1 | 2 | 0 | 2 |
| P:2205-2 | 0 | 1 | 1 |
| P:2245-3 | 0 | 0 | 1 |

## 2026-12-08

| time UTC | STP decision | dir | scenario | PMA | defining evidence | last contradicting | progress / remaining pips | 1d/4h/1h | detail |
|---|---|---|---|---|---|---|---|---|---|
| 00:00:03 | issue | SELL | P:0000-4 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 00:00:03 | issue | BUY | P:0000-5 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 02:15:03 | issue | BUY | P:0215-6 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 05:15:03 | issue | SELL | P:0515-7 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 08:00:03 | issue | SELL | P:0800-8 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 09:15:03 | issue | BUY | P:0915-9 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 10:30:03 | issue | SELL | P:1030-10 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 10:30:03 | issue | BUY | P:1030-11 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 11:45:03 | issue | BUY | P:1145-12 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 12:15:03 | issue | BUY | P:1215-13 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 12:30:03 | issue | SELL | P:1230-14 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 14:30:03 | issue | SELL | P:1430-15 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 16:00:03 | issue | SELL | P:1600-16 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 17:30:03 | issue | SELL | P:1730-17 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 17:30:03 | issue | BUY | P:1730-18 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 21:00:03 | issue | SELL | P:2100-19 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 21:00:03 | issue | BUY | P:2100-20 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 22:10:03 | issue | SELL | P:2210-1 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 22:10:03 | issue | BUY | P:2210-2 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 23:15:03 | issue | SELL | P:2315-3 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 23:15:03 | issue | BUY | P:2315-4 | unres (awaiti) | – | – | – / – | C/C/U |  |

Keeps (15-minute and hourly evaluations that kept a plan current), PMA verdict of the plan's own scenario at each keep:

| plan | supported | contradicted | unresolved |
|---|---|---|---|
| P:0000-4 | 7 | 2 | 2 |
| P:0000-5 | 4 | 4 | 5 |
| P:0215-6 | 0 | 0 | 1 |
| P:0515-7 | 0 | 0 | 2 |
| P:0800-8 | 4 | 0 | 4 |
| P:1030-10 | 1 | 2 | 0 |
| P:1030-11 | 0 | 0 | 1 |
| P:1145-12 | 3 | 3 | 1 |
| P:1215-13 | 2 | 1 | 1 |
| P:1230-14 | 0 | 1 | 0 |
| P:1430-15 | 1 | 0 | 0 |
| P:1600-16 | 4 | 2 | 1 |
| P:1730-17 | 0 | 2 | 0 |
| P:1730-18 | 2 | 1 | 0 |
| P:2100-19 | 0 | 0 | 1 |
| P:2100-20 | 0 | 0 | 1 |
| P:2210-1 | 0 | 0 | 1 |
| P:2210-2 | 0 | 0 | 1 |
| P:2315-3 | 0 | 0 | 1 |
| P:2315-4 | 0 | 0 | 1 |

## 2026-12-09

| time UTC | STP decision | dir | scenario | PMA | defining evidence | last contradicting | progress / remaining pips | 1d/4h/1h | detail |
|---|---|---|---|---|---|---|---|---|---|
| 00:00:03 | issue | SELL | P:0000-5 | unres (awaiti) | – | – | – / – | S/C/U |  |
| 00:00:03 | issue | BUY | P:0000-6 | unres (awaiti) | – | – | – / – | C/S/U |  |
| 00:30:03 | issue | BUY | P:0030-7 | unres (awaiti) | – | – | – / – | C/S/U |  |
| 06:00:03 | issue | SELL | P:0600-8 | unres (awaiti) | – | – | – / – | S/S/C |  |
| 08:00:03 | issue | SELL | P:0800-9 | unres (awaiti) | – | – | – / – | S/C/C |  |
| 08:15:03 | issue | BUY | P:0815-10 | unres (awaiti) | – | – | – / – | C/S/S |  |
| 09:00:03 | issue | SELL | P:0900-11 | unres (awaiti) | – | – | – / – | S/C/C |  |
| 11:15:03 | issue | BUY | P:1115-12 | unres (awaiti) | – | – | – / – | C/U/S |  |
| 12:00:03 | issue | SELL | P:1200-13 | unres (awaiti) | – | – | – / – | S/C/C |  |
| 12:15:03 | issue | BUY | P:1215-14 | unres (awaiti) | – | – | – / – | C/S/S |  |
| 12:45:03 | issue | BUY | P:1245-15 | unres (awaiti) | – | – | – / – | C/S/S |  |
| 13:15:03 | issue | SELL | P:1315-16 | unres (awaiti) | – | – | – / – | S/C/C |  |
| 15:51:15 | STP entry | BUY | P:1245-15 | **CON** (active) | deterioration_held_at_m5_close 15:45:00 [C] | deterioration_held_at_m5_close 15:45:00 [C] | 0.8 / 24.1 | C/S/S | at 13043.7 (STP-GBPUSD-20261209-1245-15#t1.v4) |
| 15:51:15 | STP entry | BUY | M:1245-15@155115 | unres (active) | – | – | – / – | C/S/S | at 13043.7 (STP-GBPUSD-20261209-1245-15#t1.v4) |
| 15:51:15 | movement initiated (initial selection) | BUY | P:1245-15 | **CON** (active) | deterioration_held_at_m5_close 15:45:00 [C] | deterioration_held_at_m5_close 15:45:00 [C] | 0.8 / 24.1 | C/S/S | zone ['13035.6', '13044.4'] primary 13070.0 break 13032.6 |
| 15:51:15 | movement initiated (initial selection) | BUY | M:1245-15@155115 | unres (active) | – | – | – / – | C/S/S | zone ['13035.6', '13044.4'] primary 13070.0 break 13032.6 |
| 16:17:30 | STP exit: stopped by IG | BUY | P:1245-15 | **CON** (active) | emerging_opposite_move 16:15:00 [F] | emerging_opposite_move 16:15:00 [F] | 0.5 / 24.4 | C/S/S | 13042.8 (the stop at IG (trailed to 13043.7)) |
| 16:17:30 | STP exit: stopped by IG | BUY | M:1245-15@155115 | **CON** (active) | emerging_opposite_move 16:15:00 [F] | emerging_opposite_move 16:15:00 [F] | 2.8 / 24.4 | C/S/S | 13042.8 (the stop at IG (trailed to 13043.7)) |
| 16:20:00 | STP entry | BUY | P:1245-15 | **CON** (active) | emerging_opposite_move 16:15:00 [F] | emerging_opposite_move 16:15:00 [F] | -1.9 / 26.8 | C/S/S | at 13044.2 (STP-GBPUSD-20261209-1245-15#t1.v5) |
| 16:20:00 | STP entry | BUY | M:1245-15@155115 | **CON** (active) | emerging_opposite_move 16:15:00 [F] | emerging_opposite_move 16:15:00 [F] | 0.4 / 26.8 | C/S/S | at 13044.2 (STP-GBPUSD-20261209-1245-15#t1.v5) |
| 16:25:00 | STP exit: stopped by IG | BUY | P:1245-15 | **CON** (active) | emerging_opposite_move 16:15:00 [F] | emerging_opposite_move 16:15:00 [F] | -1.8 / 26.7 | C/S/S | 13043.2 (the stop at IG (trailed to 13044.2)) |
| 16:25:00 | STP exit: stopped by IG | BUY | M:1245-15@155115 | **CON** (active) | emerging_opposite_move 16:15:00 [F] | emerging_opposite_move 16:15:00 [F] | 0.5 / 26.7 | C/S/S | 13043.2 (the stop at IG (trailed to 13044.2)) |
| 16:45:03 | issue | SELL | P:1645-17 | unres (awaiti) | – | – | – / – | S/C/C |  |
| 17:45:03 | issue | SELL | P:1745-18 | unres (awaiti) | – | – | – / – | S/C/C |  |
| 19:30:03 | issue | SELL | P:1930-19 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 19:30:03 | issue | BUY | P:1930-20 | unres (awaiti) | – | – | – / – | C/U/U |  |
| 19:45:03 | issue | SELL | P:1945-21 | unres (awaiti) | – | – | – / – | S/C/U |  |
| 19:45:03 | issue | BUY | P:1945-22 | unres (awaiti) | – | – | – / – | C/S/U |  |
| 20:01:15 | STP entry | BUY | P:1245-15 | **SUP** (active) | reclaim 20:00:00 [B] | invalidation_held_at_m5_close 19:50:00 [B] | 1.0 / 23.9 | C/S/U | at 13039.6 (STP-GBPUSD-20261209-1245-15#t1.v6) |
| 20:01:15 | STP entry | BUY | M:1245-15@155115 | **SUP** (active) | reclaim 20:00:00 [B] | invalidation_held_at_m5_close 19:50:00 [B] | 3.3 / 23.9 | C/S/U | at 13039.6 (STP-GBPUSD-20261209-1245-15#t1.v6) |
| 20:07:30 | STP exit: stopped by IG | BUY | P:1245-15 | **SUP** (active) | reclaim 20:00:00 [B] | invalidation_held_at_m5_close 19:50:00 [B] | 2.6 / 22.3 | C/S/U | 13035.8 (the stop at IG (trailed to 13039.6)) |
| 20:07:30 | STP exit: stopped by IG | BUY | M:1245-15@155115 | **SUP** (active) | reclaim 20:00:00 [B] | invalidation_held_at_m5_close 19:50:00 [B] | 4.9 / 22.3 | C/S/U | 13035.8 (the stop at IG (trailed to 13039.6)) |
| 20:27:30 | STP entry | BUY | P:1245-15 | **CON** (active) | invalidation_held_at_m5_close 20:20:00 [B] | invalidation_held_at_m5_close 20:20:00 [B] | -19.0 / 43.9 | C/S/U | at 13037.1 (STP-GBPUSD-20261209-1245-15#t1.v7) |
| 20:27:30 | STP entry | BUY | M:1245-15@155115 | **CON** (active) | invalidation_held_at_m5_close 20:20:00 [B] | invalidation_held_at_m5_close 20:20:00 [B] | -16.7 / 43.9 | C/S/U | at 13037.1 (STP-GBPUSD-20261209-1245-15#t1.v7) |
| 20:30:00 | STP exit: forced close | BUY | P:1245-15 | **SUP** (active) | reclaim 20:30:00 [B] | invalidation_held_at_m5_close 20:20:00 [B] | -12.2 / 37.1 | C/S/U | 13032.8 (20:30 UK close) |
| 20:30:00 | STP exit: forced close | BUY | M:1245-15@155115 | **SUP** (active) | reclaim 20:30:00 [B] | invalidation_held_at_m5_close 20:20:00 [B] | -9.9 / 37.1 | C/S/U | 13032.8 (20:30 UK close) |
| 21:00:03 | issue | SELL | P:2100-23 | unres (awaiti) | – | – | – / – | S/C/U |  |
| 22:15:00 | issue | SELL | P:2205-1 | unres (awaiti) | – | – | – / – | S/C/U |  |
| 22:15:00 | issue | BUY | P:2205-2 | unres (awaiti) | – | – | – / – | C/S/U |  |
| 22:30:03 | issue | BUY | P:2230-3 | unres (awaiti) | – | – | – / – | C/S/U |  |
| 23:30:03 | issue | SELL | P:2330-4 | unres (awaiti) | – | – | – / – | S/C/S |  |
| 23:45:03 | issue | SELL | P:2345-5 | unres (awaiti) | – | – | – / – | S/C/S |  |

Keeps (15-minute and hourly evaluations that kept a plan current), PMA verdict of the plan's own scenario at each keep:

| plan | supported | contradicted | unresolved |
|---|---|---|---|
| P:2210-1 | 1 | 0 | 0 |
| P:0000-5 | 0 | 1 | 0 |
| P:0000-6 | 11 | 4 | 1 |
| P:0600-8 | 3 | 0 | 0 |
| P:0815-10 | 3 | 0 | 6 |
| P:1115-12 | 1 | 0 | 1 |
| P:1200-13 | 1 | 2 | 1 |
| P:1245-15 | 13 | 11 | 2 |
| P:1645-17 | 3 | 1 | 0 |
| P:1945-21 | 2 | 1 | 0 |
| P:2100-23 | 0 | 0 | 1 |
| P:2205-1 | 1 | 1 | 2 |
| P:2230-3 | 3 | 0 | 1 |

## 2026-12-10

| time UTC | STP decision | dir | scenario | PMA | defining evidence | last contradicting | progress / remaining pips | 1d/4h/1h | detail |
|---|---|---|---|---|---|---|---|---|---|
| 00:00:03 | issue | BUY | P:0000-6 | unres (awaiti) | – | – | – / – | C/S/C |  |
| 00:30:03 | issue | SELL | P:0030-7 | unres (awaiti) | – | – | – / – | S/C/S |  |
| 00:45:03 | issue | BUY | P:0045-8 | unres (awaiti) | – | – | – / – | C/S/C |  |
| 02:15:03 | issue | SELL | P:0215-9 | unres (awaiti) | – | – | – / – | S/C/S |  |
| 07:15:03 | issue | SELL | P:0715-10 | unres (awaiti) | – | – | – / – | S/C/S |  |
| 07:30:03 | issue | SELL | P:0730-11 | unres (awaiti) | – | – | – / – | S/C/S |  |
| 07:45:03 | issue | SELL | P:0745-12 | unres (awaiti) | – | – | – / – | S/C/S |  |
| 08:15:03 | issue | SELL | P:0815-13 | unres (awaiti) | – | – | – / – | S/C/S |  |
| 08:15:03 | issue | BUY | P:0815-14 | unres (awaiti) | – | – | – / – | C/S/C |  |
| 08:45:03 | issue | SELL | P:0845-15 | unres (awaiti) | – | – | – / – | S/C/S |  |
| 09:30:03 | issue | SELL | P:0930-16 | unres (awaiti) | – | – | – / – | S/C/S |  |
| 10:15:00 | STP entry | SELL | P:0930-16 | **SUP** (active) | progress 10:10:00 [B] | – | -0.7 / 23.6 | S/C/S | at 13036.5 (STP-GBPUSD-20261210-0930-16#t1) |
| 10:15:00 | STP entry | SELL | M:0930-16@101500 | unres (active) | – | – | – / – | S/C/S | at 13036.5 (STP-GBPUSD-20261210-0930-16#t1) |
| 10:15:00 | movement initiated (initial selection) | SELL | P:0930-16 | **SUP** (active) | progress 10:10:00 [B] | – | -0.7 / 23.6 | S/C/S | zone ['13035.6', '13044.4'] primary 13012.7 break 13047.4 |
| 10:15:00 | movement initiated (initial selection) | SELL | M:0930-16@101500 | unres (active) | – | – | – / – | S/C/S | zone ['13035.6', '13044.4'] primary 13012.7 break 13047.4 |
| 11:00:03 | issue | SELL | P:1100-17 | unres (awaiti) | – | – | – / – | S/C/S |  |
| 11:30:03 | issue | SELL | P:1130-18 | unres (awaiti) | – | – | – / – | S/C/S |  |
| 12:57:30 | STP exit: half close | SELL | P:0930-16 | **SUP** (active) | protection_held 12:45:00 [F] | – | 21.4 / 1.5 | S/C/C | 13011.9 (its half-close target (the rest to its take profit) reached o |
| 12:57:30 | STP exit: half close | SELL | M:0930-16@101500 | **SUP** (active) | protection_held 12:45:00 [F] | – | 22.3 / 1.5 | S/C/C | 13011.9 (its half-close target (the rest to its take profit) reached o |
| 13:00:00 | at destination | down | M:0930-16@101500 | **SUP** (active) | progress 13:00:00 [B] | – | 26.0 / -2.2 | – | the origin COMPLETED (primary reached): a target, not a reversal; M co |
| 13:00:00 | at destination | down | P:0930-16 | **SUP** (active) | progress 13:00:00 [B] | – | 25.1 / -2.2 | – | the origin COMPLETED (primary reached): a target, not a reversal; M co |
| 13:00:03 | issue | SELL | P:1300-19 | unres (awaiti) | – | – | – / – | S/C/C |  |
| 13:15:00 | STP exit: forced close | SELL | P:0930-16 | **SUP** (active) | progress 13:05:00 [B] | – | 24.1 / -1.2 | S/C/C | 13013.4 (closed 15 minutes before big news) |
| 13:15:00 | STP exit: forced close | SELL | M:0930-16@101500 | **SUP** (active) | progress 13:05:00 [B] | – | 25.0 / -1.2 | S/C/C | 13013.4 (closed 15 minutes before big news) |
| 13:45:03 | issue | BUY | P:1345-20 | unres (awaiti) | – | – | – / – | C/S/C |  |
| 14:00:03 | issue | SELL | P:1400-21 | unres (awaiti) | – | – | – / – | S/C/C |  |
| 14:15:03 | issue | BUY | P:1415-22 | unres (awaiti) | – | – | – / – | C/S/U |  |
| 15:00:03 | issue | BUY | P:1500-23 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 15:04:55 | STP entry | BUY | P:1500-23 | unres (awaiti) | – | – | – / – | C/C/U | at 12952 (STP-GBPUSD-20261210-1500-23#t1) |
| 15:04:55 | STP entry | BUY | M:1500-23@150455 | unres (active) | – | – | – / – | C/C/U | at 12952 (STP-GBPUSD-20261210-1500-23#t1) |
| 15:04:55 | movement concluded by terminal arrival at 1500-23 | SELL | M:0930-16@101500 | **SUP** (active) | progress 15:00:00 [B] | deterioration_swing 13:50:00 [F] | 84.3 / -60.5 | S/S/U | tick 15:04:55.000 |
| 15:04:55 | movement concluded by terminal arrival at 1500-23 | SELL | P:1500-23 | unres (awaiti) | – | – | – / – | S/S/U | tick 15:04:55.000 |
| 15:04:55 | movement concluded by terminal arrival at 1500-23 | SELL | M:1500-23@150455 | unres (active) | – | – | – / – | S/S/U | tick 15:04:55.000 |
| 15:04:55 | movement initiated (terminal arrival) | BUY | P:1500-23 | unres (awaiti) | – | – | – / – | C/C/U | zone ['12950', '12956.7'] primary 12990.5 break 12947 |
| 15:04:55 | movement initiated (terminal arrival) | BUY | M:1500-23@150455 | unres (active) | – | – | – / – | C/C/U | zone ['12950', '12956.7'] primary 12990.5 break 12947 |
| 15:05:00 | STP exit: stopped by IG | BUY | P:1500-23 | **SUP** (active) | resumption 15:05:00 [B] | invalidation_breach 15:05:00 [B] | -6.2 / 40.0 | C/C/U | 12950.6 (the stop at IG (trailed to 12952)) |
| 15:05:00 | STP exit: stopped by IG | BUY | M:1500-23@150455 | **SUP** (active) | resumption 15:05:00 [B] | invalidation_breach 15:05:00 [B] | 0.0 / 40.0 | C/C/U | 12950.6 (the stop at IG (trailed to 12952)) |
| 16:00:00 | break pending | BUY | M:1500-23@150455 | **CON** (active) | invalidation_held_at_m5_close 15:50:00 [B] | invalidation_held_at_m5_close 15:50:00 [B] | -19.0 / 59.0 | C/C/U | 12931.5 |
| 16:00:00 | break pending | BUY | P:1500-23 | **CON** (active) | invalidation_held_at_m5_close 15:50:00 [B] | invalidation_held_at_m5_close 15:50:00 [B] | -25.2 / 59.0 | C/C/U | 12931.5 |
| 16:00:03 | issue | BUY | P:1600-24 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 16:45:03 | issue | BUY | P:1645-25 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 17:00:00 | break restored | BUY | M:1500-23@150455 | **SUP** (active) | m5_structure_aligned 17:00:00 [F] | invalidation_breach 16:45:00 [B] | 1.3 / 38.7 | C/C/U | 12951.8 |
| 17:00:00 | break restored | BUY | P:1500-23 | **SUP** (active) | m5_structure_aligned 17:00:00 [F] | invalidation_breach 16:45:00 [B] | -4.9 / 38.7 | C/C/U | 12951.8 |
| 18:00:00 | break pending | BUY | M:1500-23@150455 | **CON** (active) | deterioration_held_at_m5_close 17:30:00 [C] | deterioration_held_at_m5_close 17:30:00 [C] | -21.2 / 61.2 | C/C/U | 12929.3 |
| 18:00:00 | break pending | BUY | P:1500-23 | **CON** (active) | deterioration_held_at_m5_close 17:30:00 [C] | deterioration_held_at_m5_close 17:30:00 [C] | -27.4 / 61.2 | C/C/U | 12929.3 |
| 19:00:03 | issue | BUY | P:1900-26 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 20:00:03 | issue | SELL | P:2000-27 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 20:00:03 | issue | BUY | P:2000-28 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 20:15:03 | issue | SELL | P:2015-29 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 20:30:03 | issue | SELL | P:2030-30 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 21:00:00 | invalidated | BUY | M:1500-23@150455 | **CON** (active) | deterioration_held_at_m5_close 20:55:00 [C] | deterioration_held_at_m5_close 20:55:00 [C] | -48.5 / 88.5 | C/C/U | 12902 |
| 21:00:00 | invalidated | BUY | P:1500-23 | **CON** (active) | deterioration_held_at_m5_close 20:55:00 [C] | deterioration_held_at_m5_close 20:55:00 [C] | -54.7 / 88.5 | C/C/U | 12902 |
| 21:00:03 | issue | BUY | P:2100-31 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 21:15:03 | issue | SELL | P:2115-32 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 22:05:03 | issue | SELL | P:2205-1 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 22:05:03 | issue | BUY | P:2205-2 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 22:30:03 | issue | BUY | P:2230-3 | unres (awaiti) | – | – | – / – | C/C/U |  |

Keeps (15-minute and hourly evaluations that kept a plan current), PMA verdict of the plan's own scenario at each keep:

| plan | supported | contradicted | unresolved |
|---|---|---|---|
| P:2345-5 | 0 | 0 | 1 |
| P:0000-6 | 8 | 6 | 3 |
| P:0030-7 | 2 | 0 | 0 |
| P:0215-9 | 1 | 0 | 0 |
| P:0730-11 | 1 | 0 | 0 |
| P:0815-14 | 2 | 1 | 0 |
| P:0930-16 | 2 | 0 | 1 |
| P:1100-17 | 0 | 0 | 1 |
| P:1130-18 | 1 | 0 | 0 |
| P:1300-19 | 2 | 0 | 0 |
| P:1400-21 | 10 | 2 | 0 |
| P:1500-23 | 1 | 0 | 0 |
| P:1600-24 | 1 | 2 | 0 |
| P:1645-25 | 1 | 0 | 0 |
| P:1900-26 | 2 | 0 | 0 |
| P:2000-28 | 1 | 2 | 0 |
| P:2030-30 | 0 | 0 | 1 |
| P:2100-31 | 1 | 1 | 1 |
| P:2205-2 | 1 | 1 | 1 |

## 2026-12-11

| time UTC | STP decision | dir | scenario | PMA | defining evidence | last contradicting | progress / remaining pips | 1d/4h/1h | detail |
|---|---|---|---|---|---|---|---|---|---|
| 00:00:03 | issue | SELL | P:0000-4 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 00:00:03 | issue | BUY | P:0000-5 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 02:00:03 | issue | BUY | P:0200-6 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 05:00:03 | issue | SELL | P:0500-7 | unres (awaiti) | – | – | – / – | S/S/S |  |
| 07:15:03 | issue | BUY | P:0715-8 | unres (awaiti) | – | – | – / – | C/C/S |  |
| 07:30:03 | issue | SELL | P:0730-9 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 07:47:30 | STP entry | SELL | P:0730-9 | unres (awaiti) | – | – | 6.0 / 25.9 | S/S/U | at 12950.6 (STP-GBPUSD-20261211-0730-9#t1) |
| 07:47:30 | STP entry | SELL | M:0730-9@074730 | unres (active) | – | – | – / – | S/S/U | at 12950.6 (STP-GBPUSD-20261211-0730-9#t1) |
| 07:47:30 | movement initiated (initial selection) | SELL | P:0730-9 | unres (awaiti) | – | – | 6.0 / 25.9 | S/S/U | zone ['12950', '12960.3'] primary 12918.1 break 12963.3 |
| 07:47:30 | movement initiated (initial selection) | SELL | M:0730-9@074730 | unres (active) | – | – | – / – | S/S/U | zone ['12950', '12960.3'] primary 12918.1 break 12963.3 |
| 08:30:03 | issue | BUY | P:0830-10 | unres (awaiti) | – | – | – / – | C/C/U |  |
| 08:57:30 | STP exit: stopped by IG | SELL | P:0730-9 | **CON** (active) | deterioration_swing 08:55:00 [F] | deterioration_swing 08:55:00 [F] | -12.8 / 44.7 | S/S/U | 12970.2 (the stop at IG) |
| 08:57:30 | STP exit: stopped by IG | SELL | M:0730-9@074730 | **CON** (active) | deterioration_swing 08:55:00 [F] | deterioration_swing 08:55:00 [F] | -12.2 / 44.7 | S/S/U | 12970.2 (the stop at IG) |
| 09:00:00 | break pending | SELL | M:0730-9@074730 | **CON** (active) | invalidation_held_at_m5_close 09:00:00 [B] | invalidation_held_at_m5_close 09:00:00 [B] | -16.5 / 49.0 | S/S/U | 12967.1 |
| 09:00:00 | break pending | SELL | P:0730-9 | **CON** (active) | invalidation_held_at_m5_close 09:00:00 [B] | invalidation_held_at_m5_close 09:00:00 [B] | -17.1 / 49.0 | S/S/U | 12967.1 |
| 09:00:03 | issue | SELL | P:0900-11 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 11:00:00 | STP entry | SELL | P:0730-9 | unres (active) | m5_structure_mixed 10:55:00 [F] | invalidation_breach 10:50:00 [B] | -6.1 / 38.0 | S/S/U | at 12956.4 (STP-GBPUSD-20261211-0730-9#t1.v4) |
| 11:00:00 | STP entry | SELL | M:0730-9@074730 | unres (active) | m5_structure_mixed 10:55:00 [F] | invalidation_breach 10:50:00 [B] | -5.5 / 38.0 | S/S/U | at 12956.4 (STP-GBPUSD-20261211-0730-9#t1.v4) |
| 11:00:00 | break restored | SELL | M:0730-9@074730 | unres (active) | m5_structure_mixed 10:55:00 [F] | invalidation_breach 10:50:00 [B] | -5.5 / 38.0 | S/S/U | 12956.1 |
| 11:00:00 | break restored | SELL | P:0730-9 | unres (active) | m5_structure_mixed 10:55:00 [F] | invalidation_breach 10:50:00 [B] | -6.1 / 38.0 | S/S/U | 12956.1 |
| 13:00:00 | STP exit: close | SELL | P:0730-9 | **CON** (active) | invalidation_held_at_m5_close 13:00:00 [B] | invalidation_held_at_m5_close 13:00:00 [B] | -14.2 / 46.1 | S/S/U | 12965.7 (STP's zone break: the Fri 11 Dec 12:00 GMT hourly candle clos |
| 13:00:00 | STP exit: close | SELL | M:0730-9@074730 | **CON** (active) | invalidation_held_at_m5_close 13:00:00 [B] | invalidation_held_at_m5_close 13:00:00 [B] | -13.6 / 46.1 | S/S/U | 12965.7 (STP's zone break: the Fri 11 Dec 12:00 GMT hourly candle clos |
| 13:00:00 | break pending | SELL | M:0730-9@074730 | **CON** (active) | invalidation_held_at_m5_close 13:00:00 [B] | invalidation_held_at_m5_close 13:00:00 [B] | -13.6 / 46.1 | S/S/U | 12964.2 |
| 13:00:00 | break pending | SELL | P:0730-9 | **CON** (active) | invalidation_held_at_m5_close 13:00:00 [B] | invalidation_held_at_m5_close 13:00:00 [B] | -14.2 / 46.1 | S/S/U | 12964.2 |
| 14:00:00 | break restored | SELL | M:0730-9@074730 | unres (active) | consolidation 14:00:00 [X] | deterioration_swing 13:15:00 [F] | 6.0 / 26.5 | S/S/U | 12944.6 |
| 14:00:00 | break restored | SELL | P:0730-9 | unres (active) | consolidation 14:00:00 [X] | deterioration_swing 13:15:00 [F] | 5.4 / 26.5 | S/S/U | 12944.6 |
| 15:00:03 | issue | SELL | P:1500-12 | unres (awaiti) | – | – | – / – | S/S/U |  |
| 15:05:00 | at destination | down | M:0730-9@074730 | **SUP** (active) | progress 15:05:00 [B] | deterioration_swing 13:15:00 [F] | 26.0 / 6.5 | – | the origin COMPLETED (primary reached): a target, not a reversal; M co |
| 15:05:00 | at destination | down | P:0730-9 | **SUP** (active) | progress 15:05:00 [B] | deterioration_swing 13:15:00 [F] | 25.4 / 6.5 | – | the origin COMPLETED (primary reached): a target, not a reversal; M co |

Keeps (15-minute and hourly evaluations that kept a plan current), PMA verdict of the plan's own scenario at each keep:

| plan | supported | contradicted | unresolved |
|---|---|---|---|
| P:2230-3 | 1 | 0 | 1 |
| P:0000-4 | 4 | 1 | 4 |
| P:0000-5 | 0 | 0 | 1 |
| P:0200-6 | 0 | 0 | 1 |
| P:0500-7 | 1 | 0 | 4 |
| P:0715-8 | 2 | 0 | 0 |
| P:0730-9 | 3 | 2 | 7 |
| P:0830-10 | 6 | 2 | 5 |
| P:1500-12 | 4 | 1 | 0 |

## The decision sequence per acted plan (roadmap 7.1 steps 1-6)

Step 1-2 and 4 are the planner's own published fields copied into the shared record (planner/prospective.py, producer C3); step 3 is the existing news/calendar.py expected direction, a forecast only; step 5 is the PMA movement status of the plan's own scenario at each STP decision; step 6 is STP's own execution and management (approved Build 2 rules, unchanged).

### STP-GBPUSD-20261207-1000-10

1. Structure: dominant BEARISH, condition CORRECTION_ACTIVE, 4h BEARISH; daily: lower highs and lower lows: swing highs 13503.1 then 13134.7, swing lows 13272.5 then 13010.1.
2. Anticipated: up (countertrend reversal: DOWN into support, then UP); origin 13000.5 (weekly pivot); zone 12989.3-13000.5 Major; destinations intermediate 13007.6, primary 13027.1, extended 13083.8; turning locations 13027.1 (structural), 13007.6 (structural), 13083.8 (structural), 13095.7 (structural), 13268.1 (structural), 13044.4 (structural); credibility NEAR.
3. News (forecast only): no big release in the window: unresolved.
4. Entry zone 12989.3-13000.5, invalidation (hourly close) 12986.3, structure break 12914.3, destination 13027.1; reward to invalidation 1.9, TDST reward to risk 1.33 (existing calculations, no threshold).
5-6. PMA status at each STP decision:

   - 12-07T11:57:30 STP entry: **continuing** (protection_held 11:55:00)
   - 12-07T11:57:30 movement initiated (initial selection): **continuing** (protection_held 11:55:00)
   - 12-07T13:00:00 break pending: **failing** (invalidation_held_at_m5_close 13:00:00)
   - 12-07T14:00:00 break restored: **reversing** (failed_extension 14:00:00)
   - 12-07T20:30:00 STP exit: forced close: **continuing** (resumption 20:00:00)

### STP-GBPUSD-20261209-1245-15

1. Structure: dominant NEUTRAL, condition CONTINUATION, 4h NEUTRAL; daily: lower highs and lower lows: swing highs 13503.1 then 13134.7, swing lows 13272.5 then 13010.1.
2. Anticipated: up (None: DOWN into support, then UP); origin 13044.2 (daily R2); zone 13035.6-13045.1 Major; destinations intermediate 13046.1, primary 13070.0, extended 13083.8; turning locations 13070.0 (structural), 13083.8 (structural), 13095.7 (structural), 13268.1 (structural), 13046.1 (structural), 13128.6 (structural); projection candidates 13045.4 (projection: fibonacci), 13057.8 (projection: fibonacci); credibility NEAR.
3. News (forecast only): no big release in the window: unresolved.
4. Entry zone 13035.6-13045.1, invalidation (hourly close) 13032.6, structure break 12975.4, destination 13070.0; reward to invalidation 2.2, TDST reward to risk None (existing calculations, no threshold).
5-6. PMA status at each STP decision:

   - 12-09T15:51:15 STP entry: **failing** (deterioration_held_at_m5_close 15:45:00)
   - 12-09T15:51:15 movement initiated (initial selection): **failing** (deterioration_held_at_m5_close 15:45:00)
   - 12-09T16:17:30 STP exit: stopped by IG: **reversing** (emerging_opposite_move 16:15:00)
   - 12-09T16:20:00 STP entry: **reversing** (emerging_opposite_move 16:15:00)
   - 12-09T16:25:00 STP exit: stopped by IG: **reversing** (emerging_opposite_move 16:15:00)
   - 12-09T20:01:15 STP entry: **continuing** (reclaim 20:00:00)
   - 12-09T20:07:30 STP exit: stopped by IG: **continuing** (reclaim 20:00:00)
   - 12-09T20:27:30 STP entry: **failing** (invalidation_held_at_m5_close 20:20:00)
   - 12-09T20:30:00 STP exit: forced close: **continuing** (reclaim 20:30:00)

### STP-GBPUSD-20261210-0930-16

1. Structure: dominant NEUTRAL, condition CORRECTION_ACTIVE, 4h NEUTRAL; daily: lower highs and lower lows: swing highs 13503.1 then 13134.7, swing lows 13010.1 then 12917.3.
2. Anticipated: down (None: UP into resistance, then DOWN); origin 13037.3 (historical daily swing low); zone 13035.6-13044.4 Major; destinations intermediate 13027.6, primary 13012.7, extended 13000.5; turning locations 13012.7 (structural), 13000.5 (structural), 13027.6 (structural), 13020.5 (structural), 12917.3 (structural), 12978.6 (structural); credibility PLAUSIBLE.
3. News (forecast only): 12-10T13:30 no direction (the headline releases (headline CPI: Inflation Rate MoM up, Inflation Rate YoY i).
4. Entry zone 13035.6-13044.4, invalidation (hourly close) 13047.4, structure break 13065.8, destination 13012.7; reward to invalidation 2.4, TDST reward to risk None (existing calculations, no threshold).
5-6. PMA status at each STP decision:

   - 12-10T10:15:00 STP entry: **materialising** (progress 10:10:00)
   - 12-10T10:15:00 movement initiated (initial selection): **materialising** (progress 10:10:00)
   - 12-10T12:57:30 STP exit: half close: **continuing** (protection_held 12:45:00)
   - 12-10T13:00:00 at destination: **continuing** (progress 13:00:00)
   - 12-10T13:15:00 STP exit: forced close: **continuing** (progress 13:05:00)

### STP-GBPUSD-20261210-1500-23

1. Structure: dominant NEUTRAL, condition CORRECTION_ACTIVE, 4h NEUTRAL; daily: lower highs and lower lows: swing highs 13503.1 then 13134.7, swing lows 13010.1 then 12917.3.
2. Anticipated: up (None: DOWN into support, then UP); origin 12950 (round number); zone 12950-12956.7 Moderate; destinations intermediate 12960.3, primary 12990.5, extended 13002.5; turning locations 12990.5 (structural), 13002.5 (structural), 13013.9 (structural), 13023.6 (structural), 13035.6 (structural), 13083.1 (structural); credibility NEAR.
3. News (forecast only): no big release in the window: unresolved.
4. Entry zone 12950-12956.7, invalidation (hourly close) 12947, structure break 12948.5, destination 12990.5; reward to invalidation 13.5, TDST reward to risk None (existing calculations, no threshold).
5-6. PMA status at each STP decision:

   - 12-10T15:04:55 STP entry: **awaiting arrival** (None )
   - 12-10T15:04:55 movement concluded by terminal arrival at 1500-23: **awaiting arrival** (None )
   - 12-10T15:04:55 movement initiated (terminal arrival): **awaiting arrival** (None )
   - 12-10T15:05:00 STP exit: stopped by IG: **materialising** (resumption 15:05:00)
   - 12-10T16:00:00 break pending: **failing** (invalidation_held_at_m5_close 15:50:00)
   - 12-10T17:00:00 break restored: **continuing** (m5_structure_aligned 17:00:00)
   - 12-10T18:00:00 break pending: **failing** (deterioration_held_at_m5_close 17:30:00)
   - 12-10T21:00:00 invalidated: **reversing** (deterioration_held_at_m5_close 20:55:00)

### STP-GBPUSD-20261211-0730-9

1. Structure: dominant NEUTRAL, condition CORRECTION_ACTIVE, 4h NEUTRAL; daily: lower highs and lower lows: swing highs 13503.1 then 13134.7, swing lows 13010.1 then 12917.3.
2. Anticipated: down (None: UP into resistance, then DOWN); origin 12951.1 (daily pivot); zone 12950-12960.3 Major; destinations intermediate 12928.3, primary 12918.1, extended 12907.1; turning locations 12918.1 (structural), 12907.1 (structural), 12852.6 (structural), 12816.2 (structural), 12800 (structural), 12715.5 (structural); credibility PLAUSIBLE.
3. News (forecast only): no big release in the window: unresolved.
4. Entry zone 12950-12960.3, invalidation (hourly close) 12963.3, structure break 13065.8, destination 12918.1; reward to invalidation 2.7, TDST reward to risk None (existing calculations, no threshold).
5-6. PMA status at each STP decision:

   - 12-11T07:47:30 STP entry: **awaiting arrival** (None )
   - 12-11T07:47:30 movement initiated (initial selection): **awaiting arrival** (None )
   - 12-11T08:57:30 STP exit: stopped by IG: **failing** (deterioration_swing 08:55:00)
   - 12-11T09:00:00 break pending: **failing** (invalidation_held_at_m5_close 09:00:00)
   - 12-11T11:00:00 STP entry: **unresolved** (m5_structure_mixed 10:55:00)
   - 12-11T11:00:00 break restored: **unresolved** (m5_structure_mixed 10:55:00)
   - 12-11T13:00:00 STP exit: close: **failing** (invalidation_held_at_m5_close 13:00:00)
   - 12-11T13:00:00 break pending: **failing** (invalidation_held_at_m5_close 13:00:00)
   - 12-11T14:00:00 break restored: **unresolved** (consolidation 14:00:00)
   - 12-11T15:05:00 at destination: **continuing** (progress 15:05:00)

## Releases: forecast (news/calendar.py) beside the PMA-observed response

Forecast = the existing expected direction (forecast vs previous, headline precedence). Price before = last chart-side price before the release; after = at the end of the existing big-news no-new-trades window. The stored calendar is a later snapshot: forecast revisions and the actual's availability time are not recorded there, so point-in-time availability of the forecast is not proven (actual and surprise: news build).

| release | forecast | price before | after | actual move | forecast vs move | plan | plan dir | forecast vs plan | PMA before | PMA after | response evidence |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:2205-1 | down | no direction | failing | unresolved | 13:35:00 reclaim, 13:35:00 resumption, 13:50:00 deterioration_swing, 13:50:00 resumption |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:2205-2 | up | no direction | continuing | unresolved | 13:35:00 invalidation_breach, 13:35:00 invalidation_held_at_m5_close, 13:50:00 resumption, 13:50:00 deterioration_swing |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:2230-3 | up | no direction | failing | unresolved | 13:50:00 resumption, 13:50:00 deterioration_swing, 13:50:00 m5_structure_mixed |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:2330-4 | down | no direction | awaiting arrival | awaiting arrival |  |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:2345-5 | down | no direction | failing | unresolved | 13:35:00 reclaim, 13:35:00 resumption, 13:50:00 deterioration_swing, 13:50:00 resumption |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:0000-6 | up | no direction | failing | unresolved | 13:50:00 resumption, 13:50:00 deterioration_swing, 13:50:00 m5_structure_mixed |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:0030-7 | down | no direction | failing | unresolved | 13:35:00 reclaim, 13:35:00 resumption, 13:50:00 deterioration_swing, 13:50:00 resumption |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:0045-8 | up | no direction | continuing | unresolved | 13:35:00 invalidation_breach, 13:35:00 invalidation_held_at_m5_close, 13:50:00 resumption, 13:50:00 deterioration_swing |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:0215-9 | down | no direction | failing | unresolved | 13:35:00 invalidation_breach, 13:35:00 reclaim, 13:35:00 reclaim, 13:35:00 resumption |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:0715-10 | down | no direction | failing | unresolved | 13:35:00 reclaim, 13:35:00 resumption, 13:50:00 deterioration_swing, 13:50:00 resumption |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:0730-11 | down | no direction | failing | unresolved | 13:35:00 invalidation_breach, 13:35:00 reclaim, 13:35:00 reclaim, 13:35:00 resumption |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:0745-12 | down | no direction | failing | unresolved | 13:35:00 reclaim, 13:35:00 resumption, 13:50:00 deterioration_swing, 13:50:00 resumption |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:0815-13 | down | no direction | continuing | unresolved | 13:30:00 invalidation_breach, 13:30:00 reclaim, 13:35:00 invalidation_breach, 13:35:00 reclaim |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:0815-14 | up | no direction | failing | unresolved | 13:35:00 invalidation_breach, 13:35:00 invalidation_held_at_m5_close, 13:50:00 resumption, 13:50:00 deterioration_swing |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:0845-15 | down | no direction | failing | unresolved | 13:35:00 destination_reached, 13:35:00 reclaim, 13:35:00 reclaim, 13:35:00 resumption |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:0930-16 | down | no direction | failing | unresolved | 13:35:00 reclaim, 13:35:00 resumption, 13:50:00 deterioration_swing, 13:50:00 resumption |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | M:0930-16@101500 | down | no direction | failing | unresolved | 13:35:00 reclaim, 13:35:00 resumption, 13:50:00 deterioration_swing, 13:50:00 resumption |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:1100-17 | down | no direction | awaiting arrival | unresolved | 13:35:00 destination_reached, 13:35:00 progress, 13:50:00 deterioration_swing, 13:50:00 resumption |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:1130-18 | down | no direction | failing | unresolved | 13:35:00 invalidation_breach, 13:35:00 reclaim, 13:35:00 reclaim, 13:35:00 resumption |
| 12-10T13:30 | no direction | 13021.9 | 12998.6 | down | – | P:1300-19 | down | no direction | continuing | unresolved | 13:35:00 destination_reached, 13:35:00 reclaim, 13:35:00 progress, 13:50:00 deterioration_swing |

## Evidence produced (all scenarios)

| kind | relation | tag | count |
|---|---|---|---|
| arrival_at_origin | unresolved | B | 95 |
| consolidation | unresolved | X | 173 |
| destination_reached | supporting | B | 72 |
| deterioration | contradicting | B | 1049 |
| deterioration_held_at_m5_close | contradicting | C | 1049 |
| deterioration_swing | contradicting | F | 672 |
| deterioration_swing | unresolved | F | 41 |
| emerging_opposite_move | contradicting | F | 199 |
| emerging_opposite_move | unresolved | F | 20 |
| failed_extension | contradicting | F | 666 |
| failed_extension | unresolved | F | 52 |
| invalidation_breach | contradicting | B | 564 |
| invalidation_held_at_m5_close | contradicting | B | 290 |
| m5_structure_aligned | supporting | F | 200 |
| m5_structure_aligned | unresolved | F | 20 |
| m5_structure_mixed | unresolved | F | 983 |
| progress | supporting | B | 1172 |
| progress_swing | supporting | F | 451 |
| progress_swing | unresolved | F | 63 |
| protection_held | supporting | F | 383 |
| protection_held | unresolved | F | 63 |
| reclaim | supporting | B | 745 |
| resumption | supporting | B | 149 |
| resumption | supporting | F | 605 |
| scenario_ended | unresolved | S | 109 |

Scenarios: 109 (104 plans, 5 movements).
