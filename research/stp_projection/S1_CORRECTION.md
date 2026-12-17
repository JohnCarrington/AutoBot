# S1 swing-flip correction (owner's approval, 16 December 2026)

**Scope.** This is targeted functional verification. It is not a research programme and not a profitability gate.

**What changed.**
- The engine's S1 zigzag now uses the corrected rule. This is the engine's only S1 behaviour, and no switch exists.
- The recorder's original rule is kept as a parameter, `swings.zigzag(..., original=True)`. It reaches
  `Frame(original=True)` and `compute(..., s1_original=True)`. Only tests and the equivalence checks use it. The
  recorder equivalence in `EQUIVALENCE.md` is reproduced with `original=True`.

## 1. The mechanism

Recorder: `research/termination_model_20261206/dataset.py` at `b458cfd`, `zigzag()`, lines 84–108.
Port: `planner/projection/swings.py`, `zigzag()`.

| Step | Recorder (dataset.py) | Port, original path (swings.py) |
|---|---|---|
| Down move: fresh low sets `E, iE = L[i], i` | line 98 | lines 91–93 |
| Reversal test on the same bar: `H[i] >= E + R` | line 99 | line 94 |
| Re-seed of the new up move: `max(range(iE, i + 1), key=H)` | line 101 | line 98 |
| Up move: fresh high sets `E, iE = H[i], i` | line 103 | lines 102–104 |
| Reversal test on the same bar: `L[i] <= E - R` | line 104 | line 105 |
| Re-seed of the new down move: `min(range(iE, i + 1), key=L)` | line 106 | line 109 |

Two properties combine.
1. **A bar can make the extreme and confirm the reversal of that same extreme.** The fresh-extreme update (98 / 103)
   runs before the reversal test (99 / 104) on the same bar. So a bar whose range is at least R = 1.5 × ATR14 both
   sets E and reverses from it. The result is a swing with `i_ext == i_conf`.
2. **The re-seed includes the terminated extreme's own bar.** It reads `range(iE, i + 1)`, which contains `iE`.
   After an outside bar X, the new move's extreme is therefore X's other end. X's high and low are then both "the
   extreme".

Once X's two ends are separated by at least R, every later inside bar reverses again. An inside bar needs a high at
least `L_X + R`, or a low at most `H_X − R`, which is easy when R is below X's range. Each reversal adds a swing at
the same `i_ext = X`, and the direction alternates every bar.

In the recorder's 6–16 Dec records this happened in two spells:
- 6 Dec 22:00 to 7 Dec 08:00, on the 4 Dec 13:00 bar;
- 9 Dec 20:00 to 10 Dec 16:00, on the 9 Dec 19:00 bar (range 86.0 against R ≈ 30).

## 2. The corrected rule

- **(a) No reversal on the bar that set the current extreme.** If E was set on bar i itself (`iE == i`), the reversal
  test waits for a later bar. The extreme's price and bar are unchanged. Confirmation moves to the next bar that meets
  the test. Code: `and (original or iE != i)` on the two tests.
- **(b) The re-seed reads only the bars after the terminated extreme:** `range(iE_old + 1, i + 1)`. With (a), that
  range always contains at least bar i.

Both rules are needed:
- (b) alone leaves an empty range on an outside bar that reverses on itself;
- (a) alone still flips, through the re-seed reaching back to the outside bar.

## 3. Why genuine reversals are unaffected unless one bar's range is ≥ R

- **(a)** changes a result only when bar i sets a fresh extreme **and** meets the reversal test from it. For a down
  move that means `L[i] < E` and `H[i] ≥ L[i] + R`, so bar i's own range is at least R. The same holds for an up
  move.
- **(b)** changes a result only when the terminated extreme's bar holds the best opposite price in `iE..i`. For an
  up re-seed that means `H[iE] ≥ max H[iE+1..i]`, while the reversal needs `H[i] ≥ L[iE] + R`. Then
  `H[iE] − L[iE] ≥ R`: the extreme bar's own range is at least R.
- Where every bar is narrower than R, the two rules give identical swings, states and confirmation times. This is
  shown by the test `test_normal_reversal_unchanged` and by the real-data check in section 4.

**Two consequences in wide-bar cases. Both are stated, neither is hidden.**
- **Confirmation delay (rule a).** A genuine reversal can be confirmed one bar later, or later still, when one wide
  bar both makes the extreme and reaches the reversal threshold. The extreme's price and bar are unchanged; only
  `i_conf` moves. **This is a confirmation delay, not a missed reversal.** The cases in the 6–16 Dec data are listed
  in section 4.
- **The outside bar's far end does not seed the new move (rule b).**
  - The order of high and low inside one bar is not known.
  - After a reversal from bar X's extreme, the new move's running extreme starts from the bars after X.
  - So, for example, a down move confirmed after outside bar X starts at the low of the bars after X, not at X's low.
  - If price later trades between X's low and that start, the corrected rule counts it as a fresh extreme.

## 4. Genuine reversals: the check against the recorder evidence (6–16 December)

- Script: `s1_detail.py --part1`, output `s1_detail_part1_output.txt`.
- Data: the production store; one causal frame per timeframe at the last record time. The zigzag is causal, so its
  final swing list holds every earlier swing exactly as found.

Each original swing confirmed from 6 Dec is classed:
- **flip:** its extreme bar is the previous swing's bar. It is the other end of the same bar, reached through the
  re-seed. This is what the correction removes.
- **same-bar:** the bar that made the extreme also confirmed its reversal (`i_ext == i_conf`). This is what rule (a)
  addresses.
- **genuine:** everything else.

| | 1h | 4h |
|---|---|---|
| Original swings | 79 | 13 |
| **Genuine reversals: same extreme bar, price and confirmation time** | **18 of 18** | **8 of 8** |
| Same-bar reversals kept, with a **confirmation delay** | 6 | 0 |
| Same-bar reversals not kept: the next bar made a new extreme in the old direction before any later bar met the reversal test | 15 (13 were followed by a flip back on the same bar in the original) | 2 (both followed by a flip back) |
| Flip swings removed | 40 (25 inside the two spells, **15 outside them**) | 3 |
| Corrected swings that are not an original swing | 5 (4 in the spells; 1 is the rule (b) case below) | 1 (in the 9–10 Dec spell) |

Mapped to the recorder's reversal records:
- 1h (79 records):
  - genuine: 18, all the same;
  - same-bar: 6 delayed, 15 not kept;
  - flip: 12 delayed (same price and bar, confirmed once), 28 not kept.
- 4h (13 records):
  - genuine: 8, all the same;
  - same-bar: 2 not kept;
  - flip: 3 not kept.

**The flip is not limited to the two spells.**
- 15 flip swings outside them are the same mechanism on wide bars (range ≥ R) at ordinary times. Examples:
  7 Dec 08:00 and 12:00; 8 Dec 08:00 and 15:00; 9 Dec 07:00 and 11:00; 11 Dec 08:00 and 14:00; 14 Dec 07:00, 11:00
  and 14:00.
- These come in two- or three-bar episodes, as against the long runs inside the spells.

**Confirmation delays** (rule a). The extreme's price and bar are unchanged; only the confirmation moves later. **These
are not missed reversals.**

| Extreme | Bar (start, UTC) | Bar range vs R | Confirmation original → corrected |
|---|---|---|---|
| H 13020.5 | 7 Dec 08:00 | 27.5 vs 17.0 | 7 Dec 09:00 → 10:00 |
| H 12998.9 | 8 Dec 08:00 | 17.8 vs 14.4 | 8 Dec 09:00 → 10:00 |
| H 13010.9 | 8 Dec 11:00 | 28.0 vs 18.6 | 8 Dec 12:00 → 13:00 |
| L 12999.8 | 9 Dec 06:00 | 15.1 vs 14.0 | 9 Dec 07:00 → 08:00 |
| L 12971.3 | 9 Dec 19:00 | 86.0 vs 29.1 | 9 Dec 20:00 → 21:00 |
| L 12734.8 | 16 Dec 12:00 | 31.3 vs 23.6 | 16 Dec 13:00 → 14:00 |

**Do the delays move R1, R5 or R6 inputs during the delayed bar?** Yes, at every one of the six hours.
- In the original, the move has already reversed at that hour.
- In the corrected engine it has not: the move direction, the Fibonacci set and the 1h extent are those of the
  previous move.

| Hour | move_1h original | move_1h corrected | Nearest Fibonacci ahead, original / corrected | Extent 1h q50 / q90, original | Extent 1h q50 / q90, corrected |
|---|---|---|---|---|---|
| 7 Dec 09:00 | down 13020.5 → 12993.0 | up 12972.8 → 13020.5 | F0.618 12976.6 / F1.618 13027.3 | 12993.0 / 12992.8 | 13000.5 / 13022.8 |
| 8 Dec 09:00 | down 12998.9 → 12981.1 | up 12978.4 → 12998.9 | F1.000 12970.3 / F1.000 13008.3 | 12979.3 / 12962.2 | 13000.1 / 13021.4 |
| 8 Dec 12:00 | down 13010.9 → 12982.9 | up 12981.7 → 13010.9 | F1.618 12982.1 / F1.618 13014.9 | 12977.8 / 12948.5 | 13021.2 / 13043.0 |
| 9 Dec 07:00 | up 12999.8 → 13014.9 | down 13024.2 → 12999.8 | F0.618 13026.2 / F1.000 12991.9 | 13015.0 / 13021.4 | 13001.8 / 12976.6 |
| 9 Dec 20:00 | up 12971.3 → 13057.3 | down 13062.8 → 12971.3 | F2.000 13066.1 / none | 13063.5 / 13109.8 | 13030.5 / 12998.2 |
| 16 Dec 13:00 | up 12734.8 → 12766.1 | down 12863.3 → 12734.8 | F1.272 12768.3 / none | 12776.6 / 12808.3 | 12830.2 / 12810.9 |

At 9 Dec 20:00 the original's up move had already taken the 19:00 bar's own high (13057.3) as its extreme. That is
the flip's first step.

**The far end of an outside bar (rule b).**
- 8 Dec: after the delayed H 12998.9 (8 Dec 08:00 bar), the corrected down move starts from the 09:00 bar. It finds
  L 12981.7 on the 09:00 bar.
- The original took L 12981.1 from the 08:00 bar's own low: 0.6 pip lower, one bar earlier.

**Inside the spells**, the corrected rule gives:

| Spell | Original swings | Corrected swings |
|---|---|---|
| 6 Dec 22:00 – 7 Dec 08:00 | 11 | 1: L 12972.8 (bar 6 Dec 21:00, confirmed 7 Dec 07:00) |
| 9 Dec 20:00 – 10 Dec 16:00 | 16 | 4 (listed below) |

The four corrected swings in the 9–10 Dec spell:
- L 12971.3 (bar 9 Dec 19:00, confirmed 21:00);
- H 13055.7 (bar 21:00, confirmed 10 Dec 08:00);
- L 13005.7 (bar 10 Dec 08:00, confirmed 10:00);
- H 13044.6 (bar 10:00, confirmed 12:00).

## 5. Outputs, corrected vs original, at the recorder's record times

- Scripts: `s1_detail.py` (part 2, `s1_detail_output.txt`, with the full per-time table) and `s1_summary.py`
  (`s1_summary_output.txt`). Both states for every time are saved in `s1_states.jsonl.gz`.
- Run: 193 record times; production store only; mid off.

| Field | Times differing | Kind |
|---|---|---|
| move_1h | 187 | direction 33, origin 91, extreme 9, previous leg A→B 52, leg_n only 2 |
| move_4h | 181 | direction 8, origin 30, extreme 12, previous leg 103, leg_n only 28 |
| fib (levels) | 184 | plus the ahead list only: 1 |
| extent 1h q50 / q90 | 187 | |
| extent 4h q50 / q90 | 177 | plus 4 with model features or y different but quantiles equal |
| td (5m, 15m, 30m, 1h) | 0 | the TD counts do not use swings |

Every record time has at least one **material** difference: a direction, an origin or extreme price, a Fibonacci
level, or an extent quantile changed by 0.1 or more.

Sizes, corrected vs original, in pips:

| Input | Uses | Equal | Median | ≥ 5 | ≥ 20 | Max |
|---|---|---|---|---|---|---|
| Nearest Fibonacci level ahead (174 times; present on one side only at 19) | R1 candidate, R5 zone, R6 destination | 8 | 7.5 | 100 | 50 | 125.3 |
| Extent 1h q50 | R1 intermediate, R5 zone, R6 destination | 7 | 15.5 | 132 | 74 | 98.9 |
| Extent 1h q90 | R6 q90 rule | 8 | 19.8 | 147 | 94 | 157.6 |
| Extent 4h q50 | R1, R5, R6 | 16 | 3.9 | 95 | 34 | 114.4 |
| Extent 4h q90 | R6 q90 rule | 16 | 13.2 | 141 | 38 | 127.4 |

Why the differences reach far beyond the wide bars:
- Rule (a) and rule (b) themselves act only on bars with range ≥ R. Section 3 shows this, and every genuine reversal
  is unchanged.
- But 55 of the 79 original 1h swings since 6 Dec are removed (40 flips and 15 same-bar reversals not kept), and 6
  more are confirmed later.
- Every input that reads the swing **history** changes when those swings go:
  - the previous leg A→B, and so the Fibonacci levels;
  - `leg_n`, `counter_retr`, `leg_ratio`, `old_atr` and `move_bars`, the extent model's features;
  - the current move's origin.
- The 4h list also loses flips from before 6 Dec, which changes its previous legs and `leg_n` (103 and 28 times).

**Two consequences for the owner.** These are stated as facts; they are not proposals.
1. **The F7 T1 evidence was gathered on the original basis.** The "1h Fibonacci extension (S1)" tier rests on the
   recorder's live evidence (median 5.8 pips, 57 of 72; 44cd2d4), which was recorded with the uncorrected zigzag.
   The corrected engine places those levels differently at most record times: the nearest level ahead has a median
   difference of 7.5 pips.
2. **The reversal-extent models were fitted on the original swings.** The frozen `cf4cbe3` models were trained on
   rows whose GEO/FIB features (`leg_n`, previous leg, `move_bars`) came from the uncorrected zigzag. The engine now
   feeds them features from the corrected one. The trees are unchanged and still exactly equal to sklearn, but their
   inputs come from a different swing basis than their training rows.

## 6. Tests (`tests/technical/test_projection_engine.py`: 30 tests, pure Python, about 7 s)

- The existing recorder-equivalence tests run with `s1_original=True` and pass unchanged.
- `test_9_december_19h_outside_bar`:
  - the original flips at least 8 times on the bar;
  - the corrected engine takes L 12971.3 once, confirmed at 21:00;
  - the corrected engine has no flip anywhere;
  - it has 4 swings in the spell.
- `test_outside_bar_then_inside_bars_flips_in_original_not_corrected` (synthetic).
- `test_normal_reversal_unchanged`: every bar narrower than R, so swings and states are identical.
- `test_wide_bar_reversal_confirmation_moves_one_bar`: same extreme price and bar; confirmation bar 4 → 5.

**Equivalence.** The equivalence checks in `EQUIVALENCE.md` reproduce the recorder with `s1_original=True`. Their
results stand, and they were not rerun.
