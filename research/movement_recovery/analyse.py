"""Tables and the pre-registered acceptance check from out/<run>/per_leg.csv and summary.json.

  python analyse.py diagnosis holdout diagnosis_ticks  > out/tables.md
"""
import csv
import json
import statistics as stx
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES = {"A5": "A original NMS (5M)", "A5_legs9dec": "A' 9 Dec leg port (5M)", "B5": "B current analyser (5M)",
         "C5": "C movement model (5M)", "C5b": "C + original break (5M)", "B1": "B hourly layer (1H)",
         "C1": "C movement model (1H)", "B4": "B planner direction (4H)", "C4": "C movement model (4H)"}
# pre-registered comparisons: (C method, comparator, reference timeframe)
PAIRS = [("C5", "B5", "5m"), ("C5", "A5", "5m"), ("C1", "B1", "1h"), ("C1", "A5", "1h"), ("C4", "B4", "4h"),
         ("C5b", "B5", "5m"), ("C5b", "A5", "5m")]


def load(run):
    rows = list(csv.DictReader((HERE / "out" / run / "per_leg.csv").open()))
    for r in rows:
        for k in ("size_pips", "dur_min", "delay_min", "delay_pips", "remaining_pct", "min_with", "min_opposite", "min_none"):
            r[k] = float(r[k]) if r[k] not in ("", "None") else None
        for k in ("carried", "missed", "held_to_end"):
            r[k] = r[k] == "True"
    return rows, json.loads((HERE / "out" / run / "summary.json").read_text())


def med(xs):
    xs = [x for x in xs if x is not None]
    return round(stx.median(xs), 1) if xs else None


def summ(rows):
    rec = [r for r in rows if r["delay_min"] is not None]
    tot = sum(r["dur_min"] for r in rows) or 1
    return {"n": len(rows), "rec": len(rec), "carried": sum(r["carried"] for r in rows), "missed": sum(r["missed"] for r in rows),
            "dmin": med([r["delay_min"] for r in rec]), "dpips": med([r["delay_pips"] for r in rec]),
            "remain": med([r["remaining_pct"] for r in rec]), "held": sum(r["held_to_end"] for r in rec),
            "with": round(100 * sum(r["min_with"] for r in rows) / tot, 1),
            "opp": round(100 * sum(r["min_opposite"] for r in rows) / tot, 1),
            "none": round(100 * sum(r["min_none"] for r in rows) / tot, 1)}


def sel(rows, m, tf, big=False):
    return [r for r in rows if r["method"] == m and r["ref_tf"] == tf and (not big or r["size_pips"] >= 20)]


def table(rows, js, tf, methods, big=False):
    out = [f"| Method | legs | recognised | carried in | missed | median delay min | median delay pips | median % of move left |"
           f" recognised and held | time with / against / neutral % | changes: with / early / false / to neutral |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for m in methods:
        s = summ(sel(rows, m, tf, big))
        ch = js["changes"].get(f"{m}|{tf}", {})
        out.append(f"| {NAMES[m]} | {s['n']} | {s['rec']} | {s['carried']} | {s['missed']} | {s['dmin']} | {s['dpips']} | "
                   f"{s['remain']} | {s['held']} | {s['with']} / {s['opp']} / {s['none']} | "
                   f"{ch.get('with')} / {ch.get('early')} / {ch.get('false')} / {ch.get('to_none')} |")
    return "\n".join(out)


def paired(rows, a, b, tf):
    ra = {(r["t0"], r["dir"]): r for r in sel(rows, a, tf)}
    rb = {(r["t0"], r["dir"]): r for r in sel(rows, b, tf)}
    both = [k for k in ra if k in rb and ra[k]["delay_min"] is not None and rb[k]["delay_min"] is not None]
    if not both:
        return None
    return {"n": len(both), "a_dmin": med([ra[k]["delay_min"] for k in both]), "b_dmin": med([rb[k]["delay_min"] for k in both]),
            "a_dpips": med([ra[k]["delay_pips"] for k in both]), "b_dpips": med([rb[k]["delay_pips"] for k in both]),
            "a_first": sum(ra[k]["delay_min"] < rb[k]["delay_min"] for k in both),
            "b_first": sum(rb[k]["delay_min"] < ra[k]["delay_min"] for k in both)}


def verdict(rows, js, c, b, tf):
    sc, sb = summ(sel(rows, c, tf)), summ(sel(rows, b, tf))
    fc, fb = js["changes"][f"{c}|{tf}"]["false"], js["changes"][f"{b}|{tf}"]["false"]
    tests = {"delay minutes lower": sc["dmin"] is not None and sb["dmin"] is not None and sc["dmin"] < sb["dmin"],
             "delay pips lower": sc["dpips"] is not None and sb["dpips"] is not None and sc["dpips"] < sb["dpips"],
             "no more missed": sc["missed"] <= sb["missed"],
             "no more false changes": fc <= fb,
             "no more time against": sc["opp"] <= sb["opp"]}
    return all(tests.values()), tests, (sc, sb, fc, fb)


def main(runs):
    data = {r: load(r) for r in runs}
    for run, (rows, js) in data.items():
        print(f"\n## {run}: {js['window'][0][:10]} to {js['window'][1][:10]}"
              f"{' (C observations from real ticks where recorded)' if js['ticks'] else ' (completed 5-minute bars)'}\n")
        print(f"Reference movements: 4H {js['legs']['4h']}, 1H {js['legs']['1h']}, 5M {js['legs']['5m']}. "
              f"Missing 5-minute candles: {js['notes']['m5_gaps']}. Bars with ticks: {js['notes']['tick_bars']}.\n")
        print("### 4H movements\n" + table(rows, js, "4h", ["B4", "C4", "B1", "C1", "A5", "B5", "C5"]))
        print("\n### 1H movements (the agreed hourly benchmark)\n" + table(rows, js, "1h", ["B1", "C1", "A5", "A5_legs9dec", "B5", "C5", "C5b"]))
        print("\n### 5M movements (projection zigzag)\n" + table(rows, js, "5m", ["A5", "A5_legs9dec", "B5", "C5", "C5b"]))
        print("\n### 5M movements of 20 pips or more\n" + table(rows, js, "5m", ["A5", "A5_legs9dec", "B5", "C5", "C5b"], big=True))
        print("\n### C observations, judged against the reference movement at the same timeframe\n")
        print("| C reading | observation | n | reference already turned | reference continued | median lag after the turn, min | pips |")
        print("|---|---|---|---|---|---|---|")
        for m, d in js["c_obs"].items():
            for k, v in d.items():
                if k == "reclaim":
                    print(f"| {m} | reclaim | {v['n']} | – | – | – | – |  ")
                    continue
                print(f"| {m} | {k} | {v['n']} | {v['already_turned']} | {v['continued']} | {v['lag_min_median']} | {v['lag_pips_median']} |")
        print("\n### Pre-registered acceptance (criterion 2)\n")
        print("| C | comparator | scale | delay min C/comp | delay pips C/comp | missed C/comp | false C/comp | % time against C/comp | paired (n, C first, comp first, median min C/comp) | result |")
        print("|---|---|---|---|---|---|---|---|---|---|")
        for c, b, tf in PAIRS:
            ok, tests, (sc, sb, fc, fb) = verdict(rows, js, c, b, tf)
            p = paired(rows, c, b, tf)
            ps = "–" if not p else f"{p['n']}, {p['a_first']}, {p['b_first']}, {p['a_dmin']}/{p['b_dmin']}"
            fails = ", ".join(k for k, v in tests.items() if not v)
            print(f"| {c} | {b} | {tf} | {sc['dmin']}/{sb['dmin']} | {sc['dpips']}/{sb['dpips']} | {sc['missed']}/{sb['missed']} | "
                  f"{fc}/{fb} | {sc['opp']}/{sb['opp']} | {ps} | {'PASS' if ok else 'not demonstrated (' + fails + ')'} |")


if __name__ == "__main__":
    main(sys.argv[1:])
