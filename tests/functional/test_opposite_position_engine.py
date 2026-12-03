"""Functional tests for OPPOSITE_POSITION_RULE through the live engine with the real order sender, safety rules and
trade manager and a pretend IG (the harness of tests/technical/test_trading.py):

  * off: an opposite entry opens beside the open trade, as before;
  * all (option A): the opposite entry is refused, recorded with rule 12's reason, and nothing is sent to IG for it;
    the open trade is untouched; a same-direction entry still opens;
  * stp (option B): an unauthorised opposite entry is refused; one carrying STP Stage B's authorisation opens.
Contacts nobody."""

from datetime import timedelta

import pytest

from strategies.common import BREAKOUT, BUY, EMA_PULLBACK, SELL, SLOW_GRIND
from tests.technical.test_orders import Over
from tests.technical.test_trading import U, candle, decisions, feed, idea, make

T0 = U(2026, 11, 4, 10, 0)                                                     # a Wednesday, GMT
CS = [candle(T0 + timedelta(minutes=5 * k), 13400, 13400.5, 13399.5, 13400) for k in range(8)]
STP = {"stp": {"opportunity": "STP-20261104-001", "key": "k", "bypass": []}}


def settings(pretend_switches, tmp_path, mode):
    from config.settings_loader import load_settings
    s = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    return Over(s, switches={k: True for k in ("slow_grind", "ema_pullback", "bollinger_bounce", "range_trade",
                                                 "breakout", "level_reversal")}
                | {"trading": False, "opposite_position_rule": mode},
                orders={"folder": tmp_path / "orders"}, trade_manager={"folder": tmp_path / "tm"},
                safety={"folder": tmp_path / "safety"}, records={"folder": tmp_path / "records"},
                trading={"pause_file": tmp_path / "control" / "pause_new_trades"},
                dashboard={"status_folder": tmp_path / "status"})


def run(S, monkeypatch, ideas):
    e, ig, tracker, clock, quote = make(S, monkeypatch, CS, ideas, trading_on=True, clock={"t": T0})
    e.start(T0)
    feed(e, clock, CS[:5])
    return e, ig


def opened(e):            # sorted by strategy name ("EMA pullback" before "breakout")
    return sorted((t.strategy, t.direction) for t in e.manager.trades.values() if t.open)


def refusals(e):
    return [r for d in decisions(e) if d.get("kind") == "order" for r in (d.get("reasons") or [])
            if r.startswith("opposite an open position")]


def ideas(second_dir, ctx=None):
    second = idea(BREAKOUT, CS[3].start, second_dir, price="13400")
    second.context.update(ctx or {})
    return {CS[1].start: [idea(EMA_PULLBACK, CS[1].start, SELL, price="13400")], CS[3].start: [second]}


def test_off_opens_the_opposite_entry_as_before(pretend_switches, tmp_path, monkeypatch):
    e, ig = run(settings(pretend_switches, tmp_path, "off"), monkeypatch, ideas(BUY))
    assert opened(e) == [(EMA_PULLBACK, SELL), (BREAKOUT, BUY)]
    assert refusals(e) == [] and len(ig.orders_sent()) == 2


def test_all_refuses_the_opposite_entry_and_leaves_the_open_trade(pretend_switches, tmp_path, monkeypatch):
    e, ig = run(settings(pretend_switches, tmp_path, "all"), monkeypatch, ideas(BUY))
    assert opened(e) == [(EMA_PULLBACK, SELL)]
    assert refusals(e) == ["opposite an open position: 1 sell trade(s) open (EMA pullback)"]
    assert len(ig.orders_sent()) == 1                                    # nothing sent for the refused buy


def test_all_still_opens_a_same_direction_entry(pretend_switches, tmp_path, monkeypatch):
    e, ig = run(settings(pretend_switches, tmp_path, "all"), monkeypatch, ideas(SELL))
    assert opened(e) == [(EMA_PULLBACK, SELL), (BREAKOUT, SELL)]
    assert refusals(e) == []


def test_stp_refuses_an_unauthorised_opposite_entry(pretend_switches, tmp_path, monkeypatch):
    e, ig = run(settings(pretend_switches, tmp_path, "stp"), monkeypatch, ideas(BUY))
    assert opened(e) == [(EMA_PULLBACK, SELL)]
    assert refusals(e) == ["opposite an open position: 1 sell trade(s) open (EMA pullback); "
                           "STP Stage B did not authorise this entry"]


def test_stp_opens_an_stp_authorised_opposite_entry(pretend_switches, tmp_path, monkeypatch):
    e, ig = run(settings(pretend_switches, tmp_path, "stp"), monkeypatch, ideas(BUY, STP))
    assert opened(e) == [(EMA_PULLBACK, SELL), (BREAKOUT, BUY)]
    assert refusals(e) == []
