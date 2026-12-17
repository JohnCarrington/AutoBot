"""Equivalence 1: the ported planner/projection/td.py and bars.py against the frozen references
(demark_methodology_20261205/td.py and bars.py, 1dc1fb0), on the stage 1 sample: bid (sell) 2024, 2025, 2026 and
mid 2026, timeframes M5, M15, M30, H1, H4 (stage 1 data.py loader and its cache, 5-minute candles to 11 Dec 2026),
each calendar year run separately, as stage 1 crosscheck.py.

Compared, all exactly (Python ==, floats included):
  * bars: the reference bars.build vs the port, per timeframe (also 1dfx and 1wfx, all fields incl. known);
  * events: the full event dicts (every kind, Combo included), in order;
  * per-bar state S (light=True, the mode the engine uses) on every run; full state (light=False) on H1 and H4.
The stage 1 count (21,239) excludes Combo events; both counts are reported.
Run: nice -n 19 ~/venvs/research-numpy/bin/python research/stp_projection/equiv_td.py
"""
import os, sys
from collections import Counter
from datetime import datetime, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
REF = "/home/autobot/worktrees/autobot-demark-method/research/demark_methodology_20261205"
ST1 = "/home/autobot/research/projection_techniques_20261215/stage1"
sys.path.insert(0, ST1); sys.path.insert(0, REF)
import data  # noqa: E402  stage 1 loader (read-only cache)
import td as ref_td  # noqa: E402
import bars as ref_bars  # noqa: E402
sys.path.insert(0, ROOT)
from planner.projection import td as my_td, bars as my_bars  # noqa: E402

UTC = timezone.utc
TFS = {"M5": "5m", "M15": "15m", "M30": "30m", "H1": "1h", "H4": "4h"}
tot = Counter(); bad = Counter(); lines = []
for price, year in (("sell", 2024), ("sell", 2025), ("sell", 2026), ("mid", 2026)):
    B5 = data.load5(price, start=datetime(year, 1, 1, tzinfo=UTC), end=datetime(year + 1, 1, 1, tzinfo=UTC))
    for tf in ("1dfx", "1wfx"):
        rb, mb = ref_bars.build(B5, tf), my_bars.build(B5, tf)
        ok = rb == mb; tot["bars_" + tf] += len(rb); bad["bars"] += (not ok)
        lines.append(f"{price} {year} {tf}: bars {len(rb)} identical {ok}")
    for name, tf in TFS.items():
        rb, mb = ref_bars.build(B5, tf), my_bars.build(B5, tf)
        same_bars = rb == mb
        bad["bars"] += (not same_bars)
        S1, E1 = ref_td.sequential(rb, dict(light=True))
        S2, E2 = my_td.sequential(rb, dict(light=True))
        ev_ok = E1 == E2; st_ok = S1 == S2
        full = ""
        if name in ("H1", "H4"):
            F1 = ref_td.sequential(rb); F2 = my_td.sequential(rb)
            fo = F1 == F2; bad["full"] += (not fo); full = f" full-state identical {fo}"
        n = len(E1); nc = sum(1 for e in E1 if not e["kind"].startswith("combo"))
        tot["events"] += n; tot["events_no_combo"] += nc; tot["bars"] += len(rb)
        kinds = Counter(e["kind"] for e in E1)
        if not ev_ok:
            diff = sum(1 for a, b in zip(E1, E2) if a != b) + abs(len(E1) - len(E2)); bad["events"] += diff
        bad["state"] += (not st_ok)
        lines.append(f"{price} {year} {name}: bars {len(rb)} (bars identical {same_bars}) events {n} "
                     f"(non-Combo {nc}) identical {ev_ok}; light state identical {st_ok}{full}  {dict(kinds)}")
        print(lines[-1], flush=True)
print(f"TOTAL bars {tot['bars']}, events {tot['events']} (non-Combo {tot['events_no_combo']}); "
      f"mismatching events {bad['events']}, state runs differing {bad['state']}, bar sets differing {bad['bars']}, "
      f"full-state runs differing {bad['full']}")
for l in lines[:]:
    if "1dfx" in l or "1wfx" in l: print(l)
