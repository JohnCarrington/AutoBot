"""Evaluate targeted filters on the 4-strategy portfolio:
  - SEF: block ALIGNED fires (regime matches SEF trade direction)
  - CB: block non-RANGE fires (require RANGE regime at fire time)
  - M: NO filter (data shows no benefit)
  - LSR: NO filter (works in all regimes)

Run across dev-10 + existing OOS-20 + fresh unseen dates.
"""
from __future__ import annotations
import sys
from pathlib import Path
import random
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "v2"))

from common_10d import TEN_DAYS
from common import load_day, uk_window, PIP, NS, execute
from entries_and_exits import tf_momentum, run_system, exit_fn_from_name
from exp_F_original_ml import manage_trade
from session_extreme_fakeout import session_extreme_fakeout_signals
from compression_breakout_multi import compression_breakout_multi_signals
from local_swing_reversal import local_swing_reversal_signals
from market_trend_filter import classify_market_regime
from concurrent_engine import compute_concurrency_and_mtm
import pyarrow.parquet as pq

RESULTS = HERE.parent / "results"
CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")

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


def run_single_unit(ts, bid, ask, signals, mgmt, source, dl, regime=None,
                     block_rule=None):
    """block_rule: a function (side, regime_at_idx) -> bool, returns True to block.
       E.g., SEF block_rule: lambda side, reg: reg == side (block ALIGNED).
       E.g., CB block_rule: lambda side, reg: reg != 0 (require RANGE)."""
    trades = []; busy = -1; blocked = []
    for sig in signals:
        si, sd = sig[0], sig[1]
        if regime is not None and block_rule is not None:
            reg = int(regime[si]) if si < len(regime) else 0
            if block_rule(sd, reg):
                blocked.append((int(ts[si]), sd, reg))
                continue
        if int(ts[si]) < busy: continue
        tr = manage_trade(ts, bid, ask, si, sd, dl, **mgmt)
        if tr is None: continue
        tr.opened_by = source
        trades.append(tr); busy = int(tr.exit_ns)
    return trades, blocked


def run_m(ts, bid, ask, signals, dl):
    return run_system(ts, bid, ask, signals, M_EXIT, dl, "M")


def process_day(d, config):
    """config: 'frozen' or 'filtered'."""
    ts, bid, ask = load_day(d)
    s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
    regime = classify_market_regime(ts, bid, pivot_confirm_pip=10) if config == "filtered" else None

    M = run_m(ts, bid, ask,
                tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30), dl)

    sef_block = (lambda side, reg: reg == side) if config == "filtered" else None
    SEF, sef_blocked = run_single_unit(ts, bid, ask,
                                            session_extreme_fakeout_signals(bid, ts, **SEF_CFG),
                                            F_MGMT, "SEF", dl, regime, sef_block)
    cb_block = (lambda side, reg: reg != 0) if config == "filtered" else None
    CB, cb_blocked = run_single_unit(ts, bid, ask,
                                          compression_breakout_multi_signals(bid, ts, **CB_CFG),
                                          F_MGMT, "CB", dl, regime, cb_block)
    LSR, _ = run_single_unit(ts, bid, ask,
                                local_swing_reversal_signals(bid, ts, **LSR_CFG),
                                I_MGMT, "LSR", dl, None, None)
    return dict(ts=ts, bid=bid, ask=ask, dl=dl,
                 M=M, SEF=SEF, CB=CB, LSR=LSR,
                 sef_blocked=sef_blocked, cb_blocked=cb_blocked)


class _W:
    def __init__(self, src, tr): self.source = src; self.trade = tr


def summarise(d, r):
    def srn(trs): return sum(t.pips for t in trs)
    m_n = srn(r["M"]); s_n = srn(r["SEF"]); c_n = srn(r["CB"]); l_n = srn(r["LSR"])
    combined = m_n + s_n + c_n + l_n
    wraps = ([_W("M", t) for t in r["M"]] + [_W("SEF", t) for t in r["SEF"]] +
             [_W("CB", t) for t in r["CB"]] + [_W("LSR", t) for t in r["LSR"]])
    max_conc, max_mtm_dd, _, _ = compute_concurrency_and_mtm(
        wraps, r["ts"], r["bid"], r["ask"], int(r["ts"][0]), r["dl"], stride_s=60)
    return dict(date=d,
                 M_tr=len(r["M"]), M_pips=round(m_n, 2),
                 SEF_tr=len(r["SEF"]), SEF_pips=round(s_n, 2),
                 CB_tr=len(r["CB"]), CB_pips=round(c_n, 2),
                 LSR_tr=len(r["LSR"]), LSR_pips=round(l_n, 2),
                 combined=round(combined, 2),
                 max_concurrent=max_conc,
                 max_mtm_dd=round(max_mtm_dd, 2),
                 sef_blocked_n=len(r.get("sef_blocked", [])),
                 cb_blocked_n=len(r.get("cb_blocked", [])))


def select_fresh_dates(exclude_dates, n=20):
    """Deterministic selection excluding dev-10, OOS-20 and ±1 adjacent."""
    seed = int("bc24b52", 16)   # 197,474,642
    cand = []
    for yr in sorted(CACHE_DIR.iterdir()):
        if not yr.is_dir(): continue
        for p in sorted(yr.iterdir()):
            if p.suffix != ".parquet": continue
            try:
                md = pq.read_metadata(p)
                if md.num_rows < 20_000: continue
            except Exception: continue
            cand.append(p.stem)
    exclude = set(exclude_dates)
    for d in list(exclude_dates):
        dt = datetime.strptime(d, "%Y-%m-%d")
        exclude.add((dt - timedelta(days=1)).strftime("%Y-%m-%d"))
        exclude.add((dt + timedelta(days=1)).strftime("%Y-%m-%d"))
    pool = sorted([d for d in cand if d not in exclude])
    print(f"Candidate pool: {len(cand)}  Excluded: {len(cand) - len(pool)}  "
          f"Fresh pool: {len(pool)}")
    rng = random.Random(seed)
    sel = sorted(rng.sample(pool, n))
    return sel


def aggregate(label, df):
    nd = len(df)
    print(f"\n{label} ({nd} days):")
    for src in ["M", "SEF", "CB", "LSR"]:
        print(f"  {src:4s}: tr={df[f'{src}_tr'].sum():3d}  "
              f"pips={df[f'{src}_pips'].sum():+8.2f}  "
              f"avg/day={df[f'{src}_pips'].sum()/nd:+6.2f}")
    print(f"  Combined: {df.combined.sum():+8.2f}  "
          f"({df.combined.sum()/nd:+6.2f} p/day)")
    sorted_df = df.sort_values("date").reset_index(drop=True)
    cum = sorted_df.combined.cumsum()
    peak = cum.cummax()
    cum_dd = (peak - cum).max()
    print(f"  Max intraday MTM dd: {df.max_mtm_dd.max():.2f}")
    print(f"  Max cumulative dd: {cum_dd:.2f}")
    if "sef_blocked_n" in df.columns:
        print(f"  SEF blocked: {df.sef_blocked_n.sum()}  "
              f"CB blocked: {df.cb_blocked_n.sum()}")


def main():
    oos_dates = (RESULTS / "validation_dates.txt").read_text().strip().split("\n")

    # Select FRESH unseen dates
    print("=" * 80)
    print("Selecting fresh unseen validation dates")
    print("=" * 80)
    fresh_dates = select_fresh_dates(TEN_DAYS + oos_dates, n=20)
    print(f"Fresh dates (seed 0xbc24b52): {fresh_dates}")
    (RESULTS / "fresh_validation_dates.txt").write_text("\n".join(fresh_dates) + "\n")

    all_results = {}
    for config in ("frozen", "filtered"):
        print(f"\n{'=' * 80}")
        print(f"CONFIG: {config}")
        print("=" * 80)
        dev_rows = []; oos_rows = []; fresh_rows = []
        for d in TEN_DAYS:
            dev_rows.append(summarise(d, process_day(d, config)))
        for d in oos_dates:
            oos_rows.append(summarise(d, process_day(d, config)))
        for d in fresh_dates:
            fresh_rows.append(summarise(d, process_day(d, config)))
        dev_df = pd.DataFrame(dev_rows); oos_df = pd.DataFrame(oos_rows)
        fresh_df = pd.DataFrame(fresh_rows)

        aggregate("dev-10", dev_df)
        aggregate("OOS-20", oos_df)
        aggregate("FRESH-20", fresh_df)

        all_results[config] = dict(dev=dev_df, oos=oos_df, fresh=fresh_df)

    print("\n" + "=" * 80)
    print("FROZEN vs FILTERED comparison")
    print("=" * 80)
    for sample_name in ("dev", "oos", "fresh"):
        f_df = all_results["frozen"][sample_name]
        ft_df = all_results["filtered"][sample_name]
        f_tot = f_df.combined.sum(); ft_tot = ft_df.combined.sum()
        delta = ft_tot - f_tot
        nd = len(f_df)
        print(f"\n{sample_name.upper()}-{nd}:")
        print(f"  frozen:   {f_tot:+8.2f}  ({f_tot/nd:+6.2f} p/day)")
        print(f"  filtered: {ft_tot:+8.2f}  ({ft_tot/nd:+6.2f} p/day)")
        print(f"  delta:    {delta:+8.2f}  ({delta/nd:+6.2f} p/day)")
        # Per-strategy
        print(f"  per-strategy:")
        for src in ["M", "SEF", "CB", "LSR"]:
            fv = f_df[f"{src}_pips"].sum(); ftv = ft_df[f"{src}_pips"].sum()
            print(f"    {src}: frozen={fv:+7.2f}  filtered={ftv:+7.2f}  Δ={ftv-fv:+6.2f}")

    # Save
    for config in ("frozen", "filtered"):
        pd.concat([all_results[config]["dev"], all_results[config]["oos"],
                    all_results[config]["fresh"]], ignore_index=True).to_csv(
            RESULTS / f"targeted_{config}_daily.csv", index=False)


if __name__ == "__main__":
    main()
