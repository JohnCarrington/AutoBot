"""One recorded price-path excerpt, no trade decisions or replayed P&L.
Source: autobot_reports/trend_v3_vs_nms_direction_disagreement_20260925.md,
sections 4 and 7. Reference was documented in NMS's state before this excerpt.
Chart units 1.00 = 1 pip. This is not tick data; bar order is unknown.
"""
import csv
from datetime import datetime,timedelta
from decimal import Decimal as D
from pathlib import Path
from movement import MovementContext, Reference, Structure

def run():
    file=Path(__file__).with_name("sep25_specimen.csv")
    with file.open() as f:
        bars=list(csv.DictReader(f))
    seed=datetime.fromisoformat(bars[0]["bar_start_utc"])
    c=MovementContext(1)
    # Actual documented protected swing was unchanged from at least 07:25.
    # True origin/pivot time are not available in this excerpt; the seed
    # reference is the protected high, not a reconstructed leg origin.
    p=Reference(D("13228.45"),seed,"documented NMS protected high; known by seed")
    c.structure(Structure("5m",seed,"down","historic NMS logged bearish structure",p,p))
    first_wick=first_close=None
    print("Known UTC | close | observations (5m) | last established")
    for b in bars:
        end=datetime.fromisoformat(b["bar_start_utc"])+timedelta(minutes=5)
        events=c.closed_bar(end,high=b["high"],low=b["low"],close=b["close"])
        special=[e.kind for e in events if e.timeframe=="5m" and e.kind not in ("extension","first_observed_extreme")]
        if "wick_beyond_close_inside" in special and first_wick is None: first_wick=end
        if "protection_breach_observed" in special and first_close is None: first_close=end
        print(f'{end:%H:%M} | {b["close"]} | {", ".join(special) or "-"} | {c.snapshot()["5m"]["last_established"]}')
    legacy=datetime.fromisoformat("2026-09-25T08:10:00+00:00")
    assert first_wick.strftime("%H:%M")=="07:55"
    assert first_close.strftime("%H:%M")=="08:00"
    print(f"First wick evidence: {first_wick:%H:%M}, {(legacy-first_wick).total_seconds()/60:.0f} min before logged NMS flip")
    print(f"First close beyond reference: {first_close:%H:%M}, {(legacy-first_close).total_seconds()/60:.0f} min before logged NMS flip")
    print("No opposite directional confirmation claimed; only the earlier fact is established.")
    print("H1/H4 not seeded: the excerpt lacks those point-in-time structural inputs.")
    return first_wick, first_close

if __name__=="__main__": run()
