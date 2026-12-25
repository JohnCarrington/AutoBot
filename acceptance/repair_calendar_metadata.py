"""Repair historical D1/W1 expected-part metadata in a NEW acceptance input tree.

No broker/live stores modified. A mismatching row is repairable only if its
calendar start/end already agree and all genuinely stored 5-minute components
are unique open slots, match the reported actual count, and reconstruct every
bid/offer OHLC exactly. Missing bars stay missing, and remain marked incomplete.
No price, actual component count, date label, session setting or tick file is
altered. Other discrepancies stop the repair; never silently waive validation.
"""
from dataclasses import replace
from pathlib import Path
import argparse
import json
import shutil

from config.settings_loader import load_settings
from prices.calendar import Boundaries, MarketHours
from prices.model import build_from
from prices.store import CandleStore

def repaired_candle(candle, children, boundaries):
    c = candle
    first = boundaries.hours.next_open(c.start)
    if first >= c.end or boundaries.bucket(c.timeframe, first) != (c.start,c.end):
        raise ValueError(f"{c.timeframe} {c.start}: incompatible calendar boundaries")
    slots = set(boundaries.hours.open_slots(c.start,c.end))
    expected = len(slots)
    if c.expected_parts == expected or c.parts == c.expected_parts == 0:
        return c, None
    actual = sorted(children, key=lambda x:x.start)
    starts = {x.start for x in actual}
    if (not 0 < c.parts <= expected or len(actual) != c.parts or len(starts) != c.parts
        or not starts <= slots or any(x.end > c.end for x in actual)):
        raise ValueError(f"{c.timeframe} {c.start}: actual components disagree")
    rebuilt = build_from(c.timeframe,c.start,c.end,actual,expected)
    if rebuilt.prices()!=c.prices():
        raise ValueError(f"{c.timeframe} {c.start}: OHLC differs from stored 5m components")
    corrected = replace(c,expected_parts=expected)
    return corrected, {"timeframe":c.timeframe,"start":c.start.isoformat(),"end":c.end.isoformat(),
        "actual_parts":c.parts,"old_expected":c.expected_parts,"new_expected":expected,
        "missing": [x.isoformat() for x in sorted(slots-starts)],"ohlc_identical":True}

def repair_input(source, destination, settings):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if destination.exists() or destination.is_relative_to(source) or source.is_relative_to(destination):
        raise ValueError("destination must be a new, separate input tree")
    folder=source/"data/candles/GBPUSD"
    st=CandleStore(folder,10**6)
    b=Boundaries(settings.candles,MarketHours(settings.market_hours))
    changes=[]; writes=[]
    for tf in ("1d","1w"):
        for day in st.days(tf):
            rows=[]; changed=False
            for c in st.read_day(tf,day):
                # Unchanged rows still use native acceptance validation; only
                # repair rows with inconsistent count and matching boundaries.
                if c.parts != 0 and c.expected_parts!=b.expected_parts(c.start,c.end):
                    kids=[x for x in st.read_range("5m",c.start,c.end) if x.end<=c.end]
                    c,record=repaired_candle(c,kids,b)
                    if record: changes.append(record); changed=True
                rows.append(c)
            if changed: writes.append((tf,day,rows))
    shutil.copytree(source,destination)
    dst=CandleStore(destination/"data/candles/GBPUSD",10**6)
    for tf,day,rows in writes:
        dst._write_day(tf,day,rows)
    (destination/"calendar_metadata_repair.json").write_text(json.dumps(changes,indent=2)+"\n")
    return changes

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source"); p.add_argument("destination"); p.add_argument("--settings",required=True); p.add_argument("--switches",required=True)
    a=p.parse_args()
    s=load_settings(Path(a.settings),switches_from=Path(a.switches)).for_pair("GBPUSD")
    result=repair_input(a.source,a.destination,s)
    print(f"{len(result)} records repaired; all actual counts and OHLC verified against stored 5m")
