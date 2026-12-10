"""Diagnose why M survived OOS while V, R, S collapsed.

Hypotheses examined:
  H1  M is a MOMENTUM signal; V/R are mean-reversion/reversal. Trend persistence
      is a real market phenomenon with weak but consistent edge; reversal patterns
      are rarer and more noise-prone.
  H2  M's EXIT (ratchet_30_10_20) was in-sample-tuned on days whose dominant
      micro-structure was "smooth trend" (small retraces). OOS days with CHOPPY
      trends punish the tight tail of the ratchet.
  H3  Direction-alignment with day net: M's entry (30-pip momentum trigger) is
      inherently aligned with any strong move; V/R's entry (at session extremes)
      is anti-aligned with any strong trend (shorts at the high, longs at the low).
  H4  Sample size: M fires 15x OOS, V/R/S fire 5/5/1x. Low-frequency books have
      wider confidence bands.

Investigations:
  A  Per-trade table: book, side, day_direction, win/loss, mae, mfe.
  B  M with alternative exits (trail_R30 vs ratchet) to isolate the exit choice.
  C  Direction-alignment counts per book: side vs day_eod_direction.
  D  Day microstructure contrast: max_dd / max_surge / range on in-sample vs OOS.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "strategy_research" / "scripts"))
sys.path.insert(0, str(ROOT / "framework_remediation" / "scripts"))
sys.path.insert(0, str(ROOT / "v2"))

from frozen_l3 import run_l3_day
from common import load_day, uk_window, PIP, NS, SLIP
from entries_and_exits import tf_momentum, run_system, exit_fn_from_name, trail_stop

RESULTS = HERE.parent / "results"
DIAG_DIR = HERE.parent / "diagnosis"
DIAG_DIR.mkdir(exist_ok=True)

IN_SAMPLE = ["2025-07-01", "2025-07-07", "2025-08-15", "2025-09-02", "2026-01-23"]
OOS = ["2025-10-09", "2026-03-04", "2025-08-14", "2026-01-12", "2025-09-29"]


def day_direction_eod(ts, bid, s_ns, e_ns) -> int:
    i0 = int(np.searchsorted(ts, s_ns, side="left"))
    i1 = int(np.searchsorted(ts, e_ns, side="left")) - 1
    i1 = max(i1, i0)
    if bid[i1] > bid[i0]: return +1
    if bid[i1] < bid[i0]: return -1
    return 0


def inv_A_per_trade(model, dates: list[str], label: str) -> pd.DataFrame:
    rows = []
    for d in dates:
        day = run_l3_day(d, model)
        ts, bid, ask, s_ns, e_ns = day["ts"], day["bid"], day["ask"], day["s_ns"], day["e_ns"]
        day_dir = day_direction_eod(ts, bid, s_ns, e_ns)
        for book in ("M", "V", "R", "S"):
            for tr in day[book]:
                side = +1 if tr.side == "LONG" else -1
                aligned = side == day_dir
                e_idx = int(np.searchsorted(ts, tr.entry_ns, side="left"))
                x_idx = int(np.searchsorted(ts, tr.exit_ns, side="left"))
                sub_bid = bid[e_idx:x_idx + 1]; sub_ask = ask[e_idx:x_idx + 1]
                # MAE / MFE in pips from entry (signed by trade side)
                if side == +1:
                    pnl_path = (sub_bid - tr.entry_px) / PIP
                else:
                    pnl_path = (tr.entry_px - sub_ask) / PIP
                mfe = float(pnl_path.max()) if len(pnl_path) else 0.0
                mae = float(pnl_path.min()) if len(pnl_path) else 0.0
                rows.append(dict(sample=label, date=d, book=book, side=tr.side,
                                  entry_px=round(tr.entry_px, 5),
                                  exit_px=round(tr.exit_px, 5),
                                  pips=tr.pips, mfe=round(mfe, 2), mae=round(mae, 2),
                                  reason=tr.reason, day_dir=day_dir,
                                  aligned_with_day=int(aligned)))
    return pd.DataFrame(rows)


def inv_B_m_alt_exits(model, dates: list[str], label: str) -> pd.DataFrame:
    """M entry (tf_R30) with multiple exits on the SAME day set. Isolate the exit choice."""
    rows = []
    for d in dates:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60)
        for exit_name in ("trail_R30", "ratchet_30_10_20", "trail_R20", "trail_R15",
                           "tp30", "tp30_trail30", "tp50_trail30"):
            trs = run_system(ts, bid, ask, sigs, exit_fn_from_name(exit_name), dl,
                              f"M_{exit_name}")
            net = sum(t.pips for t in trs); wins = sum(1 for t in trs if t.pips > 0)
            losses = sum(1 for t in trs if t.pips < 0)
            rows.append(dict(sample=label, date=d, m_exit=exit_name,
                              trades=len(trs), wins=wins, losses=losses,
                              net=round(net, 2)))
    return pd.DataFrame(rows)


def inv_C_alignment(trades_df: pd.DataFrame) -> pd.DataFrame:
    """Direction alignment summary per book."""
    rows = []
    for (sample, book), g in trades_df.groupby(["sample", "book"]):
        n = len(g); n_al = int(g["aligned_with_day"].sum())
        pf_al = g[g.aligned_with_day == 1].pips.sum()
        pf_anti = g[g.aligned_with_day == 0].pips.sum()
        rows.append(dict(sample=sample, book=book, trades=n, aligned=n_al,
                          aligned_pct=round(n_al / n * 100, 1) if n else 0,
                          net_aligned=round(pf_al, 2),
                          net_anti_aligned=round(pf_anti, 2),
                          total=round(pf_al + pf_anti, 2)))
    return pd.DataFrame(rows)


def inv_D_microstructure(dates: list[str], label: str) -> pd.DataFrame:
    """Range, net, max_dd (worst retrace from running high to following low),
    max_surge (biggest rally from running low), and a 'choppiness' metric:
    max_dd / range + max_surge / range  (approximate counter-move ratio)."""
    rows = []
    for d in dates:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)
        m = (ts >= s_ns) & (ts <= e_ns)
        b = bid[m]
        rng = (b.max() - b.min()) / PIP
        net = (b[-1] - b[0]) / PIP
        # max drawdown from running high (opposite on short days)
        peak = np.maximum.accumulate(b); trough = np.minimum.accumulate(b)
        max_dd = ((peak - b).max()) / PIP
        max_surge = ((b - trough).max()) / PIP
        # path efficiency over the day
        path_total = float(np.abs(np.diff(b)).sum()) / PIP + 1e-9
        pe = abs(net) / path_total
        choppiness = (max_dd + max_surge) / max(rng, 1)
        rows.append(dict(sample=label, date=d, range=round(rng, 1), net=round(net, 1),
                          max_dd=round(max_dd, 1), max_surge=round(max_surge, 1),
                          path_total=round(path_total, 1), path_efficiency=round(pe, 3),
                          choppiness=round(choppiness, 3)))
    return pd.DataFrame(rows)


def main():
    import post_entry
    print("Training entry model (deterministic)…", flush=True)
    model = post_entry.train_entry_model(offset_s=30)

    # A — per-trade (in-sample + OOS)
    tA_in = inv_A_per_trade(model, IN_SAMPLE, "in-sample")
    tA_oos = inv_A_per_trade(model, OOS, "OOS")
    tA = pd.concat([tA_in, tA_oos], ignore_index=True)
    tA.to_csv(DIAG_DIR / "trades_per_book.csv", index=False)

    # B — M with alternative exits
    tB_in = inv_B_m_alt_exits(model, IN_SAMPLE, "in-sample")
    tB_oos = inv_B_m_alt_exits(model, OOS, "OOS")
    tB = pd.concat([tB_in, tB_oos], ignore_index=True)
    tB.to_csv(DIAG_DIR / "m_alt_exits.csv", index=False)

    # C — direction alignment
    tC = inv_C_alignment(tA)
    tC.to_csv(DIAG_DIR / "alignment.csv", index=False)

    # D — microstructure
    tD_in = inv_D_microstructure(IN_SAMPLE, "in-sample")
    tD_oos = inv_D_microstructure(OOS, "OOS")
    tD = pd.concat([tD_in, tD_oos], ignore_index=True)
    tD.to_csv(DIAG_DIR / "microstructure.csv", index=False)

    # Prints
    print("\n=== A/C: direction alignment per book ===")
    print(tC.to_string(index=False))

    print("\n=== B: M with alternative exits — totals ===")
    tB_tot = tB.groupby(["sample", "m_exit"]).agg(trades=("trades", "sum"),
                                                     wins=("wins", "sum"),
                                                     losses=("losses", "sum"),
                                                     net=("net", "sum")).reset_index()
    print(tB_tot.to_string(index=False))

    print("\n=== D: microstructure in-sample vs OOS ===")
    print(tD.to_string(index=False))

    print("\n=== Choppiness summary (max_dd+max_surge)/range ===")
    print(tD.groupby("sample")["choppiness"].describe().to_string())


if __name__ == "__main__":
    main()
