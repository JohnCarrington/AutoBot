"""Parity check for retiring the Breakout hourly-range setup's own engine onto the shared assessment (owner, 20 Dec:
"Do not create additional independent copies of market structure or directional assessment").

Steps Breakout's HourlyRangeSource (strategies/breakout/hourly_range.py from branch breakout-hourly-range-20261220,
given as a file path, unchanged) and the shared assessment's H1Layer on the same stored 5-minute candles, and compares
every confirmed breakout (candle, direction, top, bottom, since, reason) and every hourly-movement reading. Read only.

  python htf_breakout_parity.py BREAKOUT_HOURLY_RANGE_PY START_ISO END_ISO OUT_JSON
"""
from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adapters as A  # noqa: E402
import htf_context as H  # noqa: E402


def main(path, a, b, out):
    spec = importlib.util.spec_from_file_location("breakout_hourly_range", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    s = A.settings()
    st = H.open_store()
    a = datetime.fromisoformat(a).replace(tzinfo=timezone.utc)
    b = datetime.fromisoformat(b).replace(tzinfo=timezone.utc)
    src = mod.HourlyRangeSource(s, st)
    layer = H.H1Layer(s, st)
    rows, same, diff = [], 0, []
    for c in st.read_range("5m", a, b):
        if c.end > b:
            continue
        x = src.at(c)
        layer.step(c)
        lb = layer.last_break if layer.last_break and layer.last_break["at"] == c.end else None
        ours = None if lb is None else (lb["direction"], str(lb["top"]), str(lb["bottom"]),
                                        None if lb["since"] is None else lb["since"].isoformat(), lb["reason"])
        theirs = None if x is None else (x.direction, str(x.top), str(x.bottom),
                                         None if x.since is None else x.since.isoformat(), x.reason)
        if ours == theirs:
            same += 1
        else:
            diff.append(dict(t=c.end.isoformat(), shared=ours, breakout=theirs))
        if theirs or ours:
            rows.append(dict(t=c.end.isoformat(), shared=ours, breakout=theirs))
    res = dict(window=[a.isoformat(), b.isoformat()], m5=same + len(diff), identical=same, differences=diff,
               breakouts=rows, source=str(path))
    Path(out).write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(dict(m5=res["m5"], identical=same, differences=len(diff), breakouts=len(rows))))


if __name__ == "__main__":
    main(*sys.argv[1:5])
