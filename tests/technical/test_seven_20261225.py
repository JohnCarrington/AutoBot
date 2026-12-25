"""Version 1.3 (specification of 25 December 2026, section 12): the pair switches, the dollar breadth, each scale on its own, the
movement's phases and what each does to a trade, Fix B, both EMA pullbacks, and the account. Made-up prices show the rules; none of
them is a result."""
import json
import tomllib
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace as N

import pytest

from config import profile as pf
from config.pairs import MAJOR_PAIRS
from config.settings_loader import SettingsError, load_settings
from market_structure.context_assessment import ContextAssessment, Move
from market_structure.lifecycle import M5Fact, Stop
from market_structure.pair_assessment import (CONFIRMED, DEVELOPING, DOWN, EXHAUSTED, FAILED, PULLBACK, RESUMED, UP, Bar, Level)
from prices.calendar import MarketHours
from tests.technical.portfolio_kit import SETTINGS, Broker, settings, specs
from trading import movement_campaign as mc
from trading.portfolio import Book, Session

UTC = timezone.utc
MON = datetime(2026, 1, 12, tzinfo=UTC)
SEVEN = ("GBPUSD", "EURUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF")
OTHER = {UP: DOWN, DOWN: UP}


def profile(name="LONG_SEVEN"):
    return pf.load(name, pf.FOLDER_2)


class World:
    """One pair set directly to a wanted reading, the runtime over it, and a pretend broker."""

    def __init__(self, name="LONG_SEVEN", d=UP, w=None, daily=None, h4=None, h1=(None, CONFIRMED), pair="GBPUSD", price=12700, stop=20, ahead=None,
                 news=(), dollar=None, scale="1h"):
        self.p = profile(name) if isinstance(name, str) else name
        self.a = a = ContextAssessment(settings(pair), MarketHours(SETTINGS.market_hours))
        self.d, self.pair, self.t, s = d, pair, MON + timedelta(hours=9), 1 if d == UP else -1
        self.s, self.price = s, D(price)
        a.atr, a.watermarked, a.close = D(40), self.t, self.price
        ref = [str(price), 0]
        side = lambda x: [x or "unresolved", ref, ref, ""]                                                       # noqa: E731
        a.row = {"t": 0, "1w": side(w or d), "1d": side(daily or d), "1h": ["x", d, None, None], "h": ["established up trend", d, d, None, [], []]}
        self.h4 = h4 or d
        far = self.price - (1 if self.h4 == UP else -1) * 200
        a.h4 = N(reading=lambda: {"direction": self.h4, "ready": True, "warning": None, "protected": str(far), "established": MON.isoformat()},
                 feed=lambda c: 0, engine=None)
        for k in range(1, 10):
            x = self.price - s * (9 - k)
            a.bars.append(Bar(MON + timedelta(hours=k), x, x + 1, x - 1, x))
        self.low = self.price - s * (stop - 1)
        lv = lambda x, sc: Level(D(x), sc, MON - timedelta(hours=9), MON, "o")                                                      # noqa: E731
        h1d, h1s = h1[0] or d, h1[1]
        mk = lambda sc, dr, st: Move(f"{pair}:{sc}:{dr}", sc, dr, st, lv(self.price - (1 if dr == UP else -1) * 40, sc), MON, None if st == DEVELOPING else MON,       # noqa: E731
                                     self.price, MON, None, MON, "test", self.price if st == EXHAUSTED else None, None if st == DEVELOPING else MON)
        a.h1m = None if h1s is None else mk("1h", h1d, h1s)
        a.h4m = mk("4h", self.h4, CONFIRMED)
        a.swings = [N(kind="low" if d == UP else "high", price=self.low, candle_utc=MON + timedelta(hours=1), known_utc=MON + timedelta(hours=5))]
        if ahead is not None:
            sw = N(kind="high" if d == UP else "low", price=self.price + s * D(ahead), candle_utc=MON + timedelta(hours=1), known_utc=MON + timedelta(hours=5))
            (a._open_high if d == UP else a._open_low).append(sw)
        self.band(500)
        self.leg()
        self.broker = Broker()
        self.news = news
        hours = MarketHours(SETTINGS.market_hours)
        self.rt = mc.MovementRuntime(self.p, {pair: a}, Book(self.p, specs(pair), D(10000), lambda c: D(1)),
                                     Session(self.p, lambda t: hours.session(t)[1], lambda x, t: self.news), self.broker, dollar=dollar)

    def band(self, pips):
        """The hourly band's edges this far from the price."""
        self.a.chart = N(add=lambda c: None, band_at=lambda t, p: None if pips is None else N(upper=self.price + D(pips), lower=self.price - D(pips)))

    def leg(self, d=None, phase="continuation", bad=False):
        d = d or self.d
        s = 1 if d == UP else -1
        self.a.life.last = M5Fact(self.t, self.price, d, bad, phase, MON, self.price - s * 12, self.price - s * 8, self.price, True)
        return self

    def fire(self, source="slow grind", d=None, spread="0.8", past=0):
        d = d or self.d
        self.rt.on_trigger(self.t + timedelta(seconds=1), self.pair, source, d, self.price, D(15), D(20), (15, 10))
        return self.quote(self.price + (1 if d == UP else -1) * D(past), spread, 2)

    def quote(self, bid, spread="0.8", after=2):
        b = D(bid)
        self.broker.quote = (b, b + D(spread))
        self.rt.on_quote(self.t + timedelta(seconds=after), self.pair, b, b + D(spread))
        return self

    def hour(self, close):
        self.t += timedelta(hours=1)
        x = D(close)
        self.a.bars.append(Bar(self.t, x, x + 1, x - 1, x))
        self.a.close = self.a.watermarked = None
        self.a.close, self.a.watermarked = x, self.t
        self.rt.on_hour(self.t, [self.pair])
        if self.rt.busy:
            self.quote(x, after=1)
        return self

    @property
    def held(self):
        return self.rt.positions.get(self.pair)

    @property
    def why(self):
        return [w for r in self.rt.rows if r["event"] == "refused" for w in r["reasons"]]

    @property
    def codes(self):
        return {w.split(":")[0] for w in self.why}


both = pytest.mark.parametrize("d", [UP, DOWN])


# ---- the pair switches (F10) ----------------------------------------------------------------------------------------------------------

def test_seven_pairs_are_on_and_each_of_the_other_21_has_its_own_switch_off():
    c, p = load_settings().collection.pair_enabled, profile("base") if "base" in pf.names(pf.FOLDER_2) else profile()
    assert len(MAJOR_PAIRS) == len(c) == 28 and {x for x, on in c.items() if on} == set(SEVEN)
    assert {x: getattr(p.pair_enabled, x) for x in MAJOR_PAIRS} == dict(c)


@pytest.mark.parametrize("bad", ["missing", "extra", "not a switch"])
def test_a_wrong_table_of_switches_stops_the_start(tmp_path, bad):
    text = Path("config/settings.toml").read_text()
    text = {"missing": text.replace("CADCHF = false\n", ""), "extra": text.replace("CADCHF = false\n", "CADCHF = false\nXAUUSD = true\n"),
            "not a switch": text.replace("CADCHF = false\n", "CADCHF = 0\n")}[bad]
    f = tmp_path / "s.toml"
    f.write_text(text)
    with pytest.raises(SettingsError, match="pair_enabled"):
        load_settings(f)


def test_one_more_switch_starts_one_more_pair_and_a_held_pair_is_quoted_until_it_is_flat(tmp_path):
    from prices.collector import confirmed
    from tests.technical.test_market_data_collection_20261224 import registry
    f = registry(tmp_path)
    on = dict.fromkeys(MAJOR_PAIRS, False) | dict.fromkeys(SEVEN, True)
    s = N(pairs={}, collection=N(enabled=True, registry=f, pair_enabled=on))
    got, why = confirmed(s)
    assert {p.name for p in got} == set(SEVEN) and set(why.values()) == {"switched off"} and len(why) == 21
    on["EURJPY"] = True
    assert {p.name for p in confirmed(s)[0]} == {*SEVEN, "EURJPY"}
    on["EURJPY"] = False
    assert {p.name for p in confirmed(s, holding=("EURJPY",))[0]} == {*SEVEN, "EURJPY"}


def test_a_switched_off_pair_opens_nothing_and_its_position_is_still_managed():
    v = profile().values
    raw = tomllib.loads((pf.FOLDER_2 / "base.toml").read_text())
    off = replace(profile(), values=v | {"": v[""] | {"execution_allowlist": tuple(x for x in SEVEN if x != "GBPUSD")},
                                         "pair_enabled": v["pair_enabled"] | {"GBPUSD": False}})
    with pytest.raises(pf.BadProfile, match="GBPUSD: on the trading list but switched off"):
        pf.resolve("base", raw | {"pair_enabled": raw["pair_enabled"] | {"GBPUSD": False}})
    w = World(off).fire()
    assert not w.rt.rows and w.held is None
    w = World().fire()
    w.rt.p = off
    w.hour(w.low - 5)
    assert w.held is None and w.rt.closed[-1]["why"].startswith("STRUCTURE_H1")


# ---- the dollar by the six other pairs (F02) --------------------------------------------------------------------------------------------

def dollar(**moves):
    """Pairs' closes over 12 candles of each size, each moving by so many per cent at every step."""
    from financial.seven.market import Dollar
    base = {p: moves.get(p, 0) for p in SEVEN}
    ends = {tf: [MON + step * k for k in range(12)] for tf, step in (("1d", timedelta(days=1)), ("4h", timedelta(hours=4)), ("1h", timedelta(hours=1)))}
    return Dollar({p: {tf: [(e, 100 * (1 + m / 100) ** k) for k, e in enumerate(es)] for tf, es in ends.items()} for p, m in base.items() if m is not None})


LATE = MON + timedelta(days=30)


def test_every_pair_is_turned_to_the_dollar_and_the_traded_pair_is_never_its_own_evidence():
    strong = dict(EURUSD=-1, GBPUSD=-1, AUDUSD=-1, NZDUSD=-1, USDJPY=1, USDCAD=1, USDCHF=1)
    x = dollar(**strong)
    assert set(x.says("GBPUSD", DOWN, LATE).values()) == {"SUPPORT"} == set(x.says("USDJPY", UP, LATE).values())
    assert set(x.says("GBPUSD", UP, LATE).values()) == {"CONTRADICT"}
    # GBP/USD alone the other way changes nothing for GBP/USD, and something for every other pair
    y = dollar(**(strong | {"GBPUSD": 50}))
    assert y.breadth("GBPUSD", LATE) == x.breadth("GBPUSD", LATE) and y.breadth("EURUSD", LATE) != x.breadth("EURUSD", LATE)


def test_all_six_are_needed_and_nothing_of_the_future_is_read():
    x = dollar(EURUSD=-1, USDJPY=1, USDCHF=None)
    assert set(x.says("GBPUSD", DOWN, LATE).values()) == {"UNKNOWN"} and set(x.says("USDCHF", UP, LATE).values()) != {"UNKNOWN"}
    assert dollar().says("GBPUSD", UP, LATE)["D5"] == "NEUTRAL"
    x = dollar(EURUSD=-1, USDJPY=1)
    t = MON + timedelta(days=5)
    assert x.says("GBPUSD", DOWN, t - timedelta(seconds=1))["D5"] == "UNKNOWN" and x.says("GBPUSD", DOWN, t)["D5"] == "SUPPORT"
    cut = x.breadth("GBPUSD", t)
    for p in x.at:
        for tf in x.at[p]:
            x.at[p][tf] = {e: (v if e <= t else 9e9) for e, v in x.at[p][tf].items()}
    x.memo.clear()
    assert x.breadth("GBPUSD", t) == cut


def test_the_original_comparison_needs_both_pairs_and_the_breadth_profile_needs_two_horizons():
    assert dollar(EURUSD=1, USDJPY=-1).agreement(LATE) == UP and dollar(EURUSD=-1, USDJPY=1).agreement(LATE) == DOWN
    assert dollar(EURUSD=1, USDJPY=1).agreement(LATE) == "unresolved" == dollar(EURUSD=None).agreement(LATE)
    ok = {"D5": "SUPPORT", "H4_6": "SUPPORT", "H1_6": "CONTRADICT"}
    assert mc.currency("usd_breadth", UP, ok, None) is None
    for h in ("D5", "H4_6"):
        for v in ("CONTRADICT", "NEUTRAL", "UNKNOWN"):
            assert mc.currency("usd_breadth", UP, ok | {h: v}, None).startswith("USD_BREADTH")
    assert mc.currency("usd_breadth", UP, None, None).startswith("USD_BREADTH") and "UNKNOWN" in mc.currency("rank", UP, ok, None)


def test_a_weaker_currency_never_closes_a_trade():
    says = {"D5": "SUPPORT", "H4_6": "SUPPORT", "H1_6": "SUPPORT"}
    w = World("LONG_USD_BREADTH", dollar=N(says=lambda p, d, t: dict(says), agreement=lambda t: None)).fire()
    assert w.held is not None
    says.update(dict.fromkeys(says, "CONTRADICT"))
    w.hour(w.price + 5).hour(w.price + 3)
    assert w.held is not None


# ---- each scale on its own (F01, F04) ------------------------------------------------------------------------------------------------------

@both
@pytest.mark.parametrize("against", ["w", "daily", "h4", "all"])
@pytest.mark.parametrize("source", ["slow grind", "ema pullback A"])
def test_a_movement_against_the_larger_directions_is_traded_with_room_enough(d, against, source):
    o = OTHER[d]
    kw = {k: o for k in (("w", "daily", "h4") if against == "all" else (against,))}
    w = World(d=d, **kw).fire(source)
    assert w.held is not None and w.held.direction == d, w.why
    r = w.held.premise["record"]
    assert r["countertrend"] is (against != "w") and (r["room"]["rule"] == "FIX_B") is (against != "w")
    assert w.held.premise["governing"]["scale"] == "1h"


@both
def test_the_larger_direction_that_was_opposed_all_along_never_closes_the_trade(d):
    o = OTHER[d]
    w = World(d=d, w=o, daily=o, h4=o).fire()
    for k in range(1, 30):
        w.hour(w.price + w.s * (k % 5 - 2))
    assert w.held is not None
    w.hour(w.low - w.s * 1)
    assert w.held is None and w.rt.closed[-1]["why"].startswith("STRUCTURE_H1")


@both
def test_fix_b_needs_one_and_a_half_times_the_trades_own_stop_and_exactly_that_is_enough(d):
    w = World(d=d, daily=OTHER[d]).fire()
    entry, dist = w.held.entry, abs(w.held.entry - w.held.stop)
    edge = abs(entry + w.s * D("1.5") * dist - w.price)
    for pips, ok in ((edge, True), (edge - D("0.1"), False), (None, False), (-3, False)):
        x = World(d=d, daily=OTHER[d])
        x.band(pips)
        x.fire()
        assert (x.held is not None) is ok, (pips, x.why)
        assert ok or x.codes == {"COUNTER_TREND_ROOM"}
    x = World(d=d, w=OTHER[d])                      # Weekly alone asks for nothing
    x.band(1)
    assert x.fire().held is not None


@both
def test_with_the_larger_directions_the_known_room_is_one_stop_and_unknown_room_passes(d):
    assert World(d=d).fire().held is not None
    assert World(d=d, ahead=30).fire().held is not None and World(d=d, ahead=12).fire().codes == {"ROOM"}


def test_no_scale_is_changed_by_another():
    w = World(w=DOWN, daily=DOWN, h4=DOWN)
    before = (w.a.row["1w"][0], w.a.row["1d"][0], w.h4, w.a.h4m, w.a.h1m)
    w.fire()
    assert before == (w.a.row["1w"][0], w.a.row["1d"][0], w.h4, w.a.h4m, w.a.h1m)
    assert w.a.context().relation(UP) == {"1w": "opposed", "1d": "opposed", "4h": "opposed", "1h": "aligned"}


def test_a_missing_scale_is_unknown_and_opens_nothing_but_no_direction_is_not_missing():
    w = World()
    w.a.row["1d"] = None
    assert w.fire().codes >= {"NOT_READY"} and w.a.context().relation(UP)["1d"] == "UNKNOWN"
    w = World()
    w.a.row["1d"][0] = "unresolved"
    assert w.fire().held is not None and w.held.premise["record"]["relation"]["1d"] == "neutral"


def test_an_hour_without_a_quote_is_not_waited_out_for_a_day():
    w = World()
    w.a.gap = "1 hourly candle(s) missing"
    assert w.a.context().ready and w.fire().held is not None


def test_only_the_comparison_profile_asks_for_agreement():
    for name in pf.names(pf.FOLDER_2):
        p = profile(name) if name != "base" else None
        if p is not None and (p.campaign.alignment == "all" or p.intraday.alignment == "all" or not p.intraday.lifecycle):
            assert p.top.comparison_only, name
    w = World("LONG_SEVEN_ALIGNED", daily=DOWN).fire()
    assert "ALIGNMENT" in w.codes and World("LONG_SEVEN_ALIGNED").fire().held is not None


# ---- the phases (F03) ------------------------------------------------------------------------------------------------------------------------

@both
@pytest.mark.parametrize("state,code", [(CONFIRMED, None), (PULLBACK, None), (RESUMED, None), (DEVELOPING, "MOVEMENT_DEVELOPING"), (EXHAUSTED, "MOVEMENT_EXHAUSTED")])
def test_each_phase_decides_the_entry(d, state, code):
    w = World(d=d, h4=OTHER[d], h1=(d, state)).fire()
    assert (w.held is not None) is (code is None), w.why
    assert code is None or code in w.codes


@both
def test_without_an_hourly_movement_the_4_hour_one_governs_and_an_hourly_correction_is_its_pullback(d):
    for h1 in ((OTHER[d], CONFIRMED), (OTHER[d], DEVELOPING), (d, None)):
        w = World(d=d, h1=h1).fire()
        assert w.held is not None and w.held.premise["governing"]["scale"] == "4h", w.why
    w = World(d=d, h4=OTHER[d], h1=(OTHER[d], CONFIRMED)).fire()
    assert "NO_MOVEMENT" in w.codes


def test_the_5_minute_leg_must_go_the_trades_way_and_not_be_stopped():
    assert World().leg(DOWN).fire().codes == {"M5_NOT_CONFIRMED"} == World().leg(bad=True).fire().codes
    w = World()
    w.a.life.stops[UP] = Stop(UP, "exhaustion", w.t, w.price + 5, "a failed extension")
    assert w.fire().codes == {"M5_STOPPED"}


def test_an_old_or_far_movement_is_not_refused_for_its_age_or_size():
    w = World()
    w.a.h1m = replace(w.a.h1m, since=MON - timedelta(days=60), confirmed=MON - timedelta(days=59), origin=replace(w.a.h1m.origin, price=D(11000)))
    assert w.fire().held is not None and float(w.held.premise["record"]["displacement_pips"]) > 1600


@both
def test_exhaustion_a_correction_and_a_first_resistance_hold_the_trade(d):
    w = World(d=d, ahead=30).fire()
    for st in (PULLBACK, EXHAUSTED, RESUMED):
        w.a.h1m = replace(w.a.h1m, state=st)
        w.hour(w.price + w.s * 2)
    w.hour(w.price + w.s * 30)
    assert w.held is not None


@both
def test_a_new_confirmed_opposite_movement_ends_it_and_an_older_or_only_developing_one_does_not(d):
    w = World(d=d).fire()
    opp = lambda st, at: Move("x", "1h", OTHER[d], st, w.a.h1m.origin, at, None if st == DEVELOPING else at, w.price, at,
                               active=None if st == DEVELOPING else at)         # noqa: E731
    mine = w.a.h1m
    w.a.h1m = opp(DEVELOPING, w.t)
    w.hour(w.price)
    assert w.held is not None
    w.a.h1m = opp(CONFIRMED, MON)                   # it was there before the trade
    w.hour(w.price)
    assert w.held is not None
    w.a.h1m = opp(CONFIRMED, w.t + timedelta(hours=1))
    w.hour(w.price)
    assert w.held is None and w.rt.closed[-1]["why"].startswith("MOVEMENT_REVERSED") and mine.direction == d
    assert len([c for c in w.broker.calls if c[0] == "open"]) == 1        # nothing is opened the other way by itself


@both
def test_a_failed_movement_is_closed_for_new_trades_until_it_resumes_passes_its_furthest_price_or_is_another(d):
    def failed():
        w = World(d=d).fire()
        w.hour(w.low - w.s)
        assert w.held is None and (w.pair, d) in w.rt.failed
        w.a.swings = [replace_ns(w.a.swings[0], price=w.price - w.s * 40)]
        return w

    def again(w):
        w.a.close, w.t = w.price, w.t + timedelta(minutes=5)
        w.a.watermarked = w.t
        n = len(w.why)
        w.fire()
        return w.why[n:]
    assert any(x.startswith("FAILED_MOVEMENT") for x in again(failed()))
    w = failed()
    w.a.h1m = replace(w.a.h1m, state=RESUMED, phase_since=w.t + timedelta(minutes=1))
    assert again(w) == [] and w.held is not None
    w = failed()
    w.a.h1m = replace(w.a.h1m, id="another")
    assert again(w) == [] and w.held is not None
    w = failed()
    w.hour(w.price + w.s * 1)
    assert not w.rt.failed


def replace_ns(x, **k):
    return N(**(vars(x) | k))


def test_a_stop_is_moved_only_the_trades_way_and_only_on_a_new_confirmed_swing():
    w = World().fire()
    first = w.held.stop
    w.a.swings.append(N(kind="low", price=w.price - 5, candle_utc=w.t, known_utc=w.t + timedelta(hours=3)))
    w.hour(w.price + 10)
    assert w.held.stop > first and w.held.protection.price == w.price - 5
    kept = w.held.stop
    w.a.swings.append(N(kind="low", price=w.price - 7, candle_utc=w.t, known_utc=w.t + timedelta(hours=3)))
    w.hour(w.price + 9)
    assert w.held.stop == kept


# ---- the hourly movement from the classifier's own states -------------------------------------------------------------------------------------

def steps(*states):
    """Feeds hourly-classifier readings one 5-minute candle apart. Each: (state, own direction, its trend, close)."""
    a = ContextAssessment(settings(), MarketHours(SETTINGS.market_hours))
    t, out = MON, []
    sw = [["12600", int(MON.timestamp()) - 90000, int(MON.timestamp()) - 80000], ["12640", int(MON.timestamp()) - 50000, int(MON.timestamp()) - 40000]]
    for k, (state, own, trend, close) in enumerate(states):
        a.log, a.close = [], D(close)
        a._h1(t + timedelta(minutes=5 * k), D(close), [state, own, trend, "12640", sw, sw])
        out.append(a.h1m)
    return a, out


def test_the_phases_follow_the_classifier_and_the_identity_lasts_through_a_correction():
    from market_structure.htf import CORRECTION, EMERGING, EST_DOWN, EST_UP, RANGING, REVERSAL
    a, got = steps((EMERGING, UP, None, 12700), (EST_UP, UP, UP, 12720), (CORRECTION, DOWN, UP, 12690), (EST_UP, UP, UP, 12730),
                   (REVERSAL, DOWN, UP, 12590), (EST_DOWN, DOWN, DOWN, 12580), (RANGING, None, None, 12600))
    assert [None if m is None else (m.direction, m.state) for m in got] == [
        (UP, DEVELOPING), (UP, CONFIRMED), (UP, PULLBACK), (UP, RESUMED), (DOWN, DEVELOPING), (DOWN, CONFIRMED), None]
    assert len({m.id for m in got[:4]}) == 1 and got[4].id == got[5].id != got[0].id
    assert got[4].reversal and got[4].after == got[0].id and not got[0].reversal
    assert got[1].confirmed and got[2].confirmed == got[1].confirmed and got[0].confirmed is None


def test_a_breakout_that_does_not_hold_fails_and_its_opposite_is_a_reversal():
    from market_structure.htf import EMERGING, RANGING, REVERSAL
    a, got = steps((EMERGING, UP, None, 12700), (RANGING, None, None, 12650), (EMERGING, DOWN, None, 12590))
    assert a.last_h1.state == FAILED and got[2].after == got[0].id


def test_the_same_start_is_the_same_movement_after_a_range_and_a_broken_one_is_not():
    from market_structure.htf import EMERGING, EST_UP, RANGING, REVERSAL
    a, got = steps((EMERGING, UP, None, 12700), (RANGING, None, None, 12650), (EMERGING, UP, None, 12705))
    assert got[2].id == got[0].id and got[2].state == DEVELOPING and got[2].confirmed is None
    a, got = steps((EST_UP, UP, UP, 12720), (RANGING, None, None, 12700), (EST_UP, UP, UP, 12710), (REVERSAL, DOWN, UP, 12590), (EST_UP, UP, UP, 12720))
    assert got[2].id == got[0].id and got[2].state == RESUMED and got[2].since == got[0].since and got[2].extreme == 12720
    assert got[4].id == got[0].id + "#2" and got[4].state == CONFIRMED
    # confirmed again after a range counts as new against an older trade; its own corrections and resumptions do not
    assert got[2].active > got[2].confirmed == got[0].active
    from market_structure.htf import CORRECTION
    a, got = steps((EST_UP, UP, UP, 12720), (CORRECTION, DOWN, UP, 12690), (EST_UP, UP, UP, 12730))
    assert got[2].state == RESUMED and got[2].active == got[0].active


# ---- intraday (F05) ---------------------------------------------------------------------------------------------------------------------------

@both
def test_the_intraday_trade_needs_its_own_5_minute_movement_and_no_larger_one(d):
    o = OTHER[d]
    w = World("INTRADAY_SEVEN", d=d, h1=(o, CONFIRMED), daily=o, h4=o, w=o).fire()
    assert w.held is not None and w.held.lock == (15, 10) and w.held.target is not None
    assert World("INTRADAY_SEVEN_ALIGNED", d=d, h1=(o, CONFIRMED)).fire().codes == {"ALIGNMENT"}
    assert World("INTRADAY_SEVEN", d=d).leg(o).fire().codes == {"M5_NOT_CONFIRMED"}
    assert World("INTRADAY_SEVEN_UNFILTERED", d=d, daily=o).leg(o).fire().held is not None


@both
def test_the_movement_exit_holds_an_opposed_hour_that_was_there_and_ends_on_its_own_level(d):
    o = OTHER[d]
    w = World("INTRADAY_SEVEN_MOVEMENT", d=d, h1=(o, CONFIRMED)).fire()
    assert w.held is not None and w.held.target is None and w.held.lock is None and w.held.protection.scale == "5m"
    w.rt.on_five(w.t, w.pair)
    assert not w.rt.pending
    w.a.life.last = replace(w.a.life.last, close=w.price - w.s * 9)
    w.rt.on_five(w.t + timedelta(minutes=5), w.pair)
    assert w.rt.pending[w.pair].startswith("STRUCTURE_M5")


def test_each_profile_reads_only_its_own_ema_pullback():
    assert mc.sources(profile("LONG_SEVEN").campaign) == ("ema pullback A", "slow grind")
    assert mc.sources(profile("LONG_SEVEN_V115").campaign) == ("ema pullback B", "slow grind")
    assert World("LONG_SEVEN_V115").fire("ema pullback A").rt.rows == []
    assert World("LONG_SEVEN_SG").fire("ema pullback A").rt.rows == []


def test_the_ema_pullback_goes_first_when_both_fire_on_one_tick_and_only_one_opens():
    w = World()
    t = w.t + timedelta(seconds=1)
    for x in ("slow grind", "ema pullback A"):
        w.rt.on_trigger(t, w.pair, x, UP, w.price, D(15), D(20), None)
    w.quote(w.price)
    assert w.held.kind == "ema pullback A" and "PAIR_OWNED" in w.codes


def test_a_trigger_is_used_once_and_not_followed_too_far_or_too_late():
    w = World()
    w.fire(past=3)
    assert w.codes == {"SLIPPAGE"}
    w.fire()
    assert w.held is None                           # the same trigger again
    w = World()
    w.rt.on_trigger(w.t + timedelta(seconds=1), w.pair, "slow grind", UP, w.price, D(15), D(20), None)
    w.quote(w.price, after=8)                       # a quiet market: the next real quote comes seven seconds later
    assert w.held is not None
    w = World()
    w.rt.on_trigger(w.t + timedelta(seconds=1), w.pair, "slow grind", UP, w.price, D(15), D(20), None)
    w.quote(w.price, after=2 * 3600)
    assert w.codes == {"EXPIRED"}


# ---- the clock, the account, a restart (F04, F06, F07) ------------------------------------------------------------------------------------------

def test_a_yen_pair_is_sized_in_its_own_pips():
    w = World(pair="USDJPY", price=15700).fire()
    pips = abs(w.held.entry - w.held.stop)
    # £25 over 22.8 pips would be £1.09; one currency may hold 1.5 times the account: 15,000 / 15,700 is £0.95, down to a tenth
    assert 19 < pips < 23 and w.held.size == D("0.9") and w.held.size * w.held.entry <= 15000


def test_held_overnight_flat_before_the_news_and_the_weekend():
    w = World().fire()
    w.t = MON + timedelta(days=1, hours=1)
    w.quote(w.price)
    assert w.held is not None
    w.news = [(w.t + timedelta(minutes=10), "Big")]
    w.quote(w.price)
    assert w.held is None and w.rt.closed[-1]["why"].startswith("NEWS")
    w = World().fire()
    w.t = MON + timedelta(days=4, hours=20, minutes=30)
    w.quote(w.price)
    assert w.held is None and w.rt.closed[-1]["why"].startswith("WEEKEND")
    w = World("LONG_SEVEN_DAILY_FLAT").fire()
    w.t = MON + timedelta(hours=20, minutes=30)
    w.quote(w.price)
    assert w.rt.closed[-1]["why"].startswith("END_OF_DAY")


def test_a_restart_knows_the_position_its_movement_and_the_failed_ones():
    w = World(daily=DOWN).fire()
    rows = json.loads(json.dumps(w.rt.rows))
    x = World(daily=DOWN)
    x.rt.restore(rows)
    assert x.held.premise["governing"] == w.held.premise["governing"] and x.held.stop == w.held.stop
    x.hour(x.low - 1)
    assert x.held is None and (x.pair, UP) in x.rt.failed
    y = World(daily=DOWN)
    y.rt.restore(json.loads(json.dumps(rows + x.rt.rows)))
    assert y.rt.failed == x.rt.failed and y.held is None


def test_an_answer_that_never_came_opens_nothing_twice():
    from trading.portfolio_runtime import Answer
    w = World()
    w.broker.say = [Answer(False, unknown=True, why="timeout")]
    w.fire()
    assert w.held is None and w.rt.book.unknown
    w.t += timedelta(minutes=5)
    w.fire()
    assert "UNRECONCILED" in w.codes and len([c for c in w.broker.calls if c[0] == "open"]) == 1


# ---- the old profiles ------------------------------------------------------------------------------------------------------------------------------

def test_the_first_profiles_keep_their_keys_and_the_new_ones_have_no_channel_gate():
    for n in pf.names():
        assert not hasattr(pf.load(n).top, "schema"), n
    c = profile().campaign
    assert not hasattr(c, "early_route") and not hasattr(c, "cross_all") and c.known_room_min_rr == 1 and c.counter_trend_room_rr == D("1.5")
    src = Path("trading/movement_campaign.py").read_text() + Path("market_structure/context_assessment.py").read_text()
    assert "channel_high" not in src and "h1_slow" not in src and "LongSignals" not in src
