# LSR v2 — directional-ambiguity fix (part 35)

## Operator brief

> Correct LSR's directional ambiguity by using the most recently touched
> local extreme.  Preserve all other parameters and trade management.
> Re-run the existing 50 days and report the impact separately on BUY
> and SELL trades.

## The defect being fixed

In the original `local_swing_reversal.py` (part 20), the two fire
conditions were checked sequentially within each tick:

```python
# SHORT: window hi was touched within last W AND current bid is >= K below hi
if ts[i] - ts[hi_idx] <= watch_ns and hi - b >= K_px:
    out.append((int(i), -1, float(hi), float(lo)))
    last_fire_ns = ts[i]
    continue                            # <-- SHORT always wins ambiguity
# LONG: window lo touched within last W AND current bid is >= K above lo
if ts[i] - ts[lo_idx] <= watch_ns and b - lo >= K_px:
    out.append((int(i), +1, float(hi), float(lo)))
    last_fire_ns = ts[i]
```

Whenever both retreat conditions were simultaneously met, the SHORT
branch fired and the LONG branch was silently discarded via `continue`.
This ignored WHICH extreme price was currently reversing from.

## The fix

`scripts/local_swing_reversal_v2.py`.  ONE semantic change:

```python
hi_more_recent = ts[hi_idx] > ts[lo_idx]
if hi_more_recent and ts[i] - ts[hi_idx] <= watch_ns and hi - b >= K_px:
    # SHORT fire: price is currently reversing down from a just-touched hi
    ...
if (not hi_more_recent) and ts[i] - ts[lo_idx] <= watch_ns and b - lo >= K_px:
    # LONG fire: price is currently reversing up from a just-touched lo
    ...
```

The direction fires only when the matching extreme is the more-recent
one — i.e., price is actually reversing away from that extreme.

**Everything else is unchanged**: compress_min=30, compress_rng_pip=15,
retreat_pip=4, watch_min=15, cooldown_s=1800, hours 7-18, I-profile
management (init_sl=18, protect_at=20, protect_lock=10, trail=35).

## Results — 50 days (10 dev + 20 OOS + 20 fresh)

### Overall net impact

| sample | v1 trades / net | v2 trades / net | Δ net |
|---|---|---|---|
| dev-10 | 32 / +367.50 | 34 / +272.70 | −94.80 |
| OOS-20 | 61 / +288.80 | 68 / **−61.20** | **−350.00** |
| **FRESH-20** | 55 / +86.50 | 53 / **+112.00** | **+25.50** |
| **50-day total** | **148 / +742.80** | **155 / +323.50** | **−419.30** |

### Separated by BUY (LONG) vs SELL (SHORT)

Per-sample direction impact:

| sample | side | v1 n / net / wr | v2 n / net / wr | Δ n | Δ net |
|---|---|---|---|---|---|
| dev-10 | LONG | 14 / +182.0 / 71.4% | 15 / +153.4 / 60.0% | +1 | −28.60 |
| dev-10 | SHORT | 18 / +185.5 / 55.6% | 19 / +119.3 / 52.6% | +1 | −66.20 |
| OOS-20 | LONG | 30 / +356.5 / 73.3% | 25 / +143.7 / 68.0% | −5 | **−212.80** |
| OOS-20 | SHORT | 31 / −67.7 / 38.7% | 43 / **−204.9** / 32.6% | **+12** | **−137.20** |
| FRESH-20 | LONG | 33 / +252.5 / 60.6% | 38 / +271.2 / 60.5% | +5 | **+18.70** |
| FRESH-20 | SHORT | 22 / −166.0 / 31.8% | 15 / −159.2 / 26.7% | −7 | **+6.80** |

Grand totals (all 50 days combined):

| version | LONG n / net | SHORT n / net | TOTAL n / net |
|---|---|---|---|
| v1 | 77 / **+791.00** | 71 / −48.20 | 148 / **+742.80** |
| v2 | 78 / +568.30 | 77 / **−244.80** | 155 / **+323.50** |

### Observations

- The v2 fix is **net negative overall** (−419.30 pips / 50 days).
- Both directions deteriorate on the combined 50-day sample.
  - LONG: −222.7p
  - SHORT: −196.6p
- **On FRESH-20 (unseen sample), v2 IS slightly positive** (+25.5p):
  LONG +18.7, SHORT +6.8.  Both directions improve modestly.
- The dominant negative is OOS-20 (−350.0), driven by:
  - 5 fewer LONG trades losing −212.8p of winning setups
  - 12 more SHORT trades adding −137.2p of losses

### Mechanism

The fix shifts trade admission: changing which direction fires at each
reversal moment reshuffles the cooldown schedule.  A SHORT that v1
would have fired (and triggered 30-min cooldown) may now become a
LONG in v2 — or vice versa — and the downstream fire sequence
cascades differently.

Specifically on OOS-20, whenever both retreat conditions are
simultaneously met, v1's SHORT-biased rule happened to produce better
overall outcomes than v2's recency-based rule.  The OOS sample
contained many sequences where the RECENTLY-TOUCHED extreme's reversal
failed to continue — so v2 (which fires those "reversing-from-recent"
setups) picked losers that v1 happened to miss.

On fresh-20 the two rules are closer; v2 edges ahead modestly.

## Honest reading

- The directional-ambiguity defect is real (unconditional SHORT
  preference at ambiguous ticks).
- The chosen correction ("fire direction of the more-recent extreme")
  is semantically defensible — price reversing from the just-touched
  extreme IS the setup LSR is designed for.
- But on the measured 50-day sample, the fix REDUCES net profitability
  by −419.3 pips.  The only sample where it helps is FRESH-20 (+25.5).

The original SHORT-bias at ambiguous ticks was an undocumented
regularity that happened to be positive on this data; the "corrected"
rule is theoretically cleaner but worse empirically.

No other change has been made (per brief).  Operator decides whether
to adopt v2 (clean semantic, modest fresh improvement) or retain v1
(50-day-measured better).

## Constraints honoured

- Only change: LSR direction selection on ambiguous ticks.
- All other LSR parameters unchanged.
- M, SEF, CB, SG unchanged.
- Trade management unchanged.
- No new restrictions.
- No production changes.
- Fresh validation on same 20 dates as part 34.
- Committed via `GIT_INDEX_FILE` / `commit-tree`.

## Files added

```
trend_focus/
├── LSR_V2_DIRECTIONAL_FIX_REPORT.md       (this file)
├── scripts/
│   ├── local_swing_reversal_v2.py         (fixed detector)
│   └── eval_lsr_v2.py                     (50-day comparison)
└── results/
    └── lsr_v2_trades.csv                  (all trades, both versions)
```
