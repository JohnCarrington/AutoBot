"""Iter L — combined execution with explicit overlapping-exposure tracking.

Independent books (no pyramid on the same system; each book runs one position at a
time):
  M   tf_R30 + ratchet_30_10_20     (momentum)
  V   ML existing + trail_R30         (current ML, a mean-reversion signal in practice)
  R   session-extreme rejection (I3: rej3p, 60s window) + trail_R30
  S   session_v2 with persistence (K1: net5 PE0.5 range10) + trail_R30

Combinations:
  L1  M + V
  L2  M + V + R
  L3  M + V + R + S

Report per-day per-system totals AND overall, plus explicit overlap-second
counting per combination (seconds where two systems hold positions concurrently).
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import DAYS, load_day, uk_window, PIP, NS, SLIP, Trade
from entries_and_exits import tf_momentum, run_system, exit_fn_from_name
from day_report import per_day_stats
from iter_i_reversal import session_extreme_rejection
from iter_k_session_direction import session_v2

ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "v2"))

RESULTS = HERE.parent / "results"


def _ml_signals_existing(ts, bid, ask, model, tau=0.5, cooldown_s=300):
    from event_sequence import extract_features_at
    day_ns = int(24 * 3_600 * 1e9); hour_ns = int(3_600 * 1e9)
    sess_start_ns = (int(ts[0]) // day_ns) * day_ns + 7 * hour_ns
    sess_start = int(np.searchsorted(ts, sess_start_ns, side="left"))
    if sess_start >= len(ts): return []
    cum_lo = np.minimum.accumulate(bid[sess_start:])
    cum_hi = np.maximum.accumulate(bid[sess_start:])
    signals = []
    last_fire_ns = -10**18
    for i in range(sess_start + 100, len(ts) - 1):
        if ts[i] - last_fire_ns < cooldown_s * int(1e9): continue
        price = bid[i]
        k = i - sess_start
        at_lo = (price - cum_lo[k]) / PIP <= 1.0
        at_hi = (cum_hi[k] - price) / PIP <= 1.0
        if not (at_lo or at_hi): continue
        feat = extract_features_at(bid, ask, ts, i, 7)
        if np.isnan(feat).any(): continue
        score = float(model.predict(feat.reshape(1, -1))[0])
        if score < tau: continue
        dir_pred = int(feat[30])
        if dir_pred == 0: dir_pred = +1 if at_lo else -1
        signals.append((int(i), dir_pred))
        last_fire_ns = int(ts[i])
    return signals


def cross_book_overlap_sec(book_a: list[Trade], book_b: list[Trade]) -> int:
    ov = 0
    for a in book_a:
        for b in book_b:
            if b.entry_ns > a.exit_ns: continue
            if a.entry_ns > b.exit_ns: continue
            lo = max(a.entry_ns, b.entry_ns); hi = min(a.exit_ns, b.exit_ns)
            if hi > lo: ov += int((hi - lo) / 1e9)
    return ov


def run_system_books(date: str, model):
    ts, bid, ask = load_day(date)
    s_ns, e_ns = uk_window(date, 6, 20); dl = e_ns - 5 * 60 * NS

    # M: tf_R30 + ratchet
    m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60)
    M = run_system(ts, bid, ask, m_sigs, exit_fn_from_name("ratchet_30_10_20"), dl, "M")
    # V: ML existing + trail30
    v_sigs = _ml_signals_existing(ts, bid, ask, model)
    V = run_system(ts, bid, ask, v_sigs, exit_fn_from_name("trail_R30"), dl, "V")
    # R: session-extreme rejection (I3 config) + trail30
    r_sigs = session_extreme_rejection(ts, bid, ask, s_ns, e_ns,
                                        proximity_pip=1.0, rejection_pip=3.0,
                                        rejection_window_s=60)
    R = run_system(ts, bid, ask, r_sigs, exit_fn_from_name("trail_R30"), dl, "R")
    # S: session_v2 K1 config
    s_sigs = session_v2(ts, bid, ask, date, net_thresh=5, pe_min=0.5, prior_h_range_min=10)
    S = run_system(ts, bid, ask, s_sigs, exit_fn_from_name("trail_R30"), dl, "S")
    return {"M": M, "V": V, "R": R, "S": S}


def combine(*books) -> list[Trade]:
    out = []
    for b in books: out.extend(b)
    out.sort(key=lambda t: t.entry_ns)
    return out


def main():
    import post_entry
    print("Training existing entry model (deterministic)…", flush=True)
    model = post_entry.train_entry_model(offset_s=30)

    combos = {
        "M_alone":  ["M"],
        "V_alone":  ["V"],
        "R_alone":  ["R"],
        "S_alone":  ["S"],
        "L1_M+V":   ["M", "V"],
        "L2_M+V+R": ["M", "V", "R"],
        "L3_M+V+R+S": ["M", "V", "R", "S"],
    }
    all_rows = []
    for name, keys in combos.items():
        day_rows = []
        for d in DAYS:
            books = run_system_books(d, model)
            combined = combine(*[books[k] for k in keys])
            stats = per_day_stats(combined)
            # overlap across books
            ov = 0
            for i in range(len(keys)):
                for j in range(i + 1, len(keys)):
                    ov += cross_book_overlap_sec(books[keys[i]], books[keys[j]])
            day_rows.append(dict(date=d, **stats, overlap_sec_between_books=ov))
        df = pd.DataFrame(day_rows); df.insert(0, "system", name)
        total = df.drop(columns=["system", "date"]).sum(numeric_only=True)
        total["max_drawdown"] = df["max_drawdown"].max()
        df_full = pd.concat([df, pd.DataFrame([{"system": name, "date": "TOTAL",
                                                   **total.to_dict()}])], ignore_index=True)
        print(f"\n=== {name} ===")
        print(df_full.to_string(index=False))
        all_rows.append(df_full)
    out = pd.concat(all_rows, ignore_index=True)
    out.to_csv(RESULTS / "iter_l_combined.csv", index=False)
    # Headline cross-system totals
    print("\n=== HEADLINE ===")
    hl = out[out["date"] == "TOTAL"][["system", "trades", "wins", "losses",
                                        "winning_pips", "losing_pips", "net",
                                        "max_drawdown"]]
    print(hl.to_string(index=False))


if __name__ == "__main__":
    main()
