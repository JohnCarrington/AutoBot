# Original NMS price-leg experiment — 9 December 2026

**Research only. Failed the profitability benchmark. Not a deployment candidate.**
Base: `5f7365f830eced61a35c8d71ac37cb3774e2dcbd`. No existing runtime file,
configuration, execution or production service was changed by this experiment.

## Basis

Original NMS reference: JohnCarrington/AutoBot_161,
`nms/v3-prod-upgrade-20261013`, market_structure.py and normal_market_state.py.
Also see autobot_reports, nms_a4_trend_authoritative_fix_20260919.md and
nms_audit_for_new_bot_20261106.md.

The experiment reuses the original defaults: a strict swing takes three completed
bars on either side, HH/HL or LH/LL establishes direction, and three closes
two pips beyond a confirmed protected swing establish a break in structure.
A temporarily neutral swing sequence does not end an established leg.
A continuation requires a new extreme with a more favourable pullback.
At 06:00 UK an existing confirmed leg with agreeing structure supplies a
trend-day signal. The tracker labels 06:00, 10:00 and 14:00 sessions.
The 10:00/14:00 labels do not themselves compel an entry or reversal.

One position at a time, actual historical executable bid/ask closing quotes,
existing example-config slow-grind stop (15 pips), existing hours and scheduled
BIG news windows if supplied. Stops take priority when intrabar ordering is
unknown. Reversal watch begins after 20 pips for pre-14:00 entries or 30 pips
for NY entries; this is not a fixed TP. In this prototype the watch is recorded,
but the same structural reversal criterion applies before and after activation.
All trades are closed by the scheduled 20:30 close. No daily quota or
hindsight-selected turning points were used.

## Historical benchmark

GBPUSD recorded five-minute bid/ask candles for eight September trading days.
The two right columns are the earlier hindsight optima with a maximum of three
or four non-overlapping trades respectively, NOT executable results.

| Date | Trades | Replay net pips | Hindsight 3 | Hindsight 4 |
|---|---:|---:|---:|---:|
| 14 Sep | 4 | -18.2 | 107.2 | 126.5 |
| 15 Sep | 3 | -27.1 | 75.9 | 86.6 |
| 16 Sep | 2 | 75.8 | 137.6 | 146.9 |
| 17 Sep | 4 | -53.1 | 147.8 | 171.6 |
| 18 Sep | 2 | 4.5 | 104.0 | 113.4 |
| 21 Sep | 3 | -20.4 | 67.8 | 76.1 |
| 22 Sep | 2 | 14.6 | 138.8 | 157.1 |
| 23 Sep | 4 | 7.0 | 144.3 | 166.8 |
| Total | 24 | -16.9 | 923.4 | 1045.0 |

Average three trades per day, -2.11 net pips/day. The 16 September 09:05 sell
ran to the scheduled close for +90.8 pips. Repeated wrong-direction reversals
and slow recognition of reversals drove losses elsewhere. The earlier
multi-strategy candidate recorded 118 entries and +30.90 net closed pips
over these dates; it used different strategy and admission arrangements,
so this is a descriptive comparison, not a controlled attribution.

The hindsight test establishes opportunity only; it cannot establish whether
the move could have been recognised and traded in real time.

## Reproduction

With recorded data imported in the normal CandleStore layout:

    python -m pytest -q tests/technical/test_price_legs.py
    python -m research.price_leg_replay /path/to/GBPUSD 2026-09-13T00:00:00+00:00 2026-09-24T00:00:00+00:00

13 targeted tests passed, including non-repainting swing confirmation, protected
swing reversal, gaps, quote side, stop ordering, watch thresholds and news gate.
Results and tests reproduced on the clean base. No full suite or live acceptance
performed for this standalone research branch.

Historical calendar for the eight days was unavailable in this replay; the
calendar gate was exercised with a synthetic event. The optional calendar flag
accepts the existing historical events JSON format. Unmatched calendar logs go
to a temporary folder, never the running bot's news directory.

## Outstanding

The core price-leg implementation does not yet produce profitable entries or
exits on this benchmark. H1 completed candles are recorded but not used as
trade gates; H4/D1 context, structural barriers, and genuine historical economic
calendar coverage are not yet included. The 10:00 and 14:00 reassessment and
reversal-watch decisions require validation. No live integration, parameter
optimisation or deployment recommended on these results.

## Detailed recorded replay

```text
WARNING: no historical economic calendar supplied; price-only replay.
2026-09-14 4 -18.2 open 0
  06:00 sell 12:15 12.3 protected pullback broke after watch
  12:15 buy 13:40 -15.0 broker stop
  13:50 sell 16:55 -15.0 broker stop
  17:55 buy 20:30 -0.5 scheduled close
2026-09-15 3 -27.1 open 0
  06:00 sell 15:00 -9.8 price leg invalidated
  15:00 buy 16:40 -15.0 broker stop
  16:50 sell 20:30 -2.3 scheduled close
2026-09-16 2 75.8 open 0
  06:00 buy 09:00 -15.0 broker stop
  09:05 sell 20:30 90.8 scheduled close
2026-09-17 4 -53.1 open 0
  06:00 sell 07:25 -10.5 price leg invalidated
  07:25 buy 12:05 -15.0 broker stop
  12:15 sell 13:15 -15.0 broker stop
  16:35 sell 20:30 -12.6 scheduled close
2026-09-18 2 4.5 open 0
  12:40 sell 15:55 -15.0 broker stop
  16:30 buy 20:30 19.5 scheduled close
2026-09-21 3 -20.4 open 0
  06:00 sell 09:20 -5.3 price leg invalidated
  09:20 buy 15:10 -15.0 broker stop
  15:15 sell 20:30 -0.1 scheduled close
2026-09-22 2 14.6 open 0
  06:00 buy 07:10 -15.0 broker stop
  07:15 sell 20:30 29.6 scheduled close
2026-09-23 4 7.0 open 0
  06:00 sell 12:10 22.3 protected pullback broke after watch
  12:10 buy 12:40 -15.0 broker stop
  13:35 sell 14:30 -15.0 broker stop
  14:50 sell 20:30 14.7 scheduled close
TOTAL 24 -16.9
```
