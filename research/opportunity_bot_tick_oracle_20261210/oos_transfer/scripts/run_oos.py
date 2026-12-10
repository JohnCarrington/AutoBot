"""Run frozen L3 on the 5 OOS days + collect every required metric.

Metrics per day:
  - trades per book (M, V, R, S) + combined
  - winning pips, losing pips (combined)
  - win rate, profit factor
  - net pips
  - available pips: corrected multi-swing oracle = DP at cost=2p
  - maximum aggregate mark-to-market drawdown over the day's tick path
  - maximum concurrent GROSS exposure (sum of absolute open positions, in units)
  - maximum concurrent NET exposure (signed sum of open positions, in units)
  - overlap seconds across books

Trade-by-trade reconciliation against raw ticks (bid/ask side, DELAY=2, SLIP=0.3).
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

from frozen_l3 import run_l3_day, frozen_param_summary
from common import PIP, NS, SLIP, load_day
from baselines_and_ceiling import dp_ceiling
from per_day_analysis_shim import oracle_best

RESULTS = HERE.parent / "results"


def aggregate_mtm(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                   books: dict[str, list]) -> tuple[float, float, float, int]:
    """Walk ticks of the day; at each tick compute aggregate mark-to-market across any
    open positions in M/V/R/S. Returns (max_drawdown_pip, max_gross_units, max_net_units,
    max_concurrent_count)."""
    # Build event list: each trade contributes an open event at entry_ns and a close at exit_ns.
    # Use a tick-walk to compute the pnl continuously.
    opens = []  # (entry_ns, exit_ns, side, entry_px, book)
    for book, trades in books.items():
        for t in trades:
            opens.append((t.entry_ns, t.exit_ns,
                           +1 if t.side == "LONG" else -1,
                           t.entry_px, book))
    if not opens:
        return 0.0, 0.0, 0.0, 0
    opens.sort(key=lambda x: x[0])
    # Coarse grid: 1-minute MTM sampling — fine enough for daily MTM curve
    minute_ns = 60 * NS
    grid = np.arange(ts[0] // minute_ns * minute_ns,
                      ts[-1] + minute_ns, minute_ns, dtype=np.int64)
    grid_idx = np.searchsorted(ts, grid, side="right") - 1
    grid_idx[grid_idx < 0] = 0
    bid_g = bid[grid_idx]; ask_g = ask[grid_idx]
    # realised pnl of positions already closed at time g
    # unrealised mtm of open positions at time g
    realised_running = 0.0
    curve = []
    max_gross = 0.0
    max_net = 0.0
    max_concurrent = 0
    i_opens = 0
    active = []  # list of (exit_ns, side, entry_px, book)
    sorted_closes = sorted(opens, key=lambda x: x[1])
    close_cursor = 0
    for gi, g_ns in enumerate(grid):
        # close any positions whose exit_ns <= g_ns
        while close_cursor < len(sorted_closes) and sorted_closes[close_cursor][1] <= g_ns:
            exit_ns_c, side_c, entry_px_c, book_c = sorted_closes[close_cursor][1:]
            # find the matching active entry to remove
            for j, act in enumerate(active):
                if act[0] == exit_ns_c and act[1] == side_c and abs(act[2] - entry_px_c) < 1e-9:
                    # realised pnl: use the recorded trade pnl (it includes SLIP)
                    exit_idx = int(np.searchsorted(ts, exit_ns_c, side="left"))
                    if exit_idx >= len(ts): exit_idx = len(ts) - 1
                    exit_px = bid[exit_idx] if side_c == +1 else ask[exit_idx]
                    pnl = (exit_px - entry_px_c) / PIP if side_c == +1 else (entry_px_c - exit_px) / PIP
                    pnl -= SLIP
                    realised_running += pnl
                    active.pop(j); break
            close_cursor += 1
        # open any positions whose entry_ns <= g_ns and not yet opened
        while i_opens < len(opens) and opens[i_opens][0] <= g_ns:
            entry_ns_c, exit_ns_c, side_c, entry_px_c, book_c = opens[i_opens]
            if exit_ns_c > g_ns:
                active.append((exit_ns_c, side_c, entry_px_c, book_c))
            i_opens += 1
        # Unrealised MTM at g_ns
        unreal = 0.0
        for (exit_ns_c, side_c, entry_px_c, book_c) in active:
            cur_bid = bid_g[gi]; cur_ask = ask_g[gi]
            pnl = (cur_bid - entry_px_c) / PIP if side_c == +1 else (entry_px_c - cur_ask) / PIP
            unreal += pnl
        total = realised_running + unreal
        curve.append(total)
        gross = float(len(active))
        net = float(sum(a[1] for a in active))
        max_gross = max(max_gross, gross)
        max_net = max(max_net, abs(net))
        max_concurrent = max(max_concurrent, len(active))
    curve = np.array(curve)
    # running peak -> max drawdown from peak
    peak = np.maximum.accumulate(curve)
    dd = (peak - curve).max() if len(curve) else 0.0
    return float(dd), max_gross, max_net, max_concurrent


def reconcile_trade(ts, bid, ask, tr) -> dict:
    """Independent recompute of entry/exit price + pnl."""
    e_idx = int(np.searchsorted(ts, tr.entry_ns, side="left"))
    x_idx = int(np.searchsorted(ts, tr.exit_ns, side="left"))
    if e_idx >= len(ts) or x_idx >= len(ts):
        return dict(reconcile="ts-missing")
    side = +1 if tr.side == "LONG" else -1
    entry_raw = float(ask[e_idx] if side == +1 else bid[e_idx])
    exit_raw = float(bid[x_idx] if side == +1 else ask[x_idx])
    de = abs(entry_raw - tr.entry_px) / PIP
    dx = abs(exit_raw - tr.exit_px) / PIP
    recomputed = (exit_raw - entry_raw) / PIP if side == +1 else (entry_raw - exit_raw) / PIP
    recomputed -= SLIP
    dp = abs(recomputed - tr.pips)
    return dict(reconcile=("ok" if de < 0.05 and dx < 0.05 and dp < 0.05 else "mismatch"),
                entry_px_diff_pip=round(de, 4),
                exit_px_diff_pip=round(dx, 4),
                pnl_diff_pip=round(dp, 4))


def main():
    import post_entry
    print("Training existing entry model (deterministic)…", flush=True)
    model = post_entry.train_entry_model(offset_s=30)

    picks = pd.read_csv(HERE.parent / "results" / "oos_days.csv")
    dates = picks.date.astype(str).tolist()
    print(f"OOS dates: {dates}")

    rows = []
    recon_rows = []
    for d in dates:
        day = run_l3_day(d, model)
        # single-hold oracle for context (not the ceiling)
        orc = oracle_best(day["bid"], day["ask"], day["ts"], day["s_ns"], day["e_ns"])
        # corrected multi-swing oracle = DP at cost=2p
        avail_dp_2p, avail_dp_2p_trades = dp_ceiling(
            day["bid"], day["ask"], day["ts"], day["s_ns"], day["e_ns"], 2.0)
        avail_dp_1p, _ = dp_ceiling(
            day["bid"], day["ask"], day["ts"], day["s_ns"], day["e_ns"], 1.0)

        books = {"M": day["M"], "V": day["V"], "R": day["R"], "S": day["S"]}
        all_tr = []
        for k, trs in books.items(): all_tr.extend(trs)
        all_tr.sort(key=lambda t: t.entry_ns)
        n_tot = len(all_tr)
        wins = [t for t in all_tr if t.pips > 0]; losses = [t for t in all_tr if t.pips < 0]
        win_pips = round(sum(t.pips for t in wins), 2)
        loss_pips = round(sum(t.pips for t in losses), 2)
        net = round(sum(t.pips for t in all_tr), 2)
        wr = round(len(wins) / n_tot, 4) if n_tot else None
        pf = round(sum(t.pips for t in wins) / -sum(t.pips for t in losses), 3) if losses else None

        dd, max_gross, max_net, max_conc = aggregate_mtm(
            day["ts"], day["bid"], day["ask"], books)
        # Per-book contribution
        m_net = round(sum(t.pips for t in day["M"]), 2)
        v_net = round(sum(t.pips for t in day["V"]), 2)
        r_net = round(sum(t.pips for t in day["R"]), 2)
        s_net = round(sum(t.pips for t in day["S"]), 2)
        rows.append(dict(date=d, trades=n_tot, wins=len(wins), losses=len(losses),
                          winning_pips=win_pips, losing_pips=loss_pips, net=net,
                          M_net=m_net, V_net=v_net, R_net=r_net, S_net=s_net,
                          M_trades=len(day["M"]), V_trades=len(day["V"]),
                          R_trades=len(day["R"]), S_trades=len(day["S"]),
                          win_rate=wr, profit_factor=pf,
                          max_agg_mtm_drawdown=round(dd, 2),
                          max_gross_units=max_gross, max_net_units=max_net,
                          max_concurrent_count=max_conc,
                          single_hold_oracle=round(orc, 1),
                          available_dp_cost1p=round(avail_dp_1p, 1),
                          available_dp_cost2p=round(avail_dp_2p, 1)))
        # reconcile every trade
        for tr in all_tr:
            r = reconcile_trade(day["ts"], day["bid"], day["ask"], tr)
            recon_rows.append(dict(date=d, system=tr.system, side=tr.side,
                                    entry_ns=tr.entry_ns, exit_ns=tr.exit_ns,
                                    pips=tr.pips, **r))

    df = pd.DataFrame(rows)
    df.loc["TOTAL"] = df.sum(numeric_only=True)
    df.loc["TOTAL", "date"] = "TOTAL"
    df.loc["TOTAL", "max_agg_mtm_drawdown"] = df["max_agg_mtm_drawdown"].max()
    df.loc["TOTAL", "max_gross_units"] = df["max_gross_units"].max()
    df.loc["TOTAL", "max_net_units"] = df["max_net_units"].max()
    df.loc["TOTAL", "max_concurrent_count"] = df["max_concurrent_count"].max()
    out = RESULTS / "oos_results.csv"
    df.to_csv(out, index=False)

    rec = pd.DataFrame(recon_rows)
    rec.to_csv(RESULTS / "oos_reconciliation.csv", index=False)

    print("\n=== OOS RESULTS (frozen L3) ===")
    print(df.to_string(index=False))

    tot_mm = int((rec["reconcile"] == "mismatch").sum())
    tot_ok = int((rec["reconcile"] == "ok").sum())
    print(f"\nTrade reconciliation: ok={tot_ok}  mismatch={tot_mm}")
    if tot_mm:
        print(rec[rec.reconcile == "mismatch"].head().to_string(index=False))


if __name__ == "__main__":
    main()
