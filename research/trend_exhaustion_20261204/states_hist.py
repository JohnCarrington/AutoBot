"""Research 6: run the 6e50e66 analyser (production switches from /opt/autobot/.env, read only) over the historical
5-minute candles, one trading week at a time from the week's open, exactly as production replays a week. Records
every state change. Read-only; the guard refuses network access and writes outside this folder.
Usage: states_hist.py <first week open YYYY-MM-DD> <last> <out.jsonl>"""
import os, sys, json, time
from datetime import datetime, timedelta, timezone
R = os.path.dirname(os.path.abspath(__file__))
os.environ["REGR_SANDBOX"] = R
sys.path.insert(0, "/home/autobot/research/missed_opportunities_20261203")
import guard  # noqa
sys.path.insert(0, os.path.join(R, "code"))
from config.settings_loader import load_settings
from config.pairs import choose_pair
from prices.store import CandleStore
from analyser.market_state import StateTracker, MemoStore
S = choose_pair(load_settings(os.path.join(R, "code", "config", "settings.toml"), switches_from="/opt/autobot/.env"), "GBPUSD")
SRC = sys.argv[4] if len(sys.argv) > 4 else "/opt/autobot/data/research/stp_validation_store/GBPUSD"
store = MemoStore(CandleStore(SRC, S.candles.compress_after_days))
a = datetime.fromisoformat(sys.argv[1]).replace(tzinfo=timezone.utc); b = datetime.fromisoformat(sys.argv[2]).replace(tzinfo=timezone.utc)
out = open(sys.argv[3], "a")
w = a
while w <= b:
    t0 = time.time()
    end = w + timedelta(days=6, hours=12)            # Sunday open .. Saturday
    try:
        t = StateTracker(S, store); t.replay(end)
        for ch in t.changes:
            out.write(json.dumps(dict(week=str(w.date()), time=ch.time.isoformat(), state=ch.state, direction=ch.direction,
                                      trend_type=ch.trend_type, reason=ch.reason)) + "\n")
        out.flush()
        print(w.date(), len(t.changes), f"{time.time()-t0:.0f}s", flush=True)
    except Exception as e:
        print(w.date(), "ERROR", repr(e)[:200], flush=True)
    w += timedelta(days=7)
