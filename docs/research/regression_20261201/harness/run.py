"""Offline replay of one code version over stored candles, inside a sandbox (see guard.py).
usage: python -I run.py <sandbox> <switches.env> <from_iso> <to_iso> <out.json>
<sandbox>/code = git archive of the version (settings paths rewritten to <sandbox>/root), <sandbox>/root/data = data copy.
Paper mode, pretend IG that raises on any call; no ticks: entries at the start of the candle they were reached in."""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__))
sb = os.path.abspath(sys.argv[1]); sys.argv[2] = os.path.abspath(sys.argv[2]); sys.argv[5] = os.path.abspath(sys.argv[5])
os.environ["REGR_SANDBOX"] = sb
sys.path.insert(0, HERE)
import guard  # noqa: E402,F401  (network + write guard first)
sys.path.insert(0, os.path.join(sb, "code"))
os.chdir(os.path.join(sb, "code"))
os.environ["AUTOBOT_ENV_FILE"] = os.path.abspath(sys.argv[2])
os.environ.pop("AUTOBOT_SETTINGS", None)

from datetime import datetime, timezone  # noqa: E402
from config.settings_loader import load_settings  # noqa: E402
from prices.store import CandleStore  # noqa: E402
from prices.calendar import MarketHours  # noqa: E402
from prices.model import parse_iso  # noqa: E402
from trading.engine import Trading  # noqa: E402


class PretendIG:
    base_url, account_active = None, True

    def account_balance(self):
        return {"available": 20000.0}

    def request(self, *a, **k):
        raise AssertionError("replay must never call IG")

    def __getattr__(self, n):
        raise AssertionError(f"replay must never call IG ({n})")


class Alerts:
    def problem(self, key, text):
        pass

    def info(self, text, key=None):
        pass

    def __getattr__(self, n):
        return lambda *a, **k: None


s = load_settings(os.path.join(sb, "code", "config", "settings.toml"), switches_from=sys.argv[2]).for_pair("GBPUSD")
assert str(s.records.folder).startswith(sb) and str(s.candles.folder).startswith(sb), "settings not sandboxed"
assert not s.switches.trading
store = CandleStore(s.candles.folder, s.candles.compress_after_days)
hours = MarketHours(s.market_hours)
t0, t1 = parse_iso(sys.argv[3]), parse_iso(sys.argv[4])
out = []
t = t0
weeks = []
while t < t1:
    wo, wc = hours.session(t)
    if wo > t1:
        break
    weeks.append((wo, wc))
    t = wc + (wc - wc) if wc > t else t
    from datetime import timedelta
    t = wc + timedelta(hours=1)
for wo, wc in weeks:
    clock = {"t": wo}
    eng = Trading(s, store, PretendIG(), Alerts(), trading_on=False, now=lambda: clock["t"], replay_end=wc)
    if os.environ.get("REGR_STP_RECON"):
        import stpstate
        from types import SimpleNamespace as _NS
        eng.structure_source = _NS(state_at=stpstate.state_at)
    eng.start(wo)
    for c in store.read_range("5m", wo, min(wc, t1)):
        clock["t"] = c.start
        eng.on_candle(c.end)
    for idea, mt in eng.opened:
        last = mt.decisions[-1] if mt.decisions else None
        closed = last.at if (last and not mt.open) else None
        out.append({
            "strategy": idea.strategy, "direction": idea.direction, "idea_time": idea.time.isoformat(),
            "entry": str(idea.entry_price), "state": getattr(idea, "state", None),
            "opened": mt.opened_at.isoformat() if getattr(mt, "opened_at", None) else None,
            "stop_pips": str(getattr(mt, "stop_pips", "")),
            "closed": closed.isoformat() if closed else None,
            "close_kind": last.kind if (last and not mt.open) else None,
            "close_why": (last.why if (last and not mt.open) else None),
            "pips": f"{float(mt.total_pips()):+.1f}" if closed else None,
            "best": str(getattr(mt, "best", "")),
            "steps": list(getattr(idea, "steps", []) or []), "structure": (getattr(idea, "context", None) or {}).get("structure"),
        })
json.dump(out, open(sys.argv[5], "w"), indent=1)
print(f"{len(out)} trades")
