"""Technical tests for news/context.py (roadmap 7.7; owner 20 December 2026, F-16: news as context, record level only).

The news context reuses the existing calendar, table, expected-direction and headline machinery unchanged, keeps
FORECAST, ACTUAL FIGURE, PRICE REACTION and AGREEMENT separate, never uses an actual before AutoBot could have had it,
reports what is missing instead of inventing a direction, and changes nothing the safety rules, the day news
direction or the news-day take profit read. Never contacts the news calendar provider."""

import ast
import copy
import dataclasses
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

import pytest

from news.calendar import expected_direction, time_directions
from news.context import (NewsActual, record_news_entries, ACTUAL_FIGURE, AGREE, DISAGREE, FORECAST, NOT_RELEASED, PRICE_REACTION, RECEIPT_NOT_RECORDED,
                          SCHEMA, UNRESOLVED, Prices, fetch_times, news_context)
from prices.model import Candle, Tick
from tests.technical.test_pairs import pretend

UTC = timezone.utc
ROOT = Path(__file__).resolve().parents[2]


def T(*a):
    return datetime(*a, tzinfo=UTC)


def ev(time, country, event, estimate=None, prev=None, actual=None, impact="high"):
    return {"time_utc": time, "country": country, "event": event, "estimate": estimate, "prev": prev,
            "actual": actual, "impact": impact, "unit": "%"}


# Wed 16 Dec 2026 (UK = UTC in winter): GBP CPI at 07:00 (two big releases sharing the headline rank), a medium GBP
# release, a USD speech; Fri 18 Dec: NFP + unemployment rate at 13:30 (payrolls day).
CAL = [
    ev("2026-12-16T07:00:00Z", "GB", "Inflation Rate YoY", 3.7, 3.6, 3.6),
    ev("2026-12-16T07:00:00Z", "GB", "Core Inflation Rate MoM", -0.1, 0.3, -0.2),
    ev("2026-12-16T07:00:00Z", "GB", "GDP MoM", 0.1, 0.0, 0.2),                    # medium tier
    ev("2026-12-16T15:00:00Z", "US", "Fed Chair Speech"),                          # no figures
    ev("2026-12-18T13:30:00Z", "US", "Non Farm Payrolls", 90, 144, None),          # actual missing
    ev("2026-12-18T13:30:00Z", "US", "Unemployment Rate", 4.1, 4.1, 4.0),
    ev("2026-12-18T13:30:00Z", "US", "Retail Sales MoM", None, 0.4, 0.5),           # no forecast
    ev("2027-01-20T07:00:00Z", "GB", "Inflation Rate YoY", 3.5, 3.5, None),         # next CPI: previous 3.5 (revised)
]
STORE = {"events": CAL, "covers": ["2026-12-09/2026-12-30", "2027-01-13/2027-02-03"], "last_fetch_utc": None}
FETCHES = [T(2026, 12, 15, 22, 0), T(2026, 12, 16, 4, 0), T(2026, 12, 16, 10, 0), T(2026, 12, 18, 16, 0),
           T(2027, 1, 14, 6, 0)]


@pytest.fixture
def S(tmp_path):
    return pretend(tmp_path, pairs_on="GBPUSD").for_pair("GBPUSD")


def rel(ctx, event):
    return next(r for r in ctx.releases if r.forecast.event == event)


# ---- FORECAST: the existing machinery, unchanged ----------------------------------------------------------------------

def test_the_forecast_is_the_existing_expected_direction_and_headline_decision(S):
    ctx = news_context(S, STORE, T(2026, 12, 16, 6, 0), fetches=FETCHES)
    cpi, core = rel(ctx, "Inflation Rate YoY"), rel(ctx, "Core Inflation Rate MoM")
    assert cpi.forecast.label == FORECAST and cpi.forecast.tier == "big"
    assert (cpi.forecast.direction, cpi.forecast.why) == expected_direction(S, "GBPUSD", "GBP", "Inflation Rate YoY", 3.7, 3.6)
    assert core.forecast.direction == "down"
    (td,) = time_directions(S, "GBPUSD", T(2026, 12, 16), T(2026, 12, 17), CAL)
    assert cpi.forecast.time_direction == td.direction == "up"                     # headline CPI decides over core
    assert cpi.forecast.time_why == td.reason
    assert (cpi.forecast.no_new_trades_from, cpi.forecast.no_new_trades_until, cpi.forecast.close_open_trades_at) == (
        T(2026, 12, 16, 6, 45), T(2026, 12, 16, 7, 30), T(2026, 12, 16, 6, 45))
    assert cpi.forecast.forecast_point_in_time.startswith("not verified")


def test_medium_releases_are_listed_without_a_direction_and_small_ones_only_counted(S):
    ctx = news_context(S, STORE, T(2026, 12, 16, 6, 0), fetches=FETCHES)
    gdp = rel(ctx, "GDP MoM")
    assert gdp.forecast.tier == "medium"
    assert gdp.forecast.direction.startswith("not assessed") and gdp.forecast.no_new_trades_from is None
    assert ctx.small_releases >= 0 and all(r.forecast.tier in ("big", "medium") for r in ctx.releases)


def test_missing_figures_are_reported_never_turned_into_a_direction(S):
    ctx = news_context(S, STORE, T(2026, 12, 18, 12, 0), fetches=FETCHES)
    assert rel(ctx, "Unemployment Rate").forecast.direction == "in line"
    assert rel(ctx, "Non Farm Payrolls").forecast.direction == "up"                # 90 below 144: bad for USD
    speech = news_context(S, STORE, T(2026, 12, 16, 12, 0), fetches=FETCHES)
    for r in speech.releases:
        if r.forecast.figures.startswith("unavailable"):
            assert r.forecast.direction not in ("up", "down")
            assert r.agreement.forecast_vs_first.startswith(UNRESOLVED)


def test_no_calendar_means_calendar_unavailable_and_nothing_invented(S):
    for store in ({"events": [], "covers": []}, {"events": CAL, "covers": ["2027-03-01/2027-03-20"]}):
        ctx = news_context(S, store, T(2026, 12, 16, 6, 0), fetches=FETCHES)
        assert ctx.calendar.startswith("calendar unavailable") and ctx.releases == ()


def test_a_release_not_yet_fetched_at_as_of_is_not_in_the_context(S):
    whole = {"events": CAL, "covers": ["2026-12-09/2027-02-03"]}
    ctx = news_context(S, whole, T(2026, 12, 16, 12, 0), T(2026, 12, 16), T(2027, 1, 31), fetches=FETCHES)
    got = {(r.forecast.release_utc, r.forecast.event) for r in ctx.releases}
    assert (T(2026, 12, 16, 7), "Inflation Rate YoY") in got
    assert (T(2027, 1, 20, 7), "Inflation Rate YoY") not in got                    # first fetched 14 Jan


# ---- ACTUAL FIGURE: never before AutoBot could have had it ----------------------------------------------------------

def test_no_actual_before_the_release(S):
    ctx = news_context(S, STORE, T(2026, 12, 16, 6, 59), fetches=FETCHES)
    a = rel(ctx, "Inflation Rate YoY").actual
    assert a.label == ACTUAL_FIGURE and a.status == NOT_RELEASED and a.actual is None and a.surprise == UNRESOLVED


def test_no_actual_before_the_first_fetch_after_the_release(S):
    ctx = news_context(S, STORE, T(2026, 12, 16, 9, 0), fetches=FETCHES)           # released 07:00, next fetch 10:00
    a = rel(ctx, "Inflation Rate YoY").actual
    assert a.actual is None and a.status.startswith("released; not yet received")
    assert a.earliest_knowable_utc is None                                          # the 10:00 fetch is still future
    ctx = news_context(S, STORE, T(2026, 12, 16, 10, 0), fetches=FETCHES)
    a = rel(ctx, "Inflation Rate YoY").actual
    assert a.status == "available" and a.actual == 3.6


def test_without_fetch_times_the_release_time_is_the_bound_and_it_says_so(S):
    ctx = news_context(S, STORE, T(2026, 12, 16, 9, 0))
    a = rel(ctx, "Inflation Rate YoY").actual
    assert a.status == "available" and a.knowable_basis == RECEIPT_NOT_RECORDED
    assert any(RECEIPT_NOT_RECORDED in n for n in ctx.notes)


def test_the_surprise_uses_the_same_rule_as_the_forecast(S):
    ctx = news_context(S, STORE, T(2026, 12, 18, 16, 0), fetches=FETCHES)
    ur = rel(ctx, "Unemployment Rate").actual
    # actual 4.0 below forecast 4.1, lower is better: good for USD, so GBPUSD down (the existing rule, same arguments)
    assert ur.surprise == expected_direction(S, "GBPUSD", "USD", "Unemployment Rate", 4.0, 4.1)[0] == "down"
    assert ur.surprise_why.startswith("actual 4.0 below forecast 4.1")
    nfp = rel(ctx, "Non Farm Payrolls").actual
    assert nfp.actual is None and "missing" in nfp.status and "not inferred from price" in nfp.status
    assert ur.time_surprise == UNRESOLVED                                          # payrolls actual missing
    cpi = news_context(S, STORE, T(2026, 12, 16, 12, 0), fetches=FETCHES)
    assert rel(cpi, "Inflation Rate YoY").actual.surprise == "down"                # 3.6 below forecast 3.7
    assert rel(cpi, "Inflation Rate YoY").actual.time_surprise == "down"           # headline CPI decides
    assert rel(cpi, "Inflation Rate YoY").agreement.forecast_vs_surprise == DISAGREE


def test_a_revision_is_reported_only_once_the_next_release_was_fetched(S):
    a = rel(news_context(S, STORE, T(2026, 12, 16, 12, 0), fetches=FETCHES), "Inflation Rate YoY").actual
    assert a.revision.startswith("unknown at as_of")
    a2 = rel(news_context(S, STORE, T(2027, 1, 15), T(2026, 12, 16), T(2026, 12, 17), fetches=FETCHES),
             "Inflation Rate YoY").actual
    assert a2.revision.startswith("revised to 3.5")


# ---- PRICE REACTION: raw facts, only what was observed by as_of ----------------------------------------------------

class FakeTicks:
    def __init__(self, rows):
        self.rows = rows

    def read(self, a, b):
        return [Tick(t, buy=p + 1, sell=p) for t, p in self.rows if a <= t < b]


class FakeCandles:
    def __init__(self, bars):
        self.bars = bars

    def read_range(self, tf, a, b):
        return [c for c in self.bars if a <= c.start < b]


def bar(t, o, h, l, c):
    o, h, l, c = (D(str(x)) for x in (o, h, l, c))
    return Candle("5m", t, t + timedelta(minutes=5), o + 1, h + 1, l + 1, c + 1, o, h, l, c)


TICKS = [(T(2026, 12, 16, 6, 50), D("12800")), (T(2026, 12, 16, 6, 59, 59), D("12801")),
         (T(2026, 12, 16, 7, 0, 1), D("12790")), (T(2026, 12, 16, 7, 10), D("12780")),
         (T(2026, 12, 16, 7, 29), D("12785")), (T(2026, 12, 16, 8, 0), D("12795")), (T(2026, 12, 16, 9, 0), D("12799"))]


def test_the_reaction_is_raw_observed_facts_from_ticks(S):
    ctx = news_context(S, STORE, T(2026, 12, 16, 21, 0), fetches=FETCHES, prices=Prices(S, FakeTicks(TICKS)))
    rx = rel(ctx, "Inflation Rate YoY").reaction
    assert rx.label == PRICE_REACTION and rx.source == "ticks"
    assert (rx.first.open_price, rx.first.close_price, rx.first.direction) == (D("12801"), D("12785"), "down")
    assert rx.first.change_pips == D("-16.0") and rx.first.low == D("12780") and rx.first.low_utc == T(2026, 12, 16, 7, 10)
    assert rx.later.direction == "up" and rx.later.complete
    assert rel(ctx, "Inflation Rate YoY").agreement.surprise_vs_first == AGREE
    assert rel(ctx, "Inflation Rate YoY").agreement.forecast_vs_first == DISAGREE


def test_no_price_after_as_of_is_used(S):
    ctx = news_context(S, STORE, T(2026, 12, 16, 7, 15), fetches=FETCHES, prices=Prices(S, FakeTicks(TICKS)))
    rx = rel(ctx, "Inflation Rate YoY").reaction
    assert rx.first.end == T(2026, 12, 16, 7, 15) and not rx.first.complete and rx.first.close_price == D("12780")
    assert rx.later is None or rx.later.close_price is None


def test_candles_stand_in_for_missing_ticks_and_missing_prices_are_said(S):
    bars = [bar(T(2026, 12, 16, 6, 55), 100, 101, 99, 100)] + [
        bar(T(2026, 12, 16, 7, 0) + timedelta(minutes=5 * i), 100 - i, 101 - i, 98 - i, 99 - i) for i in range(6)]
    ctx = news_context(S, STORE, T(2026, 12, 16, 7, 40), fetches=FETCHES, prices=Prices(S, None, FakeCandles(bars)))
    rx = rel(ctx, "Inflation Rate YoY").reaction
    assert rx.source.startswith("M5 candles") and rx.first.direction == "down"
    assert rx.first.low_utc == T(2026, 12, 16, 7, 25)                              # the candle's start, never guessed
    ctx = news_context(S, STORE, T(2026, 12, 16, 20, 0), fetches=FETCHES, prices=Prices(S, None, FakeCandles([])))
    assert rel(ctx, "Inflation Rate YoY").reaction.source.startswith("unavailable")
    assert rel(ctx, "Inflation Rate YoY").agreement.forecast_vs_first.startswith(UNRESOLVED)


# ---- the record: separate parts, immutable, context only -------------------------------------------------------------

def test_the_record_field_keeps_forecast_actual_and_reaction_apart(S):
    ctx = news_context(S, STORE, T(2026, 12, 16, 20, 0), fetches=FETCHES, prices=Prices(S, FakeTicks(TICKS)))
    f = ctx.record_field()
    assert f["schema"] == SCHEMA
    assert {"news_forecast", "news_actual", "news_observed_reaction", "news_agreement"} <= set(f)
    assert all(x["label"] == FORECAST for x in f["news_forecast"])
    assert all(x["label"] == PRICE_REACTION for x in f["news_observed_reaction"])
    assert not any(k in json.dumps(f) for k in ('"authoris', '"veto', '"may_open', '"allowed"'))
    json.dumps(f)                                                                   # serialisable as it is
    with pytest.raises(dataclasses.FrozenInstanceError):
        ctx.releases[0].forecast.direction = "up"                                   # type: ignore[misc]


def test_the_calendar_it_is_given_is_not_changed(S):
    store = copy.deepcopy(STORE)
    news_context(S, store, T(2026, 12, 16, 20, 0), fetches=FETCHES, prices=Prices(S, FakeTicks(TICKS)))
    assert store == STORE


def test_fetch_times_read_the_price_service_log():
    lines = ["# header", "2026-12-16T10:00:00Z\tok\t10 releases", "2026-12-16T11:00:00Z\tfailed\tno reply",
             "2026-12-16T16:00:03+00:00 host python[1]: ... Economic calendar fetched: 3 releases"]
    assert fetch_times(lines) == [T(2026, 12, 16, 10, 0), T(2026, 12, 16, 16, 0, 3)]


# ---- invariance: the safety windows, the day news direction and the news-day take profit ----------------------------

PROBE = r"""
import json, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from tests.technical.test_pairs import pretend
CAL = json.loads(sys.argv[3])
from news.calendar import no_new_trades, close_open_trades
from strategies.common import (may_open, big_news_at, big_news_day, take_profit_pips, EMA_PULLBACK, SLOW_GRIND,
                               RANGE_TRADE, BREAKOUT, LEVEL_REVERSAL, STP_STRUCTURAL)
from trade_manager.manager import day_news_direction
from datetime import time
S = pretend(Path(sys.argv[2]), pairs_on="GBPUSD").for_pair("GBPUSD")
out = []
t = datetime(2026, 12, 16, 5, 0, tzinfo=timezone.utc)
while t < datetime(2026, 12, 18, 21, 0, tzinfo=timezone.utc):
    row = [t.isoformat(), [w.event for w in no_new_trades(S, "GBPUSD", t, CAL)],
           [w.event for w in close_open_trades(S, "GBPUSD", t, CAL)],
           big_news_at(S, "GBPUSD", t, time(13, 30), CAL), big_news_at(S, "GBPUSD", t, time(7, 0), CAL),
           big_news_day(S, "GBPUSD", t, CAL), day_news_direction(S, "GBPUSD", t, CAL)]
    for st in (EMA_PULLBACK, SLOW_GRIND, RANGE_TRADE, BREAKOUT, LEVEL_REVERSAL, STP_STRUCTURAL):
        row.append(may_open(S, "GBPUSD", st, t, CAL))
        row.append(take_profit_pips(S, st, t, "GBPUSD", CAL, direction="buy"))
    out.append(row)
    t += timedelta(minutes=5)
print(json.dumps([sys.modules.get("news.context") is None, out]))
"""


def _probe(tmp_path, code):
    r = subprocess.run([sys.executable, "-c", code, str(ROOT), str(tmp_path), json.dumps(CAL)], capture_output=True, text=True,
                       cwd=ROOT, timeout=600)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_safety_windows_day_news_direction_and_news_day_tp_are_identical_with_the_module_absent_and_present(tmp_path):
    (tmp_path / "a").mkdir(), (tmp_path / "b").mkdir()
    absent_flag, absent = _probe(tmp_path / "a", PROBE)
    assert absent_flag is True                                                      # news.context never imported
    with_module = PROBE.replace("out = []", "out = []\nimport news.context as NC\n"
                                "from news.context import Prices, news_context\n"
                                "before_ctx = [news_context(S, {'events': CAL, 'covers': ['2026-12-09/2026-12-30']}, "
                                "datetime(2026, 12, 16, 12, tzinfo=timezone.utc)).record_field()]")
    with_module = with_module.replace("print(json.dumps(", "after_ctx = news_context(S, {'events': CAL, 'covers': "
                                      "['2026-12-09/2026-12-30']}, datetime(2026, 12, 18, 20, tzinfo=timezone.utc))\n"
                                      "print(json.dumps(")
    present_flag, present = _probe(tmp_path / "b", with_module)
    assert present_flag is False                                                    # it was imported and used
    assert present == absent
    assert any(r[1] for r in absent) and any(r[6] for r in absent)                  # the probe did see windows/directions


def test_in_process_the_same_answers_before_and_after_building_contexts(S):
    from news.calendar import no_new_trades
    from strategies.common import EMA_PULLBACK, big_news_day, may_open, take_profit_pips
    from trade_manager.manager import day_news_direction
    times = [T(2026, 12, 16, 6, 50), T(2026, 12, 16, 7, 10), T(2026, 12, 18, 13, 20), T(2026, 12, 18, 14, 5)]

    def answers():
        return [([w.event for w in no_new_trades(S, "GBPUSD", t, CAL)], may_open(S, "GBPUSD", "range trade", t, CAL),
                 big_news_day(S, "GBPUSD", t, CAL), day_news_direction(S, "GBPUSD", t, CAL),
                 take_profit_pips(S, EMA_PULLBACK, t, "GBPUSD", CAL)) for t in times]
    before = answers()
    for t in times:
        news_context(S, STORE, t, fetches=FETCHES, prices=Prices(S, FakeTicks(TICKS)))
    assert answers() == before


# ---- boundaries ----------------------------------------------------------------------------------------------------

def test_the_module_imports_only_native_autobot_modules_and_nothing_decides_on_it():
    tree = ast.parse((ROOT / "news" / "context.py").read_text())
    mods = {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    mods |= {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert mods <= {"__future__", "dataclasses", "datetime", "decimal", "typing", "zoneinfo", "news", "trade_manager"}
    users = []
    for p in ROOT.rglob("*.py"):
        rel_ = p.relative_to(ROOT).parts
        if rel_[0] in ("tests", "research", ".venv", "data") or p.name == "context.py" and rel_[0] == "news":
            continue
        text = p.read_text(errors="ignore")
        if "news.context" in text or "from news import context" in text:
            users.append(str(p))
    # no strategy, safety rule, planner or trade manager reads it. The one user is the record's recorder
    # (coordinator, 20 December 2026: "use news_forecasts(...) + record_news_entries(ctx)" in the record), which copies
    # the entries onto records and decides nothing (tests/functional/test_prospective_recording_20261220.py)
    # The dashboard's market assessment tab (owner decision 11, 21 December 2026, dashboard 6e858d0) shows the same
    # entries; the dashboard is display only and never imports order, trade-management or safety code.
    assert sorted(str(p.relative_to(ROOT)) for p in map(Path, users)) in (
        [], ["trading/prospective_recording.py"], ["dashboard/assessment.py", "trading/prospective_recording.py"])


def test_record_entries_carry_the_actual_side_only_immutable_and_explicit_when_absent(S):
    before = record_news_entries(news_context(S, STORE, T(2026, 12, 16, 9, 0), fetches=FETCHES))
    after = record_news_entries(news_context(S, STORE, T(2026, 12, 16, 12, 0), fetches=FETCHES))
    assert all(isinstance(e, NewsActual) and e.kind == "actual" for e in before + after)
    assert {e.event for e in after} == {"Inflation Rate YoY", "Core Inflation Rate MoM"}       # big only
    cpi0 = next(e for e in before if e.event == "Inflation Rate YoY")
    assert cpi0.actual is None and cpi0.absent.startswith("released; not yet received") and cpi0.surprise == UNRESOLVED
    cpi = next(e for e in after if e.event == "Inflation Rate YoY")
    assert (cpi.actual, cpi.forecast, cpi.available_utc, cpi.surprise, cpi.absent) == ("3.6", "3.7", "2026-12-16T10:00:00Z", "down", None)
    assert cpi.release_utc == "2026-12-16T07:00:00+00:00"                          # NewsForecast's form
    fields = set(NewsActual.__dataclass_fields__)
    assert not fields & {"first", "later", "reaction", "direction_observed"}        # the response is the PMA's
    assert all(isinstance(getattr(cpi, k), (str, type(None))) for k in fields)
    hash(cpi)
    with pytest.raises(dataclasses.FrozenInstanceError):
        cpi.actual = "1"                                                            # type: ignore[misc]
