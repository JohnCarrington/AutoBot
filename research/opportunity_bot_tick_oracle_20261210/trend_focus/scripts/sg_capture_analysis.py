"""Capture-ratio analysis: for each SG trade in v1 and v2, compute what
fraction of the trade's MFE was captured as pips.  Also compute entry
timing relative to the preceding leg."""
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

from common import load_day, PIP, NS

RESULTS = HERE.parent / "results"


def trade_mfe(d, trade):
    ts, bid, ask = load_day(d)
    entry_idx = int(np.searchsorted(ts, trade["entry_ns"], side="left"))
    exit_idx = int(np.searchsorted(ts, trade["exit_ns"], side="left"))
    exit_idx = min(exit_idx, len(bid) - 1)
    if exit_idx <= entry_idx: return 0.0
    sub = bid[entry_idx:exit_idx + 1]
    # Note: trades CSV may not have entry_px; derive from ts
    entry_px_approx = float(bid[entry_idx])  # approximation
    if trade["side"] == "LONG":
        mfe = (sub.max() - entry_px_approx) / PIP
    else:
        mfe = max(0, (entry_px_approx - sub.min()) / PIP)
    return float(mfe)


def main():
    df = pd.read_csv(RESULTS / "sg_v2_comparison_trades.csv")
    sg = df[df.source == "SG"].copy()

    print("=" * 72)
    print("SG capture ratio (pips / MFE) by version")
    print("=" * 72)
    for ver in ("v1", "v2"):
        sub = sg[sg.version == ver].copy()
        if len(sub) == 0: continue
        sub["mfe"] = 0.0
        for i, t in sub.iterrows():
            sub.at[i, "mfe"] = trade_mfe(t["date"], t)

        wins = sub[sub.pips > 0]
        losses = sub[sub.pips <= 0]
        print(f"\n{ver}:")
        print(f"  trades: {len(sub)} (wins {len(wins)}, losses {len(losses)})")
        if len(wins):
            avg_pips = wins.pips.mean()
            avg_mfe = wins.mfe.mean()
            capture = wins.pips.sum() / wins.mfe.sum() if wins.mfe.sum() > 0 else 0
            print(f"  wins: avg pips={avg_pips:+.1f}  avg MFE={avg_mfe:+.1f}  "
                  f"aggregate capture ratio={capture*100:.1f}%")
        if len(losses):
            avg_loss = losses.pips.mean()
            avg_mfe_l = losses.mfe.mean()
            print(f"  losses: avg pips={avg_loss:+.1f}  avg MFE={avg_mfe_l:+.1f}  "
                  f"(MFE here = max unrealised gain before hitting stop)")

    print("\n" + "=" * 72)
    print("Per-version cumulative-pip distribution by sample")
    print("=" * 72)
    for ver in ("v1", "v2"):
        for samp in ("dev", "oos"):
            sub = sg[(sg.version == ver) & (sg["sample"] == samp)]
            if len(sub) == 0: continue
            print(f"\n{ver} / {samp}:  n={len(sub)}  "
                  f"total={sub.pips.sum():+.2f}  "
                  f"mean={sub.pips.mean():+.2f}  "
                  f"wins={(sub.pips > 0).sum()}  losses={(sub.pips < 0).sum()}  "
                  f"breakeven={(sub.pips == 0).sum()}")


if __name__ == "__main__":
    main()
