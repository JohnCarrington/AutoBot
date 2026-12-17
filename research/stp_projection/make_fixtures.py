"""Build the small fixtures of tests/technical/test_projection_engine.py from the references (research venv).

  store/GBPUSD/5m, history/GBPUSD/5m   40 days of production 5-minute day files (copied, gzipped), split at
                                       18 Nov 2026: days before it in history/, the rest in store/
  expected.json                        the reference results at AT with 40-day windows:
      swing.<tf>: the recorder's dataset.main(live=True) rows: the latest R row (t, dir, E0, atr, features,
                  quantile prices via model.pred_q and observe.model_projection) and the last bar's move
                  (origin, extreme, F levels)
      td.<tf>: reference td.sequential events on reference bars.build bars (sell), and the bars themselves
  trees.json                           40 rows per model from rows_<tf>_R.csv.gz with sklearn's raw predictions
Run: nice -n 19 ~/venvs/research-numpy/bin/python research/stp_projection/make_fixtures.py
"""
import csv, gzip, json, os, pickle, shutil, sys
from datetime import datetime, timedelta, timezone

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SRC = "/home/autobot/worktrees/autobot-termination-model/research/termination_model_20261206"
sys.path.insert(0, SRC)
import dataset as ds  # noqa: E402
import model as MS  # noqa: E402
import observe  # noqa: E402  (model_projection; importing it patches bars.load5 to the live loader)

bars = ds.bars
td = ds.td
UTC = timezone.utc
FIX = os.path.join(ROOT, "tests", "technical", "fixtures", "projection_engine")
PROD = "/opt/autobot/data/candles/GBPUSD/5m"
AT = datetime(2026, 12, 11, 20, 0, tzinfo=UTC)
DAYS = 40
SPLIT = "2026-11-18"


def copy_days():
    start = (AT - timedelta(days=DAYS)).date().isoformat()
    for sub in ("store", "history"):
        shutil.rmtree(os.path.join(FIX, sub), ignore_errors=True)
        os.makedirs(os.path.join(FIX, sub, "GBPUSD", "5m"))
    n = 0
    for f in sorted(os.listdir(PROD)):
        d = f[:10]
        if not (start <= d <= AT.date().isoformat()):
            continue
        src = os.path.join(PROD, f)
        data = gzip.open(src).read() if f.endswith(".gz") else open(src, "rb").read()
        sub = "history" if d < SPLIT else "store"
        with gzip.open(os.path.join(FIX, sub, "GBPUSD", "5m", d + ".csv.gz"), "wb", compresslevel=9) as fh:
            fh.write(data)
        n += 1
    return start, n


def fixture_load5(start="2024-01-01", until=None):
    rows = {}
    for sub in ("history", "store"):
        folder = os.path.join(FIX, sub, "GBPUSD", "5m")
        for f in sorted(os.listdir(folder)):
            if f[:10] < start:
                continue
            for r in csv.DictReader(gzip.open(os.path.join(folder, f), "rt")):
                t = bars.P(r["start_utc"])
                rows[t] = (float(r["sell_open"]), float(r["sell_high"]), float(r["sell_low"]), float(r["sell_close"]))
    out = []
    for t in sorted(rows):
        if until is not None and t + timedelta(minutes=5) > until:
            continue
        o, h, l, c = rows[t]
        out.append(dict(t=t, o=o, h=h, l=l, c=c))
    return out


def clean(v):
    if isinstance(v, (np.floating, float)):
        v = float(v)
        return None if v != v else v
    if isinstance(v, np.integer):
        return int(v)
    return v


def swing(tf, start):
    X, R, S = ds.main(tf, until=AT, live=True, start=start)
    allr = X + R + S
    last = max(r["t"] for r in allr)
    cur = [r for r in allr if r["t"] == last][0]
    m = pickle.load(open(os.path.join(SRC, f"model_{tf}_R.pkl"), "rb"))
    out = dict(last_t=last, dir=cur["dir"], origin_p=clean(cur["origin_p"]), origin_t=cur["origin_t"],
               extreme=clean(cur.get("E", cur.get("En"))), extreme_t=cur["extreme_t"], atr=clean(cur["atr"]),
               cands=json.loads(cur["cands"]), kind="reversal" if cur in R else ("extension" if cur in X else "state"))
    rr = [r for r in R if r["origin_t"] == cur["origin_t"] and r["dir"] == cur["dir"]]
    if rr:
        r = rr[-1]
        r["dirup"] = 1.0 if r["dir"] == "up" else 0.0
        q = MS.pred_q(m["q"], MS.matrix([r], m["feats"]))[0]
        sg = 1 if r["dir"] == "up" else -1
        mp = observe.model_projection(q, m["Q"], float(r["E0"]), sg, float(r["atr"]), float(r["close"]))
        out["reversal"] = dict(t=r["t"], dir=r["dir"], E0=clean(r["E0"]), atr=clean(r["atr"]),
                               feats={f: clean(r.get(f)) for f in m["feats"]}, y=[float(v) for v in q],
                               quantiles=mp["quantiles"])
    else:
        out["reversal"] = None
    return out


def td_events(start):
    c5 = fixture_load5(start, until=AT)
    out = {}
    for tf in ("5m", "15m", "30m", "1h"):
        B = [b for b in bars.build(c5, tf) if b["known"] <= AT]
        _, E = td.sequential(B, dict(light=True))
        out[tf] = dict(n_bars=len(B), first=B[0]["t"].isoformat(), last_known=B[-1]["known"].isoformat(),
                       bars=[[b["t"].isoformat(), b["known"].isoformat(), b["o"], b["h"], b["l"], b["c"]] for b in B]
                       if tf in ("1h",) else None,
                       events=E)
    return out


def trees():
    out = {}
    for tf in ("1h", "4h"):
        m = pickle.load(open(os.path.join(SRC, f"model_{tf}_R.pkl"), "rb"))
        rows = MS.load(tf, "R")
        for r in rows: r["dirup"] = 1.0 if r["dir"] == "up" else 0.0
        X = MS.matrix(rows, m["feats"])
        nan_rows = [i for i in range(len(rows)) if np.isnan(X[i]).any()]
        idx = sorted(set(list(range(0, len(rows), max(1, len(rows) // 30)))[:30] + nan_rows[:10]))
        Xs = X[idx]
        raw = np.column_stack([e.predict(Xs) for e in m["q"]])
        out[tf] = dict(feats=list(m["feats"]), X=[[None if v != v else float(v) for v in x] for x in Xs],
                       raw=[[float(v) for v in p] for p in raw])
    return out


if __name__ == "__main__":
    start, n = copy_days()
    bars.load5 = fixture_load5
    exp = dict(at=AT.isoformat(), days=DAYS, start=start, swing={tf: swing(tf, start) for tf in ("1h", "4h")},
               td=td_events(start))
    with gzip.open(os.path.join(FIX, "expected.json.gz"), "wt") as fh:
        json.dump(exp, fh, default=str)
    with gzip.open(os.path.join(FIX, "trees.json.gz"), "wt") as fh:
        json.dump(trees(), fh)
    print("days", n, "start", start, {tf: (v["kind"], v["reversal"] and v["reversal"]["t"]) for tf, v in exp["swing"].items()},
          {tf: len(v["events"]) for tf, v in exp["td"].items()})
