"""TREND_ONLY_MODE (owner's trend-only brief, 16 December 2026; off if left out): safety rule 13. With the switch on,
every new entry by any route must be a trend strategy (slow grind, EMA pullback, breakout) in the direction of the
analyser's emerging trend or trend at the idea; every other state refuses. Off or left out: not checked, exactly as
before. Rule 13 only refuses new entries (it is in safety.rules.decide, which the order sender calls for every new order:
candle strategies, tick strategies and STP zone entry); nothing in the trade manager reads the switch."""

import pathlib
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from analyser.states import CONSOLIDATION, EMERGING, POSSIBLE_REVERSAL, RANGING, TREND
from config.settings_loader import load_settings
from safety.rules import AccountFunds, decide, order_for
from strategies.common import (ASIAN_RANGE_BREAKOUT, BOLLINGER_BOUNCE, BOLLINGER_BOUNCE_5M, BREAKOUT, BUY,
                               EMA_PULLBACK, LEVEL_REVERSAL, LSR, MOMENTUM, NEW_YORK_OPEN_REVERSAL, RANGE_TRADE, SELL,
                               SESSION_SWEEP, SLOW_GRIND, STP_STRUCTURAL, SWITCH, TREND_ONLY_STRATEGIES, Idea)

U = lambda *a: datetime(*a, tzinfo=timezone.utc)  # noqa: E731
WED = U(2026, 11, 4, 10, 0)                         # Wednesday 10:00 UK (GMT), no news
TREND_STRATEGIES = (SLOW_GRIND, EMA_PULLBACK, BREAKOUT)
OTHERS = (RANGE_TRADE, LEVEL_REVERSAL, BOLLINGER_BOUNCE, BOLLINGER_BOUNCE_5M, SESSION_SWEEP, NEW_YORK_OPEN_REVERSAL,
          ASIAN_RANGE_BREAKOUT, LSR, MOMENTUM, STP_STRUCTURAL)
ROOT = pathlib.Path(__file__).resolve().parents[2]


class Over:
    def __init__(self, base, **sections):
        self.base, self.sections = base, {}
        for name, values in sections.items():
            items = {k: v for k, v in vars(getattr(base, name)).items() if not k.startswith("_")}
            self.sections[name] = SimpleNamespace(**(items | values))

    def __getattr__(self, name):
        return self.sections[name] if name in self.sections else getattr(self.base, name)


def settings(pretend_switches, tmp_path, value):
    env = tmp_path / f"trend_only_{value}.env"
    lines = [l for l in pretend_switches.read_text().splitlines() if not l.startswith("TREND_ONLY_MODE=")]
    if value is not None:
        lines.append(f"TREND_ONLY_MODE={value}")
    env.write_text("\n".join(lines) + "\n")
    s = load_settings(switches_from=env).for_pair("GBPUSD")
    on = {v: True for v in set(SWITCH.values())}            # every strategy switched on: rule 13 alone decides
    return Over(s, switches={**{k: v for k, v in vars(s.switches).items() if not k.startswith("_")}, **on})


def idea(strategy, direction, state, state_dir, context=None):
    ctx = dict(context or {})
    if strategy in (LEVEL_REVERSAL, STP_STRUCTURAL, MOMENTUM, SESSION_SWEEP):
        ctx.setdefault("stop_price", D("13410.0") if direction == SELL else D("13390.0"))
    return Idea("GBPUSD", strategy, direction, WED, D("13400.0"), state, state_dir, None, "made up", ["made up"],
                context=ctx)


def go(s, i):
    return decide(s, order_for(s, i), [], AccountFunds(D("20000"), WED - timedelta(minutes=30)), WED, False, [])


def rule13(d):
    return [r for r in d.reasons if r.startswith("TREND_ONLY_MODE")]


def test_the_switch_is_off_if_left_out_and_off(pretend_switches, tmp_path):
    for v in (None, "off"):
        assert settings(pretend_switches, tmp_path, v).switches.trend_only_mode is False
    assert settings(pretend_switches, tmp_path, "on").switches.trend_only_mode is True


def test_the_trend_strategies_are_exactly_the_three():
    assert set(TREND_ONLY_STRATEGIES) == set(TREND_STRATEGIES)


@pytest.mark.parametrize("value", [None, "off"])
@pytest.mark.parametrize("strategy", TREND_STRATEGIES + OTHERS)
@pytest.mark.parametrize("state", [RANGING, CONSOLIDATION, POSSIBLE_REVERSAL, EMERGING, TREND])
def test_off_rule_13_never_refuses(pretend_switches, tmp_path, value, strategy, state):
    s = settings(pretend_switches, tmp_path, value)
    for direction, sd in ((BUY, "down"), (SELL, "up"), (BUY, "up")):
        assert rule13(go(s, idea(strategy, direction, state, sd))) == []


@pytest.mark.parametrize("strategy", TREND_STRATEGIES)
@pytest.mark.parametrize("state", [EMERGING, TREND])
def test_on_a_trend_strategy_in_the_trends_direction_is_admitted(pretend_switches, tmp_path, strategy, state):
    s = settings(pretend_switches, tmp_path, "on")
    assert rule13(go(s, idea(strategy, BUY, state, "up"))) == []
    assert rule13(go(s, idea(strategy, SELL, state, "down"))) == []


@pytest.mark.parametrize("strategy", TREND_STRATEGIES)
@pytest.mark.parametrize("state", [EMERGING, TREND])
def test_on_against_the_trend_is_refused(pretend_switches, tmp_path, strategy, state):
    s = settings(pretend_switches, tmp_path, "on")
    for direction, sd in ((BUY, "down"), (SELL, "up")):
        r = rule13(go(s, idea(strategy, direction, state, sd)))
        assert len(r) == 1 and "against the analyser's" in r[0]


@pytest.mark.parametrize("strategy", TREND_STRATEGIES)
@pytest.mark.parametrize("state, sd", [(RANGING, "none"), (CONSOLIDATION, "none"), (POSSIBLE_REVERSAL, "up"),
                                       (POSSIBLE_REVERSAL, "down"), ("unknown", "none")])
def test_on_no_new_trade_outside_a_trend(pretend_switches, tmp_path, strategy, state, sd):
    s = settings(pretend_switches, tmp_path, "on")
    for direction in (BUY, SELL):
        r = rule13(go(s, idea(strategy, direction, state, sd)))
        assert len(r) == 1 and "outside an emerging trend or a trend" in r[0]


@pytest.mark.parametrize("strategy", OTHERS)
def test_on_every_other_route_is_refused_even_with_the_trend(pretend_switches, tmp_path, strategy):
    """The strategy's own STRATEGY_* switch is on here: rule 13 still refuses (no bypass), tick and STP routes included."""
    s = settings(pretend_switches, tmp_path, "on")
    for direction, sd in ((BUY, "up"), (SELL, "down")):
        d = go(s, idea(strategy, direction, TREND, sd))
        assert not d.allowed
        assert any("opens no new trade (trend strategies only" in r for r in rule13(d))


def test_on_every_reason_is_given(pretend_switches, tmp_path):
    s = settings(pretend_switches, tmp_path, "on")
    r = rule13(go(s, idea(LEVEL_REVERSAL, BUY, RANGING, "none")))
    assert len(r) == 2


def test_rule_13_is_in_decide_and_nothing_in_trade_management_reads_the_switch():
    src = (ROOT / "safety" / "rules.py").read_text()
    assert "reasons += _trend_only(settings, idea)" in src
    for folder in ("trade_manager", "orders", "trading"):
        for p in (ROOT / folder).rglob("*.py"):
            assert "trend_only_mode" not in p.read_text(), f"{p} reads TREND_ONLY_MODE: management must not"
