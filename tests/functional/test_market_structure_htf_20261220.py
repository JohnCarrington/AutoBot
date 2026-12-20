"""The shared five-scale assessment, native (market_structure/htf.py; ported from research/htf-integration-20261220
1eb0f30 + b329841 with the five scales and their provenance unchanged). Context and recording only: it decides no
trade. Contract, one movement record, the broker feed's rules (imported-whole history, calendar rejection, forming
candle refused, bid/ask apart, equal-time ticks), and on the real stored candles: point in time (a run stopped early
gives the same assessment at the same time), deterministic rebuild, the hourly scale and its breakout read from the
same shared hourly layer. Reads the store only; never contacts the broker."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from market_structure import htf as H
from market_structure.hourly import HourlyLayer
from market_structure.movement import ALL_TF, Structure
from prices.model import Candle
from tests.functional.test_breakout_hourly_range_setup_20261220 import prod, real
from tests.functional.test_range_corrections_real_candles import store  # noqa: F401

UTC = timezone.utc


def T(*a):
    return datetime(*a, tzinfo=UTC)


@pytest.fixture(scope="module")
def S():
    return prod(True)


def candle(tf, start, end, o=13000, h=13010, lo=12990, c=13005, parts=0, exp=0):
    return Candle(tf, start, end, D(o) + 2, D(h) + 2, D(lo) + 2, D(c) + 2, D(o), D(h), D(lo), D(c), parts, exp)


@pytest.fixture
def ob(S, tmp_path):
    return H.FiveScaleObserver(S, H.ReadOnlyStore(tmp_path, 10 ** 6), [], [])


def test_one_movement_record_and_the_hourly_layer_is_the_shared_one(ob):
    assert ob.ctx is ob.rc.movement and tuple(ob.ctx.frames) == ALL_TF
    assert set(ob.rc.providers) == {"1w", "1d"} and isinstance(ob.h1p, HourlyLayer)


def test_native_structure_refuses_weekly_and_daily(ob):
    with pytest.raises(ValueError):
        ob.rc.native_structure(Structure("1d", T(2026, 1, 5), "unknown", "x"))


def test_the_read_only_store_refuses_writes(tmp_path):
    st = H.ReadOnlyStore(tmp_path, 10 ** 6)
    with pytest.raises(PermissionError):
        st.add(candle("1d", T(2026, 1, 5), T(2026, 1, 6)))


def test_imported_whole_history_duplicates_and_conflicts(ob):
    w = candle("1w", T(2023, 3, 5), T(2023, 3, 10, 22))
    ob.feed.completed_candle(w, w.end)
    assert ob.feed.imported_whole == 1 and ob.feed.metadata[("1w", w.end)]["complete_parts"] is None
    assert ob.feed.completed_candle(w, w.end + timedelta(minutes=1)) == ()
    with pytest.raises(ValueError):
        ob.feed.completed_candle(candle("1w", T(2023, 3, 5), T(2023, 3, 10, 22), c=13001), w.end)


def test_calendar_rejection_is_recorded_not_repaired(ob):
    bad = candle("1d", T(2026, 12, 16, 3), T(2026, 12, 17, 3))
    assert ob.feed.completed_candle(bad, bad.end) == ()
    assert ob.feed.rejected[-1][:3] == ("1d", bad.start, bad.end) and len(ob.rc.engines["1d"].bars) == 0


def test_a_forming_candle_is_refused_and_bid_ask_kept_apart(ob):
    s, e = ob.bounds.bucket("1h", T(2026, 12, 14, 9))
    n = ob.bounds.expected_parts(s, e)
    with pytest.raises(ValueError):
        ob.feed.completed_candle(candle("1h", s, e, parts=n, exp=n), e - timedelta(seconds=1))
    ob.feed.completed_candle(candle("1h", s, e, parts=n, exp=n), e)
    bar = ob.rc.engines["1h"].bars[-1]
    assert (bar.high, bar.low) == (D(13010), D(12990))          # the chart side (sell = bid) only
    assert ob.ctx.frames["1h"].structure is None                # evidence never sets the selected hourly record
    ob.quote(e + timedelta(seconds=1), D(13000), D("13000.9"))
    n = len(ob.trace)
    ob.quote(e + timedelta(seconds=1), D(13000), D("13000.9"))  # an equal-time duplicate adds nothing
    assert len(ob.trace) == n


def test_available_at_is_the_builders_rule(S):
    c = candle("1d", T(2026, 12, 16), T(2026, 12, 17), parts=285, exp=288)
    late = c.end + timedelta(seconds=S.candles.wait_for_late_candle_seconds)
    assert H.available_at(S, candle("1d", T(2026, 12, 16), T(2026, 12, 17), parts=288, exp=288), []) == T(2026, 12, 17)
    assert H.available_at(S, c, [T(2026, 12, 17)]) == min(T(2026, 12, 17, 0, 5), late)
    assert H.available_at(S, c, []) == late


# ---- on the real stored candles --------------------------------------------------------------------------------------

A, MARK, E1, E2 = T(2026, 12, 17, 22), T(2026, 12, 18, 6, 12, 7), T(2026, 12, 18, 6, 30), T(2026, 12, 18, 7, 30)


def live(S, store, end, marks=(MARK,)):
    lv = H.Live(A, settings=S, store=H.ReadOnlyStore(store.folder, 10 ** 6), evidence=True)
    breaks = []
    for c in store.read_range("5m", A, end):
        if c.end <= end:
            lv.step(c, (), marks)
            lb = lv.ob.h1p.last_break
            if lb and lb["at"] == c.end:
                breaks.append(lb)
    return lv, breaks


@pytest.fixture(scope="module")
def runs(S, store):  # noqa: F811
    return live(S, store, E1), live(S, store, E2)


@real
def test_point_in_time_and_contract(runs):
    (a, _), (b, _) = runs
    assert [t for t, _ in a.ob.marked] == [t for t, _ in b.ob.marked] == [MARK]
    assert a.ob.marked == b.ob.marked                       # the assessment at MARK does not see later candles
    t, x = b.ob.marked[0]
    assert tuple(x) == ALL_TF
    for tf, r in x.items():
        assert r["direction"] in ("up", "down", "unresolved") and r["status"] in H.STATUS_RULE and r["selected_source"]
        for k in ("origin", "protected", "swing_high", "swing_low"):
            if r[k]:
                assert datetime.fromisoformat(r[k]["known"]) <= t, (tf, k)
    assert "NOT VALIDATED" in H.SOURCES["1w"]["status"] and "NOT VALIDATED" in H.SOURCES["1d"]["status"]
    assert x["1d"]["provider_decision"] is not None and "moving" in x["1h"]["hourly_layer"]
    assert b.ob.feed.rejected == []


@real
def test_rebuild_is_deterministic(S, store, runs):  # noqa: F811
    (a, _), _ = runs
    c, _ = live(S, store, E1)
    assert c.ob.marked == a.ob.marked and c.ob.evidence_trace == a.ob.evidence_trace and c.ob.trace == a.ob.trace


@real
def test_the_hourly_scale_reads_the_shared_layer(runs):
    _, (b, _) = runs
    h = b.hourly()
    cls = b.ob.h1p.cls
    assert (h["state"], h["direction"], h["trend"]) == (cls.state, cls.direction, cls.trend)
    assert b.assessment()["1h"]["hourly_layer"]["state"] == cls.state
