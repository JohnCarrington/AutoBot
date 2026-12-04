"""Research 7: every idea of the 6e50e66 strategies (production switches from /opt/autobot/.env, read only) over the
historical 5-minute candles, one trading week at a time from the week's open (strategies/replay.run, exactly as the
bot replays a week). Ideas carry the strategy's own checks (switch, analyser state, direction rule: `allowed`,
`blocked_by`); the admission gates after it (STP Stage B, C2, safety rules) are not applied here.
STP_AUTHORISES_ENTRIES is set off for the history: there is no STP zone history before November 2026, so the live
STP zones cannot be added to the level list (production adds them while the switch is on).
Read-only; the guard refuses network access and writes outside this folder.
Usage: ideas_hist.py <first week open YYYY-MM-DD> <last> <out.jsonl> [store]"""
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
from analyser.market_state import MemoStore
from strategies.replay import run
S = choose_pair(load_settings(os.path.join(R, "code", "config", "settings.toml"), switches_from="/opt/autobot/.env"), "GBPUSD")
object.__setattr__(S.switches, "stp_authorises_entries", False)
SRC = sys.argv[4] if len(sys.argv) > 4 else "/opt/autobot/data/research/stp_validation_store/GBPUSD"
store = MemoStore(CandleStore(SRC, S.candles.compress_after_days))
a = datetime.fromisoformat(sys.argv[1]).replace(tzinfo=timezone.utc); b = datetime.fromisoformat(sys.argv[2]).replace(tzinfo=timezone.utc)
out = open(sys.argv[3], "a")
KEEP = ("stop_price", "furthest", "level", "level_type", "level_price", "range_high", "range_low", "once_a_day", "take_profit")


def plainv(v):
    try: return str(v) if not isinstance(v, (int, float, str, bool, type(None))) else v
    except Exception: return None


w = a
while w <= b:
    t0 = time.time()
    end = w + timedelta(days=6, hours=12)
    try:
        rp = run(S, store, w, end)
        for i in rp.ideas:
            ctx = {k: plainv(v) for k, v in (i.context or {}).items() if not isinstance(v, (list, dict))}
            out.write(json.dumps(dict(week=str(w.date()), time=i.time.isoformat(), strategy=i.strategy, direction=i.direction,
                                      entry=str(i.entry_price), state=i.state, state_dir=i.state_direction, allowed=i.allowed,
                                      blocked_by=i.blocked_by, ctx=ctx, step=(i.steps[0][:160] if i.steps else ""))) + "\n")
        out.flush()
        print(w.date(), len(rp.ideas), f"{time.time()-t0:.0f}s", flush=True)
    except Exception as e:
        import traceback
        print(w.date(), "ERROR", repr(e)[:300], traceback.format_exc()[-600:], flush=True)
    w += timedelta(days=7)
