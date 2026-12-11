# LSR v1_fix — surgical ambiguity-only correction (part 37)

Reverts to v1 (the original +742.8-p profitable detector) VERBATIM and
applies the operator's **single surgical change**: evaluate BUY and SELL
eligibility independently, and on ambiguous ticks resolve by chronological
recency of the extreme touches (most-recent HIGH → SELL; most-recent LOW
→ BUY).  Supersedes the v3 state-machine attempt.

## The surgical change

v1 (lines 97–105 of `local_swing_reversal.py`):

```python
# SHORT: hi touched within W AND retreat >= K
if ts[i] - ts[hi_idx] <= watch_ns and hi - b >= K_px:
    out.append((int(i), -1, float(hi), float(lo)))
    last_fire_ns = ts[i]
    continue                    # <-- SHORT always wins on ambiguity
# LONG: lo touched within W AND retreat >= K
if ts[i] - ts[lo_idx] <= watch_ns and b - lo >= K_px:
    out.append((int(i), +1, float(hi), float(lo)))
    last_fire_ns = ts[i]
```

v1_fix:

```python
short_eligible = (ts[i] - ts[hi_idx] <= watch_ns) and (hi - b >= K_px)
long_eligible  = (ts[i] - ts[lo_idx] <= watch_ns) and (b - lo >= K_px)
if short_eligible and long_eligible:
    # ambiguity resolved by chronological recency
    if ts[hi_idx] > ts[lo_idx]:
        out.append((int(i), -1, float(hi), float(lo), 1))   # SELL
    else:
        out.append((int(i), +1, float(hi), float(lo), 1))   # BUY
    last_fire_ns = ts[i]
elif short_eligible:
    out.append((int(i), -1, float(hi), float(lo), 0))       # identical to v1 SHORT
    last_fire_ns = ts[i]
elif long_eligible:
    out.append((int(i), +1, float(hi), float(lo), 0))       # identical to v1 LONG
    last_fire_ns = ts[i]
```

Every other line — rolling-window init, compression gate, hour gate,
cooldown, trade management (I-profile unchanged), all parameters — is
preserved VERBATIM from v1.

## Parity verification (test_lsr_v1_fix.py)

Across all 50 research days (10 dev + 20 OOS + 20 fresh):

| check | value |
|---|---|
| days | 50 |
| v1 raw signals | 723 |
| v1_fix raw signals | 723 |
| ambiguous raw signals | 6 (0.8%) |
| v1 direction on those 6 ticks | 6/6 SHORT (confirms v1 always-SHORT bias) |
| fire-index mismatches | **0** (required 0) |
| non-ambiguous direction mismatches | **0** (required 0) |

**Every non-ambiguous raw signal is byte-identical to v1.**

## The 6 ambiguous raw signals

`scripts/inspect_lsr_ambiguous.py` traces each one through the trade pipeline:

| sample | date | fire_idx | v1 side | vf side | status |
|---|---|---|---|---|---|
| dev-10 | 2026-03-04 | 110738 | SELL | SELL | busy-filtered |
| OOS-20 | 2024-01-02 | 33365  | SELL | **BUY** | busy-filtered |
| OOS-20 | 2024-01-02 | 60223  | SELL | SELL | busy-filtered |
| FRESH-20 | 2024-08-16 | 21377 | SELL | **BUY** | busy-filtered |
| FRESH-20 | 2024-11-01 | 30076 | SELL | **BUY** | busy-filtered |
| FRESH-20 | 2025-10-15 | 39350 | SELL | **BUY** | busy-filtered |

- 2 of 6 would keep the SHORT direction (HIGH was indeed more recent).
- 4 of 6 would flip to BUY (LOW was more recent — v1 was wrong on these).
- **All 6 are busy-filtered** by prior open LSR trades, so none of them
  reach `manage_trade`.

## 50-day empirical comparison (LSR only; other strategies untouched)

| sample | v1 trades / net | v1_fix trades / net | Δ net |
|---|---|---|---|
| dev-10 | 32 / +367.50 | 32 / +367.50 | 0.00 |
| OOS-20 | 61 / +288.80 | 61 / +288.80 | 0.00 |
| FRESH-20 | 55 / +86.50 | 55 / +86.50 | 0.00 |
| **50-day** | **148 / +742.80** | **148 / +742.80** | **0.00** |

By direction (50 days):

| version | LONG n / net / wr | SHORT n / net / wr |
|---|---|---|
| v1 | 77 / +791.00 / 67.5% | 71 / −48.20 / 40.8% |
| v1_fix | 77 / +791.00 / 67.5% | 71 / −48.20 / 40.8% |

**Identical to the +742.80-p baseline across all 50 days and both
directions.**

### Why the identical P&L

The 6 ambiguous raw signals all fall within the busy window of an
earlier LSR trade.  The trade manager rejects them before any direction
would matter.  The fix is empirically a no-op on this 50-day sample.

### Ambiguous-signal P&L diagnostic

Per operator brief, reporting "their original direction and profitability
and corrected direction and profitability":

| signal | v1 direction | v1 trade pips | v1_fix direction | v1_fix trade pips |
|---|---|---|---|---|
| 1 | SELL | n/a (filtered) | SELL | n/a (filtered) |
| 2 | SELL | n/a (filtered) | BUY | n/a (filtered) |
| 3 | SELL | n/a (filtered) | SELL | n/a (filtered) |
| 4 | SELL | n/a (filtered) | BUY | n/a (filtered) |
| 5 | SELL | n/a (filtered) | BUY | n/a (filtered) |
| 6 | SELL | n/a (filtered) | BUY | n/a (filtered) |

Ambiguous-signal P&L contribution: **v1 = 0.00, v1_fix = 0.00, Δ = 0.00**
(no ambiguous signal became a trade in either version).

## Constraints honoured

- **One surgical change only.**  BUY/SELL eligibility evaluated
  independently; on ambiguity, chronological recency of extreme touches
  decides.
- Rolling window, compression gate, recognition conditions, timing,
  cooldowns, trade management: all preserved verbatim from v1.
- Non-ambiguous raw signals byte-identical to v1 (asserted on 717/723
  signals across 50 days).
- Detector is NOT a state machine — it is v1 plus a replacement of lines
  97–105.
- No new restrictions, no new strategies, no filter changes, no
  production changes.
- Committed via `GIT_INDEX_FILE` / `commit-tree` from the research
  worktree.

## Files added

```
trend_focus/
├── LSR_V1_FIX_SURGICAL_REPORT.md             (this file)
├── scripts/
│   ├── local_swing_reversal_v1_fix.py        (surgical detector)
│   ├── test_lsr_v1_fix.py                    (50-day parity verifier)
│   ├── inspect_lsr_ambiguous.py              (ambiguous-signal trace)
│   └── eval_lsr_v1_fix.py                    (50-day comparison)
└── results/
    ├── lsr_v1_fix_trades.csv                 (all trades, both versions)
    ├── lsr_v1_fix_ambiguous.csv              (per-ambiguous-signal record; empty — none became trades)
    └── lsr_v1_fix_ambiguous_inspection.txt   (6-row trade-manager status table)
```

## Honest reading

- Specification is implemented minimally and correctly.  The change is
  exactly as the operator specified: evaluate independently; break
  ambiguity by chronological recency.
- Non-ambiguous behaviour is provably identical to v1 on this 50-day
  sample (717/723 signals with 0 direction mismatches).
- The 6 ambiguous raw signals all fall during busy periods and do not
  become trades on this sample.  The v1_fix detector is spec-compliant
  AND preserves v1's +742.80-p result.
- v3's state-machine implementation (part 36) produced different
  non-ambiguous behaviour and lost 635.6 p; v1_fix restores v1
  behaviour everywhere except the 6 ambiguous ticks.
- Should a future sample contain ambiguous signals that DO become
  trades, v1_fix will diverge from v1 by the recency-correct direction.
  On this 50-day window that divergence is empirically zero.
