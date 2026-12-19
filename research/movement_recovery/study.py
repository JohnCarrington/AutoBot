"""Chronological functional study: A (original NMS), B (current Market Analyser), C (foundation + AutoBot providers).

  python study.py <name> <start ISO> <end ISO> [--ticks]

Reference movements (retrospective; NEVER fed to any method): existing AutoBot swing rules applied after the fact
  4H  planner.structure.swings 4h  (3 each side, 40 pips within 6)   [planner] h4_swing_*
  1H  planner.structure.swings 1h  (3 each side, 20 pips within 6)   [levels] turning_*  (the agreed hourly benchmark)
  5M  planner.projection.swings.zigzag on 5m (reversal 1.5 x ATR14)  (the live projection's swing rule; no 5M
      turning-level setting exists, so this is the only existing 5-minute leg rule; scale mismatch reported)
Consecutive pivots of one kind keep the more extreme. A movement begins at the END of the 5-minute bar holding its
origin extreme (the earliest moment that bar is complete) and ends at the end of the bar holding the next pivot.
Durations count market time only (number of 5-minute bars x 5).
No profit, no trades, no thresholds added.
"""
from __future__ import annotations

import json
import statistics as stx
import sys
from bisect import bisect_left, bisect_right
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adapters as A  # noqa: E402
from planner.projection.swings import atr14, zigzag  # noqa: E402
from planner.structure import swings  # noqa: E402

UTC = timezone.utc
OUT = HERE / "out"
PRIMARY = {"5m": ["A5", "A5_legs9dec", "B5", "C5", "C5b"], "1h": ["B1", "C1"], "4h": ["B4", "C4"]}
ALL = ["A5", "A5_legs9dec", "B5", "C5", "C5b", "B1", "C1", "B4", "C4"]
CTF = {"C5": "5m", "C5b": "5m", "C1": "1h", "C4": "4h"}


# ---- reference movements ---------------------------------------------------------------------------------------------

def _alternate(piv):
    seq = []
    for p in piv:
        if seq and seq[-1]["kind"] == p["kind"]:
            if (p["kind"] == "high" and p["price"] > seq[-1]["price"]) or (p["kind"] == "low" and p["price"] < seq[-1]["price"]):
                seq[-1] = p
            continue
        seq.append(p)
    return seq


def _bar_end_of_extreme(m5, kind, price, a, b):
    for c in m5:
        if a <= c.start < b and (c.sell_high if kind == "high" else c.sell_low) == price:
            return c.end
    return None


def reference_pivots(s, m5, h1, h4):
    out = {}
    for tf, cs, span in (("1h", h1, timedelta(hours=1)), ("4h", h4, timedelta(hours=4))):
        piv = []
        for x in swings(s, cs, tf):
            t = _bar_end_of_extreme(m5, x.kind, x.price, x.candle_utc, x.candle_utc + span)
            if t is None:
                continue                                   # outside the 5-minute record
            piv.append({"kind": x.kind, "price": x.price, "t": t})
        out[tf] = _alternate(sorted(piv, key=lambda p: p["t"]))
    B = [{"h": float(c.sell_high), "l": float(c.sell_low), "c": float(c.sell_close)} for c in m5]
    _, zz = zigzag(B, atr14(B))
    piv = [{"kind": "high" if k == "H" else "low", "price": m5[i].sell_high if k == "H" else m5[i].sell_low,
            "t": m5[i].end} for k, _p, i, _ic in zz[1:]]             # [0] is the zigzag's artificial seed
    out["5m"] = _alternate(piv)
    return out


def legs_of(piv):
    return [{"dir": "up" if a["kind"] == "low" else "down", "t0": a["t"], "p0": a["price"], "t1": b["t"],
             "p1": b["price"]} for a, b in zip(piv, piv[1:])]


# ---- measurement -------------------------------------------------------------------------------------------------------

class Clock:
    """Market time from the 5-minute record: minutes = 5 x number of bar ends in (a, b]."""

    def __init__(self, m5):
        self.ends = [c.end for c in m5]
        self.close = {c.end: c.sell_close for c in m5}

    def minutes(self, a, b):
        return 5 * (bisect_right(self.ends, b) - bisect_right(self.ends, a))

    def price(self, t):
        i = bisect_right(self.ends, t) - 1
        return self.close[self.ends[i]] if i >= 0 else None


def reading_series(rec):
    return [(t, v) for t, v, _ in rec.changes]


def at(series, t):
    i = bisect_right([x[0] for x in series], t) - 1
    return series[i][1] if i >= 0 else "none"


def per_leg(series, legs, clk, ppp):
    rows = []
    ts = [x[0] for x in series]
    for L in legs:
        d, sg = L["dir"], (1 if L["dir"] == "up" else -1)
        size = (L["p1"] - L["p0"]) * sg / ppp
        r0 = at(series, L["t0"])
        i0, i1 = bisect_right(ts, L["t0"]), bisect_right(ts, L["t1"])
        inside = series[i0:i1]
        recog = next((t for t, v in inside if v == d), None)
        carried = r0 == d
        row = {"dir": d, "t0": L["t0"], "t1": L["t1"], "p0": L["p0"], "p1": L["p1"], "size_pips": float(size),
               "dur_min": clk.minutes(L["t0"], L["t1"]), "reading_at_origin": r0, "carried": carried}
        # time with each reading over the leg (market minutes)
        cuts = [L["t0"]] + [t for t, _ in inside] + [L["t1"]]
        vals = [r0] + [v for _, v in inside]
        tm = {"with": 0, "opposite": 0, "none": 0}
        for a, b, v in zip(cuts, cuts[1:], vals):
            k = "with" if v == d else "none" if v == "none" else "opposite"
            tm[k] += clk.minutes(a, b)
        row.update({f"min_{k}": v for k, v in tm.items()})
        if recog is not None and not carried:
            pr = clk.price(recog)
            row.update(recognised=recog, delay_min=clk.minutes(L["t0"], recog),
                       delay_pips=float((pr - L["p0"]) * sg / ppp),
                       remaining_pct=float(((L["p1"] - pr) * sg / ppp) / size * 100) if size else None)
            after = [v for t, v in inside if t > recog]
            row["held_to_end"] = all(v == d for v in after)
        row["missed"] = (not carried) and recog is None
        rows.append(row)
    return rows


def classify_changes(series, legs, start, end):
    """Each change INTO up/down inside the window: with the reference movement, early (held until the reference
    turned its way), or false (the reference never turned its way while it was held)."""
    out = {"with": 0, "early": 0, "false": 0, "to_none": 0, "total": 0, "false_list": []}
    for k, (t, v) in enumerate(series):
        if not (start <= t < end):
            continue
        out["total"] += 1
        if v == "none":
            out["to_none"] += 1
            continue
        L = next((x for x in legs if x["t0"] < t <= x["t1"]), None)
        if L is None:
            continue
        if L["dir"] == v:
            out["with"] += 1
            continue
        until = series[k + 1][0] if k + 1 < len(series) else end
        if until >= L["t1"]:
            out["early"] += 1
        else:
            out["false"] += 1
            out["false_list"].append(t)
    return out


OBS_AGAINST = ("protection_breach_observed", "beyond_protection_at_observation")
DETERIORATION = {"up": ("lower_high", "lower_low"), "down": ("higher_low", "higher_high")}


def c_observations(events, rec, legs, clk, ppp, tf, start, end):
    """C's immediate observations against its own established leg, judged against the reference movement in
    progress when they were observed: 'already turned' (the reference movement is already the other way) or
    'continued' (the reference movement still had the leg's direction and went on)."""
    ser = reading_series(rec)
    res = {}
    for name, kinds in (("breach", OBS_AGAINST), ("wick_only", ("wick_beyond_close_inside",)),
                        ("reclaim", ("protection_reclaim_observed",)), ("invalidation", ("structural_invalidation",)),
                        ("deterioration", None)):
        rows = []
        for e in events:
            if e.timeframe != tf or not (start <= e.known < end):
                continue
            legd = at(ser, e.known - timedelta(microseconds=1))
            if legd not in ("up", "down"):
                continue
            if kinds is None:
                if e.kind not in DETERIORATION[legd]:
                    continue
            elif e.kind not in kinds:
                continue
            L = next((x for x in legs if x["t0"] < e.known <= x["t1"]), None)
            if L is None:
                continue
            if name == "reclaim":
                verdict = "with reference" if L["dir"] == legd else "against reference"
            else:
                verdict = "already turned" if L["dir"] != legd else "continued"
            rows.append({"t": e.known, "kind": e.kind, "leg": legd, "verdict": verdict,
                         "lag_min": clk.minutes(L["t0"], e.known) if L["dir"] != legd else None,
                         "lag_pips": float(abs((e.price if e.price is not None else clk.price(e.known)) - L["p0"]) / ppp)
                         if L["dir"] != legd else None})
        res[name] = rows
    return res


def turn_timeline(legs, series_by_method, events, clk, ppp, tf, start, end):
    """For each reference turn (the start of every movement after the first): first contradiction observed by C
    (breach of the old leg's protection), first directional recognition by each method."""
    rows = []
    for L in legs[1:]:
        if not (start <= L["t0"] < end):
            continue
        r = {"t0": L["t0"], "dir": L["dir"], "p0": float(L["p0"]), "size_pips": float(abs(L["p1"] - L["p0"]) / ppp),
             "t1": L["t1"]}
        first_obs = next((e for e in events if e.timeframe == tf and e.kind in OBS_AGAINST + ("wick_beyond_close_inside",)
                          and L["t0"] - timedelta(minutes=0) < e.known <= L["t1"]), None)
        r["C_first_contradiction"] = None if first_obs is None else (first_obs.known, first_obs.kind)
        for m, ser in series_by_method.items():
            t = next((t for t, v in ser if L["t0"] < t <= L["t1"] and v == L["dir"]), None)
            r[m] = t
        rows.append(r)
    return rows


def summarise(rows):
    rec = [r for r in rows if r.get("recognised")]
    med = lambda xs: round(stx.median(xs), 1) if xs else None  # noqa: E731
    n = len(rows)
    tot = sum(r["dur_min"] for r in rows) or 1
    return {"legs": n, "recognised": len(rec), "carried": sum(r["carried"] for r in rows),
            "missed": sum(r["missed"] for r in rows),
            "missed_pips_median": med([r["size_pips"] for r in rows if r["missed"]]),
            "delay_min_median": med([r["delay_min"] for r in rec]),
            "delay_pips_median": med([r["delay_pips"] for r in rec]),
            "remaining_pct_median": med([r["remaining_pct"] for r in rec if r["remaining_pct"] is not None]),
            "recognised_and_held": sum(1 for r in rec if r.get("held_to_end")),
            "share_with": round(100 * sum(r["min_with"] for r in rows) / tot, 1),
            "share_opposite": round(100 * sum(r["min_opposite"] for r in rows) / tot, 1),
            "share_none": round(100 * sum(r["min_none"] for r in rows) / tot, 1)}


# ---- run -------------------------------------------------------------------------------------------------------------

def main(argv):
    name, a, b = argv[0], datetime.fromisoformat(argv[1]), datetime.fromisoformat(argv[2])
    ticks = "--ticks" in argv
    out = OUT / name
    out.mkdir(parents=True, exist_ok=True)
    r = A.run(a, b, tick_mode=ticks)
    s, m5, h1, h4 = r["settings"], r["m5"], r["h1"], r["h4"]
    ppp = Decimal(s.market.points_per_pip)
    clk = Clock(m5)
    piv = reference_pivots(s, m5, h1, h4)
    legs = {tf: [L for L in legs_of(p) if a <= L["t0"] < b] for tf, p in piv.items()}
    alllegs = {tf: legs_of(p) for tf, p in piv.items()}
    report = {"window": [a.isoformat(), b.isoformat()], "ticks": ticks, "notes": {
        "m5_gaps": len(r["notes"]["m5_gaps"]), "tick_bars": r["notes"]["tick_bars"],
        "bar_only_bars": r["notes"]["bar_only_bars"]}, "legs": {tf: len(v) for tf, v in legs.items()},
        "per_method": {}, "changes": {}, "c_obs": {}, "turns": {}}
    series = {m: reading_series(r["rec"][m]) for m in ALL}
    per_leg_rows = {}
    for tf in ("5m", "1h", "4h"):
        for m in ALL:
            rows = per_leg(series[m], legs[tf], clk, ppp)
            per_leg_rows[(m, tf)] = rows
            report["per_method"][f"{m}|{tf}"] = summarise(rows)
            ch = classify_changes(series[m], alllegs[tf], a, b)
            report["changes"][f"{m}|{tf}"] = {k: v for k, v in ch.items() if k != "false_list"}
    for m, tf in CTF.items():
        ev = r["cb_events"] if m == "C5b" else r["c_events"]
        obs = c_observations(ev, r["rec"][m], alllegs[tf], clk, ppp, tf, a, b)
        report["c_obs"][m] = {k: {"n": len(v), "already_turned": sum(x["verdict"] == "already turned" for x in v),
                                  "continued": sum(x["verdict"] == "continued" for x in v),
                                  "lag_min_median": (round(stx.median([x["lag_min"] for x in v if x["lag_min"] is not None]), 1)
                                                     if any(x["lag_min"] is not None for x in v) else None),
                                  "lag_pips_median": (round(stx.median([x["lag_pips"] for x in v if x["lag_pips"] is not None]), 1)
                                                      if any(x["lag_pips"] is not None for x in v) else None)}
                            for k, v in obs.items() if k != "reclaim"}
        report["c_obs"][m]["reclaim"] = {"n": len(obs["reclaim"]),
                                         "with_reference": sum(x["verdict"] == "with reference" for x in obs["reclaim"])}
    for tf in ("5m", "1h", "4h"):
        ms = {m: series[m] for m in PRIMARY[tf]}
        report["turns"][tf] = turn_timeline(alllegs[tf], ms, r["c_events"], clk, ppp, tf, a, b)
    (out / "summary.json").write_text(json.dumps(report, indent=1, default=str))
    # per-leg CSV
    import csv
    with (out / "per_leg.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        cols = ["method", "ref_tf", "dir", "t0", "t1", "p0", "p1", "size_pips", "dur_min", "reading_at_origin", "carried",
                "recognised", "delay_min", "delay_pips", "remaining_pct", "held_to_end", "missed", "min_with",
                "min_opposite", "min_none"]
        w.writerow(cols)
        for (m, tf), rows in per_leg_rows.items():
            for x in rows:
                w.writerow([m, tf] + [x.get(c) for c in cols[2:]])
    # readings timeline for charts
    tl = {"series": {m: [(t.isoformat(), v) for t, v in series[m]] for m in ALL},
          "price": [(c.end.isoformat(), float(c.sell_high), float(c.sell_low), float(c.sell_close)) for c in m5 if c.end >= a],
          "pivots": {tf: [(p["t"].isoformat(), p["kind"], float(p["price"])) for p in v] for tf, v in piv.items()},
          "c_events": [(e.known.isoformat(), e.timeframe, e.kind, float(e.price) if e.price is not None else None)
                       for e in r["c_events"] if e.known >= a and e.kind not in ("extension", "first_observed_extreme")]}
    (out / "timeline.json").write_text(json.dumps(tl))
    print(json.dumps({k: report[k] for k in ("notes", "legs")}, default=str))
    return report


if __name__ == "__main__":
    main(sys.argv[1:])
