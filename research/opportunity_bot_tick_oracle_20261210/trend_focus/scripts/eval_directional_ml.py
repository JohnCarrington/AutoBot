"""Evaluate the retrained directional ML model on the 10 research days.

Step 1 — recognition-only evaluation:
  For each horizon in {20, 30} and tau in {0.3, 0.5, 0.6}, run the model at
  every tick (with 5-min cooldown) and record fires. Compare to the forward
  outcome. Report:
    - Directional accuracy among fires
    - Entry delay relative to the leg's start
    - Remaining achievable move after the fire
    - Adverse excursion (MAE) after the fire
    - False signals and missed legs
    - London vs NY session breakdown

Step 2 — trading evaluation:
  Apply the revised management (cut 15p, protect +10, trail 30, single-unit,
  successive directional trades) to the retrained ML fires. Compare to M alone
  and to M + retrained-ML combined.

Writes:
  results/retrained_ml_recognition.csv
  results/retrained_ml_trades.csv
  results/retrained_ml_daily.csv
"""
from __future__ import annotations
import sys
import pickle
from pathlib import Path
import numpy as np
import pandas as pd
import lightgbm as lgb
from dataclasses import dataclass

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "v2"))

from common_10d import TEN_DAYS, IN_SAMPLE, OOS, sample_of
from common import load_day, uk_window, PIP, NS, SLIP
from entries_and_exits import tf_momentum, run_system, exit_fn_from_name
from event_sequence import extract_features_at, FEATURE_NAMES
from single_unit_engine import Trade
from exp_F_original_ml import manage_trade, zigzag_legs

RESULTS = HERE.parent / "results"


def load_models():
    with open(RESULTS / "directional_models.pkl", "rb") as f:
        model_strs = pickle.load(f)
    return {k: lgb.Booster(model_str=s) for k, s in model_strs.items()}


def session_label(ns):
    uk = pd.Timestamp(ns, unit="ns", tz="UTC").tz_convert("Europe/London")
    h = uk.hour
    if 7 <= h < 13: return "London"
    if 13 <= h < 20: return "NewYork"
    return "Other"


def retrained_ml_signals(ts, bid, ask, m_up, m_dn, tau=0.5, cooldown_s=300,
                          session_start_h=7):
    day_ns = int(24 * 3_600 * 1e9); hour_ns = int(3_600 * 1e9)
    sess_start_ns = (int(ts[0]) // day_ns) * day_ns + session_start_h * hour_ns
    sess_start = int(np.searchsorted(ts, sess_start_ns, side="left"))
    if sess_start >= len(ts): return []
    signals = []
    last_fire_ns = -10**18
    feat_cols = [c for c in m_up.feature_name()]
    for i in range(sess_start + 100, len(ts) - 1):
        if ts[i] - last_fire_ns < cooldown_s * int(1e9): continue
        feat = extract_features_at(bid, ask, ts, i, session_start_h)
        if np.isnan(feat).any(): continue
        X = feat.reshape(1, -1)
        p_up = float(m_up.predict(X)[0])
        p_dn = float(m_dn.predict(X)[0])
        if p_up >= tau and p_up > p_dn:
            signals.append((int(i), +1, p_up))
            last_fire_ns = int(ts[i])
        elif p_dn >= tau and p_dn > p_up:
            signals.append((int(i), -1, p_dn))
            last_fire_ns = int(ts[i])
    return signals


def leg_lead_time(bid, ts, fire_idx, side, target_pip=20, horizon_min=60):
    """From the fire tick, find when the first `target_pip`-pip move in `side`
    happens. Return (leg_start_idx, lead_s, remaining_pip, adverse_pip)."""
    end_ns = int(ts[fire_idx]) + horizon_min * 60 * NS
    j = int(np.searchsorted(ts, end_ns, side="left"))
    start_px = float(bid[fire_idx])
    sub = bid[fire_idx:j]
    if side == +1:
        hit = (sub - start_px) / PIP >= target_pip
        adverse = (start_px - sub.min()) / PIP
    else:
        hit = (start_px - sub) / PIP >= target_pip
        adverse = (sub.max() - start_px) / PIP
    if hit.any():
        first_idx = fire_idx + int(np.argmax(hit))
        lead_s = (ts[first_idx] - ts[fire_idx]) / NS
        # remaining movement after first hit until end of horizon
        if side == +1:
            remaining = (bid[first_idx:j].max() - start_px) / PIP - target_pip
        else:
            remaining = -(bid[first_idx:j].min() - start_px) / PIP - target_pip
        return (first_idx, float(lead_s), float(remaining), float(adverse))
    return (None, None, None, float(adverse))


@dataclass
class Signal:
    sig_idx: int
    sig_ns: int
    side: int
    score: float
    sess: str
    hit: bool
    lead_s: float | None
    remaining: float | None
    adverse: float
    legs_present: int


def recognition_eval(ts, bid, ask, sigs, s_ns, e_ns, target_pip=20) -> list[Signal]:
    legs_target = zigzag_legs(bid, ts, s_ns, e_ns, min_pip=target_pip)
    out = []
    for (sig_idx, side, score) in sigs:
        leg_start, lead_s, rem, adv = leg_lead_time(bid, ts, sig_idx, side, target_pip)
        out.append(Signal(
            sig_idx=sig_idx, sig_ns=int(ts[sig_idx]), side=side, score=score,
            sess=session_label(int(ts[sig_idx])),
            hit=leg_start is not None,
            lead_s=lead_s, remaining=rem, adverse=adv,
            legs_present=len(legs_target),
        ))
    return out


def run_ml_trades(ts, bid, ask, model_up, model_dn, s_ns, e_ns, tau=0.5):
    sigs = retrained_ml_signals(ts, bid, ask, model_up, model_dn, tau=tau,
                                  cooldown_s=300)
    trades = []
    busy_until = -1
    for (sig_idx, side, score) in sigs:
        if int(ts[sig_idx]) < busy_until: continue
        tr = manage_trade(ts, bid, ask, sig_idx, side, e_ns)
        if tr is None: continue
        trades.append(tr)
        busy_until = int(tr.exit_ns)
    return trades, sigs


def stats(trades):
    if not trades: return dict(trades=0, wins=0, losses=0, win_pips=0.0,
                                 loss_pips=0.0, net=0.0, PF=None, dd=0.0)
    wins = [t for t in trades if t.pips > 0]; losses = [t for t in trades if t.pips < 0]
    cum = 0.0; peak = 0.0; dd = 0.0
    for t in sorted(trades, key=lambda x: x.entry_ns):
        cum += t.pips; peak = max(peak, cum); dd = max(dd, peak - cum)
    return dict(trades=len(trades), wins=len(wins), losses=len(losses),
                 win_pips=round(sum(t.pips for t in wins), 2),
                 loss_pips=round(sum(t.pips for t in losses), 2),
                 net=round(sum(t.pips for t in trades), 2),
                 PF=round(sum(t.pips for t in wins)/-sum(t.pips for t in losses), 3)
                 if losses else None, dd=round(dd, 2))


def main():
    print("Loading retrained models…", flush=True)
    models = load_models()
    # Primary horizon: 20p (aligned with the 'commonly 20-60p legs' operator target)
    m_up_20 = models["m_up_20p"]; m_dn_20 = models["m_dn_20p"]
    # Secondary: 30p
    m_up_30 = models["m_up_30p"]; m_dn_30 = models["m_dn_30p"]

    # === STEP 1 — recognition on the 10 research days ===
    rec_rows = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)
        for (hname, m_up, m_dn, tgt) in (("h20", m_up_20, m_dn_20, 20),
                                          ("h30", m_up_30, m_dn_30, 30)):
            for tau in (0.3, 0.5, 0.6):
                sigs = retrained_ml_signals(ts, bid, ask, m_up, m_dn, tau=tau)
                recs = recognition_eval(ts, bid, ask, sigs, s_ns, e_ns, target_pip=tgt)
                for r in recs:
                    rec_rows.append(dict(date=d, sample=sample_of(d),
                                           horizon=hname, tau=tau,
                                           sig_ns=r.sig_ns, side=r.side, score=r.score,
                                           sess=r.sess, hit=r.hit,
                                           lead_s=r.lead_s, remaining=r.remaining,
                                           adverse=r.adverse,
                                           legs_present=r.legs_present))
    rec_df = pd.DataFrame(rec_rows)
    rec_df.to_csv(RESULTS / "retrained_ml_recognition.csv", index=False)

    print("\n=== Recognition metrics by horizon / tau / session ===")
    summary = []
    for (hname, tgt) in (("h20", 20), ("h30", 30)):
        for tau in (0.3, 0.5, 0.6):
            sub = rec_df[(rec_df.horizon == hname) & (rec_df.tau == tau)]
            for sess in ("London", "NewYork", "All"):
                ssub = sub if sess == "All" else sub[sub.sess == sess]
                hits = ssub[ssub.hit]
                n_fires = len(ssub)
                n_hits = len(hits)
                hit_rate = n_hits / n_fires if n_fires else 0
                avg_lead_s = hits.lead_s.mean() if n_hits else None
                avg_rem = hits.remaining.mean() if n_hits else None
                avg_adv = ssub.adverse.mean() if n_fires else None
                summary.append(dict(horizon=hname, tau=tau, sess=sess,
                                      fires=n_fires, hits=n_hits,
                                      hit_rate_pct=round(hit_rate * 100, 1),
                                      avg_lead_s=round(avg_lead_s, 1) if avg_lead_s is not None else None,
                                      avg_remaining_pip=round(avg_rem, 2) if avg_rem is not None else None,
                                      avg_adverse_pip=round(avg_adv, 2) if avg_adv is not None else None))
    sdf = pd.DataFrame(summary)
    print(sdf.to_string(index=False))
    sdf.to_csv(RESULTS / "retrained_ml_recognition_summary.csv", index=False)

    # === STEP 2 — trading evaluation ===
    print("\n=== Trading evaluation ===")
    # Trading variants: h20 tau in {0.3, 0.5}; h30 tau in {0.5}
    trading_rows = []
    daily_rows = []
    all_m_alone = {}
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        # M alone (ratchet)
        m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
        M = run_system(ts, bid, ask, m_sigs, exit_fn_from_name("ratchet_30_10_20"),
                        dl, "M")
        all_m_alone[d] = M

        day_row = dict(date=d, sample=sample_of(d))
        day_row["M_alone_trades"] = len(M)
        day_row["M_alone_net"] = round(sum(t.pips for t in M), 2)

        for (variant, m_up, m_dn, tau) in (
            ("h20_tau03", m_up_20, m_dn_20, 0.3),
            ("h20_tau05", m_up_20, m_dn_20, 0.5),
            ("h30_tau05", m_up_30, m_dn_30, 0.5),
        ):
            trades, _ = run_ml_trades(ts, bid, ask, m_up, m_dn, s_ns, e_ns, tau=tau)
            s = stats(trades)
            day_row[f"ML_{variant}_trades"] = s["trades"]
            day_row[f"ML_{variant}_net"] = s["net"]
            # trade log
            for t in trades:
                trading_rows.append(dict(date=d, sample=sample_of(d),
                                           variant=variant, side=t.side,
                                           entry_ns=t.entry_ns, exit_ns=t.exit_ns,
                                           pips=t.pips, reason=t.reason))
        # Combined M + h20_tau05 (one-unit across both — later entry blocked if busy)
        trs_ml, _ = run_ml_trades(ts, bid, ask, m_up_20, m_dn_20, s_ns, e_ns, tau=0.5)
        # Merge trade lists, strict 1-position
        merged_sorted = sorted(M + trs_ml, key=lambda t: t.entry_ns)
        final = []
        busy_until = -1
        for t in merged_sorted:
            if t.entry_ns < busy_until: continue
            final.append(t); busy_until = int(t.exit_ns)
        s_comb = stats(final)
        day_row["M_plus_ML_trades"] = s_comb["trades"]
        day_row["M_plus_ML_net"] = s_comb["net"]
        daily_rows.append(day_row)

    pd.DataFrame(trading_rows).to_csv(RESULTS / "retrained_ml_trades.csv", index=False)
    ddf = pd.DataFrame(daily_rows)
    ddf.to_csv(RESULTS / "retrained_ml_daily.csv", index=False)
    print(ddf.to_string(index=False))

    # Totals
    print("\n=== Totals ===")
    totals_cols = ["M_alone_net", "ML_h20_tau03_net", "ML_h20_tau05_net",
                    "ML_h30_tau05_net", "M_plus_ML_net"]
    for col in totals_cols:
        orig = ddf[ddf["sample"] == "orig5"][col].sum()
        nxt = ddf[ddf["sample"] == "next5"][col].sum()
        tot = orig + nxt
        print(f"  {col:25s}  orig5={orig:+7.2f}  next5={nxt:+7.2f}  total={tot:+7.2f}")


if __name__ == "__main__":
    main()
