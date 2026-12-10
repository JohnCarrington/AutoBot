"""Four-strategy combined evaluation — M + SEF + CB_pre + LSR_intra.

CB_pre (part 18 config, retained unchanged): compression-breakout for
  pre-London 05:00-07:00 UTC, T=10 R=8 B=3 G=3 cd=600, mgmt F.
LSR_intra (new intraday detector): C30_R15_K4_W15 recognition cell, mgmt I.

All signals processed by the common chronological execution engine under
strict single-unit. Displacement accounting against the +400.7 baseline
(M + SEF + CB_pre only).

Writes:
  results/four_strategy_daily.csv
  results/four_strategy_trades.csv
  results/four_strategy_displacement.csv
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

from common_10d import TEN_DAYS, sample_of
from common import load_day, uk_window, NS, execute
from entries_and_exits import tf_momentum, exit_fn_from_name
from exp_F_original_ml import manage_trade
from session_extreme_fakeout import session_extreme_fakeout_signals
from compression_breakout_multi import compression_breakout_multi_signals
from local_swing_reversal import local_swing_reversal_signals
from common_execution_engine import run_common_engine_tracked

RESULTS = HERE.parent / "results"

M_EXIT = exit_fn_from_name("ratchet_30_10_20")
SEF_MGMT   = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)
CBPRE_MGMT = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)
LSR_MGMT   = dict(init_sl=18, protect_at=20, protect_lock=10, trail_pip=35)   # profile I
SEF_CFG = dict(retreat_pip=8, watch_min=10, warmup_min=60, cooldown_s=1800, min_room_pip=15)
CBPRE_CFG = dict(compress_min=10, compress_rng_pip=8, break_pip=3, break_gap_min=3,
                  cooldown_s=600,
                  hours_start_a=5, hours_end_a=7,
                  hours_start_b=5, hours_end_b=5)
LSR_CFG   = dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
                  watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                  hours_start=7, hours_end=18)


def m_exe(ts, bid, ask, idx, side, dl):
    return execute(ts, bid, ask, idx, side, dl, M_EXIT, system="M")


def make_mgmt_exe(mgmt, source):
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade(ts, bid, ask, idx, side, dl, **mgmt)
        if tr is not None:
            tr.opened_by = source
        return tr
    return _exe


def tag_signals(signals, admitted, skipped):
    skip_set = {(s["sig_ns"], s["source"], s["side"]) for s in skipped}
    out = []
    sig_sorted = sorted(signals, key=lambda s: s[0])
    admit_iter = iter(admitted)
    nxt = next(admit_iter, None)
    for (sig_ns, sig_idx, source, side, _exe) in sig_sorted:
        if (sig_ns, source, side) in skip_set:
            out.append(dict(sig_ns=sig_ns, source=source, side=side,
                              status="skipped", pips=None))
        else:
            if nxt is None:
                out.append(dict(sig_ns=sig_ns, source=source, side=side,
                                  status="skipped", pips=None))
            else:
                out.append(dict(sig_ns=sig_ns, source=source, side=side,
                                  status="admitted", pips=nxt.trade.pips))
                nxt = next(admit_iter, None)
    return out


def main():
    rows = []; trade_rows = []; displacement_rows = []
    grand = dict(three=0.0, four=0.0, lsr_own=0.0,
                  lsr_raw=0, lsr_admitted=0, lsr_blocked=0,
                  m_disp=0, sef_disp=0, cbpre_disp=0,
                  disp_win=0.0, disp_loss=0.0)

    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS

        # Raw signal lists
        sigs = []
        for (si, sd) in tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30):
            sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe))
        sef_exe = make_mgmt_exe(SEF_MGMT, "SEF")
        for (si, sd, _, _) in session_extreme_fakeout_signals(bid, ts, **SEF_CFG):
            sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe))
        cbpre_exe = make_mgmt_exe(CBPRE_MGMT, "CB_pre")
        for (si, sd, _, _) in compression_breakout_multi_signals(bid, ts, **CBPRE_CFG):
            sigs.append((int(ts[si]), int(si), "CB_pre", int(sd), cbpre_exe))
        lsr_exe = make_mgmt_exe(LSR_MGMT, "LSR")
        lsr_raw = local_swing_reversal_signals(bid, ts, **LSR_CFG)
        for (si, sd, _, _) in lsr_raw:
            sigs.append((int(ts[si]), int(si), "LSR", int(sd), lsr_exe))

        # Three-strategy baseline (no LSR)
        three_signals = [s for s in sigs if s[2] != "LSR"]
        three_ex, three_skip = run_common_engine_tracked(three_signals, ts, bid, ask, dl)
        # Four-strategy full
        four_ex, four_skip = run_common_engine_tracked(sigs, ts, bid, ask, dl)

        three_tagged = tag_signals(three_signals, three_ex, three_skip)
        four_tagged = tag_signals(sigs, four_ex, four_skip)

        three_adm = {(r["sig_ns"], r["source"], r["side"]): r["pips"]
                       for r in three_tagged if r["status"] == "admitted"}
        four_adm = {(r["sig_ns"], r["source"], r["side"]): r["pips"]
                      for r in four_tagged if r["status"] == "admitted"}

        day_m = day_sef = day_cbpre = 0
        day_disp_win = 0.0; day_disp_loss = 0.0
        for k, pips in three_adm.items():
            if k[1] == "LSR": continue
            if k not in four_adm:
                side_s = "LONG" if k[2] == 1 else "SHORT"
                displacement_rows.append(dict(
                    date=d, sample=sample_of(d),
                    sig_time=pd.Timestamp(k[0], unit="ns", tz="UTC").strftime("%H:%M:%S"),
                    source=k[1], side=side_s, baseline_pips=pips))
                if k[1] == "M": day_m += 1
                elif k[1] == "SEF": day_sef += 1
                else: day_cbpre += 1
                if pips > 0: day_disp_win += pips
                else: day_disp_loss += pips

        def nby(ex, src):
            return round(sum(e.trade.pips for e in ex if e.source == src), 2)

        three_net = round(sum(e.trade.pips for e in three_ex), 2)
        four_net = round(sum(e.trade.pips for e in four_ex), 2)

        lsr_adm = sum(1 for e in four_ex if e.source == "LSR")
        row = dict(
            date=d, sample=sample_of(d),
            three_M=nby(three_ex, "M"), three_SEF=nby(three_ex, "SEF"),
            three_CBpre=nby(three_ex, "CB_pre"), three_total=three_net,
            four_M=nby(four_ex, "M"), four_SEF=nby(four_ex, "SEF"),
            four_CBpre=nby(four_ex, "CB_pre"), four_LSR=nby(four_ex, "LSR"),
            four_total=four_net,
            delta=round(four_net - three_net, 2),
            lsr_raw=len(lsr_raw),
            lsr_admitted=lsr_adm,
            lsr_blocked=len(lsr_raw) - lsr_adm,
            m_displaced=day_m, sef_displaced=day_sef,
            cbpre_displaced=day_cbpre,
            disp_win_pips=round(day_disp_win, 2),
            disp_loss_pips=round(day_disp_loss, 2),
        )
        rows.append(row)

        for e in four_ex:
            trade_rows.append(dict(date=d, sample=sample_of(d),
                                     source=e.source, side=e.trade.side,
                                     entry_ns=e.trade.entry_ns, exit_ns=e.trade.exit_ns,
                                     pips=e.trade.pips, reason=e.trade.reason))

        grand["three"] += three_net; grand["four"] += four_net
        grand["lsr_own"] += nby(four_ex, "LSR")
        grand["lsr_raw"] += len(lsr_raw); grand["lsr_admitted"] += lsr_adm
        grand["lsr_blocked"] += (len(lsr_raw) - lsr_adm)
        grand["m_disp"] += day_m; grand["sef_disp"] += day_sef; grand["cbpre_disp"] += day_cbpre
        grand["disp_win"] += day_disp_win; grand["disp_loss"] += day_disp_loss

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "four_strategy_daily.csv", index=False)
    pd.DataFrame(trade_rows).to_csv(RESULTS / "four_strategy_trades.csv", index=False)
    pd.DataFrame(displacement_rows).to_csv(RESULTS / "four_strategy_displacement.csv", index=False)

    print("\n=== Per-day result ===")
    print_cols = ["date", "sample",
                   "three_total", "four_M", "four_SEF", "four_CBpre", "four_LSR",
                   "four_total", "delta",
                   "lsr_raw", "lsr_admitted",
                   "m_displaced", "sef_displaced", "cbpre_displaced",
                   "disp_win_pips", "disp_loss_pips"]
    print(df[print_cols].to_string(index=False))

    print("\n=== Totals ===")
    print(f"  Baseline 3-strategy (M+SEF+CB_pre):   {grand['three']:+8.2f}")
    print(f"  Full 4-strategy (M+SEF+CB_pre+LSR):   {grand['four']:+8.2f}")
    print(f"  Delta vs part-18 baseline:            {grand['four']-grand['three']:+8.2f}")
    print(f"\n  LSR own net:                          {grand['lsr_own']:+8.2f}")
    print(f"  LSR raw fires:    {grand['lsr_raw']}")
    print(f"  LSR admitted:     {grand['lsr_admitted']}")
    print(f"  LSR blocked:      {grand['lsr_blocked']}")
    print(f"\n  M signals displaced:      {grand['m_disp']}")
    print(f"  SEF signals displaced:    {grand['sef_disp']}")
    print(f"  CB_pre signals displaced: {grand['cbpre_disp']}")
    print(f"  Displaced trades that were WINNERS: {grand['disp_win']:+.2f}")
    print(f"  Displaced trades that were LOSERS:  {grand['disp_loss']:+.2f}")
    print(f"  Net displacement value: {grand['disp_win'] + grand['disp_loss']:+.2f}")

    # Per-sample totals
    print("\n=== Per-sample ===")
    for samp in ("orig5", "next5"):
        sub = df[df["sample"] == samp]
        print(f"  {samp}: three_total={sub.three_total.sum():+6.2f}  "
              f"four_total={sub.four_total.sum():+6.2f}  "
              f"delta={sub.four_total.sum() - sub.three_total.sum():+6.2f}")


if __name__ == "__main__":
    main()
