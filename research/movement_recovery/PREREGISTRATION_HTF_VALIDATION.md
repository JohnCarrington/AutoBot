# HTF recognition validation: weekly against weekly, daily against daily (pre-registration)

Written Sunday 20 December 2026, about 13:30 UTC, by Claude, before any scored run. Its sha256 is recorded in the
report and in `out/htf_validation/PREREG_SHA256` before the scored run is started. The harness was debugged only on
periods already used by earlier work (`--debug`: daily 6 Jan–1 Apr 2025, weekly 2024); the two scored periods below
have not been run by this harness. No number below is new: the definitions use existing settings; the acceptance rule
is the owner's frozen rule from `PREREGISTRATION.md` section 2 (18 Dec), unchanged.

## What is tested
The shared assessment's selected weekly and daily readings (`htf_context.SharedContext` providers =
`protected_context.ProtectedSequence`, fed through the broker feed at each candle's availability time):
- **S 1d:** planner.structure swings (approved daily rule 3/110/6) and P-B12 sequence; protection retained through
  mixed until planner.broke (P-B10/P-B11 close rule).
- **S 1w:** research reading, no approved weekly rule: Williams W1 weekly swings + planner sequence + planner.broke.

Comparators (same candles, same availability):
- **B1:** Build 1's 19 Dec definitions (1d planner sequence + the planner structure's own first `broken` as
  invalidation; 1w Williams W1 + P-B12 sequence, no break).
- **C1:** native C1 campaign direction (recognition_context.EvidenceEngine, unchanged C1 state route).

## Data
The server's broker candle store, read only: `/opt/autobot/data/candles/GBPUSD` 1w (13 Nov 2022 – 18 Dec 2026)
and 1d (7 Nov 2024 – 18 Dec 2026), bid/ask, chart side = settings (sell). Most of the history was imported whole from
the broker (parts 0 of 0); it is used at its candle end. Partial candles use the builder's availability rule.
Warm-up: all stored history before each block (never scored).

## Reference movements (retrospective, never an input)
- **1d:** planner.structure.swings with the approved daily rule over all stored daily candles, in hindsight;
  alternated (consecutive same-kind swings: the more extreme kept, the earlier on a tie). A leg runs from one swing
  candle's end to the next.
- **1w:** no approved weekly swing rule exists. Williams W1 weekly formations (swing_ledger) in hindsight, alternated
  the same way. **Not independent of S 1w or B1 1w**, which read the same W1 family; disclosed as a limitation.

## Scored periods (not used by earlier recognition work)
- **Daily:** D-A 2 Mar 2026 – 29 Jun 2026; D-B 29 Jun 2026 – 30 Oct 2026 22:00 UTC.
- **Weekly:** W-A 1 Jan 2023 – 31 Dec 2023; W-B 1 Mar 2026 – 30 Oct 2026 22:00 UTC.

Earlier work and its periods (excluded from scoring): movement study diagnosis 7–18 Dec 2026, holdout 16–27 Nov 2026,
controls 25 Sep and 18 Dec 2026 (5m/1h/4h); Build 1 2–13 Nov 2026 (daily reported descriptively), Build 1b 30 Nov–4
Dec 2026; validation C (cf5b345): the first complete week of each month Jan 2025 – Oct 2026 on the vendor store, scored
at 5m/1h/4h only (the daily blocks overlap those weeks in calendar time, not in scale); the 19 Dec packages: daily and
weekly 2024–2025 development and Jan–Feb 2026 blocks (vendor-mid aggregates), H4 2024 – Feb 2026, the November fixture;
the Williams comparison H4 Jan 2024 – Feb 2026. Not excluded and disclosed: the approved daily swing numbers (owner,
17 Nov 2026, "provisional") were chosen on data this file cannot date; STP's structural history work read daily swings
over 2024–2026 for levels, not for direction recognition.

## Measures (per method, per block; the owner's measures)
- **Recognition:** a reference leg is recognised if the reading equals its direction at its start (carried in) or
  changes into it after its start and before its end. Otherwise **missed**.
- **Delay (primary):** for legs recognised by a change after the start: market minutes (open 5-minute slots of the
  existing calendar × 5) from the leg's start to the change's availability, and pips travelled (close of the
  triggering candle − leg origin, signed in the leg's direction). Median over those legs. Carried-in legs are counted
  (recognised, carried_in) and also reported with zero delay as a secondary figure.
- **False changes:** each change of reading into up/down inside the block: "with" (leg in force has that direction),
  "early" (it is held until a leg of that direction starts), otherwise "false". Changes to unresolved are counted
  separately.
- **Time against:** share of market minutes inside the block (where a reference leg is in force) with the reading
  opposite to the leg; with and unresolved shares also reported.

## Acceptance (frozen, unchanged owner rule)
S passes against a comparator in a block only if: median delay lower in minutes **and** in pips, **and** no more
misses, **and** no more false changes, **and** no larger share of time against. A missing median (no change-recognised
leg) cannot be lower unless the comparator has none. **Validated** for a scale = S passes against **both** comparators
in **both** blocks. Anything else is reported as **not validated**, with the trade-off shown. No filter, threshold or
definition change is made after the scored run. The weekly result can be at most "validated against a non-independent
reference"; the report must say so.

## Code (sha256 at hashing time)
- htf_validation.py ed704c05aca762507d4420a3c6b633bb1249bed188e75254973349b70cdc9077
- htf_context.py 66041663f758b3932da5b5bacca73150ed770feed9c91bf4e6d160abedc40fb8
- protected_context.py bebf9a823e2d6946d07f814ef6b5158f22a66448f8c31b6c6b9316c24dc74933
- recognition_context.py 1c9d07e9f9994af62d1c0cfa97a42c522c62413c582c3892ced27afb4fe91862
- movement.py 43282d84838e48e33f96cd37a1ccd230ab13f2e79da844fd6bee36142a850c25
- swing_ledger.py 11ce946d1a8168ef3b062f6516669ba638003c52686da7cd7180a0265fb2123c
- c1.py 3e7aafc4f068e893721b150bfa94624e0fb83da9191bd503d34adc483484e0a8; c3.py 8088aba7aba584803ba5d73e9cb046476dc2e12a8991099e5de618e96139a438
- broker_feed.py 1a692e8bd96f002c9f1e5e1a995cfa9a4223cb4aa4a7217833801b895bafc35a; adapters.py 1e28f380f0295d5089ad34927636b356489931ac30537de883d5acecbb18a673
- planner/structure.py fdbb21dbfc2deac1f5e4a626eafabb23c3c2cdb236d4133902770e69196f1b46; levels/rules.py bb35f786fc461cd127648281636763be6b172e038a94ea48ffcd9f38d034e5d8

Command: `python htf_validation.py out/htf_validation` (nice 19, ionice idle, one process).
