"""Experiment C — combined trend-focused system with:
  - PM protective-stop management per book (except M, which keeps ratchet)
  - C1 variant (retrace=20, pulse=3) for continuation
  - A2_R60 for acceleration
  - Strategy-led state persistence: when M fires in direction D, V/R signals
    against direction D are blocked until M would have exited (its exit_ns).
  - Exhaustion: NOT applied (hurt M in Exp B).

Report every required metric per the operator's list:
  trades, wins, losses, winning/losing pips, avg win/loss, net, profit factor,
  max MTM DD, max concurrent exposure, previously-losing converted, runner retention.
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
sys.path.insert(0, str(HERE.parent.parent / "oos_transfer" / "scripts"))

from common_10d import TEN_DAYS, sample_of
from common import load_day, uk_window, PIP, NS, SLIP, Trade, execute
from entries_and_exits import tf_momentum, run_system, trail_stop, exit_fn_from_name
from iter_i_reversal import session_extreme_rejection
from iter_k_session_direction import session_v2
from frozen_l3 import _ml_signals_frozen
from experiment2_lifecycle import (emergence_signals, continuation_signals,
                                     _stop_or_trail)
from exp_B2_accel_fix import acc_higher_threshold

from management import preset

RESULTS = HERE.parent / "results"


def filter_against_trend(signals: list[tuple[int, int]], ts: np.ndarray,
                          trend_windows: list[tuple[int, int, int]]) -> list[tuple[int, int]]:
    """Remove signals whose side is OPPOSITE to an active trend window.
    trend_windows: list of (start_ns, end_ns, direction)."""
    kept = []
    for (i, side) in signals:
        t = int(ts[i])
        active_opposing = any(a <= t <= b and d == -side for (a, b, d) in trend_windows)
        if not active_opposing:
            kept.append((i, side))
    return kept


def _runner_retention(trades: list[Trade]) -> float:
    wins = [t for t in trades if t.pips > 0]
    if not wins: return 0.0
    big_pips = sum(t.pips for t in wins if t.pips > 10)
    total_wins = sum(t.pips for t in wins)
    return round(big_pips / total_wins, 3)


def book_stats(trades: list[Trade]) -> dict:
    if not trades:
        return dict(trades=0, wins=0, losses=0, avg_win=0.0, avg_loss=0.0,
                     winning_pips=0.0, losing_pips=0.0, net=0.0,
                     profit_factor=None, max_dd=0.0, runner_retention=0.0)
    wins = [t for t in trades if t.pips > 0]; losses = [t for t in trades if t.pips < 0]
    cum = 0.0; peak = 0.0; dd = 0.0
    for t in sorted(trades, key=lambda x: x.entry_ns):
        cum += t.pips; peak = max(peak, cum); dd = max(dd, peak - cum)
    return dict(trades=len(trades), wins=len(wins), losses=len(losses),
                 avg_win=round(sum(t.pips for t in wins) / max(1, len(wins)), 2),
                 avg_loss=round(sum(t.pips for t in losses) / max(1, len(losses)), 2),
                 winning_pips=round(sum(t.pips for t in wins), 2),
                 losing_pips=round(sum(t.pips for t in losses), 2),
                 net=round(sum(t.pips for t in trades), 2),
                 profit_factor=round(sum(t.pips for t in wins) / -sum(t.pips for t in losses), 3) if losses else None,
                 max_dd=round(dd, 2),
                 runner_retention=_runner_retention(trades))


def combined_day_mtm(ts, bid, ask, books: dict) -> tuple[float, int, int, int]:
    """Max aggregate MTM drawdown + max concurrent exposure. Minute-sampled."""
    opens = []
    for book, trs in books.items():
        for t in trs:
            opens.append((t.entry_ns, t.exit_ns, +1 if t.side == "LONG" else -1,
                            t.entry_px))
    if not opens: return 0.0, 0, 0, 0
    opens.sort(key=lambda x: x[0])
    minute_ns = 60 * NS
    grid = np.arange(ts[0] // minute_ns * minute_ns, ts[-1] + minute_ns,
                      minute_ns, dtype=np.int64)
    idx = np.searchsorted(ts, grid, side="right") - 1
    idx[idx < 0] = 0
    bg = bid[idx]; ag = ask[idx]
    realised = 0.0
    curve = []
    max_gross = 0; max_net = 0; max_concurrent = 0
    active = []
    closed_cursor = 0
    sorted_closes = sorted(opens, key=lambda x: x[1])
    opens_cursor = 0
    for gi, g_ns in enumerate(grid):
        while closed_cursor < len(sorted_closes) and sorted_closes[closed_cursor][1] <= g_ns:
            ens, xns, sd, epx = sorted_closes[closed_cursor]
            for j, (ens2, xns2, sd2, epx2) in enumerate(active):
                if xns == xns2 and sd == sd2 and abs(epx - epx2) < 1e-9:
                    e_idx = int(np.searchsorted(ts, xns, side="left"))
                    if e_idx >= len(ts): e_idx = len(ts) - 1
                    exit_px = bid[e_idx] if sd == +1 else ask[e_idx]
                    pnl = (exit_px - epx) / PIP if sd == +1 else (epx - exit_px) / PIP
                    realised += pnl - SLIP
                    active.pop(j); break
            closed_cursor += 1
        while opens_cursor < len(opens) and opens[opens_cursor][0] <= g_ns:
            e, x, s, p = opens[opens_cursor]
            if x > g_ns: active.append((e, x, s, p))
            opens_cursor += 1
        unreal = 0.0
        for (e, x, s, p) in active:
            pnl = (bg[gi] - p) / PIP if s == +1 else (p - ag[gi]) / PIP
            unreal += pnl
        curve.append(realised + unreal)
        max_gross = max(max_gross, len(active))
        net_signed = sum(a[2] for a in active)
        max_net = max(max_net, abs(net_signed))
        max_concurrent = max(max_concurrent, len(active))
    curve = np.array(curve)
    peak = np.maximum.accumulate(curve)
    return float((peak - curve).max()), max_gross, max_net, max_concurrent


def previously_losing_converted(frozen_tr, pm_tr) -> int:
    fb = {t.entry_ns: t for t in frozen_tr}
    pb = {t.entry_ns: t for t in pm_tr}
    conv = 0
    for ens, ft in fb.items():
        pt = pb.get(ens)
        if ft.pips <= 0 and pt is not None and pt.pips > 0: conv += 1
    return conv


def main():
    import post_entry
    print("Training ML entry model (deterministic)…", flush=True)
    model = post_entry.train_entry_model(offset_s=30)

    daily_rows = []
    per_book_rows = []
    all_trades_per_book = {b: {d: [] for d in TEN_DAYS} for b in ("M", "E", "C", "A", "V", "R", "S")}
    frozen_per_book = {b: {d: [] for d in TEN_DAYS} for b in ("V", "R", "S", "E")}

    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS

        # M — frozen (ratchet)
        m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
        M = run_system(ts, bid, ask, m_sigs, exit_fn_from_name("ratchet_30_10_20"), dl, "M")
        all_trades_per_book["M"][d] = M

        # Strategy-led state: M-direction windows active from entry to exit.
        trend_windows = [(t.entry_ns, t.exit_ns, +1 if t.side == "LONG" else -1) for t in M]

        # E — emergence frozen (trail30)
        e_sigs = emergence_signals(ts, bid, ask, s_ns, e_ns)
        E = run_system(ts, bid, ask, e_sigs, trail_stop(30), dl, "E")
        all_trades_per_book["E"][d] = E
        frozen_per_book["E"][d] = E

        # C — continuation with C1 (retrace=20, pulse=3) + trail30
        c_sigs = continuation_signals(ts, bid, ask, M, s_ns, e_ns, retrace_min=20, extreme_pulse=3)
        C = run_system(ts, bid, ask, c_sigs, _stop_or_trail(20, 30), dl, "C")
        all_trades_per_book["C"][d] = C

        # A — A2_R60 strong-momentum + trail30
        a_sigs = acc_higher_threshold(ts, bid, ask, s_ns, e_ns, 60)
        A = run_system(ts, bid, ask, a_sigs, _stop_or_trail(20, 30), dl, "A")
        all_trades_per_book["A"][d] = A

        # V with PM2 (sl=10, at=20, lock=10, trail=30), filtered against M trend
        v_sigs = _ml_signals_frozen(ts, bid, ask, model)
        v_sigs_f = filter_against_trend(v_sigs, ts, trend_windows)
        V = run_system(ts, bid, ask, v_sigs_f, preset("PM2_sl10_at20_lock10_trail30"), dl, "V")
        V_frozen = run_system(ts, bid, ask, v_sigs, trail_stop(30), dl, "V_frozen")
        all_trades_per_book["V"][d] = V
        frozen_per_book["V"][d] = V_frozen

        # R with PM1 (sl=15, at=25, lock=10, trail=30), filtered against M
        r_sigs = session_extreme_rejection(ts, bid, ask, s_ns, e_ns, 1.0, 3.0, 60, cooldown_min=15)
        r_sigs_f = filter_against_trend(r_sigs, ts, trend_windows)
        R = run_system(ts, bid, ask, r_sigs_f, preset("PM1_sl15_at25_lock10_trail30"), dl, "R")
        R_frozen = run_system(ts, bid, ask, r_sigs, trail_stop(30), dl, "R_frozen")
        all_trades_per_book["R"][d] = R
        frozen_per_book["R"][d] = R_frozen

        # S with frozen (PM3 and frozen are equivalent per Exp A); filtered against M
        s_sigs = session_v2(ts, bid, ask, d, 5, 0.5, 10)
        s_sigs_f = filter_against_trend(s_sigs, ts, trend_windows)
        S = run_system(ts, bid, ask, s_sigs_f, trail_stop(30), dl, "S")
        S_frozen = run_system(ts, bid, ask, s_sigs, trail_stop(30), dl, "S_frozen")
        all_trades_per_book["S"][d] = S
        frozen_per_book["S"][d] = S_frozen

        # Daily aggregate
        books_today = {"M": M, "E": E, "C": C, "A": A, "V": V, "R": R, "S": S}
        all_tr = sum(books_today.values(), [])
        stats = book_stats(all_tr)
        dd, max_gross, max_net, max_conc = combined_day_mtm(ts, bid, ask, books_today)
        daily_rows.append(dict(date=d, sample=sample_of(d),
                                 M_net=round(sum(t.pips for t in M), 2),
                                 E_net=round(sum(t.pips for t in E), 2),
                                 C_net=round(sum(t.pips for t in C), 2),
                                 A_net=round(sum(t.pips for t in A), 2),
                                 V_net=round(sum(t.pips for t in V), 2),
                                 R_net=round(sum(t.pips for t in R), 2),
                                 S_net=round(sum(t.pips for t in S), 2),
                                 **stats,
                                 max_agg_mtm_dd=round(dd, 2),
                                 max_gross_units=max_gross,
                                 max_net_units=max_net,
                                 max_concurrent=max_conc))

    df = pd.DataFrame(daily_rows)
    df.to_csv(RESULTS / "exp_C_combined_daily.csv", index=False)

    # Per-book aggregates across 10 days (and previously-losing converted)
    pb_rows = []
    for book in ("M", "E", "C", "A", "V", "R", "S"):
        trades = sum([all_trades_per_book[book][d] for d in TEN_DAYS], [])
        st = book_stats(trades)
        if book in frozen_per_book:
            frozen = sum([frozen_per_book[book][d] for d in TEN_DAYS], [])
            st["prev_losses_converted"] = previously_losing_converted(frozen, trades)
        pb_rows.append(dict(book=book, **st))
    pd.DataFrame(pb_rows).to_csv(RESULTS / "exp_C_combined_per_book.csv", index=False)

    print("\n=== Experiment C — combined trend-focused (10-day) ===")
    print(df[["date", "sample", "trades", "wins", "losses", "winning_pips",
               "losing_pips", "net", "max_agg_mtm_dd", "max_concurrent",
               "runner_retention"]].to_string(index=False))
    print("\n=== Per-book totals ===")
    print(pd.DataFrame(pb_rows).to_string(index=False))
    print("\n=== Sample totals ===")
    print(df.groupby("sample")[["net", "trades"]].sum().to_string())
    print(f"\n10-day net: {df['net'].sum():.1f}")


if __name__ == "__main__":
    main()
