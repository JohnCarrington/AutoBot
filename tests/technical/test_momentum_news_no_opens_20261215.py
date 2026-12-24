"""Big news and the tick strategies (specification v1.15 section 5: the common window has no exemption; before, only
Momentum's new trades were refused, by the switch MOMENTUM_NEWS_NO_OPENS, D-18 (b)).

The real case: the UK unemployment rate (big, GBP) at 07:00 UTC on Tuesday 15 December 2026; the Momentum sell at
07:00:12 UTC. The window is 15 minutes before to 30 minutes after: 06:45 to 07:30 UTC."""

from datetime import datetime, timezone

import pytest

from strategies.common import LSR, MOMENTUM, may_open

U = lambda *a: datetime(*a, tzinfo=timezone.utc)  # noqa: E731
UK_LABOUR = [{"time_utc": "2026-12-15T07:00:00Z", "country": "GB", "event": "Unemployment Rate", "estimate": 4.9,
              "prev": 4.9, "actual": None, "impact": "high", "unit": "%"}]
ENTRY = U(2026, 12, 15, 7, 0, 12)                    # the incident's Momentum signal


@pytest.fixture
def S(pretend_switches):
    from config.settings_loader import load_settings
    return load_settings(switches_from=pretend_switches).for_pair("GBPUSD")


def news(reasons):
    return [r for r in reasons if "big-news window" in r]


@pytest.mark.parametrize("strategy", (MOMENTUM, LSR))
def test_the_incident_entry_is_refused(S, strategy):
    r = may_open(S, "GBPUSD", strategy, ENTRY, UK_LABOUR)
    assert len(news(r)) == 1 and "Unemployment Rate" in r[0]


@pytest.mark.parametrize("t, refused", [
    (U(2026, 12, 15, 6, 44, 59), False),             # before the window
    (U(2026, 12, 15, 6, 45), True),                   # 15 minutes before
    (U(2026, 12, 15, 7, 0), True),
    (U(2026, 12, 15, 7, 29, 59), True),
    (U(2026, 12, 15, 7, 30), False),                  # 30 minutes after: open again
    (U(2026, 12, 15, 9, 0), False)])
def test_the_window_is_the_common_one(S, t, refused):
    assert bool(news(may_open(S, "GBPUSD", MOMENTUM, t, UK_LABOUR))) is refused


def test_a_small_release_does_not_refuse(S):
    small = [dict(UK_LABOUR[0], event="Claimant Count Change", impact="low")]
    assert may_open(S, "GBPUSD", MOMENTUM, ENTRY, small) == []


def test_momentum_keeps_its_own_hours_check(S):
    late = [dict(UK_LABOUR[0], time_utc="2026-12-15T18:00:00Z")]
    r = may_open(S, "GBPUSD", MOMENTUM, U(2026, 12, 15, 18, 5), late)
    assert any("Momentum close" in x for x in r) and len(news(r)) == 1
