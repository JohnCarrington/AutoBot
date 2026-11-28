"""Phase 3: the structural coherence assessment on the REAL order-admission paths (trading/engine.py), for all ten
strategies, on the live (intrabar, StrategyRunner.peek) and the finished-candle (StrategyRunner.step) entry paths, with
STP authorisation on and off and STRUCTURAL_COHERENCE on and off (TS-15 to TS-18, TS-28, TS-29; the brief's section 4).
The engine is the real Trading class in paper mode (TRADING off: the order sender never contacts IG); only the
strategies' runner and the analyser's tracker are replaced by scripts that hand the engine ready ideas, so every rule
from the engine's own one-try record to the order sender's safety rules runs as live."""

from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from structure import coherence as sca
from tests.structure.sca_helpers import NOW, candle, fresh_store, idea, iso, opp, settings, source, state

ALL = ["EMA pullback", "slow grind", "Bollinger bounce", "Bollinger bounce 5m", "level reversal", "range trade",
       "breakout", "Asian range breakout", "session sweep", "New York open reversal"]
GATED = ("Bollinger bounce", "Bollinger bounce 5m", "level reversal")
ON_ALL = {"STRATEGY_BREAKOUT": True, "STRATEGY_ASIAN_RANGE_BREAKOUT": True, "STRATEGY_SESSION_SWEEP": True,
          "STRATEGY_NEW_YORK_OPEN_REVERSAL": True}
ENTRY = "13098.0"                              # a BUY inside SELL zone 13093-13103: S4(a) for every strategy
REJ = NOW.replace(minute=0, second=0) - timedelta(minutes=50)       # 13:15: the rejection candle (reaches 13084-13092)


def ctx(strategy: str) -> dict:
    c = {"rejection_candle": iso(REJ)}
    if strategy in ("level reversal", "session sweep"):
        c["stop_price"] = D("13080.0")
    if strategy in ("Bollinger bounce", "session sweep", "New York open reversal"):
        c["signal"] = f"buy {iso(REJ)}"
    if strategy in ("Asian range breakout", "session sweep", "New York open reversal"):
        c["once_a_day"] = f"{strategy} buy 2026-11-27"
    return c


def the_idea(strategy: str, entry: str = ENTRY, t=NOW):
    return idea(strategy, "buy", entry, t=t, context=ctx(strategy))


def S_(tmp, sca_on=True, gate=False, **more):
    return settings(tmp, STRUCTURAL_COHERENCE=sca_on, STP_AUTHORISES_ENTRIES=gate, **ON_ALL, **more)


BARRIER = [opp("1300-60", "SELL", "13093", "13103", status="ACTIVE", created="2026-11-27T13:00:03Z")]
AGREEING_ELSEWHERE = [opp("1200-57", "BUY", "13084", "13092", status="ACTIVE", created="2026-11-27T12:00:03Z")]


def store():
    return fresh_store(price="13098", extra=[candle(REJ, "13095", "13096", "13088", "13094")])


def engine(S, st, monkeypatch, replay=False, clock=None):
    from tests.stp.harness import Alerts, PretendIG
    from trading import engine as eng
    monkeypatch.setattr(eng, "day_directions", lambda *a, **k: None)    # the day's directions: none (safety rule 9)
    clock = clock or {"t": NOW}
    from tests.structure.sca_helpers import disk_store
    e = eng.Trading(S, disk_store(S.records.folder.parent, store()), PretendIG(), Alerts(), trading_on=False, now=lambda: clock["t"],
                    quote=lambda: (D("13098.0"), D("13099.0")), calendar=[],
                    replay_end=NOW + timedelta(days=1) if replay else None)
    e.sender.start()
    e.ready = True
    src = source(st)
    e.runner = SimpleNamespace(stp=src if S.switches.stp_authorises_entries else None, stp_version=lambda: None,
                               peek=lambda p, levels=None: [], step=lambda: [], done=0, week_open=None)
    e.structure_source = src
    e.tracker = SimpleNamespace(history=[], week_open=None, watcher=SimpleNamespace(events=[], setups=[]))
    return e


def decisions(S):
    from pathlib import Path
    p = Path(S.records.folder) / S.market.pair / "paper" / "decisions.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def live(e, ideas, t=NOW):
    """The live path: the forming candle's copies of the strategies give `ideas` on this price."""
    from prices.calendar import floor_5m
    from prices.model import Tick
    e.runner.peek = lambda p, levels=None: list(ideas)
    e._levels = (floor_5m(t), None, e.runner.stp_version()) if e.runner.stp is not None else (floor_5m(t), None)
    e.on_price(Tick(t, D("13099.0"), D("13098.0")))


def at_close(e, ideas, t=NOW):
    """The finished-candle path: the strategies give `ideas` on the candle that just finished."""
    from prices.calendar import floor_5m
    c = candle(floor_5m(t) - timedelta(minutes=5), "13098", "13099", "13097", "13098")
    e.tracker = SimpleNamespace(history=[(SimpleNamespace(candle=c, upper=None, lower=None),)], week_open=None,
                                watcher=SimpleNamespace(events=[], setups=[]))
    e.runner.step = lambda: [(c, i) for i in ideas]
    e.runner.done, e.runner.week_open = 0, None
    e._take_new_candles()


def order_results(S):
    return [d["result"] for d in decisions(S) if d["kind"] == "order"]


# ---- every strategy, every path, gate on and off, the switch on and off -------------------------------------------

@pytest.mark.parametrize("path", ["live", "candle"])
@pytest.mark.parametrize("gate", [False, True])
@pytest.mark.parametrize("strategy", ALL)
def test_every_strategy_on_every_path_is_refused_inside_an_unresolved_opposing_zone(tmp_path, monkeypatch, strategy,
                                                                                    gate, path):
    S = S_(tmp_path, True, gate)
    e = engine(S, state(BARRIER), monkeypatch, replay=(path == "candle"))
    sent = []
    real = e.sender.place
    e.sender.place = lambda *a, **k: sent.append(a) or real(*a, **k)
    (live if path == "live" else at_close)(e, [the_idea(strategy)])
    kinds = [d["kind"] for d in decisions(S)]
    if gate and strategy in GATED:          # the gate decides first and fails closed: no agreeing opportunity
        assert order_results(S) == ["STP refused"] and sca.REFUSED not in kinds
    else:
        assert order_results(S) == [sca.RESULT], kinds
        (r,) = [d for d in decisions(S) if d["kind"] == sca.REFUSED]
        assert r["state"] == "S4" and r["verdict"] == "watch and wait" and r["strategy"] == strategy
    assert sent == [] and e.sender.trades == {}


@pytest.mark.parametrize("path", ["live", "candle"])
@pytest.mark.parametrize("strategy", ALL)
def test_with_the_switch_off_every_strategy_opens_exactly_as_before(tmp_path, monkeypatch, strategy, path):
    from trading import engine as eng
    S = S_(tmp_path, False, False)
    e = engine(S, state(BARRIER), monkeypatch, replay=(path == "candle"))
    monkeypatch.setattr(eng.Trading, "_structure", lambda *a, **k: pytest.fail("the SCA ran with its switch off"))
    i = the_idea(strategy)
    (live if path == "live" else at_close)(e, [i])
    assert order_results(S) == ["opened"]
    assert not any(d["kind"].startswith("structure") for d in decisions(S))
    (t,) = e.sender.trades.values()
    rec = e.meta[t.reference]
    assert "structure" not in rec and not any(s.startswith("structure:") for s in rec["steps"])


@pytest.mark.parametrize("path", ["live", "candle"])
@pytest.mark.parametrize("strategy", ALL)
def test_a_structural_permit_continues_to_the_order_sender_with_one_step_line(tmp_path, monkeypatch, strategy, path):
    S = S_(tmp_path, True, False)
    e = engine(S, state([]), monkeypatch, replay=(path == "candle"))
    (live if path == "live" else at_close)(e, [the_idea(strategy)])
    assert order_results(S) == ["opened"]
    (a,) = [d for d in decisions(S) if d["kind"] == sca.ASSESSED]
    assert (a["state"], a["verdict"]) == ("S2", "permit")
    (t,) = e.sender.trades.values()
    rec = e.meta[t.reference]
    assert rec["structure"] == {"state": "S2", "verdict": "permit", "unverifiable": False}
    assert [s for s in rec["steps"] if s.startswith("structure:")] == [
        "structure: S2 neutral (no STP opportunity in a conflicting position), permit"]


def test_no_order_admission_path_bypasses_the_check():
    """The only call of the order sender's place in the trading code is in Trading._place, after the SCA; both entry
    paths (live and finished candle) reach it only through _place."""
    import inspect
    import pathlib
    from trading import engine as eng
    root = pathlib.Path(eng.__file__).resolve().parents[1]
    calls = [str(p.relative_to(root)) for p in root.rglob("*.py")
             if not str(p.relative_to(root)).startswith(("tests", "docs", "research", ".venv"))
             and ".sender.place(" in p.read_text()]
    assert calls == ["trading/engine.py"]
    src = inspect.getsource(eng.Trading)
    assert src.count("self.sender.place(") == 1
    place = inspect.getsource(eng.Trading._place)
    assert place.index("self._structure(idea)") < place.index("self.sender.place(")
    assert place.index("entry_filters.check(") < place.index("self._structure(idea)")
    assert "self._place(idea, td)" in inspect.getsource(eng.Trading._live_entries)
    assert "self._place(idea, td)" in inspect.getsource(eng.Trading._send)
    # the gate's bypass list never names the SCA
    from config.settings_loader import load_settings
    assert not any("struct" in b for b in load_settings().stp_authorisation.bypass_filters)


# ---- TS-15: the journal ----------------------------------------------------------------------------------------------

def test_TS15_journal_shape_of_a_refusal_and_of_a_permit(tmp_path, monkeypatch):
    S = S_(tmp_path, True, False)
    e = engine(S, state(BARRIER + AGREEING_ELSEWHERE), monkeypatch)
    live(e, [the_idea("slow grind")])
    d = decisions(S)
    kinds = [x["kind"] for x in d]
    assert kinds == ["idea", sca.REFUSED, "order"]
    r = d[1]
    for k in ("strategy", "direction", "idea_time", "entry_price", "state", "verdict", "why", "findings",
              "unverifiable", "stp_written_utc", "opposite_open"):
        assert k in r, k
    assert {f["opportunity"]: f["state"] for f in r["findings"]} == {"1300-60": "S4"}
    assert d[2]["result"] == "structure: watch and wait" and d[2]["reasons"] == [r["why"]]


# ---- TS-17 / fresh confirmation: no deferred execution ----------------------------------------------------------------

def test_TS17_a_refused_idea_is_never_queued_or_retried_and_only_a_fresh_idea_can_trade(tmp_path, monkeypatch):
    S = S_(tmp_path, True, False)
    clock = {"t": NOW}
    st = {"now": state(BARRIER)}
    e = engine(S, st["now"], monkeypatch, clock=clock)
    e.structure_source = SimpleNamespace(state_at=lambda t=None: st["now"])
    i = the_idea("slow grind")
    live(e, [i])
    assert order_results(S) == [sca.RESULT]
    attrs = set(vars(e))
    # the same idea at its candle's close (the 14:05 candle, finished at 14:10) is not sent again (the engine's own
    # one-try record)
    at_close(e, [i], t=NOW + timedelta(minutes=5))
    assert order_results(S) == [sca.RESULT]
    assert [x for x in decisions(S) if x["kind"] == "idea"][-1]["already_sent_live"] is True
    # STP's structure resolves (the opposing zone ends): nothing is released by itself
    st["now"] = state([])
    clock["t"] = NOW + timedelta(minutes=10)
    e.runner.peek = lambda p, levels=None: []
    live(e, [], t=clock["t"])
    assert order_results(S) == [sca.RESULT] and e.sender.trades == {}
    assert set(vars(e)) - attrs <= {"_status_at"}                     # no queue, timer or pending store appeared
    # a fresh confirmation of the strategy, assessed afresh, trades
    fresh = the_idea("slow grind", t=clock["t"])
    live(e, [fresh], t=clock["t"])
    assert order_results(S) == [sca.RESULT, "opened"]


# ---- TS-18: a refused STP-authorised idea leaves rule 11's keys unused -------------------------------------------------

def test_TS18_a_structure_refusal_consumes_no_rule_11_key_and_a_later_fresh_setup_is_eligible(tmp_path, monkeypatch):
    S = S_(tmp_path, True, True)
    st = {"now": state(BARRIER + AGREEING_ELSEWHERE)}
    e = engine(S, st["now"], monkeypatch)
    e.runner.stp = SimpleNamespace(state_at=lambda t=None: st["now"], version=lambda t=None: None)
    live(e, [the_idea("Bollinger bounce 5m")])
    d = decisions(S)
    assert [x["kind"] for x in d] == ["idea", "STP authorised", sca.REFUSED, "order"]
    assert e.sender.used_signals() == {}
    st["now"] = state(AGREEING_ELSEWHERE)                            # the opposing zone has ended
    t2 = NOW + timedelta(minutes=5)
    live(e, [the_idea("Bollinger bounce 5m", t=t2)], t=t2)
    assert order_results(S)[-1] == "opened"
    (t,) = e.sender.trades.values()
    assert t.signal and all(k in e.sender.used_signals() for k in t.signal.split("|"))


# ---- TS-28: structural permission is not admission ---------------------------------------------------------------------

@pytest.mark.parametrize("gate", ["off", "authorised", "refused"])
@pytest.mark.parametrize("filters", [True, False])
@pytest.mark.parametrize("structure", [sca.PERMIT, sca.WATCH_AND_WAIT])
@pytest.mark.parametrize("safety", [True, False])
def test_TS28_admitted_only_if_every_layer_passes(tmp_path, monkeypatch, gate, filters, structure, safety):
    from orders.sender import Result
    from stp.authorise import Verdict
    from strategies import entry_filters as ef
    from trading import engine as eng
    S = S_(tmp_path, True, gate != "off")
    e = engine(S, state([]), monkeypatch)
    if gate != "off":
        e.runner.stp = source(state([]))
    monkeypatch.setattr("stp.authorise.authorise", lambda *a, **k: (
        Verdict(True, [], {"id": "O"}, "O#t1", "O#t1", frozenset(), ["STP authorised: test"]) if gate == "authorised"
        else Verdict(False, ["no live STP BUY opportunity"])))
    monkeypatch.setattr(ef, "check", lambda *a, **k: SimpleNamespace(allowed=filters, rule="R", why="w", details={},
                                                                      checked=[]))
    monkeypatch.setattr(sca, "assess", lambda *a, **k: sca.Assessment(
        sca.S2 if structure == sca.PERMIT else sca.S4, structure, [], "scripted"))
    calls = []
    e.sender.place = lambda idea, **k: calls.append(idea) or (
        Result(True, "opened", "REF", level=D("13099")) if safety else
        Result(False, "safety refused", reasons=["same signal already traded (rule 11)"]))
    i = the_idea("Bollinger bounce 5m")
    r = eng.Trading._place(e, i, None)
    gate_ok = gate == "off" or gate == "authorised"
    admitted = gate_ok and filters and structure == sca.PERMIT and safety
    assert r.ok == admitted
    kinds = [x["kind"] for x in decisions(S)]
    if not gate_ok:
        assert r.what == "STP refused" and not any(k.startswith("structure") for k in kinds)
    elif not filters:
        assert r.what == "entry filter refused" and not any(k.startswith("structure") for k in kinds)
    elif structure != sca.PERMIT:
        assert r.what == sca.RESULT and calls == []
    else:
        assert kinds.index(sca.ASSESSED) < len(kinds) - 1 and kinds[-1] == "order"
        assert decisions(S)[-1]["result"] == ("opened" if safety else "safety refused")
        assert any(s.startswith("structure: S2") for s in i.steps)


# ---- TS-29: the gate stays fail-closed; UNKNOWN only for the ungated ----------------------------------------------------

def test_TS29_stale_stp_the_gate_refuses_its_strategies_with_todays_text_the_others_are_unknown_and_permitted(
        tmp_path, monkeypatch):
    S = S_(tmp_path, True, True)
    stale = state(BARRIER)
    stale["written_utc"] = iso(NOW - timedelta(minutes=30))
    e = engine(S, stale, monkeypatch)
    live(e, [the_idea("Bollinger bounce 5m"), the_idea("EMA pullback")])
    d = decisions(S)
    stp = [x for x in d if x["kind"] == "STP refused"]
    assert len(stp) == 1 and stp[0]["strategy"] == "Bollinger bounce 5m"
    assert stp[0]["why"] == "STP not current: its tracker last ran 30 minutes ago (more than 10)"
    (u,) = [x for x in d if x["kind"] == sca.UNKNOWN_KIND]
    assert u["strategy"] == "EMA pullback" and u["state"] == "UNKNOWN" and u["verdict"] == "permit"
    assert u["unknown"] == stp[0]["why"]
    assert order_results(S) == ["STP refused", "opened"]


def test_the_opposite_open_positions_are_recorded_and_decide_nothing(tmp_path, monkeypatch):
    """D-6 G-1: the bot's open positions in the other direction are recorded with the assessment; no rule acts on
    them."""
    S = S_(tmp_path, True, False)
    e = engine(S, state([]), monkeypatch)
    live(e, [idea("slow grind", "sell", "13098.0", context={})])
    t2 = NOW + timedelta(minutes=5)
    live(e, [the_idea("EMA pullback", t=t2)], t=t2)
    a = [x for x in decisions(S) if x["kind"] == sca.ASSESSED]
    assert a[0]["opposite_open"] == [] and [o["strategy"] for o in a[1]["opposite_open"]] == ["slow grind"]
    assert order_results(S) == ["opened", "opened"]
