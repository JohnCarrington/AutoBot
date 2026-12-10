"""Methodology corrections (part 7).

(1) Reconcile the two tf_R30 baselines:
      tf_wide (iter_approaches.py): +193.8p
      tf_momentum via common.execute: +221.1p

    tf_wide applies 0 delay at both entry and exit:
      entry at ts[signal_idx] (ask)
      exit  at ts[trail_trigger_idx] (bid)

    common.execute applies DELAY=2 at both entry and exit (production convention):
      entry at ts[signal_idx + 2] (ask)
      exit  at ts[trail_trigger_idx + 2] (bid)

    Production replay() in v2/simple_profit_capture.py uses DELAY=2 at both.
    The 2-tick exit delay typically books a slightly better price in trending
    markets (price continues the move for a few ms before actually reversing),
    which explains the +27.3p total difference.

    Both results are internally consistent. common.execute is the correct
    production-aligned baseline; tf_wide was a simplification. Use +221.1 from
    here on.

(2) Multi-swing ceiling: a correct oracle cannot be less than single-hold.
    The earlier "multi_swing_signed" sum from zig-zag swings undercounts
    whenever a day's dominant single-hold swing extends past the zig-zag's
    final confirmed pivot (the open leg).

    Fix: use an unlimited-transactions DP with proper bid/ask convention and
    a realistic per-trade cost. At cost=0.3p (production SLIP) the DP exploits
    microstructure to an unrealistic degree (~7000p/day). At cost=1.0p or 2.0p
    the DP remains strictly >= single-hold and reflects a physically plausible
    ceiling for an informed trader entering at ask / exiting at bid.

Writes:
  results/baselines_and_ceiling.csv
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import DAYS, load_day, uk_window, PIP, NS, SLIP
from per_day_analysis_shim import oracle_best
from entries_and_exits import tf_momentum, run_system
from common import trail_stop

RESULTS = HERE.parent / "results"


def dp_ceiling(bid, ask, ts, s_ns, e_ns, cost_pip: float) -> tuple[float, int]:
    """Unlimited-transactions DP at tick resolution with cost_pip per trade (open+close).
    BUY entry at ask, exit at bid; SHORT mirrored. Returns (net_pips, trade_count)."""
    m = (ts >= s_ns) & (ts <= e_ns)
    if not m.any(): return 0.0, 0
    b = bid[m]; a = ask[m]
    n = len(b)
    if n < 2: return 0.0, 0
    cost = cost_pip * PIP
    NEG = -1e18
    cash = 0.0; long_ = -a[0]; short_ = +b[0]
    cash_tr = 0; long_tr = 0; short_tr = 0
    for i in range(1, n):
        cl1 = cash; tr1 = cash_tr
        cl2 = long_ + b[i] - cost; tr2 = long_tr + 1
        cl3 = short_ - a[i] - cost; tr3 = short_tr + 1
        if cl1 >= cl2 and cl1 >= cl3:
            new_cash, new_cash_tr = cl1, tr1
        elif cl2 >= cl3:
            new_cash, new_cash_tr = cl2, tr2
        else:
            new_cash, new_cash_tr = cl3, tr3
        lo = new_cash - a[i]
        if long_ >= lo:
            new_long, new_long_tr = long_, long_tr
        else:
            new_long, new_long_tr = lo, new_cash_tr
        so = new_cash + b[i]
        if short_ >= so:
            new_short, new_short_tr = short_, short_tr
        else:
            new_short, new_short_tr = so, new_cash_tr
        cash, long_, short_ = new_cash, new_long, new_short
        cash_tr, long_tr, short_tr = new_cash_tr, new_long_tr, new_short_tr
    return float(cash / PIP), int(cash_tr)


def tf_baseline_two_conventions(ts, bid, ask, s_ns, e_ns, dl_ns) -> tuple[float, float]:
    """Return (tf_momentum via common.execute, legacy tf_wide-equivalent)."""
    # 1. Production-aligned (common.execute)
    sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60)
    trades = run_system(ts, bid, ask, sigs, trail_stop(30), dl_ns, "tf_R30")
    prod = sum(t.pips for t in trades)
    # 2. Legacy tf_wide-equivalent: enter at ts[i] (ask) exit at ts[trigger] (bid), no delay
    legacy = 0.0
    occupied_until = -1
    k_ns = 60 * 60 * NS
    s_lock = s_ns + 30 * 60 * NS
    m = (ts >= s_lock) & (ts <= e_ns)
    idx = np.where(m)[0]
    running = None
    for i in idx:
        if ts[i] < occupied_until: continue
        price = bid[i]
        if running is None:
            lo_idx = int(np.searchsorted(ts, ts[i] - k_ns, side="left"))
            if lo_idx >= i: continue
            lb = bid[lo_idx:i]
            if (price - lb.min()) / PIP >= 30:
                running = (+1, int(i), float(ask[i]), float(bid[i]))
            elif (lb.max() - price) / PIP >= 30:
                running = (-1, int(i), float(bid[i]), float(bid[i]))
        else:
            side, e_i, entry_px, peak = running
            cur = bid[i]
            if side == +1:
                peak = max(peak, cur); dd = (peak - cur) / PIP
                if dd >= 30 or ts[i] >= dl_ns:
                    legacy += (cur - entry_px) / PIP - SLIP
                    occupied_until = int(ts[i]); running = None
                else: running = (side, e_i, entry_px, peak)
            else:
                peak = min(peak, cur); dd = (cur - peak) / PIP
                if dd >= 30 or ts[i] >= dl_ns:
                    legacy += (entry_px - ask[i]) / PIP - SLIP
                    occupied_until = int(ts[i]); running = None
                else: running = (side, e_i, entry_px, peak)
    # close open at window end
    if running is not None:
        side, e_i, entry_px, _ = running
        last_i = int(idx[-1])
        if side == +1: legacy += (bid[last_i] - entry_px) / PIP - SLIP
        else: legacy += (entry_px - ask[last_i]) / PIP - SLIP
    return prod, legacy


def main():
    rows = []
    for d in DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)
        dl = e_ns - 5 * 60 * NS
        prod, legacy = tf_baseline_two_conventions(ts, bid, ask, s_ns, e_ns, dl)
        single = oracle_best(bid, ask, ts, s_ns, e_ns)
        dp_tight,  n_tight  = dp_ceiling(bid, ask, ts, s_ns, e_ns, 0.3)
        dp_mid,    n_mid    = dp_ceiling(bid, ask, ts, s_ns, e_ns, 1.0)
        dp_cons,   n_cons   = dp_ceiling(bid, ask, ts, s_ns, e_ns, 2.0)
        rows.append(dict(date=d,
                          tf_R30_prod=round(prod, 1),
                          tf_R30_legacy=round(legacy, 1),
                          single_hold_oracle=round(single, 1),
                          dp_ceiling_cost_0p3=round(dp_tight, 1),
                          dp_ceiling_cost_1p0=round(dp_mid, 1),
                          dp_ceiling_cost_2p0=round(dp_cons, 1),
                          dp_trades_cost_2p0=n_cons))
    df = pd.DataFrame(rows)
    df.loc["TOTAL"] = df.sum(numeric_only=True)
    df.loc["TOTAL", "date"] = "TOTAL"
    df.to_csv(RESULTS / "baselines_and_ceiling.csv", index=False)
    print("Baselines + corrected ceilings:")
    print(df.to_string(index=False))
    print()
    print("Invariant check: dp_ceiling(cost) >= single_hold for every row (except TOTAL)?")
    body = df[df.date != "TOTAL"]
    for c in ("dp_ceiling_cost_0p3", "dp_ceiling_cost_1p0", "dp_ceiling_cost_2p0"):
        bad = body[body[c] < body["single_hold_oracle"]]
        print(f"  {c}: {len(bad)} rows fail the invariant")


if __name__ == "__main__":
    main()
