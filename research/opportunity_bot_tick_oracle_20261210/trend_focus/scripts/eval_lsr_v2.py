"""LSR v1 vs LSR v2 (directional-ambiguity fix) comparison across the 50
research days (10 dev + 20 OOS + 20 fresh).  LSR is the only strategy
rerun; M, SEF, CB and their trade management are unchanged.  Reports
separately by BUY (LONG) and SELL (SHORT).
"""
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
from local_swing_reversal_v2 import local_swing_reversal_v2_signals

RESULTS = HERE.parent / "results"
I_MGMT = dict(init_sl=18, protect_at=20, protect_lock=10, trail_pip=35)
LSR_CFG = dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
                watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                hours_start=7, hours_end=18)


def run_lsr(signal_fn, ts, bid, ask, dl):
    sigs = signal_fn(bid, ts, **LSR_CFG)
    trades = []; busy = -1
    for (si, sd, _, _) in sigs:
        if int(ts[si]) < busy: continue
        tr = manage_trade(ts, bid, ask, si, sd, dl, **I_MGMT)
        if tr is None: continue
        tr.opened_by = "LSR"
        trades.append(tr); busy = int(tr.exit_ns)
    return trades


def summarise(d, trades, sample, version):
    rows = []
    for t in trades:
        rows.append(dict(version=version, sample=sample, date=d,
                           side=t.side, pips=t.pips, reason=t.reason,
                           entry_ns=t.entry_ns, exit_ns=t.exit_ns))
    return rows


def main():
    oos_dates = (RESULTS / "validation_dates.txt").read_text().strip().split("\n")
    fresh_dates = (RESULTS / "fresh_validation_dates.txt").read_text().strip().split("\n")

    date_sets = [("dev-10", TEN_DAYS),
                 ("OOS-20", oos_dates),
                 ("FRESH-20", fresh_dates)]

    all_rows = []
    for sample, dates in date_sets:
        for d in dates:
            ts, bid, ask = load_day(d)
            s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
            v1_trades = run_lsr(local_swing_reversal_signals, ts, bid, ask, dl)
            v2_trades = run_lsr(local_swing_reversal_v2_signals, ts, bid, ask, dl)
            all_rows.extend(summarise(d, v1_trades, sample, "v1"))
            all_rows.extend(summarise(d, v2_trades, sample, "v2"))

    df = pd.DataFrame(all_rows)
    df.to_csv(RESULTS / "lsr_v2_trades.csv", index=False)

    # Aggregate
    print("=" * 80)
    print("LSR v1 vs v2 (directional-ambiguity fix) — overall")
    print("=" * 80)
    for sample in ("dev-10", "OOS-20", "FRESH-20"):
        for ver in ("v1", "v2"):
            sub = df[(df["sample"] == sample) & (df.version == ver)]
            print(f"  {sample:8s}  {ver}:  "
                  f"trades={len(sub):3d}  net={sub.pips.sum():+8.2f}  "
                  f"wins={(sub.pips > 0).sum()}  "
                  f"losses={(sub.pips < 0).sum()}")

    print("\n" + "=" * 80)
    print("Separated by trade direction")
    print("=" * 80)
    for sample in ("dev-10", "OOS-20", "FRESH-20"):
        print(f"\n### {sample}")
        for side in ("LONG", "SHORT"):
            v1 = df[(df["sample"] == sample) & (df.version == "v1") & (df.side == side)]
            v2 = df[(df["sample"] == sample) & (df.version == "v2") & (df.side == side)]
            v1_wins = (v1.pips > 0).sum(); v1_losses = (v1.pips < 0).sum()
            v2_wins = (v2.pips > 0).sum(); v2_losses = (v2.pips < 0).sum()
            v1_wr = v1_wins / max(len(v1), 1)
            v2_wr = v2_wins / max(len(v2), 1)
            print(f"  {side:5s}  v1: n={len(v1):3d}  net={v1.pips.sum():+8.2f}  "
                  f"wr={v1_wr:.1%}  w={v1_wins} l={v1_losses}")
            print(f"  {side:5s}  v2: n={len(v2):3d}  net={v2.pips.sum():+8.2f}  "
                  f"wr={v2_wr:.1%}  w={v2_wins} l={v2_losses}")
            print(f"       Δn={len(v2)-len(v1):+3d}  Δnet={v2.pips.sum()-v1.pips.sum():+6.2f}")

    print("\n" + "=" * 80)
    print("Grand totals across all 50 days")
    print("=" * 80)
    for ver in ("v1", "v2"):
        sub = df[df.version == ver]
        print(f"\n{ver}:")
        for side in ("LONG", "SHORT"):
            s = sub[sub.side == side]
            print(f"  {side:5s}  n={len(s):3d}  net={s.pips.sum():+8.2f}  "
                  f"avg={s.pips.mean() if len(s) else 0:+5.2f}  "
                  f"wr={(s.pips > 0).mean() if len(s) else 0:.1%}")
        print(f"  TOTAL: n={len(sub):3d}  net={sub.pips.sum():+8.2f}")

    print("\n" + "=" * 80)
    print("Δ (v2 − v1) per sample / side")
    print("=" * 80)
    for sample in ("dev-10", "OOS-20", "FRESH-20"):
        print(f"\n{sample}:")
        for side in ("LONG", "SHORT"):
            v1 = df[(df["sample"] == sample) & (df.version == "v1") & (df.side == side)]
            v2 = df[(df["sample"] == sample) & (df.version == "v2") & (df.side == side)]
            d_n = len(v2) - len(v1)
            d_pips = v2.pips.sum() - v1.pips.sum()
            print(f"  {side:5s}: Δn={d_n:+3d}  Δpips={d_pips:+7.2f}")
        v1a = df[(df["sample"] == sample) & (df.version == "v1")]
        v2a = df[(df["sample"] == sample) & (df.version == "v2")]
        print(f"  ALL:   Δn={len(v2a)-len(v1a):+3d}  "
              f"Δpips={v2a.pips.sum()-v1a.pips.sum():+7.2f}")


if __name__ == "__main__":
    main()
