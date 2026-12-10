"""Evaluate the session-extreme fakeout detector on the 10 research days.

Sweep K (retreat threshold) × W (watch window) × mgmt params. Report:
  - Per-config standalone fires + P&L + per-day decomposition
  - Combined-with-M single-unit P&L (what we really care about)
  - Do fires land on days M doesn't fire?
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
from common import load_day, uk_window, NS
from entries_and_exits import tf_momentum, run_system, exit_fn_from_name
from exp_F_original_ml import manage_trade
from session_extreme_fakeout import session_extreme_fakeout_signals

RESULTS = HERE.parent / "results"

MGMT_VARIANTS = [
    ("A_15_25_10_30", dict(init_sl=15, protect_at=25, protect_lock=10, trail_pip=30)),
    ("F_15_18_10_30", dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)),
    ("B_15_15_8_25",  dict(init_sl=15, protect_at=15, protect_lock=8,  trail_pip=25)),
    ("C_12_12_6_20",  dict(init_sl=12, protect_at=12, protect_lock=6,  trail_pip=20)),
]

DETECTOR_CONFIGS = [
    # (label, retreat_pip, watch_min, warmup_min, cooldown_s, min_room_pip)
    ("K8_W10_G60",  dict(retreat_pip=8,  watch_min=10, warmup_min=60, cooldown_s=1800, min_room_pip=15)),
    ("K10_W10_G60", dict(retreat_pip=10, watch_min=10, warmup_min=60, cooldown_s=1800, min_room_pip=15)),
    ("K12_W10_G60", dict(retreat_pip=12, watch_min=10, warmup_min=60, cooldown_s=1800, min_room_pip=15)),
    ("K10_W5_G60",  dict(retreat_pip=10, watch_min=5,  warmup_min=60, cooldown_s=1800, min_room_pip=15)),
    ("K10_W15_G60", dict(retreat_pip=10, watch_min=15, warmup_min=60, cooldown_s=1800, min_room_pip=15)),
    ("K10_W10_G90", dict(retreat_pip=10, watch_min=10, warmup_min=90, cooldown_s=1800, min_room_pip=15)),
    ("K10_W10_G30", dict(retreat_pip=10, watch_min=10, warmup_min=30, cooldown_s=1800, min_room_pip=15)),
    ("K10_W10_R20", dict(retreat_pip=10, watch_min=10, warmup_min=60, cooldown_s=1800, min_room_pip=20)),
    ("K10_W10_R10", dict(retreat_pip=10, watch_min=10, warmup_min=60, cooldown_s=1800, min_room_pip=10)),
]


def stats(trades):
    if not trades: return dict(trades=0, wins=0, losses=0, net=0.0, PF=None)
    wins = [t for t in trades if t.pips > 0]; losses = [t for t in trades if t.pips < 0]
    pf = (sum(t.pips for t in wins) / -sum(t.pips for t in losses)) if losses else None
    return dict(trades=len(trades), wins=len(wins), losses=len(losses),
                 net=round(sum(t.pips for t in trades), 2),
                 PF=round(pf, 3) if pf is not None else None)


def run_detector_trades(ts, bid, ask, signals, e_ns, mgmt):
    """Convert detector signals into trades with strict single-unit."""
    trades = []
    busy = -1
    for (sig_idx, side, _, _) in signals:
        if int(ts[sig_idx]) < busy: continue
        tr = manage_trade(ts, bid, ask, sig_idx, side, e_ns, **mgmt)
        if tr is None: continue
        trades.append(tr); busy = int(tr.exit_ns)
    return trades


def main():
    # Load M for all 10 days once
    per_day_cache = {}
    m_per_day = {}
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
        M = run_system(ts, bid, ask, m_sigs, exit_fn_from_name("ratchet_30_10_20"),
                        dl, "M")
        per_day_cache[d] = (ts, bid, ask, s_ns, e_ns)
        m_per_day[d] = M

    print(f"M alone totals: " +
          f"{sum(sum(t.pips for t in trs) for trs in m_per_day.values()):+.2f} p across 10 days\n")

    # Config sweep
    sweep_rows = []
    for det_label, det_cfg in DETECTOR_CONFIGS:
        print(f"\n=== Detector {det_label}  cfg={det_cfg} ===")
        # Collect all fires across the 10 days
        all_fires = {}
        for d in TEN_DAYS:
            ts, bid, ask, s_ns, e_ns = per_day_cache[d]
            sigs = session_extreme_fakeout_signals(bid, ts, **det_cfg)
            all_fires[d] = sigs
        total_fires = sum(len(s) for s in all_fires.values())
        print(f"  Total fires across 10 days: {total_fires}")
        if total_fires == 0:
            continue

        # For each mgmt variant, build standalone + combined trades
        for m_label, mgmt in MGMT_VARIANTS:
            orig5_net_sa = 0.0; next5_net_sa = 0.0
            orig5_net_co = 0.0; next5_net_co = 0.0
            tot_trades_sa = 0; tot_trades_co = 0
            daily_rows = []
            for d in TEN_DAYS:
                ts, bid, ask, s_ns, e_ns = per_day_cache[d]
                sigs = all_fires[d]
                # Standalone
                det_trades = run_detector_trades(ts, bid, ask, sigs, e_ns, mgmt)
                det_net = sum(t.pips for t in det_trades)
                # Combined
                M = m_per_day[d]
                merged = sorted(M + det_trades, key=lambda t: t.entry_ns)
                combo = []
                busy = -1
                for t in merged:
                    if t.entry_ns < busy: continue
                    combo.append(t); busy = int(t.exit_ns)
                co_net = sum(t.pips for t in combo)
                m_net = sum(t.pips for t in M)
                daily_rows.append(dict(date=d, sample=sample_of(d),
                                         m_fires=len(M), m_net=round(m_net, 2),
                                         det_fires=len(sigs),
                                         det_trades=len(det_trades),
                                         det_net=round(det_net, 2),
                                         combo_net=round(co_net, 2),
                                         combo_delta=round(co_net - m_net, 2)))
                if sample_of(d) == "orig5":
                    orig5_net_sa += det_net; orig5_net_co += co_net
                else:
                    next5_net_sa += det_net; next5_net_co += co_net
                tot_trades_sa += len(det_trades); tot_trades_co += len(combo)

            print(f"  mgmt {m_label}: standalone trades={tot_trades_sa} "
                  f"net={orig5_net_sa+next5_net_sa:+6.2f} (orig5 {orig5_net_sa:+6.2f} / "
                  f"next5 {next5_net_sa:+6.2f})  "
                  f"COMBO delta vs M alone = "
                  f"{(orig5_net_co+next5_net_co) - sum(sum(t.pips for t in trs) for trs in m_per_day.values()):+6.2f}")

            sweep_rows.append(dict(det=det_label, mgmt=m_label,
                                     fires=total_fires,
                                     sa_trades=tot_trades_sa,
                                     sa_net=round(orig5_net_sa+next5_net_sa, 2),
                                     sa_orig5=round(orig5_net_sa, 2),
                                     sa_next5=round(next5_net_sa, 2),
                                     co_net=round(orig5_net_co+next5_net_co, 2),
                                     co_orig5=round(orig5_net_co, 2),
                                     co_next5=round(next5_net_co, 2)))

    sweep_df = pd.DataFrame(sweep_rows)
    sweep_df.to_csv(RESULTS / "session_extreme_fakeout_sweep.csv", index=False)
    print(f"\nWrote {RESULTS / 'session_extreme_fakeout_sweep.csv'}")

    # Per-day best-cell decomposition
    print("\n=== Best 3 cells by combo_net ===")
    top = sweep_df.sort_values("co_net", ascending=False).head(3)
    print(top.to_string(index=False))


if __name__ == "__main__":
    main()
