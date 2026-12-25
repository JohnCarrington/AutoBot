"""The shared assessment of one pair over the archive: python -m financial.seven.assess OUT PAIR START WEEKS

One line for each finished 5-minute candle (market_structure/context_assessment.py context_line), by the operational assessment itself,
warmed as a run that never stopped. The blocks do not depend on each other.

One thing is made shorter, and only here: the hourly layer works out the indicators of the 300 candles before each candle to read one
fact, whether the 5-minute bands are compressed. That reading needs the last 32 candles (20 for the band, 6 more for its slope, 6 for the
narrowing and the quiet closes), it changes no state (classify.py: only a note), and WINDOW gives 48. tests/technical/test_seven_20261225.py
compares the lines with the full window's."""
from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

UTC, WINDOW = timezone.utc, 48


def lines(pair: str, a: datetime, b: datetime, window: int = WINDOW, store: Path | None = None):
    from acceptance import fast
    from analyser import context
    from financial.assess import TRIM, small_memory
    from financial.seven.market import STORE, settings
    from market_structure.context_assessment import context_line
    from market_structure.htf import Live, ReadOnlyStore
    s = settings(pair)
    if not lines.__dict__.get("ready"):
        fast.install(s)
        small_memory()
        step = Live.step

        def trimmed(self, *x, **k):
            for f in TRIM:
                f()
            return step(self, *x, **k)
        Live.step = trimmed
        lines.ready = True
    context.FEATURE_WINDOW = window
    st = ReadOnlyStore(store or STORE / pair, 10**6)
    live = Live.warmed(a, settings=s, store=st, evidence=False)
    for c in sorted(st.read_range("5m", a, b), key=lambda x: x.start):
        live.step(c)
        yield context_line(live, c, s.chart.price)


def main(argv: list[str]) -> int:
    out, pair, start, weeks = Path(argv[0]) / argv[1], argv[1], date.fromisoformat(argv[2]), int(argv[3])
    out.mkdir(parents=True, exist_ok=True)
    done = out / f"{start}.jsonl"
    if done.exists():
        return 0
    a = datetime.combine(start, datetime.min.time(), UTC)
    tmp = out / f"{start}.part{os.getpid()}"
    with tmp.open("w") as f:
        for r in lines(pair, a, a + timedelta(weeks=weeks)):
            f.write(json.dumps(r, separators=(",", ":")) + "\n")
    tmp.rename(done)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
