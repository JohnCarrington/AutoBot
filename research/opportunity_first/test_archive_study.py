import tempfile
from pathlib import Path
from datetime import datetime,timedelta,timezone
import numpy as np
from archive_study import ticks_to_minutes, context_at, mask_oracle, calendar_from_report, UK
from minute_opportunity import oracle

def test_ticks_simultaneous_quote_and_empty_minute():
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"ticks.npy"
        start=datetime(2026,9,25,5,tzinfo=timezone.utc)
        ns=int(start.timestamp())*10**9
        np.save(path,np.array([[ns+1_000_000_000,1.30000,1.30010],
                               [ns+50_000_000_000,1.30020,1.30030],
                               [ns+180_000_000_000,1.30030,1.30040]]))
        rs=ticks_to_minutes(path)
        assert len(rs)==2
        assert rs[0][0]==(start+timedelta(minutes=1)).astimezone(UK)
        assert abs(rs[0][1]-13002)<1e-8 and abs(rs[0][2]-13003)<1e-8
        assert rs[1][0]-rs[0][0]==timedelta(minutes=3)

def test_completed_context_no_future():
    start=datetime(2026,9,25,0,tzinfo=UK)
    rs=[(start+timedelta(minutes=i),i-.5,i+.5,i,i,i) for i in range(1,721)]
    t=start+timedelta(hours=8,minutes=1)
    a=context_at(rs,t)
    assert a==context_at([r for r in rs if r[0]<=t],t)
    assert a["h4"]=="up" and a["h4_levels"]==(480,241)
    assert a["d1"]=="unavailable"

def test_blackout_no_holding_across_release():
    start=datetime(2026,9,25,6,tzinfo=UK)
    rs=[(start+timedelta(minutes=i),100+i-.5,100+i+.5,100+i,100+i,100+i) for i in range(61)]
    release=start+timedelta(minutes=30)
    assert round(oracle(rs,1)[0],1)==59
    assert round(mask_oracle(rs,1,[(release,"test","BIG")]),1)==14

def test_report_extractor_ignores_summary():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"report.md"
        p.write_text("| GBPUSD | BIG | HIGH | 89 |\n## 10. Full per-release row table\n| GBPUSD | 2026-09-25T12:30:00+00:00 | release | USD | MIDDLE | HIGH |\n")
        out=calendar_from_report(p)
        assert len(out)==1 and out[0][0].hour==13 and out[0][2]=="MIDDLE"
