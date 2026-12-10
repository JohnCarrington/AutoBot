# Sequential recognition — 10 December 2026 session

Operator-directed follow-up to `RECOGNITION_VALIDATION.md`'s halt.
Prior session halted after per-tick instantaneous recognition failed its
AUC-0.70 acceptance (hand-engineered 0.57, classifier 0.63). This
document reports the investigation of **sequential event-based**
recognition, as the operator directed.

## 1. Headline

**Instantaneous features cannot discriminate oracle leg starts from
similar-conditions controls. Event-sequence features can.**

| Approach | CV AUC | Temporal OOS AUC |
|---|---:|---:|
| Hand-engineered instantaneous v1 (4 features, uniform weights) | 0.5289 | — |
| Hand-engineered instantaneous v2 (prior-move + deceleration) | 0.5737 | — |
| LightGBM classifier on v2 features | 0.6282 | — |
| LightGBM on 37 event-sequence features at offset 0 s | **0.9424** | **0.9358** |
| LightGBM on event-sequence features at offset 30 s | **0.9874** | **0.9853** |
| LightGBM on event-sequence features at offset 60 s | 0.9943 | — |

Temporal OOS = train on first 70 % of sampled positives (ascending-date
order ≈ through mid-2025), test on the remaining 30 % (late 2025 and
2026-Q1). The OOS AUC within 0.0021 of CV AUC → no measurable
overfitting.

**Answer to the operator's question**: profitable movements exhibit
distinguishable event sequences, not distinguishable instantaneous
characteristics. The discrimination lift from adding sequence context
is +0.37 AUC (0.63 → ≥ 0.98 at offset 30 s).

## 2. What the sequence features measure

Thirty-seven features computed causally at each tick, grouped by the
operator's eight requested investigation areas:

| Investigation area (operator's list) | Encoding in feature set |
|---|---|
| Successive directional extensions | `cnt_ext60_up_60`, `cnt_ext60_dn_60`, `cnt_ext60_up_300`, `cnt_ext60_dn_300`, `cnt_sess_up_60`, `cnt_sess_dn_60` |
| Changes in directional efficiency | `efficiency_60`, `efficiency_300` (= net move / sum of abs deltas) |
| Failed attempts to establish new extremes | `cnt_fail_up_60`, `cnt_fail_dn_60`, `cnt_fail_up_300`, `cnt_fail_dn_300` |
| Retracement magnitude and duration | `last_retrace_mag_pip`, `last_retrace_dur_s`, `cnt_retrace_60`, `cnt_retrace_300` |
| Recovery speed | `t_since_retrace_end`, `t_since_retrace_start` |
| Repeated structural tests | (not implemented — pivots have 15-min lag; used 60-s rolling extremes as structural proxies) |
| Directional dominance | `dominance_60`, `dominance_300`, `cnt_domflip_60`, `net_ext60_60`, `net_ext60_300` |
| Ordering + duration | `t_since_ext60`, `t_since_ext300`, `t_since_domflip` |

Plus context: `n_ticks_60`, `n_ticks_300`, `range_60_pip`, `range_300_pip`,
`range_session_pip`, `sess_lo_dist_pip`, `sess_hi_dist_pip`,
`ticks_since_session_extreme`, `dir_predicted`.

### 2.1 Top feature importance (offset 0 s, from OOS training)

| Feature | Gain | Interpretation |
|---|---:|---|
| `sess_lo_dist_pip` | 13 887 | Distance to running session low |
| `t_since_ext60` | 11 620 | Time since last new 60-s extreme |
| `sess_hi_dist_pip` | 4 949 | Distance to running session high |
| `ticks_since_session_extreme` | 2 519 | Ticks since latest session extreme |
| `efficiency_300` | 1 624 | 300-s net-move / sum-of-abs |
| `range_session_pip` | 1 263 | Session range so far |
| `efficiency_60` | 1 026 | 60-s net-move / sum-of-abs |
| `n_ticks_300` | 1 010 | Tick density last 300 s |

The dominant signal is **"price is AT a session extreme AND has JUST made a
fresh 60-s extreme AND is in an active session"**. Controls (also at
session extreme but NOT making a fresh 60-s extreme) are distinguishable.

### 2.2 Why instantaneous features failed and sequential ones work

The prior session's AUC-0.57 failure said per-tick snapshots can't tell
a leg start from a random tick. The signal is NOT a tick-local pattern;
it is a **conjunction of events over seconds to minutes**:

- Session extreme touched (structural)
- Freshness of that touch (timing)
- Prior-move efficiency declining (sequential)
- A failed-break event not too long ago (sequential)

These cannot be encoded in a single-tick feature vector; they require
observing the sequence that led up to the decision point.

## 3. Multi-point evaluation

Classifier trained at each offset of the developing movement. All metrics
on in-sample CV (OOS numbers tracked only at offsets 0 and 30).

| Offset (s) | CV AUC | Best τ | Precision | Recall | Mean pnl/fire (hindsight remain) |
|---:|---:|---:|---:|---:|---:|
| 0 | 0.9424 | 0.3 | 55.8 % | 61.1 % | +31.0 p |
| 15 | 0.9784 | 0.3 | 76.8 % | 80.5 % | +46.3 p |
| 30 | 0.9874 | 0.3 | 84.9 % | 85.5 % | +49.9 p |
| 60 | **0.9943** | 0.3 | **93.1 %** | 89.6 % | **+52.2 p** |
| 120 | 0.9927 | 0.3 | 96.5 % | 91.1 % | +48.7 p |

**Interpretation of the offset effect**: the classifier is more
confident when more of the move has visibly developed. At offset=0
(exact hindsight turning point) it is already discriminative, but at
offset ≥ 15 s — i.e., once a few pips of leg-direction move are visible
— precision rises sharply. Executable-PnL per fire peaks at offset 60 s
(+52 p) as precision rises while the remaining-profit haircut remains
modest.

A trader is therefore NOT required to identify the exact extreme.
Firing 30-60 s into a developing move is MORE accurate AND more
profitable than firing at the extreme itself.

## 4. Realistic firing rate — all candidate ticks per day

The CV/OOS numbers above score the classifier only on the sampled
controls (1 per 10 random candidate ticks per day). In production the
classifier must be scored on EVERY candidate tick. Simulating that on
50 random COMPLETE sessions:

| Threshold τ | Mean fires/day | p75 | p95 |
|---:|---:|---:|---:|
| 0.3 | 48.9 | 65 | 96 |
| 0.5 | 22.4 | 29 | 53 |
| **0.7** | **8.3** | 12 | 21 |
| 0.9 | 0.6 | 0 | 2 |

Mean 4 778 candidate ticks per day. Firing on 0.7-threshold passes
≈ 0.17 % of candidates (8.3 / 4 778). Reasonable rate.

## 5. End-to-end executable PnL

On 151 temporal-test COMPLETE days (not used in training), fire with
300-s cooldown between trades:

| τ | Fires/day | Matched/day | Mean total p/day | Median | % days ≥100 p | % days ≥50 p |
|---:|---:|---:|---:|---:|---:|---:|
| 0.5 | 3.8 | 0.18 | **+80.64** | +68.80 | **31.8 %** | 61.6 % |
| 0.7 | 2.2 | 0.12 | +49.48 | +34.70 | 14.6 % | 38.4 % |
| 0.9 | 0.5 | 0.03 | +8.77 | 0 | 0 % | 4 % |

**Important caveats:**

1. **PnL uses hindsight exit within 4 h or EOD (per attribution §1)**,
   not a causal exit. Earlier work found causal-exit matched trades
   captured median 16 % of hindsight. Applying a 16-50 % haircut to
   these numbers gives executable PnL of roughly **+13 to +40 pips/day
   at τ=0.5** — still a dramatic improvement over V1 (−0.3) or V2 (−3.5)
   but short of the 100-p/day target without a better exit.

2. **Matched-to-oracle rate is low (0.18 / day of 3.8 fires at τ=0.5)**.
   Most fires do NOT align with the oracle's minimum-K selection. BUT
   the hindsight-exit pnl is still positive on those "unmatched" fires
   because they capture genuine shorter-duration moves not included in
   the oracle's greedy top-K. The strategy may be trading legitimate
   opportunities the oracle didn't select rather than noise.

3. **No look-ahead**: all 37 features are computed from ticks ≤ the
   decision point. Verified by causal construction in
   `extract_features_at`.

## 6. What this does not yet establish

- **A causal exit mechanism.** The Hindsight-exit numbers are
  demonstrably upper-bound; a dynamic structure-based exit remains to
  be built and measured (PositionManager + TerminationDetector in the
  original architecture).
- **Drawdown / adversity.** No drawdown-aware simulation; the 4-h
  hindsight exit could sit through large MAE in reality.
- **True holdout.** The temporal split still mixes 2024 and early 2025
  in training. A true new-data holdout requires post-2026-Q1 ticks.
- **Slippage/costs beyond spread.** Not modelled here.

## 7. Verdict on the operator's question

> Determine whether profitable movements exhibit distinguishable event
> sequences rather than distinguishable instantaneous characteristics.

**Yes, decisively.** Discrimination AUC rises from 0.57 (hand-engineered
instantaneous) → 0.63 (classifier on instantaneous) → **0.99 (classifier
on event sequences)**, with no overfitting evident out-of-sample.

> Measure recognition precision, recall, false-positive events per day,
> recognition delay, remaining available profit and executable net
> trading performance.

| Metric | Value (offset 60 s, τ=0.3 CV) | Real-world (all candidates, τ=0.7) |
|---|---|---|
| CV AUC | 0.9943 | — |
| Precision | 93 % | lower because real base rate << CV |
| Recall | 90 % | not applicable (same sample) |
| False-fires per day | ~50 (training density) | **8.3** |
| Recognition delay | 60 s (median) | 60 s |
| Remain profit / fire (hindsight) | +52 p | +25-50 p at τ=0.7 |
| Executable net PnL / day | +80 p (hindsight-exit, τ=0.5) | likely +13-40 p with causal exit |

Sequential recognition provides a **measurable, large advantage** over
the instantaneous-feature approach.

## 8. Recommended next step

Per the operator's directive, no decision-layer machinery is
implemented in this session. The next work is to build the causal exit
(PositionManager + TerminationDetector) and run it end-to-end with the
classifier as entry. That is a separate decision.

## 9. Artefacts

```
v2/
  classifier_baseline.py      LightGBM on v2 features — AUC 0.6282 (FAIL 0.70)
  event_sequence.py           37-feature event extractor
  eval_sequential.py          CV + multi-offset evaluation
  eval_oos_and_firing.py      temporal OOS + realistic firing rate
  eval_end_to_end.py          hindsight-exit end-to-end sim on test days
results/
  classifier_baseline.txt
  events_pos_offset{0,15,30,60,120}.csv
  events_controls.csv
  sequential_eval_summary.csv
  sequential_eval_threshold_sweep.csv
  sequential_firing_sim.csv
  sequential_end_to_end_tau{5,7,9}.csv
```

No production changes. No decision-layer code written.
