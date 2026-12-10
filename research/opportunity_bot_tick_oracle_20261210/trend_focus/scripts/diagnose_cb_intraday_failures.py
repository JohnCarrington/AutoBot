"""Phase 1 — diagnose why part-19 intraday CB signals failed.

For each admitted CB trade in the full-day evaluation, classify the failure
mode by examining tick-level price action after entry:

  false_breakout       — MFE in first 10 min < 5p (price never followed through)
  premature_entry      — MFE in first 10 min < 10p but larger later
                          (we entered during noise; should have waited)
  wrong_direction      — MAE > MFE at 30 min AND MAE > 15p
  management_failure   — MFE > 20p but trade exited at <5p profit or loss
                          (right direction, right timing, bad exits)
  genuine_winner       — MFE > 20p and trade pips > +10

Only intraday slots (London_morning, overlap, NY, late_NY) are classified.
Pre-London CB trades are the baseline successful configuration.

Writes:
  results/cb_intraday_failure_diagnosis.csv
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

from common import load_day, PIP, NS

RESULTS = HERE.parent / "results"


def mfe_mae(bid, ts, entry_idx, side, duration_min):
    end_ns = int(ts[entry_idx]) + int(duration_min * 60 * NS)
    j = int(np.searchsorted(ts, end_ns, side="left"))
    if j <= entry_idx + 1: return 0.0, 0.0
    start = float(bid[entry_idx])
    if side == +1:
        mfe = (bid[entry_idx+1:j].max() - start) / PIP
        mae = (start - bid[entry_idx+1:j].min()) / PIP
    else:
        mfe = (start - bid[entry_idx+1:j].min()) / PIP
        mae = (bid[entry_idx+1:j].max() - start) / PIP
    return float(mfe), float(mae)


def classify(entry_mfe_10, entry_mae_10, mfe_30, mae_30, trade_pips):
    if mfe_30 >= 20 and trade_pips > 10:
        return "genuine_winner"
    if mfe_30 >= 20 and trade_pips <= 5:
        return "management_failure"      # move happened; we didn't capture it
    if mae_30 > 15 and mae_30 > mfe_30:
        return "wrong_direction"
    if entry_mfe_10 < 5:
        return "false_breakout"
    if entry_mfe_10 < 10:
        return "premature_entry"
    return "mixed"


def main():
    sigs = pd.read_csv(RESULTS / "cb_full_day_cb_signals.csv")
    trades = pd.read_csv(RESULTS / "cb_full_day_trades.csv")
    cb_trades = trades[trades.source == "CB"].copy()
    # Focus on intraday slots only
    intraday = cb_trades[cb_trades.slot != "pre_London_5-7"].copy()
    print(f"Admitted CB trades intraday: {len(intraday)} (pre-London baseline "
          f"{len(cb_trades) - len(intraday)} trades retained unchanged)")

    rows = []
    for _, tr in intraday.iterrows():
        d = tr["date"]
        ts, bid, ask = load_day(d)
        entry_ns = int(tr["entry_ns"])
        entry_idx = int(np.searchsorted(ts, entry_ns, side="left"))
        if entry_idx >= len(ts): continue
        side = +1 if tr["side"] == "LONG" else -1
        mfe10, mae10 = mfe_mae(bid, ts, entry_idx, side, 10)
        mfe30, mae30 = mfe_mae(bid, ts, entry_idx, side, 30)
        mfe60, mae60 = mfe_mae(bid, ts, entry_idx, side, 60)
        cls = classify(mfe10, mae10, mfe30, mae30, float(tr["pips"]))
        rows.append(dict(date=d, slot=tr["slot"], side=tr["side"],
                           entry_ns=entry_ns, pips=tr["pips"], reason=tr["reason"],
                           mfe_10min=round(mfe10, 1), mae_10min=round(mae10, 1),
                           mfe_30min=round(mfe30, 1), mae_30min=round(mae30, 1),
                           mfe_60min=round(mfe60, 1), mae_60min=round(mae60, 1),
                           failure_class=cls))
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "cb_intraday_failure_diagnosis.csv", index=False)
    print("\n=== Classification ===")
    print(df.failure_class.value_counts().to_string())
    print("\n=== Pips by class ===")
    print(df.groupby("failure_class").pips.agg(["count", "sum", "mean"]).round(2).to_string())
    print("\n=== Pips by slot ===")
    print(df.groupby("slot").pips.agg(["count", "sum", "mean"]).round(2).to_string())
    print("\n=== Class × slot ===")
    print(pd.crosstab(df.failure_class, df.slot, margins=True).to_string())
    print("\n=== Trade detail ===")
    print(df[["date", "slot", "side", "pips", "mfe_10min", "mae_10min",
              "mfe_30min", "mae_30min", "failure_class"]].to_string(index=False))


if __name__ == "__main__":
    main()
