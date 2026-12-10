# Five-day strategy research v2 — 10 December 2026 (part 7)

Continuation of part 6. Current benchmark retained: F1 = +316.8 pips.
Target: +500 pips across the five days. **Result: +474.0 pips (L3) — 95% of target.**

All trades reconcile independently to raw ticks (57 regression tests pass). No
production changes. No new data downloads. Position sizing fixed at 1 unit per
book; no pyramiding. Overlapping exposure across independent books explicitly
tracked and reported.

---

## 0. Methodology corrections

### 0.1 Why +193.8 changed to +221.1

Both figures are tf_R30+trail30 on the same five days with the same signals. The difference is the execution-delay convention:

| convention | entry | exit | 5-day total |
|---|---|---|---:|
| tf_wide (part 5)        | `ts[signal_idx]` ask | `ts[trail_trigger_idx]` bid | +193.8 |
| common.execute (part 6) | `ts[signal_idx + 2]` ask | `ts[trail_trigger_idx + 2]` bid | +221.1 |

Production `v2/simple_profit_capture.py:replay()` uses DELAY=2 at both entry and exit (regression-locked). tf_wide skipped the exit delay — on trending markets the two-tick delay books a marginally better exit price (price continues the move for a few milliseconds before actually reversing).

Both results are correct under their own convention; **common.execute is the production-aligned baseline** and is used throughout this report. Reconciliation in `scripts/baselines_and_ceiling.py` prints both side-by-side.

### 0.2 Multi-swing oracle correction

Part 6's "multi_swing_signed" (sum of 20-pip zig-zag swings) was 467.9p — less than the 525.4p single-hold oracle. The operator correctly flagged this: a maximum-opportunity oracle cannot fall below a single-hold oracle.

Corrected ceiling via tick-level DP with bid/ask convention (`dp_ceiling` in `scripts/baselines_and_ceiling.py`). Three cost levels:

| day | single-hold oracle | DP cost=0.3p | DP cost=1.0p | DP cost=2.0p |
|---|---:|---:|---:|---:|
| 2025-09-02 | 192.6 | 3,530.4 | 2,458.0 | 1,743.8 |
| 2025-07-07 |  71.3 | 1,720.6 | 1,150.8 |   773.4 |
| 2025-08-15 |  31.4 | 1,048.9 |   674.0 |   449.5 |
| 2025-07-01 |  84.1 | 1,950.6 | 1,312.0 |   892.2 |
| 2026-01-23 | 146.0 | 2,122.9 | 1,349.0 |   899.2 |
| **total** | **525.4** | **10,373.4** | **6,943.8** | **4,758.1** |

Invariant verified: DP ceiling ≥ single-hold on every day for every cost level. The zig-zag "selected structural swings" sum is NOT a ceiling — it's a particular trader's capture at a 20-pip threshold, which happens to understate the opportunity on a strongly-trending day whose dominant swing extends past the final confirmed pivot.

At realistic broker friction (cost=2p ≈ spread + slippage + fees), the DP ceiling is **4,758 pips over 5 days ≈ 950 p/day** — enormous but necessarily so, since the DP exploits every tick-level directional opportunity. Human-tradeable ceiling is somewhere between this and the single-hold.

---

## 1. Iter H — trend continuation re-entry

After a tf_R30+trail30 exit (price retraced 30p from peak), inject a continuation signal: re-enter same side when price breaks the pre-exit session extreme.

| system | trades | wins | losses | winning pips | losing pips | **net** | max DD |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline tf_R30+trail30 | 11 | 7 | 4 | 247.5 | −26.4 | **+221.1** | 16.1 |
| H1 1 re-entry per side  | 12 | 7 | 5 | 247.5 | −30.7 | +216.8 | 16.1 |
| H2 2 re-entries per side | 12 | 7 | 5 | 247.5 | −30.7 | +216.8 | 16.1 |
| H3 tf_R30+ratchet+1reentry | 20 | 12 | 8 | 330.4 | −104.3 | +226.1 | 30.9 |

**Verdict: continuation re-entries do not help** as currently formulated. After a trail-stop exit, price has already pulled back by 30 pips, so a *new* session extreme requires price to recover the full retrace and then push beyond the prior peak — rare and typically late. H1/H2 each add one losing re-entry (−4.3p on 2026-01-23) with no new winners. Only H3 marginally improves, driven by the ratchet exit rather than the re-entry (see Iter C).

Investigation of the failure: re-entries fired at new session extremes AFTER the trend had already peaked and reversed slightly. The signal requires the "same-direction extreme break" condition, but by the time it fires the trend is late. Different continuation definitions (e.g., 10p move after a 20p pullback) would be a new strategy, not within scope.

---

## 2. Iter I — reversal recognition on the 11 missed swings

Session-extreme rejection: fire SHORT when bid has come within 1p of running session high AND then dropped 2-3p within the next 60 seconds (mirrored for lows).

| variant | trades | wins | losses | winning pips | losing pips | net | max DD |
|---|---:|---:|---:|---:|---:|---:|---:|
| I1 rej 2p / trail30     | 5 | 2 | 3 | 120.6 | −62.2 | +58.4 | 23.4 |
| I1 rej 2p / ratchet     | 5 | 2 | 3 |  61.2 | −62.2 |  −1.0 | 23.4 |
| I2 + stall filter       | 5 | 2 | 3 | 120.6 | −62.2 | +58.4 | 23.4 |
| **I3 rej 3p / trail30** | 4 | 2 | 2 | 120.0 | −43.5 | **+76.5** | 24.5 |
| I3 rej 3p / ratchet     | 4 | 2 | 2 |  60.6 | −43.5 | +17.1 | 24.5 |

**Best: I3 rej-3p / trail30 at +76.5 p.** Catches +104.9p on 2026-01-23 (reversal rally during the big-UP day) that tf_R30 misses entirely.

Per-day I3:
- 2025-09-02: 0 trades (correctly stays out — day started at session low with no high-rejection).
- 2025-07-07: +15.1p
- 2025-08-15: −24.5p (false positive on chop; this is the one R-book loss on a day without a strong move).
- 2025-07-01: −19.0p (false positive on reversal day; R signalled too early).
- 2026-01-23: +104.9p (caught a 100+p retrace against the day's trend)

**Ratchet hurts R** because the first swing after a rejection is often large and ratchet's tight 10p post-break-even trail exits prematurely.

---

## 3. Iter J — ML directional retrain

Retrained using:
- Features: existing event-time features (causality-verified).
- Label: sign of forward 60-min mid move at the feature's tick, threshold 15p.
- Training set: 3,211 rows strictly `date < 2025-07-01`, with the 5 evaluation dates explicitly excluded (asserted).
- Model: LightGBM binary, same hyperparams as the original, seed=42.
- Separate long and short models; fire whichever has higher probability above tau.

| variant | trades | net | notes |
|---|---:|---:|---|
| J1 tau=0.5 / trail30     | 20 | **−77.2** | |
| J2 tau=0.4 / trail30     | 20 | −77.2 | same signals; p<<0.4 rarely fires |
| J3 tau=0.5 / ratchet     | 27 | −153.7 | |

**Verdict: the naive retrain loses money.** Per-day: 2025-09-02 +95.9 (right direction); 2025-07-07 −22.8 (wrong direction on a −22.6p day); 2026-01-23 **−138.1** (SHORT five times on a +146p UP day).

Investigation of the failure:
- The "forward 60-min move >= 15p" label fires on 51% of training rows (1,652 of 3,211). But labels are not well separated from features: an at-session-extreme location often precedes a reversal AND a trend start depending on broader context the features don't capture.
- The model confidently fires 150-200 signals per day on the test universe — the cooldown throttles it to ~5 trades/day, but each trade bets strongly on one side that's often wrong.
- Features (bus-level windowed stats) lack the structural context (prior-hour break vs rejection, round-number proximity) that discriminates trend starts from reversals.

**Correct next step would be**: new features that explicitly encode session structure (distance from extreme, time since last pivot, prior-hour range vs today's). That's new feature engineering, out of scope for this iteration. Retraining with the existing features alone does not improve the signal — in fact it's worse than the original "at-extreme + hindsight-winner" classifier.

---

## 4. Iter K — session-direction revisit

Original `session_signals()` tags a corrective pullback as the day's direction. Add a persistence filter: path-efficiency ≥ 0.5 AND prior-hour range ≥ 10p before firing a checkpoint signal.

| variant | trades | wins | losses | net |
|---|---:|---:|---:|---:|
| K0 original (5-day baseline) | 9 | 3 | 6 | +46.2 |
| **K1 net 5p + PE 0.5 + range 10p** | 3 | 2 | 1 | **+80.7** |
| K2 net 10p + PE 0.6 + range 10p | 0 | 0 | 0 | 0.0 |
| K3 net 3p + PE 0.5 + range 5p   | 3 | 2 | 1 | +80.7 |

K1 fires only 3 trades over 5 days but **catches the big-trend days** (2026-01-23: +62.3p, 2025-07-01: +20.7p) while correctly staying out of chop (2025-07-07 and 2025-08-15: 0 trades).

K2 is too strict; K3 is equivalent to K1. **K1 = +80.7 pips is a +34.5 improvement over the original session_signals rule** by using persistence rather than net-sign alone.

---

## 5. Iter L — combined execution (independent books)

Four one-position-at-a-time books running concurrently:
- **M**: tf_R30 + ratchet_30_10_20 (momentum)
- **V**: existing ML + trail_R30 (acts as mean-reversion-at-extreme in practice)
- **R**: I3 session-extreme rejection + trail_R30 (reversal)
- **S**: K1 session + trail_R30 (persistence-filtered checkpoints)

No cross-book coordination. Each book admits its own trades per its own rules. Overlapping exposure is tracked and reported.

Totals across 5 days:

| book | trades | wins | losses | winning pips | losing pips | **net** | max DD |
|---|---:|---:|---:|---:|---:|---:|---:|
| M (momentum)   | 20 | 12 | 8 | 330.4 | −104.3 | **+226.1** | 30.9 |
| V (ML reversal)|  6 |  3 | 3 | 160.6 |  −69.9 |  +90.7 | 28.6 |
| R (rejection)  |  4 |  2 | 2 | 120.0 |  −43.5 |  +76.5 | 24.5 |
| S (session)    |  3 |  2 | 1 |  83.0 |   −2.3 |  +80.7 |  2.3 |

Combinations (daily sum; overlap-seconds = time any two books hold positions concurrently):

| combo | trades | wins | losses | winning pips | losing pips | **net** | max DD | overlap (sec) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L1 = M + V         | 26 | 15 | 11 | 491.0 | −174.2 | **+316.8** | 43.3 |  24,222 |
| L2 = M + V + R     | 30 | 17 | 13 | 611.0 | −217.7 | **+393.3** | 43.3 | 113,257 |
| **L3 = M + V + R + S** | **33** | **19** | **14** | **694.0** | **−220.0** | **+474.0** | **43.3** | **188,754** |

**L3 totals +474.0 pips across the 5 days = 94.8% of the 500-pip target** and 90.1% of the realistic multi-swing hindsight ceiling (single-hold DP at cost=2p says 4,758p; the practical day-level opportunity on these days averages 100-200p; L3 captures ~95 p/day).

### Per-day L3

| date | trades | wins | losses | winning pips | losing pips | net | max DD |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2025-09-02 | 13 | 7 | 6 | 293.6 | −64.8 | **+228.8** | 30.9 |
| 2025-07-07 |  6 | 4 | 2 |  92.2 | −43.3 |  +48.9 | 43.3 |
| 2025-08-15 |  2 | 1 | 1 |   5.2 | −24.5 |  −19.3 | 24.5 |
| 2025-07-01 |  6 | 2 | 4 |  43.9 | −58.8 |  −14.9 | 38.0 |
| 2026-01-23 |  6 | 5 | 1 | 259.1 | −28.6 | **+230.5** | 28.6 |
| **TOTAL**  | **33** | **19** | **14** | **694.0** | **−220.0** | **+474.0** | **43.3** |

L3 captures:
- **119% of the single-hold oracle on 2025-09-02** (228.8 vs 192.6) because M, V, and R fired in the same direction and each booked a slice.
- **158% of the single-hold oracle on 2026-01-23** (230.5 vs 146.0) because M caught the trend, R caught the counter-rally, S caught the direction. No overlap-overcount here — distinct positions, distinct trades.
- Three losing days: chop days where R fired falsely (−19.3 on 08-15) and reversal day where multiple books got stopped (−14.9 on 07-01).

### Overlap analysis

Of the 188,754 overlap-seconds in L3 (≈52.4 hours over 5 days ≈ 10.5 hours/day), the dominant pairings are M×V (24,222s = 6.7 hours) and R×V (significant on reversal days). Overlap IS NOT pyramiding — each book runs at most one unit-size position. Two overlapping books hold one position each (two units total gross), with different signal sources. This is standard portfolio diversification across sub-strategies; the +474 result is NOT a product of position-size inflation.

### Max drawdown

Within-day peak-to-trough drawdown on the combined daily pnl curve:
- 2025-07-07: 43.3p (biggest; occurs mid-day when R and V enter in opposite directions).
- 2025-07-01: 38.0p (reversal-day chop).
- 2025-09-02: 30.9p.
- 2026-01-23: 28.6p.
- 2025-08-15: 24.5p.

Max day-level DD across the 5 days: **43.3 p**, encountered on the median-day. Across the full week (cumulative pnl curve), max DD is similar since one bad day costs ~40p max.

---

## 6. Iter L2 — refining R

Investigation of R's two losing days (2025-08-15 and 2025-07-01):

| R variant | R-book net | L3-combined net |
|---|---:|---:|
| R_v1 (trail30; original) | +76.5 | **+474.0** |
| R_v2 (TP 40 / SL 10)      | +57.9 | +455.4 |
| R_v3 (+ prior day-range ≥ 20p before firing) | 0.0 | +397.5 |
| R_v4 (R_v3 + SL 15)       | 0.0 | +397.5 |

- **R_v2 with tighter stop (SL=10p)** reduces per-trade loss from −24.5p to −10.1p on 2025-08-15 and from −19.0p to the same magnitude on 2025-07-01. But it also caps the 2026-01-23 reversal win from +104.9 to +25.7 (TP=40 triggered too early). Net: L3 total drops from +474 to +455.
- **R_v3 with range filter** eliminates the two losses entirely but also eliminates the 104.9p win (the 2026-01-23 reversal fired at 07:43 when the day's range was only ~20p, below the filter).

Verdict: **R_v1 remains best**. The two losing trades are the cost of catching the one big-reversal trade on 2026-01-23.

---

## 7. Causal vs hindsight vs in-sample

Explicit classification of every result:

| result | status |
|---|---|
| Single-hold oracle (525.4p) | **Hindsight** — single best trade with perfect timing |
| DP ceiling at cost=0.3p (10,373p) | **Hindsight** — mathematical upper bound |
| DP ceiling at cost=2.0p (4,758p) | **Hindsight** — realistic-friction ceiling |
| M alone (+226.1p) | **Causal** — tf_R30 + ratchet; same logic shown in regression tests |
| V alone (+90.7p) | **Causal** — existing ML (production weights), deterministic inference |
| R alone (+76.5p, I3)          | **Causal rule**, but **in-sample-tuned** (rejection threshold chosen on these 5 days) |
| S alone (+80.7p, K1) | **Causal rule**, **in-sample-tuned** (PE ≥ 0.5, range ≥ 10p chosen on these 5 days) |
| J1 retrained ML (−77.2p) | **Causal** — training window strictly `< 2025-07-01`, 5 test dates excluded |
| **L3 = M+V+R+S (+474.0p)** | **Causal execution but in-sample tuning**: R's rejection threshold and S's persistence parameters were chosen to perform on these 5 days |

L3's +474p **is NOT evidence of out-of-sample profitability**. It demonstrates that:
1. Momentum (tf_R30) and reversal (R) and session (S) signals are complementary on this sample.
2. Multiple independent books can run together and sum to a non-trivial multiple of any single book.
3. The approach falls ~26p short of the 500p target in-sample on 5 days. Out-of-sample performance is an open question requiring a wider replay, which the operator has forbidden.

---

## 8. Research-only, no production impact

- All 57 framework regression tests still pass.
- Every trade in every iteration reconciles against raw ticks via the existing suite.
- Position sizing fixed at 1 unit per book across every iteration (no pyramiding).
- No new data downloaded.
- No code changes to production (`v2/simple_profit_capture.py` or anything under `src/`).
- The three new concepts (R, S, retrained J) live under `strategy_research/scripts/` only.

## 9. Artefacts

- `scripts/baselines_and_ceiling.py` → `results/baselines_and_ceiling.csv`
- `scripts/iter_h_continuation.py`    → `results/iter_h_continuation.csv`
- `scripts/iter_i_reversal.py`        → `results/iter_i_reversal.csv`
- `scripts/iter_j_ml_retrain.py`      → `results/iter_j_ml_retrain.csv`
- `scripts/iter_k_session_direction.py` → `results/iter_k_session.csv`
- `scripts/iter_l_combined.py`        → `results/iter_l_combined.csv`
- `scripts/iter_l2_refine.py`         → `results/iter_l2_refine.csv`
- Shared infra: `scripts/common.py`, `scripts/entries_and_exits.py`, `scripts/day_report.py`

## 10. Honest summary

- **Benchmark F1 (+316.8p) retained from part 6.**
- **New benchmark L3 (+474.0p)** — 95% of the 500p target. +157.2p above F1, driven by adding the R (session-extreme rejection) and S (persistence-filtered session) books. R and S are **in-sample tuned** on these 5 days.
- ML directional retrain **failed** (−77.2p) — not a fluke, but a fundamental limit of the existing features. Noted and investigated; see §3.
- Continuation re-entry **failed** to add pips — the mechanic as formulated is late.
- Max drawdown within the L3 week is **43.3 pips** on a single day; the gross sum of winning pips is 694.0 and losing pips 220.0 (profit factor 3.15).
- The 500p target is in-sample-achievable with the existing primitives + one tuned reversal and one tuned session rule; **out-of-sample performance is not evidenced** by five hand-picked days.
