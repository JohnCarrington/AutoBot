"""How much the engine's results depend on the history store, and the engine's timing with mid on.
For every distinct as_of of the 6-16 Dec recorder swing records, the engine is run
  A: production store + validation store history (the recorder's data; mid on, timed),
  B: production store only (5-minute candles from 25 Oct 2026; no history),
  C: as A but with history_first_before = 18 Nov 2026 (the recorder's exact file choice),
and A is compared with B and with C field by field (move_1h, fib, extent 1h/4h, move_4h, td).
Run: nice -n 19 /opt/autobot/.venv/bin/python research/stp_projection/history_sensitivity.py
"""
import glob, json, os, sys, time
from collections import Counter
from datetime import date, datetime
from pathlib import Path
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, ROOT)
from prices.store import CandleStore  # noqa: E402
from planner.projection import engine, extent  # noqa: E402
Q = extent.Q_KEYS

REC = os.path.expanduser("~/research/termination_observation/projections")
store = CandleStore(Path("/opt/autobot/data/candles/GBPUSD"), 10 ** 6)
hist = CandleStore(Path("/opt/autobot/data/research/stp_validation_store/GBPUSD"), 10 ** 6)
MID = "--no-mid" not in sys.argv
ats = sorted({json.loads(l)["as_of"] for f in glob.glob(os.path.join(REC, "2026-12-*.jsonl")) for l in open(f)
              if '"scale": "swing"' in l})
diffB, diffC = Counter(), Counter(); times = []
for a in ats:
    at = datetime.fromisoformat(a)
    t0 = time.time(); A = engine.compute(None, store, at, history=hist, mid=MID, s1_original=True).as_dict(); times.append(time.time() - t0)
    B = engine.compute(None, store, at, mid=False, s1_original=True).as_dict()
    C = engine.compute(None, store, at, history=hist, history_first_before=date(2026, 11, 18), mid=False, s1_original=True).as_dict()
    for k in ("move_1h", "fib", "move_4h"):
        diffB[k] += A[k] != B[k]; diffC[k] += A[k] != C[k]
    for tf in ("1h", "4h"):
        used = set(extent.load(tf).feats)
        for X, dd in ((B, diffB), (C, diffC)):
            ea, ex = A["extent"][tf], X["extent"][tf]
            if (ea is None) != (ex is None):
                dd["extent " + tf + " presence"] += 1; continue
            if ea is None:
                continue
            dd["extent " + tf + " q10..q90/from/E0"] += any(ea[k] != ex[k] for k in Q + ("from_utc", "terminated_extreme"))
            fa = {k: v for k, v in ea["features"].items() if k in used}; fx = {k: v for k, v in ex["features"].items() if k in used}
            dd["extent " + tf + " model features (exact)"] += fa != fx
            dd["extent " + tf + " other features (exact)"] += ({k: v for k, v in ea["features"].items() if k not in used}
                                                             != {k: v for k, v in ex["features"].items() if k not in used})
    for tf in A["td"]:
        x = dict(A["td"][tf]); x.pop("mid_agrees"); y = dict(B["td"][tf]); y.pop("mid_agrees"); z = dict(C["td"][tf]); z.pop("mid_agrees")
        diffB["td " + tf] += x != y; diffC["td " + tf] += x != z
first = times[0]; times.sort()
print(f"as_of compared: {len(ats)}")
print("A vs B (no history), as_of with a difference:", dict(diffB))
print("A vs C (history first before 18 Nov), as_of with a difference:", dict(diffC))
print(f"timing A (history, mid {'on' if MID else 'off'}): first {first:.2f} s, median {times[len(times)//2]:.2f} s, max {times[-1]:.2f} s")
