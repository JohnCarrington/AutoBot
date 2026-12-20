"""News context on the stored records (roadmap 7.7): reproducibility of the copies, identity of the reused news code
with the server source, and the point-in-time facts the demonstration reports. Research only; reads copies."""
from __future__ import annotations

import hashlib
import inspect
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))

import news_context_demo as N  # noqa: E402
from news.context import NOT_RELEASED, Prices, fetch_times, news_context, uk_day  # noqa: E402

UTC = timezone.utc
SERVER = Path("/opt/autobot")


def T(*a):
    return datetime(*a, tzinfo=UTC)


@pytest.fixture(scope="module")
def env():
    import json
    from prices.store import CandleStore
    from prices.tick_log import TickLog
    s = N.settings()
    store = json.loads(N.CAL.read_text())
    fetches = fetch_times(N.FETCHES.read_text().splitlines())
    prices = None
    if N.PRICE_DATA.exists():
        prices = Prices(s, TickLog(N.PRICE_DATA / "ticks", "GBPUSD", 10 ** 6),
                        CandleStore(N.PRICE_DATA / "candles" / "GBPUSD", 10 ** 6))
    return s, store, fetches, prices


def test_the_calendar_copy_is_the_one_reported():
    assert hashlib.sha256(N.CAL.read_bytes()).hexdigest().startswith("4bb2b24d85b7e4bf")


@pytest.mark.skipif(not SERVER.exists(), reason="server source not on this machine")
def test_the_reused_news_code_is_the_server_source_unchanged():
    for f in ("news/calendar.py", "news/table.py", "news/finnhub.py", "analyser/day_direction.py",
              "config/news_table.toml"):
        assert (ROOT / f).read_bytes() == (SERVER / f).read_bytes(), f
    from trade_manager.manager import day_news_direction
    assert inspect.getsource(day_news_direction) in (SERVER / "trade_manager/manager.py").read_text()


def test_the_fetch_history_starts_7_november_and_is_six_hourly(env):
    _, _, fetches, _ = env
    assert fetches[0] == T(2026, 11, 7, 17, 53, 4)
    gaps = [(b - a) for a, b in zip(fetches, fetches[1:])]
    assert sorted(gaps)[len(gaps) // 2] == pytest.approx(timedelta(hours=6), abs=timedelta(minutes=10))


def test_no_big_release_shows_its_actual_before_release_or_before_a_fetch(env):
    s, store, fetches, _ = env
    for t in N.big_releases(s, store, T(2026, 10, 31), T(2026, 12, 19)):
        d0, d1 = uk_day(s, t)
        for r in news_context(s, store, t - timedelta(minutes=1), d0, d1, fetches=fetches).releases:
            if r.forecast.release_utc == t:
                assert r.actual.status == NOT_RELEASED and r.actual.actual is None
        for r in news_context(s, store, t + timedelta(minutes=30), d0, d1, fetches=fetches).releases:
            if r.forecast.release_utc == t and t > fetches[0]:
                assert r.actual.actual is None                  # no fetch within 30 minutes of any of these releases


def test_17_december_bank_rate_point_in_time(env):
    s, store, fetches, prices = env
    if prices is None:
        pytest.skip("copied price store not present")
    d0, d1 = uk_day(s, T(2026, 12, 17, 12))
    r = next(x for x in news_context(s, store, d1 - timedelta(seconds=1), d0, d1, fetches=fetches,
                                     prices=prices).releases if x.forecast.event == "Interest Rate")
    assert (r.forecast.tier, r.forecast.direction, r.forecast.time_direction) == ("big", "up", "up")
    assert r.actual.actual == 4 and r.actual.earliest_knowable_utc.strftime("%d %H:%M") == "17 16:34"
    assert r.actual.surprise == "down"
    assert r.reaction.source == "ticks" and r.reaction.first.direction == "down" and r.reaction.later.direction == "up"
    assert r.agreement.forecast_vs_first == "disagree" and r.agreement.surprise_vs_first == "agree"
    assert r.agreement.first_vs_later == "disagree"
    at_1300 = news_context(s, store, T(2026, 12, 17, 13), d0, d1, fetches=fetches, prices=prices)
    r13 = next(x for x in at_1300.releases if x.forecast.event == "Interest Rate")
    assert r13.actual.actual is None and r13.actual.surprise == "unresolved"     # not received until 16:34


def test_the_fed_rate_decision_is_not_big_in_the_existing_table(env):
    s, store, _, _ = env
    d0, d1 = uk_day(s, T(2026, 12, 9, 19))
    ctx = news_context(s, store, d1 - timedelta(seconds=1), d0, d1)
    assert not any(r.forecast.event == "Interest Rate" and r.forecast.currency == "USD" for r in ctx.releases)
