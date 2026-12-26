# AutoBot v1.15 — fresh movement entry recovery

Baseline: 8b159fec972258be2bd0baed8f3aad30044cd91c. Research build: a71b702c1b4e84e60a1482dcfe37c9de12307155.
Status: complete eight-day replay. No deployment. All enabled strategies evaluated in the same paper engine, independent daily original warm-up, 00:00–21:00 UTC. 9 December ticks begin at 05:00 UTC, as in the reference. Original historical bid/offer tick hashes verified. Seven-position aggregate limit, no individual strategy caps, original management parameters and risk rules. The previously used deterministic accelerated full tick harness is unchanged.

| Date | Ticks | Prior net pips | New net pips | Delta | Trades prior/new | Winners prior/new | Peak |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2025-12-09 | 59,354 | -31.50 | -31.50 | +0.00 | 4/4 | 1/1 | 3 |
| 2025-12-10 | 76,022 | -10.10 | -31.60 | -21.50 | 1/5 | 0/1 | 3 |
| 2025-12-11 | 71,012 | -11.50 | +255.15 | +266.65 | 7/15 | 2/8 | 7 |
| **9–11 Dec (3/3 days)** | **206,388** | **-53.10** | **+192.05** | **+245.15** | **12/24** | **3/10** | **7** |
| 2025-12-15 | 56,574 | -19.85 | -19.95 | -0.10 | 6/9 | 3/4 | 6 |
| 2025-12-16 | 97,746 | +211.60 | +211.60 | +0.00 | 21/21 | 21/21 | 7 |
| 2025-12-17 | 76,697 | +490.00 | +490.00 | +0.00 | 7/7 | 7/7 | 7 |
| 2025-12-18 | 81,709 | +69.30 | +78.40 | +9.10 | 12/16 | 11/15 | 7 |
| 2025-12-19 | 66,208 | +36.70 | +36.70 | +0.00 | 3/3 | 2/2 | 2 |
| **15–19 Dec (5/5 days)** | **378,934** | **+787.75** | **+796.75** | **+9.00** | **49/56** | **44/49** | **7** |

**Combined:** +734.65 to +988.80 pips (+254.15 pips). All 61 baseline positions were retained with unchanged entry and exit records. The 19 additional positions generated 12 wins and 7 losses; total 80 positions, 59 winners, 21 losers. All eight daily ledger counts matched the engine, all positions closed, and there were no movement-assessment exceptions.

## Strategy comparison (net pips)

| Strategy | 9–11 prior | 9–11 new | 15–19 prior | 15–19 new |
|---|---:|---:|---:|---:|
| Bollinger bounce | +0.00 | +0.00 | +0.00 | +0.00 |
| EMA pullback | -6.60 | -21.65 | +16.05 | +16.05 |
| STP structural | +0.00 | +0.00 | +0.00 | +0.00 |
| direct price movement | -25.00 | +267.50 | +530.80 | +539.60 |
| level reversal | -20.20 | -32.20 | +16.70 | +16.60 |
| range trade | +0.00 | +0.00 | +73.20 | +73.20 |
| slow grind | -1.30 | -21.60 | +151.00 | +151.30 |

## Correction

Previously, a range destination was deemed reached by the latest historical edge event, even after a distinct local movement had formed. A range-rejection or exhaustion stop could similarly suppress a new directional movement. The entry authority now requires the fresh origin to postdate the old event: a newly established M5 leg with intact protection, or at least two completed M5 closes through the same opposing protected swing, with current price still on the new movement side. It does not clear the lifecycle state for existing positions. The range destination may be reconsidered only after a rejected edge and with at least the existing half-stop room; the standard reward and 1.5R countertrend tests still apply. Failed movement/premise stops and unconfirmed range breakouts retain their prior refusal logic.
On 11 December, the 02:10 range rejection had incorrectly blocked a new morning rise. Six native EMA21 crossover buys were opened between 07:56:29 and 07:58:44; all closed at the unchanged 20-pip trailing stop at 16:29:57 (combined +281.70 pips). These were overlapping positions on one movement, not six independent opportunities. The exact strategy and total trade ledger is in the companion evidence.
No strategy signal triggers, management configuration, lifecycle management state or position limit changed. 287 targeted tests passed; one older architecture-enforcement test failed in both baseline and candidate, so it was confirmed pre-existing. Eleven new tests passed.

## Configuration invariance

| File | SHA-256, identical to previous version |
|---|---|
| trade_manager/strategy_policy.py | a5b31b42fcf63fb229151075cfb5480f9ccdd0f51ad2eca5502df1ba7da8c4c3 |
| trade_manager/manager.py | 5103eeb8101aa6b882e587739cfd9ffedca08d238f40b63f2ccbf317be75ebd4 |
| trading/movement_management.py | a814551bac03727222f690df4be57b596a0e9c69f2fc45b3336184670b2ee260 |
| market_structure/lifecycle.py | bbe4ef29369b88e5efb0933787473232bc8e853da7f5fa2596e4b812409afb08 |
| trading/direct_movement.py | 3c44720787d2e6a107b1e7552c4e816ae6f5be44fdd3ff7ea8514d1f63e4bd69 |
| deploy/v115-consolidated.env.example | 893722e9d95dc9d4f08fc174abbcc6184dd63fe881ce769ba2dd193c1a5b27be |
| safety/rules.py | 650b44ddeeba56e198370a0daead52b467d3d363cc24d0d5675040ea72204a36 |
| orders/sender.py | b8ee5aa1b5080b92ab420c946bed96ef125a18b7513dc505e7ff354641cb13fe |

## Verification limits

The 9–11 December 2025 dates were used to diagnose the known failures; the new result is in-sample for this correction. 15–19 December is a preservation benchmark from earlier research. These short periods and concentrated entries do not establish an out-of-sample edge. No deployment was performed.
