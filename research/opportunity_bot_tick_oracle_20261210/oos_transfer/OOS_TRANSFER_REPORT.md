# L3 out-of-sample transfer test — 10 December 2026 (part 8)

Frozen L3 (research branch `research/backtest-integrity-audit-20261210`, commit
`c67e345`) run without parameter changes on five previously-unseen days from
the same tick archive.

Verdict: **L3 does not transfer. Net −93.4 pips over 5 OOS days (vs +474.0
in-sample). Win rate 34.6% (vs 57.6%). Profit factor 0.68 (vs 3.15).**

26/26 trades reconcile bit-exactly against raw ticks. The loss is signal-driven,
not a framework defect.

---

## 1. Frozen configuration (verified)

Four independent books, one position each, no pyramiding:
- **M** tf_R30 + ratchet(initial=30, tight=10, at=20)
- **V** existing ML (seed=42, tau=0.5, cooldown=300s, at-extreme gate) + trail_30
- **R** session_extreme_rejection(proximity=1p, rejection=3p, window=60s) + trail_30
- **S** session_v2 K1 (net=5p, PE=0.5, prior_range=10p) + trail_30

Execution: DELAY=2 ticks, SLIP=0.3p, 06-20 UK window, deadline = 19:55 UK.

Sanity: `frozen_l3.run_l3_day('2025-09-02', ...)` produces M=+111.3, V=+119.8, R=0.0, S=−2.3, total **+228.8** — exactly the in-sample report figure. The configuration is faithfully frozen.

---

## 2. OOS day selection (deterministic, pre-committed)

Selection rule (in `scripts/select_oos_days.py`, chosen BEFORE running L3):

1. Universe: the 194-day eligible set (framework_remediation coverage).
2. Exclude the 5 in-sample dates.
3. Rank the remaining 189 by range_pip descending.
4. Pick at symmetric range-rank positions p95 / p75 / p50 / p25 / p05 of the pool.
5. Ties by earliest date.

Picks:

| rank | date | weekday | ticks | range (pip) | net | max dd | max surge |
|---|---|---|---:|---:|---:|---:|---:|
| p95_high | 2025-10-09 | Thursday | 76,717 | 128.0 | −116.3 | 128.0 | 52.5 |
| p75 | 2026-03-04 | Wednesday | 146,698 | 97.9 | +57.0 | 56.9 | 97.9 |
| p50 | 2025-08-14 | Thursday | 75,452 | 74.0 | −41.7 | 74.0 | 31.8 |
| p25 | 2026-01-12 | Monday | 67,706 | 56.6 | +32.5 | 30.7 | 56.6 |
| p05_chop | 2025-09-29 | Monday | 61,697 | 40.8 | −7.1 | 40.8 | 32.1 |

Mirrors the in-sample shape (one very-high-range day, one high, one median, one low, one chop) without reusing any in-sample date.

---

## 3. OOS results (frozen L3, one position per book)

### 3.1 Daily table

| date | trades | wins | losses | winning pips | losing pips | **net** | max agg MTM DD | max gross | max net | max concurrent |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2025-10-09 | 8 | 5 | 3 | +119.9 | −64.9 | **+55.0** |  74.7 | 4 | 3 | 4 |
| 2026-03-04 | 10 | 3 | 7 | +61.3 | −110.6 | **−49.3** | 110.4 | 3 | 2 | 3 |
| 2025-08-14 | 3 | 1 | 2 | +20.9 | −27.8 |  −6.9 |  49.9 | 2 | 1 | 2 |
| 2026-01-12 | 2 | 0 | 2 |   0.0 | −54.4 | **−54.4** |  57.1 | 2 | 2 | 2 |
| 2025-09-29 | 3 | 0 | 3 |   0.0 | −37.8 | **−37.8** |  73.4 | 2 | 2 | 2 |
| **TOTAL**  | **26** | **9** | **17** | **+202.1** | **−295.5** | **−93.4** | **110.4** | **4** | **3** | **4** |

Win rate: 9/26 = **34.6%** (in-sample 57.6%).
Profit factor: 202.1 / 295.5 = **0.68** (in-sample 3.15).
Net per day: **−18.7 p** (in-sample +94.8 p).

Maximum aggregate MTM drawdown is per-day: largest **110.4 pips** on 2026-03-04. Cumulative week-level drawdown is higher (the MTM curve runs continuously down for three days).

Maximum concurrent exposure in units (= open positions across M/V/R/S at the same tick): **4 gross / 3 net** on 2025-10-09, meaning all four books held an open position at one moment and three agreed on direction.

### 3.2 Per-book contribution

| date | M trades | M net | V trades | V net | R trades | R net | S trades | S net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2025-10-09 | 5 | **+74.9** | 1 | −31.4 | 1 | +31.4 | 1 | −19.9 |
| 2026-03-04 | 8 | **−44.3** | 1 | −14.4 | 1 |  +9.4 | 0 |   0.0 |
| 2025-08-14 | 1 | +20.9 | 1 |  −8.0 | 1 | −19.8 | 0 |   0.0 |
| 2026-01-12 | 0 |   0.0 | 1 | −25.9 | 1 | −28.5 | 0 |   0.0 |
| 2025-09-29 | 1 |  −8.6 | 1 | −13.3 | 1 | −15.9 | 0 |   0.0 |
| **TOTAL**  | **15** | **+42.9** | **5** | **−93.0** | **5** | **−23.4** | **1** | **−19.9** |

Only **M is net-positive OOS** (+42.9 over 15 trades). V (−93.0), R (−23.4) and S (−19.9) all lose.

### 3.3 Corrected available-pips oracle (DP at cost=2p)

For each day, the multi-swing DP ceiling (proper bid/ask, 2p per-trade friction):

| date | single-hold | DP cost=1p | **DP cost=2p (corrected multi-swing oracle)** |
|---|---:|---:|---:|
| 2025-10-09 | 127.3 | 1,530.7 | **1,045.1** |
| 2026-03-04 |  96.7 | 2,452.2 | 1,642.3 |
| 2025-08-14 |  73.0 | 1,201.7 |   834.2 |
| 2026-01-12 |  55.6 |   831.9 |   534.9 |
| 2025-09-29 |  39.9 |   750.1 |   489.1 |
| **total**  | **392.5** | **6,766.6** | **4,545.6** |

L3's −93.4p OOS is deeply negative against a 4,545p theoretical ceiling and a 392p single-hold reference.

---

## 4. Independent tick-level reconciliation

All 26 OOS trades reconciled against raw ticks (bid-ask side convention, DELAY=2, SLIP=0.3). Table `results/oos_reconciliation.csv`.

- **ok = 26, mismatch = 0.**

Every trade's entry price, exit price and reported pnl match the raw-tick recompute to <0.05 pips. The OOS loss is a signal-quality finding, not a framework defect.

---

## 5. Why L3 fails out-of-sample

### 5.1 M (momentum) — net positive but volatile

M catches the one directional day (2025-10-09: +74.9 on a −116p down trend). On 2026-03-04 (an up day with strong retraces) M fires 8 times, catching the trend occasionally but getting trail-stopped on each ~30p retrace. The 30p trail-stop that gave the in-sample Fridays their edge now produces 7 losing retries.

### 5.2 V (existing ML) — wrong direction

V loses on 4 of 5 OOS days (+net −93.0). The at-session-extreme gate means V shorts from the running high and longs from the running low — the same mean-reversion behaviour as in-sample. In-sample this happened to catch big down trends on 2025-09-02 (new lows after at-high shorts later winning); OOS the pattern inverts.

Per day V:
- 2025-10-09 (down trend): V SHORT from a session high → should win. But the SHORT was stopped by a mid-day rally. −31.4.
- 2026-03-04 (up trend): V SHORT at session high → wrong. −14.4.
- 2025-08-14 (down day): V signal with wrong direction. −8.0.
- 2026-01-12 (up day): V SHORT at high → wrong. −25.9.
- 2025-09-29 (chop): V SHORT → wrong. −13.3.

V worked in-sample because the in-sample sample had a big down day where V's reflex at-high-sell strategy was correct. Out of sample, that pattern doesn't hold.

### 5.3 R (rejection) — also direction-biased

R only wins when rejection at an extreme actually leads to a 30+p reversal. In-sample, the big 2026-01-23 trend day had a 100p+ pullback that R caught. OOS, 4 of 5 R firings were false — the "rejection" was the local extreme of a longer trend, not a reversal pivot.

Net R OOS: −23.4 (vs +76.5 in-sample).

### 5.4 S (session) — rarely fires

S fires once OOS (2025-10-09) and loses −19.9. In-sample K1's persistence filter correctly stayed out of chop days but also fired on the two big-trend days (+62.3 and +20.7). OOS the big-trend days don't satisfy K1's exact combination of PE ≥ 0.5 + prior-range ≥ 10p, so S mostly sits out. On the one day it fires, it gets stopped.

---

## 6. Honest conclusions

1. **L3 is an in-sample curve-fit.** +474p in-sample is explained by two tuned-on-the-sample books (R and S) catching the specific swings of those specific days.
2. **Only M (production-aligned, not tuned on the 5 days) retains a positive edge OOS** (+42.9 over 15 trades) — but at a drawdown ratio that is worse than acceptable (max 74p intra-day MTM, PF ~1 alone).
3. **The ML entry model as currently labelled (hindsight-winners at extremes) is a mean-reversion signal that reverses direction with the sample.** Earlier research (iter J) confirmed a naive retrain also fails.
4. The 500-pip target is NOT achievable out-of-sample with the primitives tested.

### What the OOS test validates
- The framework (reconciliation, costs, execution delay, overlap tracking) is correct — 26/26 trades reconcile with zero mismatches.
- Available-pips oracle correctly dominates realised results (−93.4 ≪ 4,545).
- Max MTM DD per day: 110p in a non-outlier day — real capital-at-risk.
- Max concurrent gross exposure: 4 units; max net 3 units. L3 can be running full-exposure on wrong-direction trades for extended periods.

### What the OOS test does NOT validate
- L3's in-sample edge.
- R or S as individual signals.
- V (existing ML) as a reversal signal.
- The claim that four complementary books diversify away single-signal error.

---

## 7. Artefacts

- `scripts/select_oos_days.py` → `results/oos_days.csv`
- `scripts/frozen_l3.py` (frozen L3 behaviour reference)
- `scripts/run_oos.py` → `results/oos_results.csv`, `results/oos_reconciliation.csv`

All 57 framework regression tests still pass. No production changes. No additional data downloaded.
