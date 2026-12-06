"""Prospective observation of the day-scale termination model (owner's brief, 6 December 2026).

At the latest completed hourly close, records for the current FX day (17:00 New York) and each side:
  * the projected termination price of the day's low / high (q50) and its q10..q90 band,
  * the probability that the day's extreme is already in (to within 0.05 ADR),
  * the readings of every analytical family (TD counts, Range Projection, pivots, measured moves, divergence, REI),
before the outcome is known. Research only: reads the candle store read-only, writes only under
~/research/termination_observation, never touches the bot, its settings or its processes.

  python observe.py                 record the latest hour (prospective; appends to records.jsonl, idempotent)
  python observe.py --at ISO        illustration at a past moment (appends to illustrations.jsonl, never to records)
"""
import os, sys, json, glob, gzip, csv, pickle, argparse, subprocess
from datetime import datetime, timezone, timedelta
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dataset as ds  # noqa: E402
import daily  # noqa: E402
from model_day import ALIAS, M  # noqa: E402
bars = ds.bars
UTC = timezone.utc
OBS = os.path.expanduser("~/research/termination_observation")
PROD = "/opt/autobot/data/candles/GBPUSD/5m"
SWITCH = "2026-11-18"          # validation store before this date, the production store from it (read-only)


def live_load5(start="2024-01-01", until=None):
    files = {}
    for f in glob.glob(os.path.join(bars.VAL, "*.csv")):
        d = os.path.basename(f)[:10]
        if start <= d < SWITCH: files[d] = f
    for f in sorted(glob.glob(os.path.join(PROD, "*.csv*"))):
        d = os.path.basename(f)[:10]
        if d >= max(start, SWITCH) and (d not in files or f.endswith(".csv")): files[d] = f
    rows = {}
    for d in sorted(files):
        f = files[d]
        with (gzip.open(f, "rt") if f.endswith(".gz") else open(f)) as fh:
            for r in csv.DictReader(fh):
                if not r.get("sell_high"): continue
                t = bars.P(r["start_utc"])
                rows[t] = (float(r["sell_open"]), float(r["sell_high"]), float(r["sell_low"]), float(r["sell_close"]))
    out = []
    for t in sorted(rows):
        if until is not None and t + timedelta(minutes=5) > until: continue
        o, h, l, c = rows[t]; out.append(dict(t=t, o=o, h=h, l=l, c=c))
    return out


bars.load5 = live_load5


def commit():
    try: return subprocess.run(["git", "-C", HERE, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    except Exception: return "?"


def snapshot(at):
    start = (at - timedelta(days=420)).strftime("%Y-%m-%d")
    rows = daily.main(until=at, live=True, start=start)
    if not rows: return []
    last = max(r["t"] for r in rows); rows = [r for r in rows if r["t"] == last]
    mdl = pickle.load(open(os.path.join(HERE, "model_day.pkl"), "rb"))
    for r in rows:
        for k, v in ALIAS.items():
            if r.get("lvl_" + k, "") not in ("", None): r["lvl_" + v] = r["lvl_" + k]
        r["is_low"] = 1.0 if r["side"] == "low" else 0.0
        for k in list(r):
            if isinstance(r[k], float) and np.isnan(r[k]): r[k] = ""
    X = M(rows, mdl["feats"]); P = np.column_stack([m.predict(X) for m in mdl["q"]]); P.sort(axis=1); P = np.maximum(P, 0)
    pin = mdl["clf"].predict_proba(M(rows, mdl["cfeats"]))[:, 1]
    out = []
    for r, q, pe in zip(rows, P, pin):
        sg = -1 if r["side"] == "low" else 1; ext, adr = float(r["ext"]), float(r["adr"])
        price = lambda y: round(ext + sg * y * adr, 1)
        rd = {k: (round(float(r[k]), 3) if r.get(k, "") != "" else None) for k in
              ("h1_setup", "h1_seq", "h1_combo", "h4_setup", "h4_seq", "h4_combo", "d1_setup", "d1_seq", "d1_combo",
               "h1_rsi", "h4_rsi", "d1_rsi", "h1_rei", "h4_rei", "d1_rei", "h1_div", "h4_dir_align", "ema20_align", "used", "pull")}
        out.append(dict(recorded_at=datetime.now(UTC).isoformat(timespec="seconds"), as_of=r["t"], fx_day=r["day"],
                        side=r["side"], active=r["active"] == 1.0 or r["active"] == "1.0", hours_in=r["hours_in"],
                        extreme_so_far=ext, close=float(r["close"]), adr=round(adr, 1),
                        projected=price(q[2]), band={f"q{int(Q * 100)}": price(v) for Q, v in zip(mdl["Q"], q)},
                        p_extreme_in=round(float(pe), 3), levels=json.loads(r["cands"]), readings=rd,
                        model=dict(commit=commit(), n_train=mdl["n"])))
    return out


def swing(at):
    """Swing scale (1h, 4h): at a bar that set a fresh extreme of the active move, the projected termination price of
    that move and P(less than 0.5 ATR left); at a bar that confirmed a reversal, the projected extent of the new move."""
    import model as MS
    out = []
    for tf, days in (("1h", 160), ("4h", 400)):
        X, R = ds.main(tf, until=at, live=True, start=(at - timedelta(days=days)).strftime("%Y-%m-%d"))
        B = [b for b in bars.build(bars.load5((at - timedelta(days=3)).strftime("%Y-%m-%d"), until=at), tf) if b["known"] <= at]
        if not B: continue
        last = B[-1]["known"].isoformat()
        for kind, rows in (("X", X), ("R", R)):
            rows = [r for r in rows if r["t"] == last]
            if not rows: continue
            mdl = pickle.load(open(os.path.join(HERE, f"model_{tf}_{kind}.pkl"), "rb"))
            for r in rows: r["dirup"] = 1.0 if r["dir"] == "up" else 0.0
            Xm = MS.matrix(rows, mdl["feats"]); P = MS.pred_q(mdl["q"], Xm)
            for r, q in zip(rows, P):
                sg = 1 if r["dir"] == "up" else -1; a = float(r["atr"])
                ref = float(r["E"]) if kind == "X" else float(r["E0"])
                price = lambda y: round(ref + sg * y * a, 1)
                rec = dict(recorded_at=datetime.now(UTC).isoformat(timespec="seconds"), as_of=r["t"], tf=tf,
                           kind="extension" if kind == "X" else "reversal", dir=r["dir"], atr=round(a, 1),
                           reference=ref, projected=price(q[2]), band={f"q{int(Q * 100)}": price(v) for Q, v in zip(mdl["Q"], q)},
                           levels=json.loads(r["cands"]), model=dict(commit=commit(), n_train=mdl["n"]),
                           readings={k: r.get(k) for k in ("move_atr", "leg_n", "leg_ratio", "rsi_div", "rei", "td_setup",
                                                            "td_seq", "td_combo", "htf_seq", "htf_combo", "pull_atr")})
                if kind == "X": rec["p_exhausted"] = round(float(mdl["clf"].predict_proba(Xm[[rows.index(r)]])[0, 1]), 3)
                out.append(rec)
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--at"); a = ap.parse_args()
    os.makedirs(OBS, exist_ok=True)
    if a.at:
        at = bars.P(a.at); path = os.path.join(OBS, "illustrations.jsonl")
    else:
        now = datetime.now(UTC); at = now.replace(minute=0, second=0, microsecond=0); path = os.path.join(OBS, "records.jsonl")
    recs = snapshot(at)
    seen = set()
    if os.path.exists(path):
        for line in open(path):
            try: j = json.loads(line); seen.add((j["as_of"], j["side"]))
            except Exception: pass
    new = [r for r in recs if (r["as_of"], r["side"]) not in seen]
    with open(path, "a") as fh:
        for r in new: fh.write(json.dumps(r) + "\n")
    for r in recs:
        print(f"{r['as_of']} {r['side']:<4} {'ACTIVE' if r['active'] else 'other '} so far {r['extreme_so_far']}  projected {r['projected']}"
              f"  band {r['band']['q10']}..{r['band']['q90']}  P(extreme in) {r['p_extreme_in']:.2f}")
    print(f"{len(new)} new record(s) -> {path}")
    sw = swing(at); spath = path.replace(".jsonl", "_swing.jsonl")
    seen = set()
    if os.path.exists(spath):
        for line in open(spath):
            try: j = json.loads(line); seen.add((j["as_of"], j["tf"], j["kind"]))
            except Exception: pass
    new = [r for r in sw if (r["as_of"], r["tf"], r["kind"]) not in seen]
    with open(spath, "a") as fh:
        for r in new: fh.write(json.dumps(r, default=float) + "\n")
    for r in sw:
        print(f"{r['as_of']} {r['tf']} {r['kind']:<9} {r['dir']:<4} from {r['reference']}  projected {r['projected']}"
              f"  band {r['band']['q10']}..{r['band']['q90']}" + (f"  P(exhausted) {r['p_exhausted']:.2f}" if "p_exhausted" in r else ""))
    print(f"{len(new)} new swing record(s) -> {spath}")


if __name__ == "__main__":
    main()
