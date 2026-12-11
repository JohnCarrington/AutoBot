"""Three-config comparison:
  1. Original 5-strategy portfolio (SG v1, no additional filter)
  2. Portfolio with SG v2 pos_in_60m_range filter
  3. Portfolio with market-level trend filter gating M + CB + SG (SG v1).
     SEF and LSR remain unrestricted (counter-trend by design).

Reports per operator brief (part 33):
  - daily and aggregate profitability
  - individual strategy contributions
  - drawdown (intraday + cumulative)
  - losing trades prevented
  - profitable trades blocked
  - trend recognition delays
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "v2"))

from common_10d import TEN_DAYS, sample_of
from common import load_day, uk_window, PIP, NS, execute
from entries_and_exits import tf_momentum, run_system, exit_fn_from_name
from exp_F_original_ml import manage_trade, zigzag_legs
from session_extreme_fakeout import session_extreme_fakeout_signals
from compression_breakout_multi import compression_breakout_multi_signals
from local_swing_reversal import local_swing_reversal_signals
from structural_trend import structural_trend_signals, manage_structural_trade
from structural_trend_v2 import structural_trend_v2_signals
from market_trend_filter import classify_market_regime, regime_events
from concurrent_engine import compute_concurrency_and_mtm

RESULTS = HERE.parent / "results"

M_EXIT = exit_fn_from_name("ratchet_30_10_20")
F_MGMT = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)
I_MGMT = dict(init_sl=18, protect_at=20, protect_lock=10, trail_pip=35)
SEF_CFG = dict(retreat_pip=8, watch_min=10, warmup_min=60, cooldown_s=1800,
                session_start_h=7, session_end_h=18, min_room_pip=15)
CB_CFG = dict(compress_min=10, compress_rng_pip=8, break_pip=3, break_gap_min=3,
                cooldown_s=600, hours_start_a=5, hours_end_a=7,
                hours_start_b=5, hours_end_b=5)
LSR_CFG = dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
                watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                hours_start=7, hours_end=18)
SG_V1_RECOG = dict(pivot_confirm_pip=5, min_progression_pip=0)
SG_V2_RECOG = dict(pivot_confirm_pip=5, min_progression_pip=0,
                     upper_frac=0.75, range_window_min=60)
SG_MGMT = dict(init_sl=15, protect_at=14, protect_lock=10,
                structural_buffer=2, pivot_confirm_pip=5, hard_trail_pip=40)
MARKET_FILTER_CONFIRM = 10.0  # slow-pivot confirm for market regime


def run_strategy_single_unit(ts, bid, ask, signals, mgmt, source, dl,
                                regime_arr=None):
    """Run signals through per-strategy single-unit admission.  If
    `regime_arr` is provided, only admit signals where regime_arr[idx]
    matches signal direction."""
    trades = []; busy = -1
    blocked_by_regime = []
    for sig in signals:
        si = sig[0]; sd = sig[1]
        if regime_arr is not None and regime_arr[si] != sd:
            blocked_by_regime.append((int(ts[si]), int(si), int(sd)))
            continue
        if int(ts[si]) < busy: continue
        tr = manage_trade(ts, bid, ask, si, sd, dl, **mgmt)
        if tr is None: continue
        tr.opened_by = source
        trades.append(tr); busy = int(tr.exit_ns)
    return trades, blocked_by_regime


def run_m_single_unit(ts, bid, ask, signals, dl, regime_arr=None):
    """M uses run_system; pre-filter signals by regime if given."""
    if regime_arr is None:
        return run_system(ts, bid, ask, signals, M_EXIT, dl, "M"), []
    kept = []
    blocked = []
    for (si, sd) in signals:
        if regime_arr[si] != sd:
            blocked.append((int(ts[si]), int(si), int(sd)))
        else:
            kept.append((si, sd))
    return run_system(ts, bid, ask, kept, M_EXIT, dl, "M"), blocked


def run_sg(signals, ts, bid, ask, dl, regime_arr=None):
    trades = []; busy = -1; blocked = []
    for sig in signals:
        si = sig[0]; sd = sig[1]; pop = sig[2]
        if regime_arr is not None and regime_arr[si] != sd:
            blocked.append((int(ts[si]), int(si), int(sd)))
            continue
        if int(ts[si]) < busy: continue
        tr = manage_structural_trade(ts, bid, ask, si, sd, dl,
                                       pivot_opposite_price=pop, **SG_MGMT)
        if tr is None: continue
        tr.opened_by = "SG"
        trades.append(tr); busy = int(tr.exit_ns)
    return trades, blocked


class _W:
    def __init__(self, src, tr): self.source = src; self.trade = tr


def process_day(d, config):
    """config in {'v1', 'v2', 'mkt'}."""
    ts, bid, ask = load_day(d)
    s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS

    regime_arr = None
    if config == "mkt":
        regime_arr = classify_market_regime(ts, bid,
                                               pivot_confirm_pip=MARKET_FILTER_CONFIRM)

    # M (may be gated by regime)
    m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
    M, m_blocked = run_m_single_unit(ts, bid, ask, m_sigs, dl, regime_arr)

    # SEF (always unrestricted)
    sef_sigs = session_extreme_fakeout_signals(bid, ts, **SEF_CFG)
    SEF, _ = run_strategy_single_unit(ts, bid, ask, sef_sigs, F_MGMT, "SEF", dl, None)

    # CB (may be gated by regime)
    cb_sigs = compression_breakout_multi_signals(bid, ts, **CB_CFG)
    CB, cb_blocked = run_strategy_single_unit(ts, bid, ask, cb_sigs, F_MGMT, "CB", dl, regime_arr)

    # LSR (always unrestricted)
    lsr_sigs = local_swing_reversal_signals(bid, ts, **LSR_CFG)
    LSR, _ = run_strategy_single_unit(ts, bid, ask, lsr_sigs, I_MGMT, "LSR", dl, None)

    # SG (v1 or v2; may be gated by regime for mkt)
    if config == "v2":
        sg_sigs = structural_trend_v2_signals(ts, bid, ask, s_ns, e_ns, **SG_V2_RECOG)
        SG, sg_blocked = run_sg(sg_sigs, ts, bid, ask, dl, None)
    else:
        sg_sigs = structural_trend_signals(ts, bid, ask, s_ns, e_ns, **SG_V1_RECOG)
        SG, sg_blocked = run_sg(sg_sigs, ts, bid, ask, dl, regime_arr if config == "mkt" else None)

    return {
        "ts": ts, "bid": bid, "ask": ask, "dl": dl,
        "M": M, "SEF": SEF, "CB": CB, "LSR": LSR, "SG": SG,
        "m_blocked": m_blocked, "cb_blocked": cb_blocked,
        "sg_blocked": sg_blocked,
        "regime": regime_arr,
    }


def summarise_day(d, d_result):
    def srn(trs): return sum(t.pips for t in trs)
    m_n = srn(d_result["M"]); s_n = srn(d_result["SEF"])
    c_n = srn(d_result["CB"]); l_n = srn(d_result["LSR"])
    g_n = srn(d_result["SG"])
    combined = m_n + s_n + c_n + l_n + g_n
    all_trades = (d_result["M"] + d_result["SEF"] + d_result["CB"] +
                  d_result["LSR"] + d_result["SG"])
    wraps = ([_W("M", t) for t in d_result["M"]] +
             [_W("SEF", t) for t in d_result["SEF"]] +
             [_W("CB", t) for t in d_result["CB"]] +
             [_W("LSR", t) for t in d_result["LSR"]] +
             [_W("SG", t) for t in d_result["SG"]])
    max_conc, max_mtm_dd, _, _ = compute_concurrency_and_mtm(
        wraps, d_result["ts"], d_result["bid"], d_result["ask"],
        int(d_result["ts"][0]), d_result["dl"], stride_s=60)
    return dict(
        date=d,
        M_tr=len(d_result["M"]), M_pips=round(m_n, 2),
        SEF_tr=len(d_result["SEF"]), SEF_pips=round(s_n, 2),
        CB_tr=len(d_result["CB"]), CB_pips=round(c_n, 2),
        LSR_tr=len(d_result["LSR"]), LSR_pips=round(l_n, 2),
        SG_tr=len(d_result["SG"]), SG_pips=round(g_n, 2),
        combined=round(combined, 2),
        total_trades=len(all_trades),
        wins=sum(1 for t in all_trades if t.pips > 0),
        losses=sum(1 for t in all_trades if t.pips < 0),
        max_concurrent=max_conc,
        max_mtm_dd=round(max_mtm_dd, 2),
        m_blocked_n=len(d_result["m_blocked"]),
        cb_blocked_n=len(d_result["cb_blocked"]),
        sg_blocked_n=len(d_result["sg_blocked"]),
    )


def recognize_delay(d, regime_arr, ts, bid, s_ns, e_ns):
    """For each ≥20p zig-zag leg, measure how long after its start the
    market filter signalled matching regime."""
    legs = zigzag_legs(bid, ts, s_ns, e_ns, min_pip=20)
    deltas = []
    for (lstart_ns, lend_ns, ldir, lp) in legs:
        i_start = int(np.searchsorted(ts, lstart_ns, side="left"))
        i_end = int(np.searchsorted(ts, lend_ns, side="left"))
        # Find first tick after i_start where regime matches ldir
        found_at = None
        for j in range(i_start, i_end + 1):
            if regime_arr[j] == ldir:
                found_at = j
                break
        if found_at is not None:
            delay_s = (ts[found_at] - ts[i_start]) / NS
            deltas.append(dict(date=d,
                                 leg_start=pd.Timestamp(int(lstart_ns), unit="ns", tz="UTC").strftime("%H:%M:%S"),
                                 side=("LONG" if ldir == +1 else "SHORT"),
                                 pips=round(lp, 1),
                                 delay_s=round(delay_s, 1)))
        else:
            deltas.append(dict(date=d,
                                 leg_start=pd.Timestamp(int(lstart_ns), unit="ns", tz="UTC").strftime("%H:%M:%S"),
                                 side=("LONG" if ldir == +1 else "SHORT"),
                                 pips=round(lp, 1),
                                 delay_s=None))
    return deltas


def main():
    oos_dates = (RESULTS / "validation_dates.txt").read_text().strip().split("\n")
    all_dates = list(TEN_DAYS) + oos_dates
    sample_map = {d: "dev-10" for d in TEN_DAYS}
    sample_map.update({d: "OOS-20" for d in oos_dates})

    # Process all days for all 3 configs
    rows = []
    blocked_rows = []
    delay_rows = []

    for d in all_dates:
        samp = sample_map[d]
        r_v1 = process_day(d, "v1")
        r_v2 = process_day(d, "v2")
        r_mkt = process_day(d, "mkt")

        s_v1 = summarise_day(d, r_v1); s_v1["config"] = "v1"; s_v1["sample"] = samp
        s_v2 = summarise_day(d, r_v2); s_v2["config"] = "v2"; s_v2["sample"] = samp
        s_mkt = summarise_day(d, r_mkt); s_mkt["config"] = "mkt"; s_mkt["sample"] = samp
        rows.extend([s_v1, s_v2, s_mkt])

        # Record blocks for mkt config
        for (ns, idx, sd) in r_mkt["m_blocked"]:
            blocked_rows.append(dict(date=d, sample=samp, source="M",
                                       side=sd, blocked_ns=ns))
        for (ns, idx, sd) in r_mkt["cb_blocked"]:
            blocked_rows.append(dict(date=d, sample=samp, source="CB",
                                       side=sd, blocked_ns=ns))
        for (ns, idx, sd) in r_mkt["sg_blocked"]:
            blocked_rows.append(dict(date=d, sample=samp, source="SG",
                                       side=sd, blocked_ns=ns))

        # Trend-recognition delay
        ts, bid = r_mkt["ts"], r_mkt["bid"]
        s_ns, e_ns = uk_window(d, 6, 20)
        for row in recognize_delay(d, r_mkt["regime"], ts, bid, s_ns, e_ns):
            row["sample"] = samp
            delay_rows.append(row)

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "trend_filter_daily.csv", index=False)
    bdf = pd.DataFrame(blocked_rows)
    bdf.to_csv(RESULTS / "trend_filter_blocked.csv", index=False)
    ddf = pd.DataFrame(delay_rows)
    ddf.to_csv(RESULTS / "trend_filter_recog_delay.csv", index=False)

    # Aggregate stats per config
    print("=" * 80)
    print("AGGREGATE RESULTS")
    print("=" * 80)
    for config in ("v1", "v2", "mkt"):
        sub = df[df.config == config]
        dev = sub[sub["sample"] == "dev-10"]
        oos = sub[sub["sample"] == "OOS-20"]
        print(f"\n{config}:")
        print(f"  dev-10 ({len(dev)} days): "
              f"combined={dev.combined.sum():+.2f}  p/day={dev.combined.sum()/len(dev):+.2f}")
        print(f"  OOS-20 ({len(oos)} days): "
              f"combined={oos.combined.sum():+.2f}  p/day={oos.combined.sum()/len(oos):+.2f}")
        print(f"  30-day TOTAL: {sub.combined.sum():+.2f}  "
              f"p/day={sub.combined.sum()/len(sub):+.2f}")
        for src in ["M", "SEF", "CB", "LSR", "SG"]:
            print(f"    {src}: tr={sub[f'{src}_tr'].sum()} "
                  f"dev={dev[f'{src}_pips'].sum():+7.2f} "
                  f"OOS={oos[f'{src}_pips'].sum():+7.2f} "
                  f"total={sub[f'{src}_pips'].sum():+7.2f}")
        # Drawdowns
        sub_sorted = sub.sort_values("date").reset_index(drop=True)
        cum = sub_sorted.combined.cumsum()
        peak = cum.cummax()
        cum_dd = (peak - cum).max()
        print(f"  Max intraday MTM dd (any day): {sub.max_mtm_dd.max():.2f}")
        print(f"  Max cumulative MTM dd (day-close): {cum_dd:.2f}")

    # Blocked-trade analysis — compare mkt-blocked signals against what they
    # WOULD have been (we have v1 trades for those signals).  For each blocked
    # signal, find the matching trade in v1 and record its pips.
    print("\n" + "=" * 80)
    print("BLOCKED TRADES — pips that would have been earned/lost")
    print("=" * 80)
    v1_trades = pd.read_csv(RESULTS / "sg_v2_comparison_trades.csv")
    v1_trades = v1_trades[v1_trades.version == "v1"].copy()
    v1_trades["entry_ns"] = v1_trades["entry_ns"].astype(np.int64)
    # Join blocked signals (by date+source+side+approx time) to v1 trades
    bdf["blocked_ns"] = bdf["blocked_ns"].astype(np.int64)
    matched = []
    for _, br in bdf.iterrows():
        cand = v1_trades[(v1_trades.date == br["date"]) &
                           (v1_trades.source == br["source"]) &
                           (((v1_trades.side == "LONG") & (br["side"] == 1)) |
                            ((v1_trades.side == "SHORT") & (br["side"] == -1)))]
        # Closest entry_ns within 5s of blocked_ns
        cand = cand[(cand.entry_ns - br["blocked_ns"]).abs() < 5 * 10**9]
        if len(cand) >= 1:
            t = cand.iloc[0]
            matched.append(dict(date=br["date"], source=br["source"],
                                  side=t["side"], pips=t["pips"]))
    mdf = pd.DataFrame(matched)
    if len(mdf):
        mdf.to_csv(RESULTS / "trend_filter_blocked_matched.csv", index=False)
        print(f"Matched {len(mdf)} blocked signals to v1 trades")
        print(f"  Profitable blocked (would-be winners lost):  "
              f"{(mdf.pips > 0).sum()} trades  pips={mdf[mdf.pips > 0].pips.sum():+.2f}")
        print(f"  Losing blocked (losses prevented):           "
              f"{(mdf.pips < 0).sum()} trades  pips={mdf[mdf.pips < 0].pips.sum():+.2f}")
        print(f"  Net pips if blocks hadn't fired: "
              f"{-mdf.pips.sum():+.2f} "
              f"(positive = blocks helped, negative = blocks hurt)")
        print()
        for src in ["M", "CB", "SG"]:
            sub = mdf[mdf.source == src]
            wins = (sub.pips > 0).sum(); losses = (sub.pips < 0).sum()
            print(f"  {src}: blocked wins={wins} ({sub[sub.pips>0].pips.sum():+.1f}p) "
                  f"blocked losses={losses} ({sub[sub.pips<0].pips.sum():+.1f}p)")

    # Trend-recognition delay
    print("\n" + "=" * 80)
    print("TREND RECOGNITION DELAY (vs zig-zag ≥20p legs)")
    print("=" * 80)
    recognized = ddf[ddf.delay_s.notna()]
    unrecognized = ddf[ddf.delay_s.isna()]
    print(f"Legs across 30 days: {len(ddf)}")
    print(f"  recognized (regime matched before leg end): {len(recognized)}")
    print(f"  never recognized within leg window: {len(unrecognized)}")
    if len(recognized):
        print(f"  delay distribution (seconds): median={recognized.delay_s.median():.1f}  "
              f"mean={recognized.delay_s.mean():.1f}  "
              f"p25={recognized.delay_s.quantile(0.25):.1f}  "
              f"p75={recognized.delay_s.quantile(0.75):.1f}")


if __name__ == "__main__":
    main()
