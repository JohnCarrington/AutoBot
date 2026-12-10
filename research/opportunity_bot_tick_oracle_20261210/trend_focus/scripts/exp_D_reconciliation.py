"""Experiment D — numerical reconciliation of Experiment C's findings.

Seven investigations:
  D1 Arithmetic reconcile: per-book trades/wins/losses/pips add up.
  D2 E baseline drift: compare "E with trail30 only" vs "E with sl15 + trail30".
  D3 IG broker minimum stop: 4 points (= 4 pips), not 10. Test PM presets at min=4.
  D4 Per-strategy per-day table.
  D5 Why Exp C next5 (+41) under-performs EMCA next5 (+145).
  D6 Concurrent-exposure accounting: single-unit-equivalent portfolio pnl.
  D7 Big-day dependency: net excluding the 3 largest days.

No parameter changes to Experiment C. This is diagnostic only.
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

from common_10d import TEN_DAYS, IN_SAMPLE, OOS, sample_of
from common import load_day, uk_window, PIP, NS, SLIP, Trade, execute
from entries_and_exits import tf_momentum, run_system, trail_stop, exit_fn_from_name
from iter_i_reversal import session_extreme_rejection
from iter_k_session_direction import session_v2
from frozen_l3 import _ml_signals_frozen
from experiment2_lifecycle import (emergence_signals, continuation_signals,
                                     _stop_or_trail)
from exp_B2_accel_fix import acc_higher_threshold

from management import preset, protect_plus_trail

RESULTS = HERE.parent / "results"


def filter_against_trend(signals, ts, trend_windows):
    kept = []
    for (i, side) in signals:
        t = int(ts[i])
        opp = any(a <= t <= b and d == -side for (a, b, d) in trend_windows)
        if not opp: kept.append((i, side))
    return kept


def run_exp_c(ts, bid, ask, s_ns, e_ns, dl, model,
               e_exit, v_exit, r_exit, s_exit, date: str = ""):
    """Exp C composition. Lets caller substitute exits for E/V/R/S to run variants."""
    m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
    M = run_system(ts, bid, ask, m_sigs, exit_fn_from_name("ratchet_30_10_20"), dl, "M")
    tw = [(t.entry_ns, t.exit_ns, +1 if t.side == "LONG" else -1) for t in M]

    e_sigs = emergence_signals(ts, bid, ask, s_ns, e_ns)
    E = run_system(ts, bid, ask, e_sigs, e_exit, dl, "E")

    c_sigs = continuation_signals(ts, bid, ask, M, s_ns, e_ns, retrace_min=20, extreme_pulse=3)
    C = run_system(ts, bid, ask, c_sigs, _stop_or_trail(20, 30), dl, "C")

    a_sigs = acc_higher_threshold(ts, bid, ask, s_ns, e_ns, 60)
    A = run_system(ts, bid, ask, a_sigs, _stop_or_trail(20, 30), dl, "A")

    v_sigs = _ml_signals_frozen(ts, bid, ask, model)
    V = run_system(ts, bid, ask, filter_against_trend(v_sigs, ts, tw), v_exit, dl, "V")

    r_sigs = session_extreme_rejection(ts, bid, ask, s_ns, e_ns, 1.0, 3.0, 60, cooldown_min=15)
    R = run_system(ts, bid, ask, filter_against_trend(r_sigs, ts, tw), r_exit, dl, "R")

    ss_sigs = session_v2(ts, bid, ask, date, 5, 0.5, 10)
    return dict(M=M, E=E, C=C, A=A, V=V, R=R, S=run_system(ts, bid, ask,
                 filter_against_trend(ss_sigs, ts, tw), s_exit, dl, "S"))


def emca_books(ts, bid, ask, s_ns, e_ns, dl):
    """EMCA composition (Experiment 2, part 10). E uses sl15+trail30."""
    m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
    M = run_system(ts, bid, ask, m_sigs, exit_fn_from_name("ratchet_30_10_20"), dl, "M")
    e_sigs = emergence_signals(ts, bid, ask, s_ns, e_ns)
    E = run_system(ts, bid, ask, e_sigs, _stop_or_trail(15, 30), dl, "E")
    c_sigs = continuation_signals(ts, bid, ask, M, s_ns, e_ns, retrace_min=15, extreme_pulse=2)
    C = run_system(ts, bid, ask, c_sigs, _stop_or_trail(20, 30), dl, "C")
    # A as part-10 (zero fires)
    A = []
    return dict(M=M, E=E, C=C, A=A)


def single_unit_portfolio(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                           books: dict[str, list[Trade]]) -> tuple[float, int]:
    """Admit at most ONE open position across all books at any time. Earlier
    entry wins; later concurrent signals are skipped. Returns (net_pips, trades)."""
    # Flatten
    all_tr = []
    for b, trs in books.items():
        for t in trs: all_tr.append((t.entry_ns, b, t))
    all_tr.sort(key=lambda x: x[0])
    net = 0.0; count = 0; occupied_until = -1
    for ens, book, tr in all_tr:
        if ens < occupied_until: continue
        net += tr.pips; count += 1; occupied_until = int(tr.exit_ns)
    return round(net, 2), count


def main():
    import post_entry
    print("Training ML entry model (deterministic)…", flush=True)
    model = post_entry.train_entry_model(offset_s=30)

    # === D1 + D4: per-strategy per-day tables for Exp C ===
    rows = []
    rows_emca = []
    exp_c_books = {b: {d: [] for d in TEN_DAYS} for b in ("M", "E", "C", "A", "V", "R", "S")}
    emca_books_cache = {b: {d: [] for d in TEN_DAYS} for b in ("M", "E", "C", "A")}
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS

        # Exp C as reported in part 11 (same exits/compositions)
        books = run_exp_c(ts, bid, ask, s_ns, e_ns, dl, model,
                          e_exit=trail_stop(30),  # Exp C used trail_stop(30) for E (not sl15+trail30)
                          v_exit=preset("PM2_sl10_at20_lock10_trail30"),
                          r_exit=preset("PM1_sl15_at25_lock10_trail30"),
                          s_exit=trail_stop(30), date=d)
        for b, trs in books.items():
            exp_c_books[b][d] = trs
            wins = sum(1 for t in trs if t.pips > 0); losses = sum(1 for t in trs if t.pips < 0)
            wp = sum(t.pips for t in trs if t.pips > 0); lp = sum(t.pips for t in trs if t.pips < 0)
            rows.append(dict(date=d, sample=sample_of(d), book=b, trades=len(trs),
                              wins=wins, losses=losses, winning_pips=round(wp, 2),
                              losing_pips=round(lp, 2), net=round(wp + lp, 2)))

        # EMCA (part 10) composition for comparison
        emca = emca_books(ts, bid, ask, s_ns, e_ns, dl)
        for b, trs in emca.items():
            emca_books_cache[b][d] = trs
            net = round(sum(t.pips for t in trs), 2)
            rows_emca.append(dict(date=d, sample=sample_of(d), book=b, net=net))

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "exp_D_per_strategy_per_day.csv", index=False)
    df_emca = pd.DataFrame(rows_emca)
    df_emca.to_csv(RESULTS / "exp_D_emca_per_day.csv", index=False)

    # --- Arithmetic reconciliation (D1) ---
    print("\n=== D1 — Arithmetic reconciliation of Experiment C (10-day) ===")
    agg = df.groupby("book").agg(
        trades=("trades", "sum"),
        wins=("wins", "sum"),
        losses=("losses", "sum"),
        winning_pips=("winning_pips", "sum"),
        losing_pips=("losing_pips", "sum"),
        net=("net", "sum"),
    )
    agg["avg_win"] = (agg.winning_pips / agg.wins.replace(0, 1)).round(2)
    agg["avg_loss"] = (agg.losing_pips / agg.losses.replace(0, 1)).round(2)
    agg["PF"] = (agg.winning_pips / -agg.losing_pips.replace(0, 1e-9)).round(3)
    print(agg.to_string())
    print(f"\n10-day totals:")
    print(f"  trades = {agg.trades.sum()}")
    print(f"  wins = {agg.wins.sum()}, losses = {agg.losses.sum()}")
    print(f"  winning_pips = {agg.winning_pips.sum():.2f}")
    print(f"  losing_pips  = {agg.losing_pips.sum():.2f}")
    print(f"  net          = {agg.net.sum():.2f}")
    print(f"  avg_win      = {agg.winning_pips.sum()/agg.wins.sum():.2f}  (previously reported +25.9)")
    print(f"  avg_loss     = {agg.losing_pips.sum()/agg.losses.sum():.2f}  (previously reported -14.1)")
    print(f"  PF           = {agg.winning_pips.sum()/-agg.losing_pips.sum():.3f}  (previously reported 2.38)")

    # --- D4 Per-strategy per-day ---
    print("\n=== D4 — Per-strategy per-day net (combined sample) ===")
    piv = df.pivot_table(index=["date", "sample"], columns="book", values="net",
                           aggfunc="sum").fillna(0).reset_index()
    piv["total"] = piv[["A", "C", "E", "M", "R", "S", "V"]].sum(axis=1)
    piv = piv.sort_values(["sample", "date"])
    print(piv.to_string(index=False))

    # --- D5 EMCA vs Exp C on next5 ---
    print("\n=== D5 — EMCA next5 vs Exp C next5 ===")
    for d in OOS:
        emca_net = df_emca[df_emca.date == d].net.sum()
        expc_net = df[df.date == d].net.sum()
        print(f"  {d}: EMCA={emca_net:+7.2f}  ExpC={expc_net:+7.2f}  diff={expc_net - emca_net:+7.2f}")
    emca_next5 = df_emca[df_emca["sample"]=='next5'].net.sum()
    expc_next5 = df[df["sample"]=='next5'].net.sum()
    print(f"  TOTAL: EMCA={emca_next5:+7.2f}  ExpC={expc_next5:+7.2f}")

    # --- D2 E baseline drift ---
    print("\n=== D2 — E baseline drift ===")
    e_trail30_only = []
    e_sl15_trail30 = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        e_sigs = emergence_signals(ts, bid, ask, s_ns, e_ns)
        E_t30 = run_system(ts, bid, ask, e_sigs, trail_stop(30), dl, "E_trail30_only")
        E_sl15_t30 = run_system(ts, bid, ask, e_sigs, _stop_or_trail(15, 30), dl, "E_sl15_trail30")
        e_trail30_only.append((d, round(sum(t.pips for t in E_t30), 2), len(E_t30)))
        e_sl15_trail30.append((d, round(sum(t.pips for t in E_sl15_t30), 2), len(E_sl15_t30)))
    df_e = pd.DataFrame({
        "date": [x[0] for x in e_trail30_only],
        "sample": [sample_of(x[0]) for x in e_trail30_only],
        "E_trail30_only_net": [x[1] for x in e_trail30_only],
        "E_trail30_only_trades": [x[2] for x in e_trail30_only],
        "E_sl15_trail30_net": [x[1] for x in e_sl15_trail30],
        "E_sl15_trail30_trades": [x[2] for x in e_sl15_trail30],
    })
    print(df_e.to_string(index=False))
    print(f"\nTotals:")
    print(f"  E with trail30 only       = {df_e.E_trail30_only_net.sum():+7.2f}  "
          f"(reported as frozen in Exp A & C — SHOULD HAVE been sl15+trail30)")
    print(f"  E with sl15 + trail30     = {df_e.E_sl15_trail30_net.sum():+7.2f}  "
          f"(original EMCA baseline, part 10: +78.1)")
    print(f"  Drift                      = {df_e.E_trail30_only_net.sum() - df_e.E_sl15_trail30_net.sum():+7.2f}")

    # --- D3 IG 4-point minimum stop ---
    print("\n=== D3 — IG broker minimum stop (4 points = 4 pips) ===")
    results_bmin = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        v_sigs = _ml_signals_frozen(ts, bid, ask, model)
        r_sigs = session_extreme_rejection(ts, bid, ask, s_ns, e_ns, 1.0, 3.0, 60, cooldown_min=15)
        # PM2 with broker_min=10 vs broker_min=4
        pm2_m10 = protect_plus_trail(10, 20, 10, 30, broker_min_stop_pip=10)
        pm2_m4 = protect_plus_trail(10, 20, 10, 30, broker_min_stop_pip=4)
        V_m10 = run_system(ts, bid, ask, v_sigs, pm2_m10, dl, "V_PM2_m10")
        V_m4 = run_system(ts, bid, ask, v_sigs, pm2_m4, dl, "V_PM2_m4")
        R_m10 = run_system(ts, bid, ask, r_sigs, preset("PM1_sl15_at25_lock10_trail30"), dl, "R_m10")
        pm1_m4 = protect_plus_trail(15, 25, 10, 30, broker_min_stop_pip=4)
        R_m4 = run_system(ts, bid, ask, r_sigs, pm1_m4, dl, "R_m4")
        results_bmin.append(dict(date=d, sample=sample_of(d),
                                   V_m10=round(sum(t.pips for t in V_m10), 2),
                                   V_m4=round(sum(t.pips for t in V_m4), 2),
                                   R_m10=round(sum(t.pips for t in R_m10), 2),
                                   R_m4=round(sum(t.pips for t in R_m4), 2)))
    bdf = pd.DataFrame(results_bmin)
    print(bdf.to_string(index=False))
    print(f"\nTotals (broker_min_stop 4p vs 10p):")
    print(f"  V_PM2 m=10: {bdf.V_m10.sum():+7.2f}   m=4: {bdf.V_m4.sum():+7.2f}   "
          f"diff: {bdf.V_m4.sum() - bdf.V_m10.sum():+6.2f}")
    print(f"  R_PM1 m=10: {bdf.R_m10.sum():+7.2f}   m=4: {bdf.R_m4.sum():+7.2f}   "
          f"diff: {bdf.R_m4.sum() - bdf.R_m10.sum():+6.2f}")

    # --- D6 Single-unit portfolio accounting ---
    print("\n=== D6 — Single-unit-equivalent portfolio (max 1 concurrent position across ALL books) ===")
    portfolio_rows = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        day_books = {b: exp_c_books[b][d] for b in ("M", "E", "C", "A", "V", "R", "S")}
        net_multi = sum(sum(t.pips for t in day_books[b]) for b in day_books)
        net_single, n_single = single_unit_portfolio(ts, bid, ask, day_books)
        n_multi = sum(len(day_books[b]) for b in day_books)
        portfolio_rows.append(dict(date=d, sample=sample_of(d),
                                     multi_books_net=round(net_multi, 2),
                                     multi_books_trades=n_multi,
                                     single_unit_net=net_single,
                                     single_unit_trades=n_single))
    pdf = pd.DataFrame(portfolio_rows)
    print(pdf.to_string(index=False))
    print(f"\nTotals:")
    print(f"  Multi-book (headline):    {pdf.multi_books_net.sum():+7.2f}  "
          f"({pdf.multi_books_trades.sum()} trades)")
    print(f"  Single-unit equivalent:   {pdf.single_unit_net.sum():+7.2f}  "
          f"({pdf.single_unit_trades.sum()} trades)")
    print(f"  Inflation (multi/single): {pdf.multi_books_net.sum()/max(1,pdf.single_unit_net.sum()):+6.2f}x")

    # --- D7 Big-day dependency ---
    print("\n=== D7 — Big-day dependency ===")
    daily_net = df.groupby("date").net.sum().sort_values(ascending=False)
    print("Days ranked by net:")
    print(daily_net.to_string())
    top3 = daily_net.head(3)
    print(f"\n  Top 3 days: {top3.sum():+.2f}")
    print(f"  Remaining 7 days: {daily_net.iloc[3:].sum():+.2f}")
    print(f"  All 10 days: {daily_net.sum():+.2f}")
    top2 = daily_net.head(2)
    print(f"\n  Top 2 days: {top2.sum():+.2f}")
    print(f"  Remaining 8 days: {daily_net.iloc[2:].sum():+.2f}")


if __name__ == "__main__":
    main()
