"""The shared assessment of the historical archive, worked out once and then read by every profile alike.

    python -m financial.assess OUT START WEEKS          one block of weeks -> OUT/<START>.jsonl

One line per finished 5-minute candle: what market_structure/htf.py's Live (the operational assessment itself, warmed as a run that
never stopped) holds at its close. The blocks are independent, so they can run side by side. The candles are read, never
written."""
from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

UTC = timezone.utc
STORE = Path("/opt/autobot/data/research/stp_phase_store/GBPUSD")


def small_memory(keep: int = 40) -> None:
    """The harness's accelerator keeps every indicator window it has worked out (a replayed day asks for them again). A walk
    through years never does: only the last few are kept, so that blocks can run side by side."""
    from analyser import features
    f = features.compute
    windows = dict(zip(f.__code__.co_freevars, f.__closure__))["windows"].cell_contents
    TRIM.append(lambda: windows.clear() if len(windows) > keep else None)


TRIM: list = []


def main(argv: list[str]) -> int:
    from acceptance import fast
    from config.settings_loader import load_settings
    from market_structure.htf import Live, ReadOnlyStore
    from market_structure.pair_assessment import shared_line
    out, start, weeks = Path(argv[0]), date.fromisoformat(argv[1]), int(argv[2])
    done = out / f"{start}.jsonl"
    if done.exists():
        return 0
    s = load_settings().for_pair("GBPUSD")
    fast.install(s)
    small_memory()
    st = ReadOnlyStore(STORE, 10**6)
    a = datetime.combine(start, datetime.min.time(), UTC)
    b = a + timedelta(weeks=weeks)
    step = Live.step

    def trimmed(self, *x, **k):
        for f in TRIM:
            f()
        return step(self, *x, **k)
    Live.step = trimmed                                 # the warm-up steps too
    live = Live.warmed(a, settings=s, store=st, evidence=False)
    side = s.chart.price
    tmp = out / f"{start}.part{os.getpid()}"
    with tmp.open("w") as f:
        for c in sorted(st.read_range("5m", a, b), key=lambda x: x.start):
            live.step(c)
            f.write(json.dumps(shared_line(live, c, side), separators=(",", ":")) + "\n")
    tmp.rename(done)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
