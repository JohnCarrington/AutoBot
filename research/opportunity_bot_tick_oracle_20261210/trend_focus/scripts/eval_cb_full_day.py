"""Three-strategy evaluation with CB running the FULL trading day
(05:00-18:00 UTC). Common chronological execution engine, strict single-unit,
no retrospective window identification.

Also builds the displacement diagnostic:
  A baseline-admitted M/SEF trade is "displaced" by CB when the SAME sig_ns
  (source, side) that was admitted in the M+SEF baseline is NOT admitted in
  the full M+SEF+CB run because CB's position was holding the single-unit
  slot.

Report columns per day:
  CB fires total / admitted / blocked
  M/SEF signals displaced: count and their baseline pips (positive = CB cost
    us a winner, negative = CB saved us from a loser)
  Full-book per-source nets

Writes:
  results/cb_full_day_daily.csv
  results/cb_full_day_trades.csv
  results/cb_full_day_displacement.csv  (per-signal admission diff)
"""
from __future__ import annotations
import sys
from pathlib import Path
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
from common_execution_engine import run_common_engine_tracked

RESULTS = HERE.parent / "results"
M_EXIT = exit_fn_from_name("ratchet_30_10_20")
SEF_MGMT = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)
CB_MGMT  = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)
SEF_CFG = dict(retreat_pip=8, watch_min=10, warmup_min=60, cooldown_s=1800, min_room_pip=15)

# CB config: EXISTING recognition parameters, widened hours to full trading day.
# Dual-window spans 05:00-18:00 by setting window A = full range.
CB_CFG  = dict(compress_min=10, compress_rng_pip=8, break_pip=3, break_gap_min=3,
                cooldown_s=600,
                hours_start_a=5, hours_end_a=18,
                hours_start_b=5, hours_end_b=5)   # second window disabled


def m_exe(ts, bid, ask, idx, side, dl):
    return execute(ts, bid, ask, idx, side, dl, M_EXIT, system="M")


def make_mgmt_exe(mgmt, source):
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade(ts, bid, ask, idx, side, dl, **mgmt)
        if tr is not None:
            tr.opened_by = source
        return tr
    return _exe


def session_slot(ns):
    """Classify a sig_ns to a London-style slot for the uncontested-window audit."""
    h = pd.Timestamp(ns, unit="ns", tz="UTC").hour
    if h < 7: return "pre_London_5-7"
    if h < 11: return "London_morning_7-11"
    if h < 13: return "London_NY_overlap_11-13"
    if h < 16: return "NY_13-16"
    return "late_NY_16-18"


def main():
    rows = []
    trade_rows = []
    displacement_rows = []
    cb_signal_rows = []

    grand = dict(bl=0.0, full=0.0, cb_own=0.0,
                  cb_raw=0, cb_admitted=0, cb_blocked=0,
                  m_displaced=0, sef_displaced=0,
                  displaced_winners_pips=0.0, displaced_losers_pips=0.0)

    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS

        # Build signals
        m_sigs_raw = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
        sef_sigs_raw = session_extreme_fakeout_signals(bid, ts, **SEF_CFG)
        cb_sigs_raw = compression_breakout_multi_signals(bid, ts, **CB_CFG)

        sef_exe = make_mgmt_exe(SEF_MGMT, "SEF")
        cb_exe  = make_mgmt_exe(CB_MGMT, "CB")

        all_sigs = []
        for (si, sd) in m_sigs_raw:
            all_sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe))
        for (si, sd, _, _) in sef_sigs_raw:
            all_sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe))
        for (si, sd, _, _) in cb_sigs_raw:
            all_sigs.append((int(ts[si]), int(si), "CB", int(sd), cb_exe))

        # Baseline: M + SEF only
        bl_signals = [s for s in all_sigs if s[2] != "CB"]
        bl_ex, bl_skip = run_common_engine_tracked(bl_signals, ts, bid, ask, dl)
        # Full: all three
        full_ex, full_skip = run_common_engine_tracked(all_sigs, ts, bid, ask, dl)

        # Build admitted-signal sets (keyed by (sig_ns, source, side))
        bl_admitted = {(e.trade.entry_ns if hasattr(e.trade, "entry_ns") else None,
                         e.source) for e in bl_ex}
        # Easier: key by exact sig_ns match from the signal tuple
        # Rebuild admit sets using sig_ns from the executed order
        # The common engine processes in sig_ns order; the entry_ns == ts[sig_idx+DELAY]
        # So we need to track sig_ns before admission. Rework:

        # Re-run tracked to extract sig_ns of admitted trades (they come out in admit order)
        # We need to tag each ExecutedTrade with sig_ns. Since engine sorts input
        # and admits chronologically, admitted trades correspond to some SUBSET of
        # the input signals. We re-derive by walking signals in order and matching
        # entry_ns against admitted trades.

        def tag_signals(signals, admitted, skipped):
            # Returns list of (sig_ns, source, side, status, pips_or_none)
            # status in {"admitted", "skipped"}
            sig_sorted = sorted(signals, key=lambda s: s[0])
            admitted_iter = iter(admitted)
            next_adm = next(admitted_iter, None)
            # skipped is already a list of dicts with sig_ns
            skip_set = {(s["sig_ns"], s["source"], s["side"]) for s in skipped}
            out = []
            busy_until = -1
            for (sig_ns, sig_idx, source, side, _exe) in sig_sorted:
                if (sig_ns, source, side) in skip_set:
                    out.append(dict(sig_ns=sig_ns, source=source, side=side,
                                      status="skipped", pips=None))
                    continue
                # Must be admitted
                if next_adm is None:
                    out.append(dict(sig_ns=sig_ns, source=source, side=side,
                                      status="skipped", pips=None))
                    continue
                out.append(dict(sig_ns=sig_ns, source=source, side=side,
                                  status="admitted", pips=next_adm.trade.pips))
                next_adm = next(admitted_iter, None)
            return out

        bl_tagged = tag_signals(bl_signals, bl_ex, bl_skip)
        full_tagged = tag_signals(all_sigs, full_ex, full_skip)

        # Displacement: M/SEF signals admitted in baseline but SKIPPED in full
        bl_adm_set = {(r["sig_ns"], r["source"], r["side"]): r["pips"]
                       for r in bl_tagged if r["status"] == "admitted"}
        full_adm_set = {(r["sig_ns"], r["source"], r["side"]): r["pips"]
                         for r in full_tagged if r["status"] == "admitted"}

        day_m_displaced = 0; day_sef_displaced = 0
        day_disp_winners = 0.0; day_disp_losers = 0.0
        for k, bl_pips in bl_adm_set.items():
            if k[1] == "CB": continue
            if k not in full_adm_set:
                side_str = "LONG" if k[2] == 1 else "SHORT"
                displacement_rows.append(dict(
                    date=d, sample=sample_of(d),
                    sig_time=pd.Timestamp(k[0], unit="ns", tz="UTC").isoformat(),
                    source=k[1], side=side_str,
                    baseline_pips=bl_pips,
                    slot=session_slot(k[0])))
                if k[1] == "M": day_m_displaced += 1
                else: day_sef_displaced += 1
                if bl_pips > 0: day_disp_winners += bl_pips
                else: day_disp_losers += bl_pips

        # Full-book sources
        def net_src(ex, src):
            return round(sum(e.trade.pips for e in ex if e.source == src), 2)

        cb_admit = sum(1 for e in full_ex if e.source == "CB")
        cb_raw = len(cb_sigs_raw)
        cb_blocked = cb_raw - cb_admit

        # CB signal attribution
        full_cb_status = [(r["sig_ns"], r["side"], r["status"], r["pips"])
                           for r in full_tagged if r["source"] == "CB"]
        for (sns, sd, st, pp) in full_cb_status:
            cb_signal_rows.append(dict(
                date=d, sample=sample_of(d),
                sig_time=pd.Timestamp(sns, unit="ns", tz="UTC").isoformat(),
                side="LONG" if sd == 1 else "SHORT",
                status=st, pips=pp,
                slot=session_slot(sns)))

        bl_net = round(sum(e.trade.pips for e in bl_ex), 2)
        full_net = round(sum(e.trade.pips for e in full_ex), 2)
        rows.append(dict(
            date=d, sample=sample_of(d),
            bl_M_trades=sum(1 for e in bl_ex if e.source == "M"),
            bl_SEF_trades=sum(1 for e in bl_ex if e.source == "SEF"),
            bl_M_net=net_src(bl_ex, "M"),
            bl_SEF_net=net_src(bl_ex, "SEF"),
            bl_total=bl_net,
            full_M_trades=sum(1 for e in full_ex if e.source == "M"),
            full_SEF_trades=sum(1 for e in full_ex if e.source == "SEF"),
            full_CB_trades=cb_admit,
            full_M_net=net_src(full_ex, "M"),
            full_SEF_net=net_src(full_ex, "SEF"),
            full_CB_net=net_src(full_ex, "CB"),
            full_total=full_net,
            delta=round(full_net - bl_net, 2),
            cb_raw_fires=cb_raw,
            cb_admitted=cb_admit,
            cb_blocked=cb_blocked,
            m_displaced=day_m_displaced,
            sef_displaced=day_sef_displaced,
            displaced_winners_pips=round(day_disp_winners, 2),
            displaced_losers_pips=round(day_disp_losers, 2),
        ))

        for e in full_ex:
            trade_rows.append(dict(
                date=d, sample=sample_of(d), source=e.source, side=e.trade.side,
                entry_ns=e.trade.entry_ns, exit_ns=e.trade.exit_ns,
                pips=e.trade.pips, reason=e.trade.reason,
                slot=session_slot(e.trade.entry_ns)))

        grand["bl"] += bl_net; grand["full"] += full_net
        grand["cb_own"] += net_src(full_ex, "CB")
        grand["cb_raw"] += cb_raw; grand["cb_admitted"] += cb_admit; grand["cb_blocked"] += cb_blocked
        grand["m_displaced"] += day_m_displaced
        grand["sef_displaced"] += day_sef_displaced
        grand["displaced_winners_pips"] += day_disp_winners
        grand["displaced_losers_pips"] += day_disp_losers

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "cb_full_day_daily.csv", index=False)
    pd.DataFrame(trade_rows).to_csv(RESULTS / "cb_full_day_trades.csv", index=False)
    pd.DataFrame(displacement_rows).to_csv(RESULTS / "cb_full_day_displacement.csv", index=False)
    pd.DataFrame(cb_signal_rows).to_csv(RESULTS / "cb_full_day_cb_signals.csv", index=False)

    print("\n=== Per-day result ===")
    print_cols = ["date", "sample",
                   "bl_total", "full_M_net", "full_SEF_net", "full_CB_net",
                   "full_total", "delta",
                   "cb_raw_fires", "cb_admitted", "cb_blocked",
                   "m_displaced", "sef_displaced",
                   "displaced_winners_pips", "displaced_losers_pips"]
    print(df[print_cols].to_string(index=False))

    print("\n=== Totals ===")
    print(f"  Baseline M+SEF (common engine):           {grand['bl']:+8.2f}")
    print(f"  Full M+SEF+CB (CB full-day, common engine): {grand['full']:+8.2f}")
    print(f"  Delta vs baseline:                        {grand['full']-grand['bl']:+8.2f}")
    print(f"  Delta vs part-18 pre-London-only (+400.7): {grand['full']-400.7:+8.2f}")
    print(f"\n  CB own net:                               {grand['cb_own']:+8.2f}")
    print(f"  CB raw fires:          {grand['cb_raw']}")
    print(f"  CB admitted:           {grand['cb_admitted']}")
    print(f"  CB blocked:            {grand['cb_blocked']}")
    print(f"\n  M signals displaced by CB:  {grand['m_displaced']}")
    print(f"  SEF signals displaced by CB: {grand['sef_displaced']}")
    print(f"  Displaced trades that were WINNERS: {grand['displaced_winners_pips']:+.2f} pips")
    print(f"  Displaced trades that were LOSERS:  {grand['displaced_losers_pips']:+.2f} pips")
    print(f"  Net displacement value (winners + losers): "
          f"{grand['displaced_winners_pips'] + grand['displaced_losers_pips']:+.2f} pips")

    print("\n=== CB signals by slot (admitted vs skipped) ===")
    cb_sig_df = pd.DataFrame(cb_signal_rows)
    if len(cb_sig_df):
        pivot = cb_sig_df.pivot_table(index="slot", columns="status",
                                         values="sig_time", aggfunc="count",
                                         fill_value=0)
        print(pivot.to_string())
        # Admitted CB pips by slot
        admitted = cb_sig_df[cb_sig_df.status == "admitted"]
        if len(admitted):
            print("\n=== Admitted CB P&L by slot ===")
            print(admitted.groupby("slot")["pips"].agg(["count", "sum", "mean"]).to_string())


if __name__ == "__main__":
    main()
