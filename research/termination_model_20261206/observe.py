"""Prospective observation of trend termination methodologies (owner's briefs, 6 December 2026).

At each completed hourly close this records, BEFORE the outcome is known, one append-only, timestamped record per
scale:
  * day scale:  the FX day's low and high (17:00 New York), both sides;
  * swing scale: the active 1h and 4h move (zigzag, 1.5 x ATR reversal), at every new 1h / 4h bar.
Each record holds the active move (direction, origin, extreme so far), the projected termination price and range of
EVERY methodology (the combined models, Fibonacci leg extensions / retracements, measured move, classic pivots,
TD Range Projection, prior day / week extremes, round numbers), the remaining projected travel from the current price,
and the exhaustion assessment (model probability, TD setup / Sequential / Combo counts on several timeframes, RSI
divergence, TD REI, wave-position proxy). Every methodology is kept, including those that failed their historical
criteria (the 4h extension model, the day model, the level families).

Originals are never edited: outcomes are written later by score.py to a separate file, keyed by record id.
Research only: reads the candle store read-only, writes only under ~/research/termination_observation.

  python observe.py               record the latest completed hour (idempotent; skipped when the market is closed)
  python observe.py --at ISO      illustration at a past moment (written to illustrations/, never to projections/)
"""
import os, sys, json, glob, gzip, csv, pickle, argparse, subprocess, hashlib
from datetime import datetime, timezone, timedelta
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dataset as ds  # noqa: E402
import daily  # noqa: E402
import model as MS  # noqa: E402
from model_day import ALIAS, M  # noqa: E402
bars = ds.bars
UTC = timezone.utc
OBS = os.path.expanduser("~/research/termination_observation")
PROD = "/opt/autobot/data/candles/GBPUSD/5m"
SWITCH = "2026-11-18"          # validation store before this date, the production candle store from it (read-only)
STALE = timedelta(minutes=90)  # no candle in the last 90 minutes: market closed or data missing, nothing recorded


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


def f_(x, nd=3):
    try:
        v = float(x)
        return None if np.isnan(v) else round(v, nd)
    except (TypeError, ValueError):
        return None


FAMILIES_SWING = {   # methodology -> candidate keys in the row's level set (nearest one AHEAD of the extreme is its projection)
    "fibonacci_extension": ["F0.618", "F1.000", "F1.272", "F1.618", "F2.000", "F2.618"],
    "measured_move_equal_leg": ["F1.000"],
    "classic_pivots": ["S1", "S2", "S3", "R1", "R2", "R3"],
    "td_range_projection": ["RP"],
    "prior_day_week_extreme": ["PDL", "PDH", "PWL", "PWH"],
    "round_number": ["R50"],
    "fibonacci_retracement": ["T0.382", "T0.500", "T0.618", "T0.786", "T1.000"],
}
FAMILIES_DAY = {
    "classic_pivots": ["S1", "S2", "S3", "R1", "R2", "R3"],
    "td_range_projection": ["RP"],
    "prior_day_week_extreme": ["PDL", "PDH", "PWL", "PWH"],
    "adr_target": ["ADR"],
    "measured_move_equal_leg": ["EQ"],
    "round_number": ["R50"],
}


def level_projections(levels, ref, sg, close, families):
    """Each family's projection = its nearest level still ahead of the extreme so far (sg = +1 up, -1 down); the
    range runs to that family's next level ahead. Families with no level ahead are recorded as 'all passed'."""
    out = {}
    for fam, keys in families.items():
        vals = sorted([v for k, v in levels.items() if k in keys], key=lambda v: sg * v)
        if not vals: continue
        ahead = [v for v in vals if sg * (v - ref) > 0]
        if not ahead:
            out[fam] = dict(projected=None, note="all levels already passed", passed=[round(v, 1) for v in vals]); continue
        p = ahead[0]
        out[fam] = dict(projected=round(p, 1), range=[round(p, 1), round(ahead[1], 1)] if len(ahead) > 1 else None,
                        remaining_pips=round(sg * (p - close), 1),
                        levels={k: v for k, v in levels.items() if k in keys})
    return out


def model_projection(q, Q, ref, sg, scale, close):
    price = lambda y: round(ref + sg * y * scale, 1)
    return dict(projected=price(q[2]), range_50=[price(q[1]), price(q[3])], range_80=[price(q[0]), price(q[4])],
                quantiles={f"q{int(a * 100)}": price(v) for a, v in zip(Q, q)}, remaining_pips=round(sg * (price(q[2]) - close), 1))


def digest(rec):
    return hashlib.sha256(json.dumps(rec, sort_keys=True, default=str).encode()).hexdigest()[:16]


def day_records(at, now_s, ver):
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
        sg = -1 if r["side"] == "low" else 1; ext, adr, c = float(r["ext"]), float(r["adr"]), float(r["close"])
        meth = {"day_model": dict(model_projection(q, mdl["Q"], ext, sg, adr, c), p_extreme_in=round(float(pe), 3),
                                  historical_status="narrowly failed its frozen criteria (equal to a time-of-day table)")}
        meth.update(level_projections(json.loads(r["cands"]), ext, sg, c, FAMILIES_DAY))
        rec = dict(id=f"day|{r['day'][:10]}|{r['side']}|{r['t']}", recorded_at=now_s, as_of=r["t"], scale="day", tf="1d",
                   kind="day_" + r["side"], fx_day=r["day"],
                   move=dict(direction="down" if sg < 0 else "up", active=r["active"] in (1.0, "1.0"),
                             origin=dict(price=round(ext - sg * float(r["used"]) * adr, 1),
                                         note="opposite extreme of the day so far"),
                             extreme_so_far=ext, close=c, adr=round(adr, 1), hours_into_day=r["hours_in"],
                             range_used_adr=f_(r["used"]), pullback_adr=f_(r["pull"])),
                   methodologies=meth,
                   exhaustion=dict(p_extreme_in=round(float(pe), 3),
                                   td={k: f_(r.get(k), 0) for k in ("h1_setup", "h1_seq", "h1_combo", "h4_setup", "h4_seq",
                                                                    "h4_combo", "d1_setup", "d1_seq", "d1_combo")},
                                   rsi={k: f_(r.get(k), 1) for k in ("h1_rsi", "h4_rsi", "d1_rsi")},
                                   td_rei={k: f_(r.get(k), 1) for k in ("h1_rei", "h4_rei", "d1_rei")},
                                   h1_divergence={1.0: True, 0.0: False}.get(f_(r.get("h1_div"), 0), None),
                                   h4_direction_aligned=f_(r.get("h4_dir_align"), 0), ema20_aligned=f_(r.get("ema20_align"), 0)),
                   model=ver)
        out.append(rec)
    return out


def swing_records(at, now_s, ver):
    out = []
    for tf, days in (("1h", 160), ("4h", 400)):
        X, R, S = ds.main(tf, until=at, live=True, start=(at - timedelta(days=days)).strftime("%Y-%m-%d"))
        allr = X + R + S
        if not allr: continue
        last = max(r["t"] for r in allr)
        if bars.P(last) <= at - (timedelta(hours=1) if tf == "1h" else timedelta(hours=4)): continue   # no new bar this hour
        mX = pickle.load(open(os.path.join(HERE, f"model_{tf}_X.pkl"), "rb"))
        mR = pickle.load(open(os.path.join(HERE, f"model_{tf}_R.pkl"), "rb"))
        status = {"1h_X": "passed its frozen criterion marginally", "1h_R": "passed its frozen criterion",
                  "4h_X": "failed its frozen criterion", "4h_R": "passed its frozen criterion"}
        for kind, rows in (("extension", [r for r in X if r["t"] == last]), ("reversal", [r for r in R if r["t"] == last]),
                           ("state", [r for r in S if r["t"] == last])):
            for r in rows:
                r["dirup"] = 1.0 if r["dir"] == "up" else 0.0
                sg = 1 if r["dir"] == "up" else -1; a = float(r["atr"]); c = float(r["close"])
                E = float(r["En"]) if kind == "reversal" else float(r["E"])
                meth = {}
                if kind == "extension":
                    q = MS.pred_q(mX["q"], MS.matrix([r], mX["feats"]))[0]
                    pe = float(mX["clf"].predict_proba(MS.matrix([r], mX["feats"]))[0, 1])
                    meth[f"extension_model_{tf}"] = dict(model_projection(q, mX["Q"], E, sg, a, c), p_exhausted=round(pe, 3),
                                                         historical_status=status[f"{tf}_X"])
                elif kind == "state":
                    # the latest fresh-extreme projection of THIS move, carried with its own timestamp
                    same = [x for x in X if x["origin_t"] == r["origin_t"] and x["dir"] == r["dir"]]
                    if same:
                        x = same[-1]; x["dirup"] = r["dirup"]
                        q = MS.pred_q(mX["q"], MS.matrix([x], mX["feats"]))[0]
                        pe = float(mX["clf"].predict_proba(MS.matrix([x], mX["feats"]))[0, 1])
                        meth[f"extension_model_{tf}"] = dict(model_projection(q, mX["Q"], float(x["E"]), sg, a, c),
                                                             p_exhausted=round(pe, 3), carried_from=x["t"],
                                                             historical_status=status[f"{tf}_X"])
                else:
                    q = MS.pred_q(mR["q"], MS.matrix([r], mR["feats"]))[0]
                    meth[f"reversal_model_{tf}"] = dict(model_projection(q, mR["Q"], float(r["E0"]), sg, a, c),
                                                        historical_status=status[f"{tf}_R"],
                                                        note="projected extent of the new move from the terminated extreme")
                fams = {k: v for k, v in FAMILIES_SWING.items() if (k == "fibonacci_retracement") == (kind == "reversal")}
                meth.update(level_projections(json.loads(r["cands"]), E, sg, c, fams))
                mv = dict(direction=r["dir"], origin=dict(price=f_(r.get("origin_p"), 1), time=r.get("origin_t")),
                          extreme_so_far=E, extreme_time=r.get("extreme_t"), close=c, atr=round(a, 1),
                          move_size_atr=f_(r.get("move_atr")), move_bars=f_(r.get("move_bars"), 0), pullback_atr=f_(r.get("pull_atr")),
                          reversal_threshold_pips=round(ds.K * a, 1))
                if kind == "reversal":
                    mv.update(terminated_extreme=float(r["E0"]), terminated_move_pips=round(float(r["old_move"]), 1),
                              reversal_confirmed_at=r["t"])
                exh = dict(td=dict(setup=f_(r.get("td_setup"), 0), sequential=f_(r.get("td_seq"), 0), combo=f_(r.get("td_combo"), 0),
                                   htf_setup=f_(r.get("htf_setup"), 0), htf_sequential=f_(r.get("htf_seq"), 0), htf_combo=f_(r.get("htf_combo"), 0)),
                           rsi=f_(r.get("rsi"), 1), rsi_divergence={1.0: True, 0.0: False}.get(f_(r.get("rsi_div"), 0), None),
                           td_rei=f_(r.get("rei"), 1), wave_position_proxy=f_(r.get("leg_n"), 0),
                           leg_ratio_to_previous=f_(r.get("leg_ratio")), htf_direction_aligned=f_(r.get("htf_align"), 0))
                for k_, v in meth.items():
                    if "p_exhausted" in v: exh["p_exhausted_model"] = v["p_exhausted"]
                out.append(dict(id=f"swing|{tf}|{kind}|{r['t']}|{r['dir']}", recorded_at=now_s, as_of=r["t"], scale="swing", tf=tf,
                                kind=kind, move=mv, methodologies=meth, exhaustion=exh, model=ver))
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--at"); a = ap.parse_args()
    now = datetime.now(UTC); now_s = now.isoformat(timespec="seconds")
    if a.at:
        at = bars.P(a.at); outdir = os.path.join(OBS, "illustrations")
    else:
        at = now.replace(minute=0, second=0, microsecond=0); outdir = os.path.join(OBS, "projections")
    os.makedirs(outdir, exist_ok=True)
    recent = live_load5((at - timedelta(days=2)).strftime("%Y-%m-%d"), until=at)
    if not recent or recent[-1]["t"] + timedelta(minutes=5) < at - STALE:
        print(f"{now_s} no candles in the 90 minutes before {at.isoformat()}: market closed or data missing; nothing recorded"); return
    ver = dict(commit=commit(), models_fitted_to="2026-12-03 FX close")
    recs = day_records(at, now_s, ver) + swing_records(at, now_s, ver)
    path = os.path.join(outdir, at.strftime("%Y-%m-%d") + ".jsonl")
    seen = set()
    for f in glob.glob(os.path.join(outdir, "*.jsonl")):
        for line in open(f):
            try: seen.add(json.loads(line)["id"])
            except Exception: pass
    new = [r for r in recs if r["id"] not in seen]
    with open(path, "a") as fh:
        for r in new:
            r["digest"] = digest(r); fh.write(json.dumps(r, default=str) + "\n")
    for r in new:
        m = r["methodologies"]; key = next((k for k in m if "model" in k), None)
        mp = m[key]["projected"] if key else None
        print(f"{r['as_of']} {r['scale']:<5} {r['tf']} {r['kind']:<9} {r['move']['direction']:<4} extreme {r['move']['extreme_so_far']}"
              f"  {key or '-'} {mp}  " + " ".join(f"{k}={v.get('projected')}" for k, v in m.items() if "model" not in k))
    print(f"{now_s} {len(new)} new record(s) -> {path}")


if __name__ == "__main__":
    main()
