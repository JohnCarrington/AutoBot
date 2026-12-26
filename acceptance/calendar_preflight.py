"""Read-only D1/W1 directional-data preflight against a stable candle-store copy.

Run using the intended production settings and a snapshot of the production
GBPUSD candle folder. Never changes any price or metadata. Exit code 2 means
a mismatch, missing history or structural error requires review. Proposed
repairs are shown only when genuine M5 components prove exact OHLC and counts.
"""
import argparse
import json
from pathlib import Path

from acceptance.repair_calendar_metadata import repaired_candle
from config.settings_loader import load_settings
from prices.calendar import Boundaries, MarketHours
from prices.checks import file_problems
from prices.store import CandleStore


def inspect_calendar(folder, settings):
    st = CandleStore(Path(folder), 10**6)
    b = Boundaries(settings.candles, MarketHours(settings.market_hours))
    report = {"source": str(st.folder), "counts": {}, "problems": [],
              "proposed_repairs": [], "incomplete": {}, "broker_counts_unknown": {}}
    for tf in ("1d", "1w"):
        n = incomplete = unknown = 0
        for day in st.days(tf):
            try:
                rows = st.read_day(tf, day)
                report["problems"].extend(file_problems(tf, day, rows, b))
                for c in rows:
                    n += 1
                    first = b.hours.next_open(c.start)
                    if first >= c.end or b.bucket(tf, first) != (c.start, c.end):
                        report["problems"].append(f"{tf} {c.start}: incompatible calendar boundaries")
                        continue
                    expected = b.expected_parts(c.start, c.end)
                    if c.parts == c.expected_parts == 0:
                        unknown += 1
                        continue
                    if not 0 < c.parts <= expected:
                        report["problems"].append(f"{tf} {c.start}: invalid actual count {c.parts}/{expected}")
                        continue
                    incomplete += int(c.parts < expected)
                    if c.expected_parts != expected:
                        kids = [x for x in st.read_range("5m", c.start, c.end) if x.end <= c.end]
                        _, rec = repaired_candle(c, kids, b)
                        if rec:
                            report["proposed_repairs"].append(rec)
            except Exception as exc:
                report["problems"].append(f"{tf} {day}: {type(exc).__name__}: {exc}")
        report["counts"][tf] = n
        report["incomplete"][tf] = incomplete
        report["broker_counts_unknown"][tf] = unknown
        if not n:
            report["problems"].append(f"no stored {tf} history")
    report["metadata_valid"] = not report["problems"] and not report["proposed_repairs"]
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--settings", required=True)
    p.add_argument("--switches", required=True)
    p.add_argument("--source", required=True, help="stable pair-specific candle folder, not the tick folder")
    a = p.parse_args()
    s = load_settings(Path(a.settings), switches_from=Path(a.switches)).for_pair("GBPUSD")
    report = inspect_calendar(a.source, s)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["metadata_valid"] else 2)
