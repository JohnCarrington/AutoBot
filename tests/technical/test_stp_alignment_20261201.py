"""STP structural alignment (stp/alignment.py; owner's brief, 1 December 2026): the rule, unit by unit, and the
engine hook. The live trades are in tests/functional/test_stp_alignment_live_trades_20261201.py."""

from __future__ import annotations

from decimal import Decimal as D
from types import SimpleNamespace

from planner.keeper import COMPLETED, INVALIDATED
from planner.opportunities import ACTIVE, BROKEN
from stp.alignment import check
from tests.technical.test_stp_integration import AT, T, auth_settings, auth_state, auth_store, hour, opp, src

SELL_ZONE = opp("SELL", (13240, 13250))                  # zone break 13253 (far edge + 3)
BUY_ZONE = opp("BUY", (13160, 13170))                    # zone break 13157


def idea(direction, price, strategy="slow grind"):
    return SimpleNamespace(strategy=strategy, direction=direction, time=AT, entry_price=D(price), context={}, steps=[])


def run(direction, price, *opps_, store=None, authorised=False, **st):
    return check(auth_settings(None), store or auth_store(), idea(direction, price), AT, src(auth_state(*opps_, **st)),
                 authorised=authorised)


def test_room_before_the_opposing_zone_is_allowed_and_reaching_it_by_stps_touch_rule_is_refused():
    assert run("buy", "13236", SELL_ZONE).allowed                         # 4 pips under: not reached
    r = run("buy", "13237", SELL_ZONE)                                    # 3 pips under: reached ([rejection] 3)
    assert not r.allowed and "STP-GBPUSD-SELL-13240" in r.reasons[0]
    assert run("sell", "13174", BUY_ZONE).allowed
    assert not run("sell", "13173", BUY_ZONE).allowed


def test_inside_or_past_an_unresolved_opposing_zone_is_refused():
    assert not run("buy", "13245", SELL_ZONE).allowed
    assert not run("buy", "13252", SELL_ZONE).allowed                     # past the far edge, short of the break
    assert not run("buy", "13260", dict(SELL_ZONE, status=ACTIVE)).allowed  # past the break, no hourly close yet
    assert not run("sell", "13150", BUY_ZONE).allowed


def test_a_zone_stp_has_ended_does_not_refuse_continuation_after_a_confirmed_break():
    for status in (BROKEN, INVALIDATED, COMPLETED):
        assert run("buy", "13260", dict(SELL_ZONE, status=status)).allowed


def test_a_break_confirmed_since_the_trackers_last_run_counts_by_the_trackers_own_rule():
    store = auth_store(extra1=[hour(T(2026, 11, 17, 9, 0), 13240, 13256, 13238, 13254)])   # closes past 13253
    assert run("buy", "13255", SELL_ZONE, store=store, h1=T(2026, 11, 17, 9, 0)).allowed
    store = auth_store(extra1=[hour(T(2026, 11, 17, 9, 0), 13240, 13256, 13238, 13251)])   # closes short of it
    assert not run("buy", "13255", SELL_ZONE, store=store, h1=T(2026, 11, 17, 9, 0)).allowed


def test_a_zone_in_the_trades_own_direction_never_refuses():
    assert run("sell", "13245", SELL_ZONE).allowed
    assert run("buy", "13165", BUY_ZONE).allowed


def test_a_reversal_stage_b_authorised_at_its_own_zone_is_not_refused_by_an_overlapping_opposing_zone():
    r = run("buy", "13245", SELL_ZONE, authorised=True)
    assert r.allowed and "reversal Stage B authorised" in r.note


def test_without_current_stp_data_nothing_is_refused_and_the_check_is_recorded_as_not_made():
    s = auth_settings(None)
    st = auth_state(SELL_ZONE) | {"current": False}
    r = check(s, auth_store(), idea("buy", "13245"), AT, src(st))
    assert r.allowed and not r.checked and "not checked" in r.note
    r = check(s, auth_store(), idea("buy", "13245"), AT, None)
    assert r.allowed and not r.checked


def _engine(monkeypatch, tmp_path, on, calls, strategy):
    from trading import engine as eng
    monkeypatch.setattr("stp.alignment.check", lambda *a, **k: (calls.append(k.get("authorised")), SimpleNamespace(
        allowed=False, reasons=["into a zone"], note=""))[1])
    monkeypatch.setattr("stp.authorise.authorise", lambda *a, **k: SimpleNamespace(
        allowed=True, reasons=[], signal="K", stp_key="K", opportunity={"id": "O"}, bypass=frozenset(), steps=[]))
    monkeypatch.setattr(eng, "MemoStore", lambda store: None)
    monkeypatch.setattr(eng.entry_filters, "check", lambda *a, **k: SimpleNamespace(
        allowed=False, rule="test", why="stop here", details={}, checked=[]))
    s = auth_settings(tmp_path, stp_authorises_entries=on)
    e = SimpleNamespace(s=s, runner=SimpleNamespace(stp=None), store=None, now=lambda: AT, replay=False, partial=None,
                        _last_tick=None, book=SimpleNamespace(decision=lambda *a, **k: None),
                        _trend_on=lambda: False)
    return eng.Trading._place(e, idea("buy", "13245", strategy), None)


def test_the_engine_refuses_every_strategy_while_stage_b_is_on_and_never_checks_while_it_is_off(monkeypatch, tmp_path):
    calls = []
    assert _engine(monkeypatch, tmp_path, True, calls, "slow grind").what == "STP alignment refused"
    assert _engine(monkeypatch, tmp_path, True, calls, "Bollinger bounce 5m").what == "STP alignment refused"
    assert calls == [False, True]                    # a gated idea reaches it only after Stage B authorised it
    calls.clear()
    assert _engine(monkeypatch, tmp_path, False, calls, "slow grind").what == "entry filter refused"
    assert calls == []
