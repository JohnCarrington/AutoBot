"""LSR v1 (original, +742.8 baseline across 50d) vs LSR v3 (state-machine fix)
on dev-10 + OOS-20 + fresh-20.  LSR only; other strategies untouched.
Reports separately by BUY (LONG) and SELL (SHORT)."""
from __future__ import annotations
import sys
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "v2"))

from common_10d import TEN_DAYS
from common import load_day, uk_window, NS
from exp_F_original_ml import manage_trade
from local_swing_reversal import local_swing_reversal_signals
from local_swing_reversal_v3 import local_swing_reversal_v3_signals

RESULTS = HERE.parent / "results"
I_MGMT = dict(init_sl=18, protect_at=20, protect_lock=10, trail_pip=35)
LSR_CFG = dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
                watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                hours_start=7, hours_end=18)


def run_lsr(signal_fn, ts, bid, ask, dl):
    sigs = signal_fn(bid, ts, **LSR_CFG)
    trades = []; busy = -1
    for s in sigs:
        si = s[0]; sd = s[1]
        if int(ts[si]) < busy: continue
        tr = manage_trade(ts, bid, ask, si, sd, dl, **I_MGMT)
        if tr is None: continue
        trades.append(tr); busy = int(tr.exit_ns)
    return trades


def main():
    oos = (RESULTS / "validation_dates.txt").read_text().strip().split("\n")
    fresh = (RESULTS / "fresh_validation_dates.txt").read_text().strip().split("\n")
    sets = [("dev-10", TEN_DAYS), ("OOS-20", oos), ("FRESH-20", fresh)]

    rows = []
    for sample, dates in sets:
        for d in dates:
            ts, bid, ask = load_day(d)
            s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
            v1 = run_lsr(local_swing_reversal_signals, ts, bid, ask, dl)
            v3 = run_lsr(local_swing_reversal_v3_signals, ts, bid, ask, dl)
            for t in v1:
                rows.append(dict(version="v1", sample=sample, date=d,
                                   side=t.side, pips=t.pips, reason=t.reason,
                                   entry_ns=t.entry_ns, exit_ns=t.exit_ns))
            for t in v3:
                rows.append(dict(version="v3", sample=sample, date=d,
                                   side=t.side, pips=t.pips, reason=t.reason,
                                   entry_ns=t.entry_ns, exit_ns=t.exit_ns))
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "lsr_v3_trades.csv", index=False)

    print("=" * 80)
    print("LSR v1 vs v3 (state-machine fix) — per sample")
    print("=" * 80)
    for sample in ("dev-10", "OOS-20", "FRESH-20"):
        print(f"\n### {sample}")
        for ver in ("v1", "v3"):
            sub = df[(df["sample"] == sample) & (df.version == ver)]
            long_ = sub[sub.side == "LONG"]; short_ = sub[sub.side == "SHORT"]
            print(f"  {ver}: trades={len(sub):3d}  net={sub.pips.sum():+8.2f}  "
                  f"wins={(sub.pips > 0).sum()}  losses={(sub.pips < 0).sum()}")
            print(f"       LONG:  n={len(long_):3d}  net={long_.pips.sum():+8.2f}  "
                  f"wr={(long_.pips > 0).mean() if len(long_) else 0:.1%}")
            print(f"       SHORT: n={len(short_):3d}  net={short_.pips.sum():+8.2f}  "
                  f"wr={(short_.pips > 0).mean() if len(short_) else 0:.1%}")
        # Per-direction deltas
        v1_long = df[(df["sample"] == sample) & (df.version == "v1") & (df.side == "LONG")]
        v3_long = df[(df["sample"] == sample) & (df.version == "v3") & (df.side == "LONG")]
        v1_short = df[(df["sample"] == sample) & (df.version == "v1") & (df.side == "SHORT")]
        v3_short = df[(df["sample"] == sample) & (df.version == "v3") & (df.side == "SHORT")]
        print(f"  Δ LONG:  Δn={len(v3_long)-len(v1_long):+3d}  "
              f"Δpips={v3_long.pips.sum()-v1_long.pips.sum():+7.2f}")
        print(f"  Δ SHORT: Δn={len(v3_short)-len(v1_short):+3d}  "
              f"Δpips={v3_short.pips.sum()-v1_short.pips.sum():+7.2f}")
        print(f"  Δ ALL:   Δpips={df[(df['sample']==sample)&(df.version=='v3')].pips.sum() - df[(df['sample']==sample)&(df.version=='v1')].pips.sum():+7.2f}")

    print("\n" + "=" * 80)
    print("Grand totals across all 50 days")
    print("=" * 80)
    for ver in ("v1", "v3"):
        sub = df[df.version == ver]
        long_ = sub[sub.side == "LONG"]; short_ = sub[sub.side == "SHORT"]
        print(f"\n{ver}:")
        print(f"  LONG:  n={len(long_):3d}  net={long_.pips.sum():+8.2f}  "
              f"avg={long_.pips.mean() if len(long_) else 0:+5.2f}  "
              f"wr={(long_.pips > 0).mean() if len(long_) else 0:.1%}")
        print(f"  SHORT: n={len(short_):3d}  net={short_.pips.sum():+8.2f}  "
              f"avg={short_.pips.mean() if len(short_) else 0:+5.2f}  "
              f"wr={(short_.pips > 0).mean() if len(short_) else 0:.1%}")
        print(f"  TOTAL: n={len(sub):3d}  net={sub.pips.sum():+8.2f}")

    v1_total = df[df.version == "v1"].pips.sum()
    v3_total = df[df.version == "v3"].pips.sum()
    print(f"\n50-day v1 total: {v1_total:+.2f}  (baseline reference: +742.80)")
    print(f"50-day v3 total: {v3_total:+.2f}")
    print(f"Delta: {v3_total - v1_total:+.2f}")


if __name__ == "__main__":
    main()
