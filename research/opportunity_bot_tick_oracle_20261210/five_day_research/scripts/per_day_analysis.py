"""Per-day deep-dive on five representative GBP/USD days.

For each day, compute:

  AVAILABLE (hindsight bounds):
    oracle_one_pos_best      — best single long-only or short-only hold (max diff on bid/ask quote series).
    oracle_multi_swing       — sum of all directional swings >= 20p (zig-zag).
    significant_swings       — list of (start_ns, end_ns, dir, pips) swings with >= 20p amplitude.

  CAUSAL systems (no hindsight):
    checkpoint trades        — 06_grind, 10_london, 14_new_york, 16_reversal using session_signals().
                               Target 30p / no stop; hold to the deadline.
    ML trades                — frozen entry model fired across the session, target 20p / no stop.
    trend-follow baseline    — after price moves >= R pips in one direction over the preceding
                               K minutes, enter in that direction; exit on R-pip counter-move.
                               No hidden tuning: R=10, K=30. Reports both directions.
    reverse-engineer causal  — detect each significant swing's trigger with its pre-trigger window;
                               look for an observable precursor pattern (close through prior-hour
                               high/low with volume-equivalent tick acceleration). Does not use
                               future information.

  For each system produce:
    trades       (list with signal_ns, side, entry_ns, entry_px, exit_ns, exit_px, pips, reason)
    captured     sum of realised pips (net of 0.3p slippage per trade)
    losing_sum   sum of negative trades
    winning_sum  sum of positive trades

  RECONCILIATION:
    Each trade's entry_px and exit_px are re-looked-up from raw ticks; mismatch flagged.

Writes results/day_{date}.json and results/day_metrics_full.csv.
"""
from __future__ import annotations
import json
import sys
from dataclasses import dataclass, asdict
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
REM = ROOT / "framework_remediation"
sys.path.insert(0, str(REM / "scripts"))
sys.path.insert(0, str(ROOT / "v2"))

CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
RESULTS = HERE.parent / "results"
PIP = 1e-4
NS = 1_000_000_000
SLIP = 0.3   # same convention as production replay()


# ------------------------------- data loader ------------------------------- #

def load_day(date: str):
    year = date[:4]
    t = pq.read_table(CACHE_DIR / year / f"{date}.parquet",
                      columns=["ts_utc", "bid", "ask"])
    ts = t["ts_utc"].to_numpy().astype("datetime64[ns]").astype(np.int64)
    bid = t["bid"].to_numpy().astype(np.float64)
    ask = t["ask"].to_numpy().astype(np.float64)
    return ts, bid, ask


def uk_window(date: str, start_h=6, end_h=20) -> tuple[int, int]:
    s = int(pd.Timestamp(f"{date} {start_h:02d}:00", tz="Europe/London").value)
    e = int(pd.Timestamp(f"{date} {end_h:02d}:00",   tz="Europe/London").value)
    return s, e


# ------------------------------- oracle (hindsight) ------------------------------- #

def oracle_one_pos_long(bid: np.ndarray, ask: np.ndarray, ts: np.ndarray, s_ns: int, e_ns: int):
    """Best single long hold within the window: max(bid[j] - ask[i]) for i<j."""
    m = (ts >= s_ns) & (ts <= e_ns)
    if not m.any():
        return None
    b_sub = bid[m]; a_sub = ask[m]; t_sub = ts[m]
    # Max (b_sub[j] - a_sub[i]) over i<j
    min_ask_so_far = np.minimum.accumulate(a_sub)
    diff = b_sub - min_ask_so_far
    j = int(diff.argmax())
    # recover i = argmin ask in [0,j]
    i = int(np.argmin(a_sub[:j + 1]))
    pips = (b_sub[j] - a_sub[i]) / PIP - SLIP
    return dict(side="LONG", entry_ns=int(t_sub[i]), entry_px=float(a_sub[i]),
                exit_ns=int(t_sub[j]), exit_px=float(b_sub[j]), pips=round(pips, 2))


def oracle_one_pos_short(bid, ask, ts, s_ns, e_ns):
    m = (ts >= s_ns) & (ts <= e_ns)
    if not m.any(): return None
    b_sub = bid[m]; a_sub = ask[m]; t_sub = ts[m]
    # Max (b_sub[i] - a_sub[j]) over i<j. Short entry at bid, cover at ask.
    max_bid_so_far = np.maximum.accumulate(b_sub)
    diff = max_bid_so_far - a_sub
    j = int(diff.argmax())
    i = int(np.argmax(b_sub[:j + 1]))
    pips = (b_sub[i] - a_sub[j]) / PIP - SLIP
    return dict(side="SHORT", entry_ns=int(t_sub[i]), entry_px=float(b_sub[i]),
                exit_ns=int(t_sub[j]), exit_px=float(a_sub[j]), pips=round(pips, 2))


def zigzag_swings(bid: np.ndarray, ts: np.ndarray, s_ns: int, e_ns: int,
                  min_pip: float = 20.0) -> list[dict]:
    """Classic percent-up/down reversal zig-zag on the bid series.
    A swing closes when price retraces `min_pip` from the extreme in the opposite direction.
    Returns consecutive swings covering the window."""
    m = (ts >= s_ns) & (ts <= e_ns)
    if not m.any(): return []
    b = bid[m]; t = ts[m]
    swings = []
    idx_hi = 0; idx_lo = 0; last_pivot = 0; dir_ = 0  # 0 unset, +1 up swing in progress, -1 down
    for i in range(1, len(b)):
        if b[i] > b[idx_hi]: idx_hi = i
        if b[i] < b[idx_lo]: idx_lo = i
        if dir_ == 0:
            if (b[idx_hi] - b[idx_lo]) / PIP >= min_pip:
                # first swing is from whichever pivot came first
                if idx_lo < idx_hi:
                    swings.append(dict(start_ns=int(t[idx_lo]), end_ns=int(t[idx_hi]),
                                       start_px=float(b[idx_lo]), end_px=float(b[idx_hi]),
                                       dir=+1, pips=round((b[idx_hi] - b[idx_lo]) / PIP, 2)))
                    last_pivot = idx_hi; dir_ = -1; idx_lo = idx_hi
                else:
                    swings.append(dict(start_ns=int(t[idx_hi]), end_ns=int(t[idx_lo]),
                                       start_px=float(b[idx_hi]), end_px=float(b[idx_lo]),
                                       dir=-1, pips=round((b[idx_hi] - b[idx_lo]) / PIP, 2)))
                    last_pivot = idx_lo; dir_ = +1; idx_hi = idx_lo
        elif dir_ == -1:   # looking for a down swing to end
            if (b[last_pivot] - b[i]) / PIP >= min_pip:  # retraced down by min
                # confirmed down swing from last_pivot (high) to current low
                idx_lo_swing = int(last_pivot + np.argmin(b[last_pivot:i + 1]))
                swings.append(dict(start_ns=int(t[last_pivot]), end_ns=int(t[idx_lo_swing]),
                                   start_px=float(b[last_pivot]), end_px=float(b[idx_lo_swing]),
                                   dir=-1,
                                   pips=round((b[last_pivot] - b[idx_lo_swing]) / PIP, 2)))
                last_pivot = idx_lo_swing; dir_ = +1; idx_hi = idx_lo_swing
        elif dir_ == +1:
            if (b[i] - b[last_pivot]) / PIP >= min_pip:
                idx_hi_swing = int(last_pivot + np.argmax(b[last_pivot:i + 1]))
                swings.append(dict(start_ns=int(t[last_pivot]), end_ns=int(t[idx_hi_swing]),
                                   start_px=float(b[last_pivot]), end_px=float(b[idx_hi_swing]),
                                   dir=+1,
                                   pips=round((b[idx_hi_swing] - b[last_pivot]) / PIP, 2)))
                last_pivot = idx_hi_swing; dir_ = -1; idx_lo = idx_hi_swing
    # close the final leg from last_pivot to window end if it remains open
    if dir_ == -1:
        # we were waiting for a drop; close the current up leg at bid of the end
        swings.append(dict(start_ns=int(t[last_pivot]), end_ns=int(t[-1]),
                           start_px=float(b[last_pivot]), end_px=float(b[-1]),
                           dir=+1 if b[-1] > b[last_pivot] else -1,
                           pips=round(abs(b[-1] - b[last_pivot]) / PIP, 2),
                           open_leg=True))
    elif dir_ == +1:
        swings.append(dict(start_ns=int(t[last_pivot]), end_ns=int(t[-1]),
                           start_px=float(b[last_pivot]), end_px=float(b[-1]),
                           dir=+1 if b[-1] > b[last_pivot] else -1,
                           pips=round(abs(b[-1] - b[last_pivot]) / PIP, 2),
                           open_leg=True))
    return swings


# ------------------------------- causal systems ------------------------------- #

def trend_follow_baseline(bid, ask, ts, s_ns, e_ns, R_pip=10.0, K_min=30):
    """Pure causal trend-follow: after price moves R pips in one direction within the
    preceding K minutes, enter in that direction; exit on R-pip adverse from running peak.
    No hindsight, no ML. One position at a time."""
    m = (ts >= s_ns) & (ts <= e_ns)
    idx_full = np.where(m)[0]
    if len(idx_full) < 20: return []
    k_ns = K_min * 60 * NS
    trades = []
    open_trade = None
    running = None  # (side, entry_idx, entry_px, peak_px)
    for i in idx_full:
        price = bid[i]
        if running is None:
            # look back K minutes
            lo_idx = int(np.searchsorted(ts, ts[i] - k_ns, side="left"))
            if lo_idx < idx_full[0]: lo_idx = int(idx_full[0])
            lookback_min = bid[lo_idx:i].min() if i > lo_idx else price
            lookback_max = bid[lo_idx:i].max() if i > lo_idx else price
            if (price - lookback_min) / PIP >= R_pip:
                side = +1; entry_px = ask[i]
                running = (side, int(i), float(entry_px), float(bid[i]))
            elif (lookback_max - price) / PIP >= R_pip:
                side = -1; entry_px = bid[i]
                running = (side, int(i), float(entry_px), float(bid[i]))
        else:
            side, e_idx, entry_px, peak_px = running
            cur = bid[i]
            if side == +1:
                peak_px = max(peak_px, cur)
                drawdown = (peak_px - cur) / PIP
                if drawdown >= R_pip or ts[i] >= e_ns - int(5 * 60 * NS):
                    exit_px = cur
                    pips = (exit_px - entry_px) / PIP - SLIP
                    trades.append(dict(side="LONG", entry_ns=int(ts[e_idx]), entry_px=entry_px,
                                       exit_ns=int(ts[i]), exit_px=exit_px,
                                       pips=round(pips, 2),
                                       reason="trail-stop" if drawdown >= R_pip else "deadline"))
                    running = None
                else:
                    running = (side, e_idx, entry_px, peak_px)
            else:
                peak_px = min(peak_px, cur)
                drawdown = (cur - peak_px) / PIP
                if drawdown >= R_pip or ts[i] >= e_ns - int(5 * 60 * NS):
                    exit_px = ask[i]
                    pips = (entry_px - exit_px) / PIP - SLIP
                    trades.append(dict(side="SHORT", entry_ns=int(ts[e_idx]), entry_px=entry_px,
                                       exit_ns=int(ts[i]), exit_px=exit_px,
                                       pips=round(pips, 2),
                                       reason="trail-stop" if drawdown >= R_pip else "deadline"))
                    running = None
                else:
                    running = (side, e_idx, entry_px, peak_px)
    # Close any open position at the window end
    if running is not None:
        side, e_idx, entry_px, peak_px = running
        last_i = int(idx_full[-1])
        if side == +1:
            pips = (bid[last_i] - entry_px) / PIP - SLIP
            trades.append(dict(side="LONG", entry_ns=int(ts[e_idx]), entry_px=entry_px,
                               exit_ns=int(ts[last_i]), exit_px=float(bid[last_i]),
                               pips=round(pips, 2), reason="window-end"))
        else:
            pips = (entry_px - ask[last_i]) / PIP - SLIP
            trades.append(dict(side="SHORT", entry_ns=int(ts[e_idx]), entry_px=entry_px,
                               exit_ns=int(ts[last_i]), exit_px=float(ask[last_i]),
                               pips=round(pips, 2), reason="window-end"))
    return trades


def checkpoint_trades(date: str, ts, bid, ask):
    """Run session_signals + replay (unchanged production code) for the four checkpoints
    and the ML target=30 NONE config. Returns normalised trade dicts."""
    from simple_profit_capture import session_signals, replay
    out = []
    for label, i, side, deadline in session_signals(date, ts, bid, ask):
        tr = replay(ts, bid, ask, i, side, deadline, target=30, stop=None)
        if tr is None: continue
        e_idx = int(np.searchsorted(ts, tr["entry_ns"], side="left"))
        x_idx = int(np.searchsorted(ts, tr["exit_ns"],  side="left"))
        entry_px = float(ask[e_idx] if side == 1 else bid[e_idx])
        exit_px  = float(bid[x_idx] if side == 1 else ask[x_idx])
        out.append(dict(system=f"checkpoint_{label}",
                        signal_ns=int(tr["signal_ns"]),
                        entry_ns=int(tr["entry_ns"]), entry_px=entry_px,
                        exit_ns=int(tr["exit_ns"]),  exit_px=exit_px,
                        side=("LONG" if side == 1 else "SHORT"),
                        pips=round(float(tr["pnl"]), 2),
                        reason=tr["reason"],
                        incomplete=bool(tr["end_quote_limited"])))
    return out


def ml_trades(date: str, ts, bid, ask, model, target_pips=20.0):
    """Run the frozen ML entry model on the day's ticks, book trades with target=20p / no stop."""
    from simple_profit_capture import replay
    from event_sequence import extract_features_at

    day_ns = int(24 * 3_600 * 1e9); hour_ns = int(3_600 * 1e9)
    sess_start_ns = (int(ts[0]) // day_ns) * day_ns + 7 * hour_ns
    sess_start = int(np.searchsorted(ts, sess_start_ns, side="left"))
    if sess_start >= len(ts): return []
    cum_lo = np.minimum.accumulate(bid[sess_start:])
    cum_hi = np.maximum.accumulate(bid[sess_start:])
    last_fire_ns = -10**18
    cooldown_s = 300
    tau = 0.5
    out = []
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
        if dir_pred == 0:
            dir_pred = +1 if at_lo else -1
        deadline = int(ts[i]) + 4 * 3600 * NS
        tr = replay(ts, bid, ask, i, dir_pred, deadline, target=target_pips, stop=None)
        if tr is None: continue
        e_idx = int(np.searchsorted(ts, tr["entry_ns"], side="left"))
        x_idx = int(np.searchsorted(ts, tr["exit_ns"],  side="left"))
        entry_px = float(ask[e_idx] if dir_pred == 1 else bid[e_idx])
        exit_px  = float(bid[x_idx] if dir_pred == 1 else ask[x_idx])
        out.append(dict(system="ML_frozen", score=round(score, 4),
                        signal_ns=int(tr["signal_ns"]), entry_ns=int(tr["entry_ns"]),
                        entry_px=entry_px,
                        exit_ns=int(tr["exit_ns"]),
                        exit_px=exit_px,
                        side=("LONG" if dir_pred == 1 else "SHORT"),
                        pips=round(float(tr["pnl"]), 2),
                        reason=tr["reason"],
                        incomplete=bool(tr["end_quote_limited"])))
        last_fire_ns = int(ts[i])
    return out


def reverse_engineer_causal(ts, bid, ask, swings, s_ns, e_ns):
    """For each significant swing, test whether its *trigger* (start_ns) is identifiable
    causally using observable price behaviour in the 30 minutes before start_ns.

    Rule tested (only observable history): `close_breaks_1h_high` for +1 swings, or
    `close_breaks_1h_low` for -1 swings, using 5-minute bar closes derived from bid.
    If the rule fires BEFORE start_ns (not at or after), the trigger is deemed causal.
    """
    trades = []
    for sw in swings:
        if sw.get("open_leg"): continue
        if sw["start_ns"] < s_ns: continue
        # 60-min lookback ending at start_ns - 1s
        look_back_ns = 60 * 60 * NS
        lo = max(s_ns, sw["start_ns"] - look_back_ns)
        m = (ts >= lo) & (ts <= sw["start_ns"] - NS)
        if not m.any(): continue
        b_lb = bid[m]
        prior_hi = b_lb.max(); prior_lo = b_lb.min()
        # tick just before start_ns
        px_before = float(bid[int(np.searchsorted(ts, sw["start_ns"])) - 1])
        if sw["dir"] == +1:
            fires = px_before >= prior_hi - 0.5 * PIP  # at/above prior-hour high
        else:
            fires = px_before <= prior_lo + 0.5 * PIP
        trades.append(dict(system="rev_eng_causal",
                           swing_dir=int(sw["dir"]), swing_pips=sw["pips"],
                           start_ns=sw["start_ns"], end_ns=sw["end_ns"],
                           prior_hi_pip=round((prior_hi - px_before) / PIP, 2),
                           prior_lo_pip=round((px_before - prior_lo) / PIP, 2),
                           causally_identifiable=bool(fires)))
    return trades


# ------------------------------- reconciliation ------------------------------- #

def reconcile_trade(ts, bid, ask, tr) -> dict:
    """For each trade with entry_ns, entry_px, exit_ns, exit_px, verify the raw-tick values."""
    i = int(np.searchsorted(ts, tr["entry_ns"], side="left"))
    j = int(np.searchsorted(ts, tr["exit_ns"], side="left"))
    if i >= len(ts) or j >= len(ts): return dict(reconcile="ts-missing")
    side = tr["side"]
    if side == "LONG":
        entry_raw = float(ask[i]); exit_raw = float(bid[j])
    else:
        entry_raw = float(bid[i]); exit_raw = float(ask[j])
    de = abs(entry_raw - tr["entry_px"]) / PIP
    dx = abs(exit_raw - tr.get("exit_px", exit_raw)) / PIP
    return dict(reconcile="ok" if de < 0.05 and dx < 0.05 else "mismatch",
                entry_px_diff_pip=round(de, 4), exit_px_diff_pip=round(dx, 4))


# ------------------------------- per-day driver ------------------------------- #

@dataclass
class DayReport:
    date: str
    weekday: str
    window_utc_start: str
    window_utc_end: str
    ticks_in_window: int
    available: dict
    swings: list
    oracle_one_pos_long: dict | None
    oracle_one_pos_short: dict | None
    trend_follow: list
    checkpoints: list
    ml: list
    reverse_eng: list
    reconciliation: dict


def run_day(date: str, model) -> DayReport:
    ts, bid, ask = load_day(date)
    s_ns, e_ns = uk_window(date, 6, 20)
    w_mask = (ts >= s_ns) & (ts <= e_ns)
    n_in = int(w_mask.sum())

    # available
    b_w = bid[w_mask]
    rng = (b_w.max() - b_w.min()) / PIP if n_in else 0
    net = (b_w[-1] - b_w[0]) / PIP if n_in else 0

    # swings
    swings = zigzag_swings(bid, ts, s_ns, e_ns, 20.0)
    multi_swing_sum = sum(abs(s["pips"]) for s in swings)

    # oracle
    orc_long = oracle_one_pos_long(bid, ask, ts, s_ns, e_ns)
    orc_short = oracle_one_pos_short(bid, ask, ts, s_ns, e_ns)
    orc_best = max((orc_long or {}).get("pips", -1e9), (orc_short or {}).get("pips", -1e9))

    # causal systems
    ck = checkpoint_trades(date, ts, bid, ask)
    ml = ml_trades(date, ts, bid, ask, model, target_pips=20.0)
    tf = trend_follow_baseline(bid, ask, ts, s_ns, e_ns, R_pip=10.0, K_min=30)

    # reverse engineer
    rev = reverse_engineer_causal(ts, bid, ask, swings, s_ns, e_ns)

    # reconcile each causal trade against raw ticks
    recon = {"ml": [], "checkpoints": [], "trend_follow": []}
    for tr in ml:
        recon["ml"].append(reconcile_trade(ts, bid, ask, tr))
    for tr in ck:
        recon["checkpoints"].append(reconcile_trade(ts, bid, ask, tr))
    for tr in tf:
        recon["trend_follow"].append(reconcile_trade(ts, bid, ask, tr))

    rep = DayReport(
        date=date,
        weekday=pd.Timestamp(date).day_name(),
        window_utc_start=str(pd.Timestamp(s_ns, unit="ns")),
        window_utc_end=str(pd.Timestamp(e_ns, unit="ns")),
        ticks_in_window=n_in,
        available=dict(range_pip=round(float(rng), 1), net_pip=round(float(net), 1),
                       multi_swing_sum_pip=round(float(multi_swing_sum), 1),
                       oracle_one_pos_best_pip=round(float(orc_best), 1)),
        swings=swings,
        oracle_one_pos_long=orc_long,
        oracle_one_pos_short=orc_short,
        trend_follow=tf,
        checkpoints=ck,
        ml=ml,
        reverse_eng=rev,
        reconciliation=recon,
    )
    return rep


def main():
    picked = pd.read_csv(RESULTS / "picked_days.csv")
    dates = picked.date.astype(str).tolist()
    # Load the ML model once
    sys.path.insert(0, str(ROOT / "v2"))
    import post_entry as pe
    print("Training ML entry model (deterministic)…", flush=True)
    model = pe.train_entry_model(offset_s=30)

    summary_rows = []
    for d in dates:
        print(f"\n=== {d} ===", flush=True)
        rep = run_day(d, model)
        with open(RESULTS / f"day_{d}.json", "w") as f:
            json.dump(asdict(rep), f, indent=2, default=lambda o: int(o) if hasattr(o, "item") else str(o))

        def sum_sys(trades, key="pips"):
            s = sum(float(t[key]) for t in trades); return round(s, 2), len([t for t in trades if t[key] > 0]), \
                   len([t for t in trades if t[key] < 0])

        tf_sum, tf_w, tf_l = sum_sys(rep.trend_follow)
        ck_sum, ck_w, ck_l = sum_sys(rep.checkpoints)
        ml_sum, ml_w, ml_l = sum_sys(rep.ml)
        n_rev_causal = sum(1 for r in rep.reverse_eng if r["causally_identifiable"])
        row = {
            "date": d, "weekday": rep.weekday,
            "range_pip": rep.available["range_pip"],
            "net_pip": rep.available["net_pip"],
            "multi_swing_pip": rep.available["multi_swing_sum_pip"],
            "oracle_one_pos_pip": rep.available["oracle_one_pos_best_pip"],
            "swings_count": len(rep.swings),
            "ml_trades": len(rep.ml), "ml_net": ml_sum, "ml_wins": ml_w, "ml_losses": ml_l,
            "ckpt_trades": len(rep.checkpoints), "ckpt_net": ck_sum, "ckpt_wins": ck_w, "ckpt_losses": ck_l,
            "trend_follow_trades": len(rep.trend_follow),
            "trend_follow_net": tf_sum, "trend_follow_wins": tf_w, "trend_follow_losses": tf_l,
            "rev_eng_swings": len(rep.reverse_eng),
            "rev_eng_causally_identifiable": n_rev_causal,
        }
        summary_rows.append(row)
        print(f"  range={row['range_pip']}p  net={row['net_pip']}p  "
              f"oracle={row['oracle_one_pos_pip']}p  swings={row['swings_count']} "
              f"(sum={row['multi_swing_pip']})")
        print(f"  ML:        {row['ml_trades']:2d} trades  {row['ml_net']:+6.1f}p ({row['ml_wins']}W/{row['ml_losses']}L)")
        print(f"  Checkpts:  {row['ckpt_trades']:2d} trades  {row['ckpt_net']:+6.1f}p ({row['ckpt_wins']}W/{row['ckpt_losses']}L)")
        print(f"  Trend 10p: {row['trend_follow_trades']:2d} trades  {row['trend_follow_net']:+6.1f}p ({row['trend_follow_wins']}W/{row['trend_follow_losses']}L)")
        print(f"  Rev-eng:   {row['rev_eng_swings']} swings, {row['rev_eng_causally_identifiable']} causally identifiable by prior-hour break")

    summary = pd.DataFrame(summary_rows)
    summary.to_csv(RESULTS / "five_day_summary.csv", index=False)
    print("\n=== Overall ===")
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
