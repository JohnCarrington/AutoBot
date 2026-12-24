"""F09 of the multi-currency specification (24 December 2026, section 12): the replay's prices, order of events and money, on
made-up ticks. (The real archive's own checks are financial/audit.py's.) Needs numpy; skipped where it is not installed."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

np = pytest.importorskip("numpy")

from config import profile as pf                                                    # noqa: E402
from financial import market                                                       # noqa: E402
from financial.replay import COSTS, NS, Run, nights, ns                             # noqa: E402
from tests.technical.test_pair_assessment_20261224 import run, walk                 # noqa: E402,F401
from tests.technical.portfolio_kit import row                                       # noqa: E402

UTC = timezone.utc
T0 = datetime(2026, 1, 13, 9, tzinfo=UTC)


class Tape:
    """Ticks given by hand: (seconds after 09:00, bid, offer)."""

    def __init__(self, ticks):
        self.t = np.array([ns(T0) + int(s * NS) for s, _, _ in ticks], np.int64)
        self.bid = np.array([round(b * 10) for _, b, _ in ticks], np.int64)
        self.offer = np.array([round(o * 10) for _, _, o in ticks], np.int64)

    def week(self, *a):
        pass


def trade(ticks, cost="recorded", direction="up", stop=15, target=20, lock=None, minutes=60, news=None):
    """One native trigger at 09:00:10 in the unfiltered intraday profile."""
    import financial.replay as fr
    a0 = datetime(2026, 1, 13, tzinfo=UTC)
    five = [(a0 + timedelta(minutes=5 * k), D(12700), D(0), row(a0 + timedelta(minutes=5 * k))) for k in range(1, 108 + minutes // 5 + 1)]
    trig = [(ns(T0) + 10 * NS, "slow grind", direction, D(12700), D(stop), D(target), lock)]
    r = Run({"five": five, "hourly": [], "cross": [], "triggers": trig, "news": news or {}, "about": {}}, pf.load("INTRADAY_NATIVE"), COSTS[cost], Tape(ticks))
    x = r.a                                                  # ready readings without the recognisers
    from types import SimpleNamespace as N
    x.atr = D(40)
    x.ch.slow = 1
    x.h4 = N(reading=lambda: {"direction": "up", "ready": True, "as_of": "", "warning": None, "protected": "12000", "established": a0.isoformat()}, feed=lambda c: 0)
    old, fr.PERIODS = fr.PERIODS, (("one", date(2026, 1, 13), date(2026, 1, 14)),)
    try:
        return r.go()["one"]
    finally:
        fr.PERIODS = old


BASE = [(k, 12700, 12700.8) for k in range(0, 30, 2)]


def test_it_opens_on_the_first_tick_a_second_after_and_pays_the_spread_once():
    got = trade([(9, 12700, 12700.8), (10, 12700.2, 12701), (10.9, 12700.4, 12701.2), (11.1, 12700.6, 12701.4), (60, 12721.4, 12722.2)])
    t = got["trades"][0]
    assert (t["entry"], t["exit"], t["why"], t["pips"]) == ("12701.4", "12721.4", "TARGET", "20.0")
    assert D(got["cash"]) == 10000 + 20 * D(t["size"])


def test_a_gap_through_the_stop_costs_what_it_cost():
    t = trade(BASE + [(40, 12680, 12681)])["trades"][0]
    assert t["why"] == "BROKER_STOP" and t["exit"] == "12680" and D(t["pips"]) == D("-20.8") and t["mae"] == -20.8


def test_a_short_is_the_mirror_and_its_stop_is_on_the_offer():
    t = trade(BASE + [(40, 12714, 12714.9), (41, 12714.3, 12715.1)], direction="down")["trades"][0]
    assert t["entry"] == "12700" and t["exit"] == "12715.1" and t["why"] == "BROKER_STOP"


def test_the_first_of_stop_target_and_lock_wins():
    up = [(40, 12716, 12716.8), (41, 12710.8, 12711.6), (42.5, 12709, 12709.8), (50, 12730, 12731)]
    t = trade(BASE + up, lock=(15, 10))["trades"][0]
    assert t["why"].startswith("PROFIT_LOCK") and t["exit"] == "12709"      # a second later, at that tick's own price
    assert trade(BASE + up)["trades"][0]["why"] == "TARGET"


def test_the_stress_cases_charge_what_they_say():
    end = [(40, 12722, 12722.8)]
    base, slip = (trade(BASE + end, c)["trades"][0] for c in ("recorded", "slip"))
    assert D(slip["entry"]) - D(base["entry"]) == D("0.5")
    assert D(trade(BASE + [(40, 12680, 12681)], "slip")["trades"][0]["pips"]) == D("-21.8")


def test_the_wider_spread_keeps_the_middle(monkeypatch, tmp_path):
    d = date(2025, 7, 7)
    at = [ns(datetime(2025, 7, 7, 9, 0, k, tzinfo=UTC)) for k in range(3)]
    np.save(tmp_path / f"{d}.npy", np.array([[t - 4 * 3600 * NS, 1.27, 1.2701] for t in at]))
    monkeypatch.setattr(market, "TICKS", tmp_path)
    ok = {d: {"status": "ok", "regime_match": "True", "expected_regime_lag_s": "-14400"}}
    w = (datetime(2025, 7, 6, 21, tzinfo=UTC), datetime(2025, 7, 11, 21, tzinfo=UTC))
    a, b = market.Ticks(ok), market.Ticks(ok, 1.5)
    a.week(*w)
    b.week(*w)
    assert (a.bid[0], a.offer[0]) == (127000, 127010) and (b.bid[0], b.offer[0]) == (126997, 127013) and int(a.t[0]) // 1000 == at[0] // 1000


def test_the_ticks_clock_is_london_less_five_hours_all_year():
    assert [market.lag_seconds(date(2025, m, d)) for m, d in ((1, 6), (3, 17), (4, 7), (10, 28))] == [-18000, -18000, -14400, -18000]


def test_nights_are_counted_at_ten_with_three_on_wednesday():
    f = lambda a, b: nights(datetime(2026, 1, *a, tzinfo=UTC), datetime(2026, 1, *b, tzinfo=UTC))       # noqa: E731
    assert f((12, 10), (12, 21)) == 0 and f((12, 10), (13, 1)) == 1 and f((14, 10), (15, 1)) == 3 and f((12, 10), (16, 20)) == 6
    assert f((16, 10), (19, 9)) == 1                        # Friday's; the weekend is in Wednesday's three


def test_every_window_is_the_same_as_tick_by_tick():
    rnd = np.random.default_rng(3)
    ticks, p = [], 12700.0
    for k in range(9000):
        p += float(rnd.normal(0, .45))
        ticks.append((k * .37, round(p, 1), round(p + .8, 1)))
    whole = trade(ticks, lock=(6, 3))
    first = Run.advance

    def small(self, end):
        """The same market one tick at a time."""
        j = int(np.searchsorted(self.ticks.t, end))
        while self.i < j:
            i = self.i
            first(self, int(self.ticks.t[i]) + 1)
            if self.i == i:                                 # it stopped for something due
                break
        else:
            first(self, end)
    Run.advance = small
    try:
        assert trade(ticks, lock=(6, 3)) == whole
    finally:
        Run.advance = first


def test_what_is_still_open_is_marked_not_closed():
    got = trade(BASE + [(40, 12710, 12710.8)])
    assert not got["trades"] and got["open"] and D(got["cash"]) == 10000
    assert D(list(got["daily"].values())[-1]) == 10000 + D("9.2") * D(got["open"]["size"])


def test_no_new_trade_near_a_release_and_flat_before_it():
    at = T0 + timedelta(minutes=30)
    news = {T0.date(): [(at, "Big")]}
    got = trade(BASE + [(890, 12702, 12702.8), (902, 12703, 12703.8)], news=news)
    assert got["trades"][0]["why"].startswith("NEWS") and got["trades"][0]["exit"] == "12703"
    assert not trade(BASE, news={T0.date(): [(T0 + timedelta(minutes=10), "Big")]})["trades"]
