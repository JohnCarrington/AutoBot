"""Scores the prospective records (observe.py) once their FX day is complete. Research only, read-only.

For every record of a completed day: the actual final low/high, the error of the projected termination price in pips,
whether the actual extreme fell inside the 50% and 80% bands, and whether the extreme was already in. Also the same
error for 'B1, the extreme is already in' and for each logged level used as the projection, so the record keeps
measuring every analytical family.
  python score.py [records.jsonl]
"""
import os, sys, json
from datetime import datetime, timezone, timedelta
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import observe  # noqa: E402  (installs the read-only live candle loader)
bars = observe.bars
UTC = timezone.utc


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(observe.OBS, "records.jsonl")
    recs = [json.loads(l) for l in open(path) if l.strip()]
    if not recs: print("no records"); return
    start = min(r["fx_day"] for r in recs)[:10]
    c5 = bars.load5((datetime.fromisoformat(start) - timedelta(days=2)).strftime("%Y-%m-%d"))
    D = {b["t"].isoformat(): b for b in bars.build(c5, "1dfx")}
    now = datetime.now(UTC); done = []
    for r in recs:
        b = D.get(r["fx_day"])
        if not b or b["known"] > now or c5[b["i1"]]["t"] + timedelta(minutes=5) < b["known"] - timedelta(minutes=30): continue
        act = b["l"] if r["side"] == "low" else b["h"]
        sg = -1 if r["side"] == "low" else 1
        e = abs(r["projected"] - act); bd = r["band"]
        lo80, hi80 = sorted((bd["q10"], bd["q90"])); lo50, hi50 = sorted((bd["q25"], bd["q75"]))
        lv = {k: abs((v if sg * (v - r["extreme_so_far"]) > 0 else r["extreme_so_far"]) - act) for k, v in r["levels"].items()}
        done.append(dict(r=r, err=e, b1=abs(r["extreme_so_far"] - act), in80=lo80 <= act <= hi80, in50=lo50 <= act <= hi50,
                         was_in=sg * (act - r["extreme_so_far"]) < 0.05 * r["adr"], lv=lv))
    print(f"{len(recs)} records, {len(done)} on completed days")
    if not done: return
    for lbl, sel in (("all", lambda d: True), ("active side", lambda d: d["r"]["active"]),
                     ("active, hours <= 10", lambda d: d["r"]["active"] and d["r"]["hours_in"] <= 10)):
        s = [d for d in done if sel(d)]
        if not s: continue
        e = np.array([d["err"] for d in s]); b1 = np.array([d["b1"] for d in s])
        pin = np.array([d["r"]["p_extreme_in"] for d in s]); win = np.array([d["was_in"] for d in s], float)
        print(f"-- {lbl}: n {len(s)}, days {len(set(d['r']['fx_day'] for d in s))}")
        print(f"   projected price: median error {np.median(e):.1f} pips (B1 {np.median(b1):.1f}); mean {e.mean():.1f} (B1 {b1.mean():.1f})")
        print(f"   band coverage: 80% band {np.mean([d['in80'] for d in s]):.0%}, 50% band {np.mean([d['in50'] for d in s]):.0%}")
        print(f"   P(extreme in): mean predicted {pin.mean():.2f}, actual {win.mean():.2f}, Brier {np.mean((pin - win) ** 2):.3f}")
        keys = sorted(set(k for d in s for k in d["lv"]))
        print("   logged levels used as the projection, median error (pips): " +
              ", ".join(f"{k} {np.median([d['lv'][k] for d in s if k in d['lv']]):.1f}" for k in keys))


if __name__ == "__main__":
    main()
