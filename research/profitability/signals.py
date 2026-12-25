"""ATR x8 signals over all the ticks by the 22 December study's own engine (research/stop_and_reverse, branch research/stop-and-reverse-20261222)."""
import os, sys, glob
import numpy as np
from research.profitability.sim import STUDY, TICKS
os.environ.setdefault("SAR_WORK", str(STUDY / "data"))
sys.path.insert(0, "/home/autobot/dev/stop-and-reverse-20261222/research/stop_and_reverse")
def main():
    keep = sys.argv; sys.argv = ["year.py", "2024"]; import sar; sys.argv = keep
    t, b, a = [], [], []
    for f in sorted(glob.glob(str(TICKS / "20*.npy"))):
        if f[-10:-4] > "202610": continue
        x = np.load(f, mmap_mode="r"); ok = x[:, 2] >= x[:, 1]; t.append(x[ok, 0] / 1000); b.append((x[ok, 1] / 10)); a.append((x[ok, 2] / 10))
    m = sar.Market(np.concatenate(t), np.concatenate(b), np.concatenate(a)); del t, b, a
    for k in (4, 6, 8):
        i, d, _ = sar.signals(sar.lib(), m, sar.SPECS[f"ATR trail 1h x{k}"]); np.savez(STUDY / f"data/atr_x{k}.npz", t=m.t[i], d=d); print(k, len(i))
main()
