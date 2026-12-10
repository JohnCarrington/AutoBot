"""Experiment F — recover the original ML event-sequence recognition.

Call the original entry classifier (post_entry.train_entry_model) WITHOUT the
at-session-extreme location gate. The V implementation (frozen L3) wrapped the
classifier with `at_lo or at_hi` which forces mean-reversion-at-extreme behaviour.
Dropping that gate restores the classifier's native tick-by-tick recognition.

Direction source: feat[30] ("dir_predicted"), which is +1 when recent down events
dominate (expect long), -1 when up events dominate (expect short), 0 when balanced.
Signals with dir_predicted=0 are DROPPED (no fallback — the at-extreme fallback
only made sense with the gate).

Signal cadence: cooldown = 300 s (same as V).
Threshold: tau = 0.5 (same as V).

Trade management (new):
  - Initial SL: 15 pips (cut losers early).
  - Protect at pnl >= 25 → move stop to entry + 10 pips. Stop never moves
    backward. Broker min stop = 4 pips.
  - Trail at 30 pips (lets runners run).
  - Allow SUCCESSIVE directional trades: no state filter between trades. After
    one exits, the next ML signal fires regardless of direction.
  - Single-unit exposure: one open position at a time.

Reports:
  - Recognition-only report: locations and directions of all ML fires per day,
    alongside the zig-zag legs (20p threshold) that actually occurred.
  - Trading report: per-day net, profit factor, drawdown.
  - Comparison to M alone and the Trend 1U lifecycle (from part 13).
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from dataclasses import dataclass, field

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "oos_transfer" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "v2"))

from common_10d import TEN_DAYS, IN_SAMPLE, OOS, sample_of
from common import load_day, uk_window, PIP, NS, SLIP
from entries_and_exits import tf_momentum, run_system, exit_fn_from_name
from event_sequence import extract_features_at
from single_unit_engine import Trade

RESULTS = HERE.parent / "results"
WEAK_DAYS = ["2025-07-01", "2025-07-07", "2025-08-15", "2025-08-14",
             "2026-01-12", "2026-03-04", "2025-09-29"]


def ml_native_signals(ts, bid, ask, model, tau=0.5, cooldown_s=300,
                      session_start_h=7):
    """Call the entry classifier at every tick inside the session window; emit
    (idx, side, score) tuples when score >= tau and dir_predicted != 0.
    No location gate, no price-at-extreme filter."""
    day_ns = int(24 * 3_600 * 1e9); hour_ns = int(3_600 * 1e9)
    sess_start_ns = (int(ts[0]) // day_ns) * day_ns + session_start_h * hour_ns
    sess_start = int(np.searchsorted(ts, sess_start_ns, side="left"))
    if sess_start >= len(ts): return []
    signals = []
    last_fire_ns = -10**18
    for i in range(sess_start + 100, len(ts) - 1):
        if ts[i] - last_fire_ns < cooldown_s * int(1e9): continue
        feat = extract_features_at(bid, ask, ts, i, session_start_h)
        if np.isnan(feat).any(): continue
        dir_predicted = int(feat[30])
        if dir_predicted == 0: continue       # no direction read -> skip
        score = float(model.predict(feat.reshape(1, -1))[0])
        if score < tau: continue
        signals.append((int(i), dir_predicted, score))
        last_fire_ns = int(ts[i])
    return signals


@dataclass
class OpenTrade:
    side: int
    entry_idx: int
    entry_ns: int
    entry_px: float
    stop_px: float
    peak_px: float
    peak_ns: int
    protected: bool = False
    opened_by: str = "ML"


def manage_trade(ts, bid, ask, entry_idx: int, side: int, deadline_ns: int,
                  init_sl=15, protect_at=25, protect_lock=10, trail_pip=30,
                  broker_min_stop=4, delay=2) -> Trade | None:
    """Single-trade management: cut losers at init_sl, protect +10 when pnl>=protect_at,
    trail at trail_pip, exit at deadline."""
    if entry_idx + delay >= len(ts): return None
    e = entry_idx + delay
    if ts[e] >= deadline_ns: return None
    entry_px = float(ask[e] if side == +1 else bid[e])
    peak_px = float(bid[e])
    peak_ns = int(ts[e])
    stop_px = (entry_px - init_sl * PIP) if side == +1 else (entry_px + init_sl * PIP)
    protected = False
    for i in range(e + 1, len(ts)):
        if ts[i] >= deadline_ns:
            exit_idx = i - 1; reason = "deadline"
            exit_px = float(bid[exit_idx] if side == +1 else ask[exit_idx])
            pips = ((exit_px - entry_px) / PIP if side == +1
                    else (entry_px - exit_px) / PIP) - SLIP
            return Trade(opened_by="ML", reinforcements=[],
                          side="LONG" if side == +1 else "SHORT",
                          entry_ns=int(ts[e]), entry_px=entry_px,
                          exit_ns=int(ts[exit_idx]), exit_px=exit_px,
                          pips=round(pips, 2), reason=reason)
        if side == +1 and bid[i] > peak_px:
            peak_px = float(bid[i]); peak_ns = int(ts[i])
        if side == -1 and bid[i] < peak_px:
            peak_px = float(bid[i]); peak_ns = int(ts[i])
        if side == +1:
            pnl = (bid[i] - entry_px) / PIP
        else:
            pnl = (entry_px - ask[i]) / PIP
        # Activate protection
        if not protected and pnl >= protect_at:
            if pnl - protect_lock >= broker_min_stop:
                protected = True
                stop_px = (entry_px + protect_lock * PIP) if side == +1 \
                         else (entry_px - protect_lock * PIP)
        # Exit checks
        exit_reason = None; exit_px_raw = None
        if not protected:
            if pnl <= -init_sl:
                exit_reason = "initial_stop"
                exit_px_raw = float(bid[i] if side == +1 else ask[i])
        else:
            if side == +1 and bid[i] <= stop_px:
                exit_reason = "protect_hit"; exit_px_raw = float(bid[i])
            elif side == -1 and ask[i] >= stop_px:
                exit_reason = "protect_hit"; exit_px_raw = float(ask[i])
        if exit_reason is None:
            if side == +1:
                dd = (peak_px - bid[i]) / PIP
                if dd >= trail_pip:
                    exit_reason = "trail_hit"; exit_px_raw = float(bid[i])
            else:
                surge = (ask[i] - peak_px) / PIP
                if surge >= trail_pip:
                    exit_reason = "trail_hit"; exit_px_raw = float(ask[i])
        if exit_reason is not None:
            x_idx = min(i + delay, len(ts) - 1)
            exit_px = float(bid[x_idx] if side == +1 else ask[x_idx])
            pips = ((exit_px - entry_px) / PIP if side == +1
                    else (entry_px - exit_px) / PIP) - SLIP
            return Trade(opened_by="ML", reinforcements=[],
                          side="LONG" if side == +1 else "SHORT",
                          entry_ns=int(ts[e]), entry_px=entry_px,
                          exit_ns=int(ts[x_idx]), exit_px=exit_px,
                          pips=round(pips, 2), reason=exit_reason)
    # Ran off end of tick stream
    last = len(ts) - 1
    exit_px = float(bid[last] if side == +1 else ask[last])
    pips = ((exit_px - entry_px) / PIP if side == +1
            else (entry_px - exit_px) / PIP) - SLIP
    return Trade(opened_by="ML", reinforcements=[],
                  side="LONG" if side == +1 else "SHORT",
                  entry_ns=int(ts[e]), entry_px=entry_px,
                  exit_ns=int(ts[last]), exit_px=exit_px,
                  pips=round(pips, 2), reason="end-of-ticks")


def zigzag_legs(bid, ts, s_ns, e_ns, min_pip=20):
    """Return list of (start_ns, end_ns, direction, pips) for zig-zag swings
    of magnitude >= min_pip within the window."""
    m = (ts >= s_ns) & (ts <= e_ns)
    if not m.any(): return []
    b = bid[m]; t = ts[m]
    swings = []
    last_pivot = 0; dir_ = 0
    idx_hi = 0; idx_lo = 0
    for i in range(1, len(b)):
        if b[i] > b[idx_hi]: idx_hi = i
        if b[i] < b[idx_lo]: idx_lo = i
        if dir_ == 0:
            if (b[idx_hi] - b[idx_lo]) / PIP >= min_pip:
                if idx_lo < idx_hi:
                    swings.append((int(t[idx_lo]), int(t[idx_hi]), +1,
                                    round((b[idx_hi] - b[idx_lo]) / PIP, 2)))
                    last_pivot = idx_hi; dir_ = -1; idx_lo = idx_hi
                else:
                    swings.append((int(t[idx_hi]), int(t[idx_lo]), -1,
                                    round((b[idx_hi] - b[idx_lo]) / PIP, 2)))
                    last_pivot = idx_lo; dir_ = +1; idx_hi = idx_lo
        elif dir_ == -1:
            if (b[last_pivot] - b[i]) / PIP >= min_pip:
                idx_lo_sw = int(last_pivot + np.argmin(b[last_pivot:i + 1]))
                swings.append((int(t[last_pivot]), int(t[idx_lo_sw]), -1,
                                round((b[last_pivot] - b[idx_lo_sw]) / PIP, 2)))
                last_pivot = idx_lo_sw; dir_ = +1; idx_hi = idx_lo_sw
        else:
            if (b[i] - b[last_pivot]) / PIP >= min_pip:
                idx_hi_sw = int(last_pivot + np.argmax(b[last_pivot:i + 1]))
                swings.append((int(t[last_pivot]), int(t[idx_hi_sw]), +1,
                                round((b[idx_hi_sw] - b[last_pivot]) / PIP, 2)))
                last_pivot = idx_hi_sw; dir_ = -1; idx_lo = idx_hi_sw
    return swings


def run_ml_native_single_unit(ts, bid, ask, model, s_ns, e_ns) -> list[Trade]:
    """Native ML recognition + revised management + successive directional trades
    + single-unit exposure."""
    signals = ml_native_signals(ts, bid, ask, model, tau=0.5, cooldown_s=300)
    trades = []
    busy_until = -1
    for (sig_idx, side, score) in signals:
        if int(ts[sig_idx]) < busy_until: continue
        tr = manage_trade(ts, bid, ask, sig_idx, side, e_ns)
        if tr is None: continue
        trades.append(tr)
        busy_until = int(tr.exit_ns)
    return trades


def recognition_quality(signals, bid, ts, ask, forward_min=60, threshold_pip=20):
    """For each ML fire, look forward up to `forward_min` minutes. Compute the
    forward MFE and MAE on bid; the 'leg direction' is the sign of whichever
    reaches `threshold_pip` first. Returns per-signal alignment stats."""
    rows = []
    for (sig_idx, side, score) in signals:
        sig_ts = int(ts[sig_idx])
        end_ns = sig_ts + forward_min * 60 * NS
        # Scan forward
        max_up = 0.0; max_down = 0.0
        hit_dir = 0
        start_px = bid[sig_idx]
        for k in range(sig_idx + 1, len(ts)):
            if ts[k] > end_ns: break
            up = (bid[k] - start_px) / PIP
            down = (start_px - bid[k]) / PIP
            if up > max_up: max_up = up
            if down > max_down: max_down = down
            if max_up >= threshold_pip and hit_dir == 0:
                hit_dir = +1; break
            if max_down >= threshold_pip and hit_dir == 0:
                hit_dir = -1; break
        aligned = (hit_dir == side) if hit_dir != 0 else None
        rows.append(dict(sig_ts=sig_ts, ml_side=side, score=score,
                          hit_dir=hit_dir, max_up=round(max_up, 1),
                          max_down=round(max_down, 1),
                          aligned=aligned))
    return rows


def main():
    import post_entry
    print("Training ML entry model (deterministic)…", flush=True)
    model = post_entry.train_entry_model(offset_s=30)

    recognition_rows = []
    trade_rows = []
    all_trades = {d: [] for d in TEN_DAYS}
    m_alone = {d: [] for d in TEN_DAYS}

    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS

        # Zig-zag legs (for reporting)
        legs_20 = zigzag_legs(bid, ts, s_ns, e_ns, min_pip=20)

        # ML signals (native, no gate)
        signals = ml_native_signals(ts, bid, ask, model, tau=0.5, cooldown_s=300)
        rec = recognition_quality(signals, bid, ts, ask, forward_min=60, threshold_pip=20)
        for r in rec:
            recognition_rows.append(dict(date=d, sample=sample_of(d), **r))

        # Managed trades (revised management)
        trades = run_ml_native_single_unit(ts, bid, ask, model, s_ns, e_ns)
        all_trades[d] = trades
        for t in trades:
            trade_rows.append(dict(date=d, sample=sample_of(d),
                                     side=t.side, entry_ns=t.entry_ns,
                                     exit_ns=t.exit_ns, pips=t.pips, reason=t.reason))

        # M alone for reference
        m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
        from entries_and_exits import run_system
        M = run_system(ts, bid, ask, m_sigs, exit_fn_from_name("ratchet_30_10_20"),
                        dl, "M")
        m_alone[d] = M

    pd.DataFrame(recognition_rows).to_csv(RESULTS / "exp_F_recognition.csv", index=False)
    pd.DataFrame(trade_rows).to_csv(RESULTS / "exp_F_trades.csv", index=False)

    # Recognition-only summary
    print("\n=== Recognition-only summary (ML signals vs 20p zig-zag legs) ===")
    recdf = pd.DataFrame(recognition_rows)
    # Hits where hit_dir != 0 (a 20p move happened within 60 min)
    hit_only = recdf[recdf.hit_dir != 0]
    agg = hit_only.groupby("sample").agg(
        n_signals=("sig_ts", "count"),
        aligned=("aligned", "sum"),
    )
    agg["aligned_pct"] = (agg.aligned.astype(float) / agg.n_signals * 100).apply(lambda x: round(float(x), 1))
    # Score distribution for diagnostics
    score_dist = recdf.groupby("sample").apply(
        lambda x: pd.Series({
            "score>=0.5": int((x["score"] >= 0.5).sum()),
            "score>=0.7": int((x["score"] >= 0.7).sum()),
            "score>=0.9": int((x["score"] >= 0.9).sum()),
            "total_fires": len(x),
        }))
    print("Score distribution:")
    print(score_dist.to_string())
    print()
    print(agg.to_string())

    print("\n=== Weak-7-days recognition detail ===")
    weak = recdf[recdf.date.isin(WEAK_DAYS)]
    for d in WEAK_DAYS:
        sub = weak[weak.date == d]
        legs_d = zigzag_legs(*load_day(d)[:1] +
                              (load_day(d)[1],) + (load_day(d)[0],) + (uk_window(d, 6, 20)[0], uk_window(d, 6, 20)[1]), 20) if False else []
        # Recompute properly
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)
        legs = zigzag_legs(bid, ts, s_ns, e_ns, 20)
        n_legs = len(legs)
        total_leg_pips = sum(abs(leg[3]) for leg in legs)
        print(f"  {d} ({sample_of(d)}): {len(sub)} ML fires, "
               f"{int(sub.aligned.sum())} aligned with next leg  |  "
               f"zig-zag legs: {n_legs} totalling {total_leg_pips:.1f}p")

    # Trading summary
    def stats(trades):
        if not trades: return dict(trades=0, wins=0, losses=0, net=0.0,
                                    win_pips=0.0, loss_pips=0.0, PF=None, dd=0.0)
        wins = [t for t in trades if t.pips > 0]; losses = [t for t in trades if t.pips < 0]
        cum = 0.0; peak = 0.0; dd = 0.0
        for t in sorted(trades, key=lambda x: x.entry_ns):
            cum += t.pips; peak = max(peak, cum); dd = max(dd, peak - cum)
        return dict(trades=len(trades), wins=len(wins), losses=len(losses),
                     win_pips=round(sum(t.pips for t in wins), 2),
                     loss_pips=round(sum(t.pips for t in losses), 2),
                     net=round(sum(t.pips for t in trades), 2),
                     PF=round(sum(t.pips for t in wins)/-sum(t.pips for t in losses), 3) if losses else None,
                     dd=round(dd, 2))

    print("\n=== Daily trading results — ML native (revised mgmt, single-unit) ===")
    daily_rows = []
    for d in TEN_DAYS:
        s_ml = stats(all_trades[d])
        # m_alone normalisation: wrap the Trade objects differently
        m_trs = m_alone[d]
        if m_trs:
            wins = [t for t in m_trs if t.pips > 0]; losses = [t for t in m_trs if t.pips < 0]
            cum = 0.0; peak = 0.0; dd = 0.0
            for t in sorted(m_trs, key=lambda x: x.entry_ns):
                cum += t.pips; peak = max(peak, cum); dd = max(dd, peak - cum)
            m_s = dict(trades=len(m_trs), net=round(sum(t.pips for t in m_trs), 2))
        else:
            m_s = dict(trades=0, net=0.0)
        daily_rows.append(dict(date=d, sample=sample_of(d),
                                 ml_native_trades=s_ml["trades"], ml_native_net=s_ml["net"],
                                 ml_native_wins=s_ml["wins"], ml_native_losses=s_ml["losses"],
                                 ml_native_dd=s_ml["dd"],
                                 M_alone_trades=m_s["trades"], M_alone_net=m_s["net"]))
    ddf = pd.DataFrame(daily_rows)
    ddf.to_csv(RESULTS / "exp_F_daily.csv", index=False)
    print(ddf.to_string(index=False))

    print("\n=== Totals ===")
    for sample in ("orig5", "next5"):
        sub = ddf[ddf["sample"] == sample]
        print(f"  {sample}: ML_native net={sub.ml_native_net.sum():+.2f}  "
               f"trades={sub.ml_native_trades.sum()}  "
               f"M_alone net={sub.M_alone_net.sum():+.2f}")
    all_ml = sum([all_trades[d] for d in TEN_DAYS], [])
    all_m = sum([m_alone[d] for d in TEN_DAYS], [])
    s_all = stats(all_ml)
    all_m_net = sum(t.pips for t in all_m)
    print(f"  10-day ML_native: trades={s_all['trades']}  net={s_all['net']}  "
           f"PF={s_all['PF']}  wins={s_all['wins']}  losses={s_all['losses']}  "
           f"max_dd={s_all['dd']}")
    print(f"  10-day M_alone:   net={all_m_net:+.2f}")

    print("\n=== Weak-7-days focus ===")
    weak_daily = ddf[ddf.date.isin(WEAK_DAYS)]
    print(weak_daily.to_string(index=False))
    print(f"\n  Weak-7 ML_native net: {weak_daily.ml_native_net.sum():+.2f}")
    print(f"  Weak-7 M_alone net:    {weak_daily.M_alone_net.sum():+.2f}")


if __name__ == "__main__":
    main()
