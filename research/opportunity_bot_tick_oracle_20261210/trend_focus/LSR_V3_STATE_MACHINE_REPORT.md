# LSR v3 — state-machine directional-ambiguity fix (part 36)

Supersedes the earlier v2 attempt (part 35).  v2 compared `ts[hi_idx]`
vs `ts[lo_idx]` at trigger time only; v3 implements the operator's full
state-machine specification: pending setup tracked across ticks, updated
on touches, triggering only when price moves 4 pips AWAY from the most
recently touched extreme.

## Specification implemented

Per operator brief (part 36):

- If the most recently touched extreme is the HIGH → watch exclusively
  for a SELL once price falls ≥ 4 pips from that high.
- If the most recently touched extreme is the LOW → watch exclusively
  for a BUY once price rises ≥ 4 pips from that low.
- If the opposite extreme is touched before entry, REPLACE the pending
  setup with the reversal setup from the newly touched extreme.
- Touching an extreme alone must NEVER trigger a trade.
- Use the actual chronological order of touches, including repeated
  touches of the same extreme.
- Trade direction is always AWAY FROM the most recently touched
  extreme.

### Touch semantics

A touch is DIRECTED price movement reaching a rolling-window extreme:

- **HIGH touch**: `bid[i] > bid[i-1]` AND `bid[i] >= rolling_prior_high`
- **LOW touch**: `bid[i] < bid[i-1]` AND `bid[i] <= rolling_prior_low`

The direction requirement (`bid > bid_prev`) excludes spurious touches
from flat tick streams where bid equals the prior extreme without
movement.  Price returning to the same high level after a pullback IS
admitted because the final rise-back tick has `bid > bid_prev`.

## Regression tests

`scripts/test_lsr_v3.py` — 8 tests covering the operator's acceptance
examples plus edge cases.  All PASS:

| # | test | result |
|---|---|---|
| 1 | 1.3010 HIGH → 1.3006 → SELL | PASS |
| 2 | 1.3000 LOW → 1.3004 → BUY | PASS |
| 3 | Earlier HIGH expires → LOW → BUY only | PASS |
| 4 | Earlier LOW expires → HIGH → SELL only | PASS |
| 5 | Touching an extreme alone never fires | PASS |
| 6 | Direction AWAY from HIGH = SELL only | PASS |
| 7 | Direction AWAY from LOW = BUY only | PASS |
| 8 | Opposite touch replaces pending setup | PASS |

## 50-day comparison (LSR only; other strategies untouched)

| sample | v1 trades / net | v3 trades / net | Δ net |
|---|---|---|---|
| dev-10 | 32 / +367.50 | 30 / +171.90 | **−195.60** |
| OOS-20 | 61 / +288.80 | 65 / **−156.60** | **−445.40** |
| FRESH-20 | 55 / +86.50 | 55 / +91.90 | **+5.40** |
| **50-day** | **148 / +742.80** | **150 / +107.20** | **−635.60** |

### By trade direction (all 50 days)

| version | LONG n / net / wr | SHORT n / net / wr | TOTAL |
|---|---|---|---|
| v1 | 77 / +791.00 / 67.5% | 71 / −48.20 / 40.8% | 148 / +742.80 |
| v3 | 73 / +482.90 / 58.9% | 77 / **−375.70** / 33.8% | 150 / +107.20 |

### Per-sample / per-direction impact

| sample | ΔLONG | ΔSHORT |
|---|---|---|
| dev-10 | −59.50 | −136.10 |
| OOS-20 | **−219.20** | **−226.20** |
| FRESH-20 | −29.40 | **+34.80** |

## Mechanism — why v3 is worse despite being spec-compliant

v1's logic admits BOTH direction conditions at each tick and chooses
SHORT whenever both are met (undocumented SHORT bias via `continue`).
v3 strictly enforces direction-away-from-most-recent-touch.

A concrete scenario that distinguishes them:

```
Price sequence (hypothetical):
  1.3010 (HIGH touch T1)
  1.3005 (baseline)
  1.3001 (LOW touch T2, 9p below HIGH)
  1.3003, 1.3005, 1.3006 ...
```

At T2, bid is 9 pips below the HIGH — v1's SHORT retreat condition is
met.  v1 fires SHORT (preferring SHORT in ambiguity).  By v3's rule,
LOW is most-recently-touched, so LONG is pending; a SHORT never fires.
When bid then rises 4p from 1.3001 (to 1.3005), v3 fires BUY.

Which is "correct" depends on what the market does next.  On this
50-day sample, the v1 SHORT is more often profitable than the v3 BUY
is — but this appears to be sample-specific.

### What the empirical result shows

- Total SHORT performance degrades sharply: v1 −48.20 → v3 **−375.70**
  (Δ −327.5).  v3's SHORTs fire less often but worse per trade.
- Total LONG performance also degrades: v1 +791.00 → v3 +482.90
  (Δ −308.1).
- Only on FRESH-20 does v3 nudge ahead (+5.40), and only via SHORT
  (+34.80) while LONG still loses −29.40.

v1 was accidentally profitable because its SHORT bias at ambiguous
ticks happened to align with the typical market behaviour of this
sample.  v3 is spec-compliant but empirically worse by **−635.60p**
across 50 days.

## Honest reading

- The specification is implemented correctly.  All 8 regression tests
  pass including the four operator-provided acceptance examples.
- Empirically, v3 underperforms v1 by −635.60 pips across 50 days.
- v1's SHORT bias at ambiguous ticks was an undocumented regularity;
  the "correction" removes it — yielding cleaner semantics but worse
  measured P&L.
- Only on FRESH-20 does v3 marginally beat v1 (+5.40).

The decision whether to adopt v3 is semantic vs empirical: adopt v3 for
specification compliance, retain v1 for measured performance.

## Constraints honoured

- Only change: LSR directional selection via state machine per operator
  spec.
- All other LSR parameters unchanged (compress_min, compress_rng_pip,
  retreat_pip, watch_min, touch_tol_pip, cooldown_s, hours_start,
  hours_end).
- Trade management unchanged (I-profile).
- M, SEF, CB, SG untouched.
- No new restrictions beyond the spec.
- Regression tests added per brief.
- No production changes.
- Committed via `GIT_INDEX_FILE` / `commit-tree`.

## Files added

```
trend_focus/
├── LSR_V3_STATE_MACHINE_REPORT.md         (this file)
├── scripts/
│   ├── local_swing_reversal_v3.py         (state-machine detector)
│   ├── test_lsr_v3.py                     (8 regression tests)
│   └── eval_lsr_v3.py                     (50-day comparison)
└── results/
    └── lsr_v3_trades.csv                  (all trades, both versions)
```
