"""Resolves the prospective records of observe.py and writes the daily review. Research only, read-only on candles.

  python score.py                 resolve what can be resolved, then write review/<today UTC>.md and review/latest.md
  python score.py --day YYYY-MM-DD   review for that day (resolution runs as well)
  python score.py --dir illustrations   work on the illustrations folder instead (never mixed with projections)

Outcome rules (the same definitions the models were built on):
  swing record (1h / 4h, extension, state, reversal): from the record's time and the move's extreme so far, the move
     terminates when price comes back by the record's reversal threshold (1.5 x ATR) on the 5-minute path; the
     termination price is the extreme reached before that; the reversal is confirmed at that moment. Not confirmed
     within 100 bars: censored.
  day record: the FX day's final low / high, once the day is complete.
Original records are never changed; outcomes are appended to resolutions.jsonl keyed by record id, with the time they
were resolved. Warning time = time of the actual termination minus the time the projection was RECORDED; projections
recorded after the termination are counted as 'after the event', never as predictions.
"""
import os, sys, json, glob, argparse
from datetime import datetime, timezone, timedelta
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import observe  # noqa: E402  (installs the read-only candle loader)
bars = observe.bars
UTC = timezone.utc
P = bars.P
HORIZON_BARS = 100


def load_records(d):
    recs = []
    for f in sorted(glob.glob(os.path.join(d, "*.jsonl"))):
        for line in open(f):
            if line.strip(): recs.append(json.loads(line))
    return recs


def resolve_swing(r, c5, T5):
    mv = r["move"]; sg = 1 if mv["direction"] == "up" else -1
    E = float(mv["extreme_so_far"]); R = float(mv["reversal_threshold_pips"])
    t0 = P(r["as_of"]); tmax = t0 + timedelta(hours=HORIZON_BARS * (4 if r["tf"] == "4h" else 1))
    ext, text = E, t0
    if mv.get("extreme_time"):          # the 5-minute candle inside the record's bars where the extreme so far was made
        a = int(np.searchsorted(T5, P(mv["extreme_time"]).timestamp())); b = int(np.searchsorted(T5, t0.timestamp()))
        hit = [c5[k]["t"] for k in range(a, b) if abs((c5[k]["h"] if sg > 0 else c5[k]["l"]) - E) < 0.05]
        if hit: text = hit[0]
    j = int(np.searchsorted(T5, t0.timestamp()))
    while j < len(c5):
        c = c5[j]
        if c["t"] >= tmax: return dict(status="censored", note="not confirmed within 100 bars")
        if (sg > 0 and c["l"] <= ext - R) or (sg < 0 and c["h"] >= ext + R):
            return dict(status="resolved", actual=round(ext, 1), actual_time=text.isoformat(),
                        confirmed_time=(c["t"] + timedelta(minutes=5)).isoformat(),
                        further_travel_pips=round(sg * (ext - E), 1),
                        further_travel_atr=round(sg * (ext - E) / float(mv["atr"]), 3))
        if (sg > 0 and c["h"] > ext) or (sg < 0 and c["l"] < ext): ext, text = (c["h"] if sg > 0 else c["l"]), c["t"]
        j += 1
    return None   # still open


def resolve_day(r, days, c5, now):
    b = days.get(r["fx_day"])
    if not b or b["known"] > now or c5[b["i1"]]["t"] + timedelta(minutes=5) < b["known"] - timedelta(minutes=30): return None
    seg = c5[b["i0"]:b["i1"] + 1]
    if r["kind"] == "day_low": c = min(seg, key=lambda x: x["l"]); act = c["l"]
    else: c = max(seg, key=lambda x: x["h"]); act = c["h"]
    sg = -1 if r["kind"] == "day_low" else 1; E = float(r["move"]["extreme_so_far"])
    return dict(status="resolved", actual=round(act, 1), actual_time=c["t"].isoformat(), confirmed_time=b["known"].isoformat(),
                further_travel_pips=round(sg * (act - E), 1), further_travel_adr=round(sg * (act - E) / float(r["move"]["adr"]), 3))


def score_methods(r, out):
    """Per methodology: error, inside its range, warning time, advance or after the event."""
    act = out["actual"]; ta = P(out["actual_time"]); rec = P(r["recorded_at"])
    sg = 1 if r["move"]["direction"] == "up" else -1
    res = {}
    for k, m in r["methodologies"].items():
        if m.get("projected") is None: continue
        rg = m.get("range_80") or m.get("range")
        e = dict(projected=m["projected"], error_pips=round(abs(m["projected"] - act), 1),
                 signed_pips=round(sg * (act - m["projected"]), 1))       # >0: the move went beyond the projection
        if rg: e["inside_range"] = min(rg) <= act <= max(rg)
        if "range_50" in m: e["inside_50"] = min(m["range_50"]) <= act <= max(m["range_50"])
        e["warning_hours"] = round((ta - rec).total_seconds() / 3600, 2)
        e["timing"] = "advance" if rec < ta else "after the event"
        res[k] = e
    return res


def run_resolve(d, now):
    recs = load_records(d)
    rpath = os.path.join(os.path.dirname(d.rstrip("/")), "resolutions" + ("" if d.endswith("projections") else "_" + os.path.basename(d)) + ".jsonl")
    done = set()
    if os.path.exists(rpath):
        for line in open(rpath):
            try:
                j = json.loads(line)
                if j["outcome"]["status"] in ("resolved", "censored"): done.add(j["id"])
            except Exception: pass
    todo = [r for r in recs if r["id"] not in done]
    if not todo: return rpath
    start = (min(P(r["as_of"]) for r in todo) - timedelta(days=2)).strftime("%Y-%m-%d")
    c5 = observe.live_load5(start)
    T5 = np.array([c["t"].timestamp() for c in c5])
    days = {b["t"].isoformat(): b for b in bars.build(c5, "1dfx")}
    new = []
    for r in todo:
        out = resolve_swing(r, c5, T5) if r["scale"] == "swing" else resolve_day(r, days, c5, now)
        if out is None: continue
        if out["status"] == "resolved":
            out["methodologies"] = score_methods(r, out)
            if r["scale"] == "swing":
                out["recognition_lag_hours"] = round((P(out["confirmed_time"]) - P(out["actual_time"])).total_seconds() / 3600, 2)
                out["exhausted_actual"] = out["further_travel_atr"] < 0.5
            else:
                out["extreme_in_actual"] = out["further_travel_adr"] < 0.05
        new.append(dict(id=r["id"], resolved_at=now.isoformat(timespec="seconds"), outcome=out))
    with open(rpath, "a") as fh:
        for x in new: fh.write(json.dumps(x) + "\n")
    # completed days' projection files are made read-only (originals are never edited)
    for f in glob.glob(os.path.join(d, "*.jsonl")):
        if os.path.basename(f)[:10] < (now - timedelta(days=1)).strftime("%Y-%m-%d"): os.chmod(f, 0o444)
    return rpath


def med(x): return f"{np.median(x):.1f}" if len(x) else "–"


def review(d, rpath, day, now):
    recs = {r["id"]: r for r in load_records(d)}
    res = {}
    if os.path.exists(rpath):
        for line in open(rpath):
            j = json.loads(line); res[j["id"]] = j
    L = [f"# Termination observation — daily review {day}", "",
         f"Generated {now.isoformat(timespec='minutes')}. Source: `{d}` (original timestamped projections, never edited) "
         f"and `{os.path.basename(rpath)}` (outcomes added later). Research only; no trading use.", ""]
    today = [r for r in recs.values() if r["as_of"][:10] == day]
    L += ["## 1. Recorder", "",
          f"- Records with an as-of time on {day}: {len(today)} "
          f"(day {sum(r['scale'] == 'day' for r in today)}, 1h {sum(r['tf'] == '1h' for r in today)}, 4h {sum(r['tf'] == '4h' for r in today)}).",
          f"- Hours covered: {len(set(r['as_of'] for r in today))}. Records awaiting an outcome (all days): "
          f"{sum(1 for i in recs if i not in res)}.", ""]
    # moves that terminated today: group swing records by (tf, direction, actual termination time)
    ev = {}
    for i, j in res.items():
        o = j["outcome"]
        if o["status"] != "resolved" or i not in recs or o["actual_time"][:10] != day: continue
        r = recs[i]; key = (r["scale"], r["tf"], r.get("kind") if r["scale"] == "day" else r["move"]["direction"], o["actual_time"])
        ev.setdefault(key, []).append((r, o))
    L += [f"## 2. Terminations that occurred on {day}", ""]
    if not ev: L += ["None resolved yet.", ""]
    for key in sorted(ev, key=lambda k: k[3]):
        rows = sorted(ev[key], key=lambda x: x[0]["recorded_at"])
        r0, o0 = rows[0]
        conf = o0.get("confirmed_time", "")
        L += [f"### {key[1]} {key[2]} — actual termination {o0['actual']} at {key[3][11:16]} UTC"
              + (f", reversal confirmed {conf[11:16]} UTC (lag {o0.get('recognition_lag_hours', '–')} h)" if r0["scale"] == "swing" else ""), ""]
        if r0["scale"] == "swing":
            L += [f"Origin {r0['move']['origin'].get('price')} at {str(r0['move']['origin'].get('time'))[:16]}.", ""]
        L += ["| Recorded (as of) | Extreme then | Methodology | Projected | Range | Error (pips) | Warning (h) | Exhaustion then |",
              "|---|---|---|---|---|---|---|---|"]
        lastp = {}
        for r, o in rows:
            ex = r["exhaustion"]; pe = ex.get("p_exhausted_model", ex.get("p_extreme_in"))
            td = ex.get("td", {}); tds = ",".join(f"{k}{int(v)}" for k, v in td.items() if v)
            exs = f"P={pe}" + (f" TD {tds}" if tds else "") + (" div" if ex.get("rsi_divergence") or ex.get("h1_divergence") else "")
            for k, m in o["methodologies"].items():
                if "model" not in k and lastp.get(k) == m["projected"]: continue      # level unchanged: shown once
                lastp[k] = m["projected"]
                rg = r["methodologies"][k].get("range_80") or r["methodologies"][k].get("range")
                L.append(f"| {r['as_of'][5:16]} | {r['move']['extreme_so_far']} | {k} | {m['projected']} | "
                         f"{('–'.join(str(x) for x in rg)) if rg else '–'} | {m['error_pips']} | "
                         f"{m['warning_hours'] if m['timing'] == 'advance' else 'after event'} | {exs} |")
                exs = ""
        L.append("")
    # cumulative accuracy per methodology (advance projections only)
    L += ["## 3. Cumulative accuracy by methodology (projections recorded before the termination)", "",
          "| Scale | Methodology | n | Median error (pips) | Within 5 / 10 pips | Inside its range | Median warning (h) |",
          "|---|---|---|---|---|---|---|"]
    acc = {}
    for i, j in res.items():
        o = j["outcome"]
        if o["status"] != "resolved" or i not in recs: continue
        r = recs[i]
        for k, m in o["methodologies"].items():
            if m["timing"] != "advance": continue
            acc.setdefault((r["scale"] + (" " + r["tf"] if r["scale"] == "swing" else ""), k), []).append(m)
    for (sc, k), ms in sorted(acc.items()):
        e = np.array([m["error_pips"] for m in ms]); ins = [m["inside_range"] for m in ms if "inside_range" in m]
        L.append(f"| {sc} | {k} | {len(ms)} | {med(e)} | {np.mean(e <= 5):.0%} / {np.mean(e <= 10):.0%} | "
                 f"{(f'{np.mean(ins):.0%}') if ins else '–'} | {med([m['warning_hours'] for m in ms])} |")
    L.append("")
    # exhaustion readings against what happened
    L += ["## 4. Exhaustion readings against the outcome (cumulative, advance records)", "",
          "Swing: exhausted = less than 0.5 ATR of further travel. Day: extreme in = less than 0.05 ADR further.", "",
          "| Scale | Reading | n | Actually exhausted | Median further travel (pips) |", "|---|---|---|---|---|"]
    groups = {}
    for i, j in res.items():
        o = j["outcome"]
        if o["status"] != "resolved" or i not in recs: continue
        r = recs[i]
        if P(r["recorded_at"]) >= P(o["actual_time"]) or r.get("kind") == "reversal": continue
        sc = r["scale"] + (" " + r["tf"] if r["scale"] == "swing" else "")
        ex = r["exhaustion"]; act = o.get("exhausted_actual", o.get("extreme_in_actual")); ft = o["further_travel_pips"]
        pe = ex.get("p_exhausted_model", ex.get("p_extreme_in"))
        tdv = ex.get("td", {})
        sigs = {"all records": True,
                "model probability >= 0.6": pe is not None and pe >= 0.6,
                "model probability < 0.3": pe is not None and pe < 0.3,
                "TD Sequential or Combo >= 9 (own timeframe)": any((tdv.get(k) or 0) >= 9 for k in ("sequential", "combo", "h1_seq", "h1_combo")),
                "TD Sequential or Combo >= 9 (higher timeframe)": any((tdv.get(k) or 0) >= 9 for k in ("htf_sequential", "htf_combo", "h4_seq", "h4_combo", "d1_seq", "d1_combo")),
                "RSI divergence": bool(ex.get("rsi_divergence") or ex.get("h1_divergence")),
                "TD REI beyond 45 in the move direction": (ex.get("td_rei") or 0) > 45 if r["scale"] == "swing" else any((v or 0) > 45 for v in (ex.get("td_rei") or {}).values()),
                "model >= 0.6 AND a TD count >= 9": pe is not None and pe >= 0.6 and any((v or 0) >= 9 for v in tdv.values()),
                "model >= 0.6 AND divergence": pe is not None and pe >= 0.6 and bool(ex.get("rsi_divergence") or ex.get("h1_divergence"))}
        for s, on in sigs.items():
            if on: groups.setdefault((sc, s), []).append((act, ft))
    for (sc, s), v in sorted(groups.items()):
        L.append(f"| {sc} | {s} | {len(v)} | {np.mean([a for a, _ in v]):.0%} | {med([f for _, f in v])} |")
    L.append("")
    # combinations: agreement of the level methodologies with the model's 50% range
    L += ["## 5. Combinations: model error by number of other methodologies inside the model's 50% range", "",
          "| Scale | Methodologies agreeing | n | Model median error (pips) | Model inside 80% range |", "|---|---|---|---|---|"]
    comb = {}
    for i, j in res.items():
        o = j["outcome"]
        if o["status"] != "resolved" or i not in recs: continue
        r = recs[i]; mk = next((k for k in r["methodologies"] if "model" in k and "range_50" in r["methodologies"][k]), None)
        if not mk or mk not in o["methodologies"] or o["methodologies"][mk]["timing"] != "advance": continue
        lo, hi = sorted(r["methodologies"][mk]["range_50"])
        n = sum(1 for k, m in r["methodologies"].items() if k != mk and m.get("projected") is not None and lo <= m["projected"] <= hi)
        sc = r["scale"] + (" " + r["tf"] if r["scale"] == "swing" else "")
        comb.setdefault((sc, min(n, 3)), []).append(o["methodologies"][mk])
    for (sc, n), ms in sorted(comb.items()):
        L.append(f"| {sc} | {n if n < 3 else '3+'} | {len(ms)} | {med([m['error_pips'] for m in ms])} | "
                 f"{np.mean([m.get('inside_range', False) for m in ms]):.0%} |")
    L += ["", "Small samples: read these tables as a running log, not as evidence, until several weeks have accumulated.", ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--day"); ap.add_argument("--dir", default="projections"); a = ap.parse_args()
    now = datetime.now(UTC)
    d = os.path.join(observe.OBS, a.dir)
    if not glob.glob(os.path.join(d, "*.jsonl")): print("no records in", d); return
    rpath = run_resolve(d, now)
    day = a.day or now.strftime("%Y-%m-%d")
    txt = review(d, rpath, day, now)
    rd = os.path.join(observe.OBS, "review" if a.dir == "projections" else "review_" + a.dir); os.makedirs(rd, exist_ok=True)
    open(os.path.join(rd, f"{day}.md"), "w").write(txt); open(os.path.join(rd, "latest.md"), "w").write(txt)
    print(f"review -> {os.path.join(rd, day + '.md')}")


if __name__ == "__main__":
    main()
