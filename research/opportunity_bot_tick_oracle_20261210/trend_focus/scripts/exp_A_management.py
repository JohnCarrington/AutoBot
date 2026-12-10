"""Experiment A — profit-protection management applied independently.

Apply each PM preset to each existing book's entries:
  M  tf_R30 entries  (currently ratchet_30_10_20)
  E  emergence entries
  V  existing ML entries
  R  session-extreme rejection entries
  S  session_v2 K1 entries

Baseline for each book is its frozen-L3 exit. Report per-preset per-book totals,
10-day split orig5 / next5, PLUS the requested metrics:
  trades, wins, losses, avg_win, avg_loss, net, profit_factor, max_mtm_dd,
  prev_losses_converted (trades that frozen lost but PM wins), runner_retention
  (fraction of PM's winning pips that came from trades held past +10).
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
from common import load_day, uk_window, PIP, NS, SLIP, Trade
from entries_and_exits import tf_momentum, run_system, trail_stop, exit_fn_from_name
from iter_i_reversal import session_extreme_rejection
from iter_k_session_direction import session_v2
from frozen_l3 import _ml_signals_frozen
from experiment2_lifecycle import emergence_signals

from management import preset, PRESETS

RESULTS = HERE.parent / "results"


def _runner_retention(trades: list[Trade]) -> float:
    """Fraction of total winning pips that came from trades booking > 10 pips."""
    wins = [t for t in trades if t.pips > 0]
    if not wins: return 0.0
    big = [t for t in wins if t.pips > 10]
    big_pips = sum(t.pips for t in big)
    total_wins = sum(t.pips for t in wins)
    return round(big_pips / total_wins, 3) if total_wins > 0 else 0.0


def stats(trades: list[Trade]) -> dict:
    if not trades:
        return dict(trades=0, wins=0, losses=0, avg_win=0.0, avg_loss=0.0,
                     winning_pips=0.0, losing_pips=0.0, net=0.0,
                     profit_factor=None, max_dd=0.0, runner_retention=0.0)
    wins = [t for t in trades if t.pips > 0]
    losses = [t for t in trades if t.pips < 0]
    win_pips = sum(t.pips for t in wins); loss_pips = sum(t.pips for t in losses)
    # max MTM DD over cumulative trade-ordered pnl
    cum = 0.0; peak = 0.0; dd = 0.0
    for t in sorted(trades, key=lambda x: x.entry_ns):
        cum += t.pips; peak = max(peak, cum); dd = max(dd, peak - cum)
    return dict(
        trades=len(trades), wins=len(wins), losses=len(losses),
        avg_win=round(win_pips / len(wins), 2) if wins else 0.0,
        avg_loss=round(loss_pips / len(losses), 2) if losses else 0.0,
        winning_pips=round(win_pips, 2), losing_pips=round(loss_pips, 2),
        net=round(win_pips + loss_pips, 2),
        profit_factor=round(win_pips / -loss_pips, 3) if losses else None,
        max_dd=round(dd, 2), runner_retention=_runner_retention(trades),
    )


def book_frozen_trades(date: str, model) -> dict:
    """Return {book: (signals, frozen_exit_fn, frozen_trades)} for this date."""
    ts, bid, ask = load_day(date)
    s_ns, e_ns = uk_window(date, 6, 20); dl = e_ns - 5 * 60 * NS
    m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
    e_sigs = emergence_signals(ts, bid, ask, s_ns, e_ns)
    v_sigs = _ml_signals_frozen(ts, bid, ask, model)
    r_sigs = session_extreme_rejection(ts, bid, ask, s_ns, e_ns,
                                         proximity_pip=1.0, rejection_pip=3.0,
                                         rejection_window_s=60, cooldown_min=15)
    s_sigs = session_v2(ts, bid, ask, date, 5, 0.5, 10)
    exits = {
        "M": exit_fn_from_name("ratchet_30_10_20"),
        "E": trail_stop(30),  # emergence baseline exit
        "V": trail_stop(30),
        "R": trail_stop(30),
        "S": trail_stop(30),
    }
    sigs = {"M": m_sigs, "E": e_sigs, "V": v_sigs, "R": r_sigs, "S": s_sigs}
    frozen_trades = {k: run_system(ts, bid, ask, sigs[k], exits[k], dl, f"{k}_frozen")
                      for k in sigs}
    return dict(ts=ts, bid=bid, ask=ask, s_ns=s_ns, e_ns=e_ns, dl=dl,
                 sigs=sigs, frozen=frozen_trades)


def main():
    import post_entry
    print("Training ML entry model (deterministic)…", flush=True)
    model = post_entry.train_entry_model(offset_s=30)

    rows = []
    recon_rows = []
    for d in TEN_DAYS:
        print(f"  [{d}] …", flush=True)
        day = book_frozen_trades(d, model)
        for book, sigs in day["sigs"].items():
            # Frozen (baseline for this book)
            fs = stats(day["frozen"][book])
            rows.append(dict(sample=sample_of(d), date=d, book=book, variant="frozen", **fs))
            # Each PM preset
            for p_name in PRESETS:
                trs = run_system(day["ts"], day["bid"], day["ask"], sigs,
                                   preset(p_name), day["dl"], f"{book}_{p_name}")
                st = stats(trs)
                st["prev_losses_converted"] = count_converted(day["frozen"][book], trs)
                rows.append(dict(sample=sample_of(d), date=d, book=book,
                                  variant=p_name, **st))
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "exp_A_management.csv", index=False)

    # Headline: per-book per-variant totals (across 10 days)
    print("\n=== Experiment A — profit-protection management ===")
    agg = df.groupby(["book", "variant"]).agg(
        trades=("trades", "sum"),
        wins=("wins", "sum"),
        losses=("losses", "sum"),
        winning_pips=("winning_pips", "sum"),
        losing_pips=("losing_pips", "sum"),
        net=("net", "sum"),
        max_dd=("max_dd", "max"),
    ).reset_index()
    agg["profit_factor"] = (agg.winning_pips / -agg.losing_pips.replace(0, 1e-9)).round(3)
    agg["net_vs_frozen"] = agg.apply(
        lambda r: round(r.net - agg[(agg.book == r.book) & (agg.variant == "frozen")].net.iloc[0], 2),
        axis=1)
    agg = agg.sort_values(["book", "net"], ascending=[True, False])
    print(agg.to_string(index=False))

    # Per-sample view for the best variant per book
    print("\n=== Best variant per book, per sample ===")
    best = agg[agg.variant != "frozen"].loc[agg[agg.variant != "frozen"].groupby("book").net.idxmax()]
    for _, row in best.iterrows():
        sub = df[(df.book == row.book) & (df.variant == row.variant)]
        orig = sub[sub["sample"] == "orig5"].net.sum()
        nxt = sub[sub["sample"] == "next5"].net.sum()
        print(f"  {row.book}: {row.variant}  orig5={orig:+.1f}  next5={nxt:+.1f}  total={orig + nxt:+.1f}  (frozen total={agg[(agg.book == row.book) & (agg.variant == 'frozen')].net.iloc[0]:+.1f})")


def count_converted(frozen: list[Trade], pm: list[Trade]) -> int:
    f_by = {t.entry_ns: t for t in frozen}
    p_by = {t.entry_ns: t for t in pm}
    conv = 0
    for ens, ft in f_by.items():
        pt = p_by.get(ens)
        if ft.pips <= 0 and pt is not None and pt.pips > 0:
            conv += 1
    return conv


if __name__ == "__main__":
    main()
