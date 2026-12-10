"""Iter K — revisit the 06/10/14/16 UK hypothesis with a persistence filter.

Original rule (session_signals()): direction at checkpoint = sign of net price
change across the preceding analysis window. Known failure: tags corrective
pullbacks as the day's direction.

Replacement candidates:
  K1  Breakout + direction: at 10 UK, check whether 08-10 window shows net move
      with path efficiency >= 0.5 AND prior-hour range >= 10p. Only fire if both.
  K2  As K1 but with net threshold 10p and PE 0.6.
  K3  Checkpoint fires in the direction of the prior 15-min net move (shorter
      window), with PE >= 0.5 requirement.

Exit: trail_R30 (same as original session_signals() tests).

Report per-day.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import DAYS, load_day, uk_window, PIP, NS, SLIP, Trade, execute
from entries_and_exits import run_system, exit_fn_from_name
from day_report import per_day_stats

RESULTS = HERE.parent / "results"


def _samples_on_5m_grid(ts, bid, start_ns, end_ns):
    grid = np.arange(start_ns, end_ns + 1, 300 * NS, dtype=np.int64)
    ix = np.searchsorted(ts, grid, side="right") - 1
    if np.any(ix < 0): return None
    gaps = grid - ts[ix]
    if np.any(gaps > 60 * NS): return None
    return bid[ix]


def _direction_pe(samples, net_pip_thresh=5, pe_min=0.5) -> int:
    if samples is None or len(samples) < 2: return 0
    net = (samples[-1] - samples[0]) / PIP
    path = float(np.abs(np.diff(samples)).sum()) / PIP + 1e-9
    pe = abs(net) / path
    if abs(net) >= net_pip_thresh and pe >= pe_min:
        return int(np.sign(net))
    return 0


def session_v2(ts, bid, ask, date: str, net_thresh=5.0, pe_min=0.5,
                prior_h_range_min=10.0):
    """K1/K2 variant: path-efficiency + prior-range requirement."""
    def stamp(h, m=0):
        return int(pd.Timestamp(f"{date} {h:02d}:{m:02d}", tz="Europe/London").value)
    checks = [
        ("06_grind",  stamp(4),  stamp(6),  stamp(10), stamp(5, 30), stamp(6)),
        ("10_london", stamp(8),  stamp(10), stamp(14), stamp(9),    stamp(10)),
        ("14_new_york", stamp(13), stamp(14), stamp(16), stamp(13, 30), stamp(14)),
        ("16_reversal", stamp(14), stamp(16), stamp(20), stamp(15, 30), stamp(16)),
    ]
    signals = []
    for name, an_start, an_end, dl, prior_start, prior_end in checks:
        a = _samples_on_5m_grid(ts, bid, an_start, an_end)
        if a is None: continue
        d = _direction_pe(a, net_thresh, pe_min)
        if d == 0: continue
        # prior-hour range filter
        prior_samples = _samples_on_5m_grid(ts, bid, prior_start, prior_end)
        if prior_samples is None: continue
        prior_range = (prior_samples.max() - prior_samples.min()) / PIP
        if prior_range < prior_h_range_min: continue
        # entry tick near an_end
        i = int(np.searchsorted(ts, an_end, side="left"))
        if i >= len(ts) or ts[i] - an_end > 60 * NS: continue
        signals.append((int(i), d))
    return signals


def main():
    variants = [
        ("K0_baseline (original session_signals)", dict(use_original=True)),
        ("K1_net5_PE0.5_range10", dict(net=5, pe=0.5, rng=10)),
        ("K2_net10_PE0.6_range10", dict(net=10, pe=0.6, rng=10)),
        ("K3_net3_PE0.5_range5",  dict(net=3,  pe=0.5, rng=5)),
    ]
    all_rows = []
    for name, cfg in variants:
        day_rows = []
        for d in DAYS:
            ts, bid, ask = load_day(d)
            s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
            if cfg.get("use_original"):
                from simple_profit_capture import session_signals, replay
                sigs = [(i, side) for (label, i, side, _dl) in session_signals(d, ts, bid, ask)]
            else:
                sigs = session_v2(ts, bid, ask, d, cfg["net"], cfg["pe"], cfg["rng"])
            trades = run_system(ts, bid, ask, sigs, exit_fn_from_name("trail_R30"), dl, name)
            stats = per_day_stats(trades)
            day_rows.append(dict(date=d, **stats, signals=len(sigs)))
        df = pd.DataFrame(day_rows); df.insert(0, "system", name)
        total = df.drop(columns=["system", "date"]).sum(numeric_only=True)
        total["max_drawdown"] = df["max_drawdown"].max()
        df_full = pd.concat([df, pd.DataFrame([{"system": name, "date": "TOTAL",
                                                   **total.to_dict()}])], ignore_index=True)
        print(f"\n=== {name} ===")
        print(df_full.to_string(index=False))
        all_rows.append(df_full)
    out = pd.concat(all_rows, ignore_index=True)
    out.to_csv(RESULTS / "iter_k_session.csv", index=False)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "v2"))
    main()
