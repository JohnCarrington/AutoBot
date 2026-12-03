"""SHADOW AUDIT variant (missed-opportunities study, 3 Dec 2026): identical replay, plus, at every idea record, a
read-only evaluation of every admission gate for that idea (strategy/analyser block, STP Stage B, C2 alignment,
entry filters, safety rules) and its order stop, written to <sandbox>/audit.jsonl. Nothing the replay does changes.

Offline replay of one code version over stored candles, inside a sandbox (see guard.py).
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
from datetime import timedelta
while t < t1:
    wo, wc = hours.session(t)
    if wc <= t:                                     # t is after that week's close: move on to the next week's open
        t = wo + timedelta(days=7)
        continue
    if wo > t1:
        break
    weeks.append((wo, wc))
    assert len(weeks) <= (t1 - t0).days // 7 + 2, f"week loop not advancing: {weeks[-3:]}"
    t = wc + timedelta(hours=1)
_audit_out = open(os.path.join(sb, 'audit.jsonl'), 'w')
for wo, wc in weeks:
    clock = {"t": wo}
    eng = Trading(s, store, PretendIG(), Alerts(), trading_on=False, now=lambda: clock["t"], replay_end=wc)
    if os.environ.get("RP_STP"):                      # STP as production held it (rebuilt from its journal)
        import stpstate
        from datetime import timedelta as _td
        _memo = {}
        def _st(t=None, _c=clock):
            t = t or _c["t"]
            k = t.replace(second=0, microsecond=0) - _td(minutes=t.minute % 5)
            if k not in _memo:                        # only the latest state is kept (memory)
                _memo.clear()
                _memo[k] = stpstate.state_at(k + _td(seconds=4))
            return _memo[k]
        from types import SimpleNamespace as _NS2
        eng.runner.stp = _NS2(state_at=_st, version=lambda t=None: _st(t)["written_utc"])
    if os.environ.get("REGR_STP_RECON"):
        import stpstate
        from types import SimpleNamespace as _NS
        eng.structure_source = _NS(state_at=stpstate.state_at)

    # ---- shadow audit (read only) ---------------------------------------------------------------------------
    import copy as _copy
    from stp.gate import gated as _gated
    from stp.authorise import authorise as _authorise
    from stp.alignment import check as _align
    from strategies import entry_filters as _ef
    from analyser.market_state import MemoStore as _Memo
    from analyser.day_direction import day_directions as _days
    from safety.rules import decide as _decide, order_for as _order_for
    _ideas = {}
    _orig_step = eng.runner.step
    def _step(_o=_orig_step):
        r = _o()
        for c, idea in r:
            _ideas[(idea.strategy, idea.direction, idea.time, str(idea.entry_price))] = (idea, c)
        return r
    eng.runner.step = _step
    _orig_dec = eng.book.decision
    def _audit(idea, c):
        S = eng.s; now = eng.now(); a = {}
        x = _copy.copy(idea); x.context = dict(idea.context or {}); x.steps = list(idea.steps or []); x.allowed = True; x.blocked_by = ""
        bypass = frozenset(); authorised = False
        src = getattr(eng.runner, "stp", None)
        if _gated(S, idea.strategy):
            sv = _authorise(S, eng.store, x, now, src, None, None)
            a["stp"] = None if sv.allowed else "; ".join(sv.reasons)
            if sv.allowed:
                x.context = dict(x.context) | {"signal": sv.signal, "stp": {"opportunity": sv.opportunity["id"], "key": sv.stp_key, "bypass": sorted(sv.bypass)}}
                bypass = sv.bypass; authorised = True
        if getattr(S.switches, "stp_authorises_entries", False):
            al = _align(S, eng.store, x, now, src, None, None, authorised=authorised)
            a["c2"] = None if al.allowed else "; ".join(al.reasons)
        trend = eng.trend_watch.direction_at(idea.time) if eng._trend_on() else None
        v = _ef.check(S, _Memo(eng.store), x, trend=trend, **({"bypass": bypass} if bypass else {}))
        a["filter"] = None if v.allowed else f"{v.rule}: {v.why}"
        td = eng._trend_day(idea.time)
        day = _days(S, eng.store, idea.time, eng.calendar, td)
        o = _order_for(S, x)
        d = _decide(S, o, eng.sender.open_trades(), eng.sender.funds, now, False, eng.calendar, day,
                    eng.sender.used_once_a_day(), eng.sender.used_signals())
        a["safety"] = list(d.reasons)
        a["stop_pips"] = str(o.stop_pips)
        a["open_trades"] = [(t.strategy, t.direction) for t in eng.sender.open_trades()]
        a["candle"] = c.start.isoformat(); a["spread"] = str(c.buy_open - c.sell_open)
        a["trend_day"] = td
        return a
    def _dec(kind, t, **kw):
        if kind == "idea":
            k = (kw.get("strategy"), kw.get("direction"), t, str(kw.get("entry_price")))
            got = _ideas.get(k)
            row = dict(time=t.isoformat(), strategy=kw.get("strategy"), direction=kw.get("direction"),
                       entry=str(kw.get("entry_price")), allowed=kw.get("allowed"), blocked_by=kw.get("blocked_by"),
                       state=kw.get("state"), sent_live=kw.get("already_sent_live"))
            if got is None:
                row["audit_error"] = "idea object not found"
            else:
                try:
                    row.update(_audit(*got))
                except Exception as e:                    # the audit must never change the replay
                    row["audit_error"] = repr(e)[:300]
            _audit_out.write(json.dumps(row, default=str) + "\n"); _audit_out.flush()
        return _orig_dec(kind, t, **kw)
    eng.book.decision = _dec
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
            "steps": list(getattr(idea, "steps", []) or []), "structure": (getattr(idea, "context", None) or {}).get("structure"), "stp": (getattr(idea, "context", None) or {}).get("stp"),
        })
json.dump(out, open(sys.argv[5], "w"), indent=1)
print(f"{len(out)} trades")
