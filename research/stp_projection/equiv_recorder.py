"""Equivalence 2 and 3b: the engine (planner/projection, pure Python) against the live recorder's swing records
(~/research/termination_observation/projections/2026-12-06 .. 2026-12-16.jsonl, recorder commit b458cfd).

For every swing record, the engine is run at the record's as_of on the production candle store, with the STP
validation store as history for the days the production 5-minute store lacks (as the recorder reads them), and with
s1_original=True (the recorder's uncorrected zigzag; the engine's own S1 is the 16 Dec correction, S1_CORRECTION.md).
Compared (prices to 0.1, i.e. equality of the 0.1-rounded values):
  every record (1h with move_1h, 4h with move_4h): direction, origin price and time, extreme and its time, ATR;
  extension/state records: the fibonacci_extension levels F0.618..F2.618;
  reversal records: terminated extreme, confirmation time, and the reversal_model_<tf> quantiles q10..q90, plus the
  recorded exhaustion fields of the row (td setup/sequential/combo, htf, rsi, rei, leg_n, move_size_atr, move_bars,
  pullback_atr, leg_ratio).
Run with the production interpreter (pure Python): nice -n 19 /opt/autobot/.venv/bin/python research/stp_projection/equiv_recorder.py
"""
import glob, json, os, sys, time
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, ROOT)
from prices.store import CandleStore  # noqa: E402
from planner.projection import engine  # noqa: E402

REC = os.path.expanduser("~/research/termination_observation/projections")
store = CandleStore(Path("/opt/autobot/data/candles/GBPUSD"), 10 ** 6)
hist = CandleStore(Path("/opt/autobot/data/research/stp_validation_store/GBPUSD"), 10 ** 6)


def D(x):
    return None if x is None else Decimal(str(round(float(x), 1)))


def iso(t):
    return None if t is None else t.isoformat()


def r_(x, nd):
    return None if x is None else round(float(x), nd)


recs = []
for f in sorted(glob.glob(os.path.join(REC, "2026-12-*.jsonl"))):
    for line in open(f):
        r = json.loads(line)
        if r["scale"] == "swing": recs.append(r)
by_at = defaultdict(list)
for r in recs: by_at[r["as_of"]].append(r)

# overlap check: production vs validation store 5-minute files on the days both hold
both = sorted(set(store.days("5m")) & set(hist.days("5m")))
ov_bad = [d for d in both if [c.prices() + (c.start,) for c in store.read_day("5m", d)] != [c.prices() + (c.start,) for c in hist.read_day("5m", d)]]
print(f"store overlap: {len(both)} days held by both ({both[0] if both else '-'} .. {both[-1] if both else '-'}), differing {len(ov_bad)} {ov_bad}")

n = Counter(); bad = Counter(); notes = []; times = []
for at_s in sorted(by_at):
    at = datetime.fromisoformat(at_s)
    t0 = time.time(); s = engine.compute(None, store, at, history=hist, mid=False, s1_original=True); times.append(time.time() - t0)
    for r in by_at[at_s]:
        tf, kind = r["tf"], r["kind"]; key = f"{tf} {kind}"
        mv = s.move_1h if tf == "1h" else s.move_4h
        m = r["move"]
        if mv is None:
            n[key] += 1; bad[key] += 1; notes.append(f"{r['id']}: engine has no move"); continue
        checks = {
            "dir": (mv["dir"], m["direction"]),
            "origin": (mv["origin"]["price"], D(m["origin"]["price"])),
            "origin_t": (iso(mv["origin"]["utc"]), m["origin"]["time"]),
            "extreme": (mv["extreme"], D(m["extreme_so_far"])),
            "extreme_t": (iso(mv["extreme_utc"]), m["extreme_time"]),
            "atr": (mv["atr"], D(m["atr"])),
        }
        meth = r["methodologies"]
        if kind != "reversal" and tf == "1h":
            fe = meth.get("fibonacci_extension")
            if fe is not None:
                if "levels" in fe:
                    for k, v in fe["levels"].items(): checks["fib " + k] = (s.fib.get(k), D(v))
                else:
                    checks["fib passed"] = (sorted(s.fib.values()), sorted(D(v) for v in fe["passed"]))
                    checks["fib ahead"] = (s.fib_ahead, [])
                n["fib levels compared"] += 1
            else:
                checks["fib none"] = (s.fib, {})
        if kind == "reversal":
            checks["terminated"] = (mv["terminated_extreme"], D(m["terminated_extreme"]))
            checks["confirmed"] = (iso(mv["reversal_utc"]), m["reversal_confirmed_at"])
            ex = s.extent[tf]
            rm = meth.get(f"reversal_model_{tf}")
            if ex is None or rm is None:
                checks["extent present"] = (ex is not None, rm is not None)
            else:
                checks["extent from"] = (iso(ex["from_utc"]), at_s)
                for q, v in rm["quantiles"].items(): checks["q " + q] = (ex[q], D(v))
                n[f"{tf} reversal quantiles compared"] += 1
                f = ex["features"]; e = r["exhaustion"]
                fx = {"td setup": (f.get("td_setup"), e["td"]["setup"]), "td seq": (f.get("td_seq"), e["td"]["sequential"]),
                      "td combo": (f.get("td_combo"), e["td"]["combo"]), "htf setup": (f.get("htf_setup"), e["td"]["htf_setup"]),
                      "htf seq": (f.get("htf_seq"), e["td"]["htf_sequential"]), "htf combo": (f.get("htf_combo"), e["td"]["htf_combo"]),
                      "rsi": (r_(f.get("rsi"), 1), e["rsi"]), "rei": (r_(f.get("rei"), 1), e["td_rei"]),
                      "leg_n": (f.get("leg_n"), e["wave_position_proxy"]), "leg_ratio": (r_(f.get("leg_ratio"), 3), e["leg_ratio_to_previous"]),
                      "move_atr": (r_(f.get("move_atr"), 3), m["move_size_atr"]), "move_bars": (f.get("move_bars"), m["move_bars"]),
                      "pull_atr": (r_(f.get("pull_atr"), 3), m["pullback_atr"])}
                for k, (a, b) in fx.items():
                    a = None if a is None else float(a); b = None if b is None else float(b)
                    checks["feat " + k] = (a, b)
        wrong = {k: v for k, v in checks.items() if v[0] != v[1]}
        n[key] += 1; n["fields"] += len(checks)
        if wrong:
            bad[key] += 1; bad["fields"] += len(wrong); notes.append(f"{r['id']}: {wrong}")
print("records:", dict(n))
print("records with any mismatch:", dict(bad))
for x in notes: print("  ", x)

first = times[0]; times.sort()
print(f"engine calls {len(times)} (mid=False): first (cold) {first:.2f} s, median {times[len(times)//2]:.2f} s, max {times[-1]:.2f} s")
