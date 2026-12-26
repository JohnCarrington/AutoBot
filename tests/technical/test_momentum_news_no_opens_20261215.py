"""Regression of the 15 December Momentum incident under the v1.15 universal news gate. The obsolete switch cannot exempt a strategy."""

from datetime import datetime, timezone

import pytest

from config.settings_loader import load_settings
from strategies.common import LSR, MOMENTUM, may_open

U = lambda *a: datetime(*a, tzinfo=timezone.utc)  # noqa: E731
UK_LABOUR = [{"time_utc": "2026-12-15T07:00:00Z", "country": "GB", "event": "Unemployment Rate", "estimate": 4.9,
              "prev": 4.9, "actual": None, "impact": "high", "unit": "%"}]
ENTRY = U(2026, 12, 15, 7, 0, 12)                    # the incident's Momentum signal


def settings(pretend_switches, tmp_path, value):
    env = tmp_path / f"news_{value}.env"
    lines = [l for l in pretend_switches.read_text().splitlines() if not l.startswith("MOMENTUM_NEWS_NO_OPENS=")]
    if value is not None:
        lines.append(f"MOMENTUM_NEWS_NO_OPENS={value}")
    env.write_text("\n".join(lines) + "\n")
    return load_settings(switches_from=env).for_pair("GBPUSD")


def news(reasons):
    return [r for r in reasons if "big-news window" in r]


def test_off_and_left_out_momentum_still_refused_by_common_news_gate(pretend_switches, tmp_path):
    for value in (None, "off"):
        s = settings(pretend_switches, tmp_path, value)
        assert news(may_open(s, "GBPUSD", MOMENTUM, ENTRY, UK_LABOUR))


def test_on_the_incident_entry_is_refused_by_the_existing_window(pretend_switches, tmp_path):
    s = settings(pretend_switches, tmp_path, "on")
    r = may_open(s, "GBPUSD", MOMENTUM, ENTRY, UK_LABOUR)
    assert len(news(r)) == 1 and "Unemployment Rate" in r[0]


@pytest.mark.parametrize("t, refused", [
    (U(2026, 12, 15, 6, 44, 59), False),             # before the window
    (U(2026, 12, 15, 6, 45), True),                   # 15 minutes before
    (U(2026, 12, 15, 7, 0), True),
    (U(2026, 12, 15, 7, 29, 59), True),
    (U(2026, 12, 15, 7, 30), False),                  # 30 minutes after: open again
    (U(2026, 12, 15, 9, 0), False)])
def test_on_the_window_is_the_existing_one(pretend_switches, tmp_path, t, refused):
    s = settings(pretend_switches, tmp_path, "on")
    assert bool(news(may_open(s, "GBPUSD", MOMENTUM, t, UK_LABOUR))) is refused


def test_on_a_small_release_does_not_refuse(pretend_switches, tmp_path):
    s = settings(pretend_switches, tmp_path, "on")
    small = [dict(UK_LABOUR[0], event="Claimant Count Change", impact="low")]
    assert may_open(s, "GBPUSD", MOMENTUM, ENTRY, small) == []


def test_lsr_is_unchanged_with_the_switch_on(pretend_switches, tmp_path):
    for value in ("on", "off"):
        s = settings(pretend_switches, tmp_path, value)
        assert news(may_open(s, "GBPUSD", LSR, ENTRY, UK_LABOUR))


def test_compulsory_pre_news_closure(pretend_switches, tmp_path):
    from decimal import Decimal as D
    from trade_manager.manager import plan
    s = settings(pretend_switches, tmp_path, "on")
    for name in (MOMENTUM, LSR):
        t = plan(s, "test", name, "buy", U(2026,12,15,6,30), D(100), D(100), D(12), UK_LABOUR)
        assert t.close_at == U(2026,12,15,6,45)

def test_on_momentum_keeps_its_own_hours_check(pretend_switches, tmp_path):
    """Its close (18:00 UK) still refuses; the news reason is added, never replaces it."""
    s = settings(pretend_switches, tmp_path, "on")
    late = [dict(UK_LABOUR[0], time_utc="2026-12-15T18:00:00Z")]
    r = may_open(s, "GBPUSD", MOMENTUM, U(2026, 12, 15, 18, 5), late)
    assert any("Momentum close" in x for x in r) and len(news(r)) == 1


def test_through_the_safety_rules_the_order_is_refused(pretend_switches, tmp_path):
    """The tick strategies' orders go through safety.rules.decide, which reads may_open with the calendar."""
    import inspect
    from safety import rules
    assert "may_open(settings, settings.market.pair, idea.strategy, now, calendar)" in inspect.getsource(rules)
