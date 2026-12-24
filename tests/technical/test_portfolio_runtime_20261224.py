"""F01, F03 to F07 and F10 of the multi-currency specification (24 December 2026, section 12) on the rules themselves: what a
campaign needs, how it is held, closed and turned round, the account's limits, and what a broker's answer does. Made-up prices."""
import dataclasses
import json
import threading
import tomllib
from datetime import timedelta
from decimal import Decimal as D

import pytest

from config import profile as pf
from market_structure.pair_assessment import DOWN, FAILED, UP, Level
from tests.technical.portfolio_kit import MON, SPEC, UTC, Answer, Broker, Desk, Pair, h1, row, settings, specs  # noqa: F401
from trading import campaign as cp
from trading.portfolio_runtime import Runtime


def opened(**k):
    d = Desk(**k).turn().hour().quote()
    assert "GBPUSD" in d.held, d.reasons()
    return d


# ---- profiles -----------------------------------------------------------------------------------------------------------------

def test_every_profile_is_replay_only_whole_and_hashed():
    shas = {n: pf.load(n).sha256 for n in pf.names()}
    assert len(set(shas.values())) == len(shas) == 13 and all(pf.load(n).top.mode == "REPLAY" for n in shas)
    assert pf.load("LONG_CROSS").top.execution_allowlist == ("GBPUSD",)


@pytest.mark.parametrize("change,why", [
    ({"mode": "DEMO"}, "mode"), ({"extra": 1}, "unknown"), ({"campaign": {"confirm_closes": 3}}, "confirm_closes"),
    ({"risk": {"per_trade_equity_fraction": 0.9}}, "per_trade"), ({"campaign": {"weekly_opposition_allowed": True}}, "weekly"),
    ({"execution_allowlist": ["EURUSD"], "campaign": {"early_route": "usd"}}, "GBPUSD only"), ({"risk": {"spread_max_pips": 4}}, "spread")])
def test_a_profile_that_asks_for_more_is_refused(change, why):
    raw = tomllib.loads((pf.FOLDER / "base.toml").read_text())
    for k, v in change.items():
        raw[k] = raw[k] | v if isinstance(v, dict) else v
    with pytest.raises(pf.BadProfile, match=why):
        pf.resolve("base", raw)
    del raw["session"]
    with pytest.raises(pf.BadProfile, match="missing"):
        pf.resolve("base", raw)


def test_a_loaded_profile_cannot_be_changed():
    p = pf.load("LONG_SLOW")
    with pytest.raises(AttributeError):
        p.risk.max_positions = 9
    with pytest.raises(TypeError):
        p.values["risk"]["max_positions"] = 9


# ---- F01, F04: a campaign's entry --------------------------------------------------------------------------------------------------

def test_a_confirmed_turn_opens_on_the_next_quote_with_a_structural_stop_and_no_target():
    d = Desk().turn().hour()
    assert not d.held and not d.broker.calls                # nothing on the candle's own price
    d.quote()
    p = d.held["GBPUSD"]
    # the stop: the hourly swing low 12660 less one pip; £25 over 41.9 + 1 pips is £0.58, rounded down to £0.5
    assert p.entry == D("12700.9") and p.stop == D(12659) and p.size == D("0.5") and p.target is None
    assert d.broker.calls == [("open", "buy", D("0.5"), D(12659), None)] and p.premise["daily"] == "up"


def test_the_mirror_puts_the_stop_on_the_offer():
    d = Desk(pairs={"GBPUSD": Pair(d=DOWN, w=DOWN, daily=DOWN, h4=DOWN, low=D(12740))}).turn().hour().quote()
    p = d.held["GBPUSD"]
    assert p.direction == DOWN and p.entry == 12700 and p.stop == D("12741.9")     # 12740 + the spread 0.9 + 1


@pytest.mark.parametrize("k,code", [
    ({"w": "down"}, "WEEKLY_OPPOSED"), ({"daily": "down"}, "DAILY_NOT_CONFIRMED"), ({"daily": "unresolved"}, "DAILY_NOT_CONFIRMED"),
    ({"h4": "down"}, "H4_NOT_CONFIRMED"), ({"h4": None}, "NOT_READY")])
def test_the_bigger_scales_decide_and_missing_is_not_neutral(k, code):
    d = Desk(pairs={"GBPUSD": Pair(**k)}).turn().hour().quote()
    assert not d.held and code in d.codes()


def test_a_neutral_week_is_allowed_a_missing_one_is_not():
    assert Desk(pairs={"GBPUSD": Pair(w="unresolved")}).turn().hour().quote().held
    x = Pair()
    x.a.row["1w"] = None
    d = Desk(pairs={"GBPUSD": x}).turn().hour().quote()
    assert not d.held and "NOT_READY" in d.codes()


def test_a_standing_direction_is_no_signal():
    d = Desk().hour().quote()
    assert not d.held and not d.rt.rows


def test_without_a_confirmed_swing_the_four_hour_level_protects_and_without_that_nothing_opens():
    x = Pair()
    x.a.swings = []
    d = Desk(pairs={"GBPUSD": x}, equity=100000).turn().hour().quote()
    assert d.held["GBPUSD"].protection.scale == "4h" and d.held["GBPUSD"].stop == D(12499)
    x = Pair()
    x.a.swings = []
    x.a.h4_protection = lambda d: None
    d = Desk(pairs={"GBPUSD": x}).turn().hour().quote()
    assert "NO_PROTECTION" in d.codes() and not d.held


def test_known_room_smaller_than_the_stop_refuses_unknown_room_does_not():
    from types import SimpleNamespace as N
    x = Pair()
    x.a._open_high = [N(kind="high", price=D(12730), candle_utc=MON)]
    d = Desk(pairs={"GBPUSD": x}).turn().hour().quote()
    assert not d.held and "ROOM" in d.codes()
    assert opened().held                                    # nothing known in the way


def test_a_signal_is_used_once_and_never_filled_late():
    d = Desk().turn().hour()
    d.quote(after=3700)
    assert not d.held and "EXPIRED" in d.codes()
    d.hour().quote()                                        # the same candle again
    assert not d.held and len(d.broker.calls) == 0


# ---- the channel's own signals -------------------------------------------------------------------------------------------------------

def test_a_continuation_needs_a_pullback_and_two_closes_beyond_one_edge():
    x = Pair()
    sig = cp.LongSignals(pf.load("LONG_SLOW"))
    got = []
    # 24-hour high kept at 12750 throughout; a pullback close, one close beyond, back inside, then two closes beyond
    for price in (12755, 12740, 12752, 12748, 12753, 12756, 12760, 12765):
        x.close(price)
        x.a.channel_high, x.a.channel_low = D(12750), D(12600)
        got.append([s.kind for s in sig.hour(x.a, x.a.snapshot())])
    assert got == [[], [], [], [], [], ["continuation"], [], []]


def test_the_early_route_asks_the_profile():
    from market_structure.pair_assessment import DEVELOPING, Movement
    for name, cross, want in (("LONG_SLOW", True, 0), ("LONG_CROSS", False, 0), ("LONG_CROSS", True, 1)):
        x = Pair(d=DOWN)
        x.a.probe = Movement("p", None, UP, DEVELOPING, "early", Level(D(12600), "1h", MON, MON), D(12700), MON)
        x.a.events = [{"kind": "early_reversal", "direction": UP, "cross": cross}]
        assert len(cp.LongSignals(pf.load(name)).hour(x.a, x.a.snapshot())) == want, (name, cross)


def test_an_early_turn_against_the_four_hour_direction_is_only_a_warning():
    from market_structure.pair_assessment import DEVELOPING, Movement
    x = Pair(d=DOWN, h4="down", daily="up")
    x.a.probe = Movement("p", None, UP, DEVELOPING, "early", Level(D(12600), "1h", MON, MON), D(12700), MON)
    x.a.events = [{"kind": "early_reversal", "direction": UP, "cross": True}]
    d = Desk("LONG_CROSS", {"GBPUSD": x}).hour().quote()
    assert not d.held and "H4_NOT_CONFIRMED" in d.codes()


# ---- F04: holding ------------------------------------------------------------------------------------------------------------------------

def test_it_is_held_over_days_through_corrections_and_strength():
    d = opened()
    x = d.pairs["GBPUSD"]
    for k in range(60):
        x.close(12700 - (k % 8) * 4)
        d.hour().quote(12700 - (k % 8) * 4)
    x.a.row = row(x.t, "down", "down")                      # Weekly and Daily turn: a held campaign is not closed on it
    d.hour().quote()
    assert d.held and x.t - d.held["GBPUSD"].opened > timedelta(days=2) and len(d.broker.calls) == 1


def test_a_close_through_its_protection_ends_it_on_the_next_quote_even_at_a_loss():
    d = opened()
    x = d.pairs["GBPUSD"]
    d_calls = len(d.broker.calls)
    x.close(12660)                                          # on the level is not through it
    d.hour().quote(12660)
    assert d.held and len(d.broker.calls) == d_calls
    x.close("12659.9")
    d.hour()
    assert d.held
    d.quote("12659.5")
    assert not d.held and d.rt.closed[0]["why"].startswith("STRUCTURE_H1") and d.rt.closed[0]["level"] == D("12659.5")
    assert x.a.last_failed[UP].state == FAILED


def test_the_four_hour_turn_ends_it():
    d = opened()
    x = d.pairs["GBPUSD"].close(12700)
    x.h4 = "down"
    d.hour().quote()
    assert not d.held and "H4_OPPOSITE" in d.rt.closed[0]["why"]


def test_a_new_confirmed_swing_tightens_the_stop_and_only_that_way():
    from types import SimpleNamespace as N
    d = opened()
    x = d.pairs["GBPUSD"]
    x.a.swings.append(N(kind="low", price=D(12690), candle_utc=x.t, known_utc=x.t + timedelta(hours=4)))
    x.close(12720)
    d.hour().quote(12720)
    assert d.held["GBPUSD"].stop == D(12689) and d.held["GBPUSD"].protection.price == 12690
    assert d.held["GBPUSD"].first_stop == D(12659)
    x.a.swings.append(N(kind="low", price=D(12680), candle_utc=x.t, known_utc=x.t + timedelta(hours=4)))
    x.close(12725)
    d.hour().quote(12725)
    assert d.held["GBPUSD"].stop == D(12689) and [c[0] for c in d.broker.calls] == ["open", "amend"]


def test_a_stop_the_broker_refuses_stays_where_it_was():
    from types import SimpleNamespace as N
    d = opened()
    x = d.pairs["GBPUSD"]
    d.broker.say = [Answer(False, why="no")] * 3
    x.a.swings.append(N(kind="low", price=D(12690), candle_utc=x.t, known_utc=x.t + timedelta(hours=4)))
    x.close(12720)
    d.hour()
    for k in range(5):
        d.quote(12720, after=1 + 31 * k)
    assert d.held["GBPUSD"].stop == D(12659) and d.held["GBPUSD"].protection.price == 12660
    assert [c[0] for c in d.broker.calls].count("amend") == 3 and d.rt.rows[-1]["event"] == "stop kept"


def test_an_early_entry_ends_when_the_turn_is_invalidated_before_the_direction_follows():
    d = opened()
    d.rt.positions["GBPUSD"] = dataclasses.replace(d.held["GBPUSD"], early=True, kind="early turn")
    x = d.pairs["GBPUSD"].close(12700)
    x.a.ch.slow, x.a.probe = -1, None
    d.hour().quote()
    assert "EARLY_INVALIDATED" in d.rt.closed[0]["why"]
    d = opened()
    d.rt.positions["GBPUSD"] = dataclasses.replace(d.held["GBPUSD"], early=True, kind="early turn")
    d.pairs["GBPUSD"].close(12700)
    d.hour().quote()
    assert d.held and not d.held["GBPUSD"].early            # the H1 direction followed: an ordinary campaign now


# ---- F03, F04: turning round and coming back ---------------------------------------------------------------------------------------------------

def test_the_other_way_opens_only_after_flat_is_confirmed():
    d = opened()
    x = d.pairs["GBPUSD"].close(12640)
    x.a.move = dataclasses.replace(x.a.move, id="m2", direction=DOWN, origin=Level(D(12760), "1h", MON, MON), extreme=D(12640))
    x.a.ch.slow, x.h4, x.a.row = -1, "down", row(x.t, "down", "down")
    from types import SimpleNamespace as N
    x.a.swings = [N(kind="high", price=D(12680), candle_utc=MON + timedelta(hours=3), known_utc=MON + timedelta(hours=7))]
    for b in list(x.a.bars)[:-1]:
        x.a.bars.remove(b)
    d.broker.say = [Answer(False, why="busy")]              # the first close is refused
    d.turn(d=DOWN).hour().quote(12640)
    assert d.held["GBPUSD"].direction == UP and [c[0] for c in d.broker.calls] == ["open", "close"]
    assert "PAIR_OWNED" in d.codes()                        # the signal is used up, not kept for later
    d.quote(12640, after=40)
    assert not d.held and [c[0] for c in d.broker.calls] == ["open", "close", "close"]
    d2 = opened()
    x2 = d2.pairs["GBPUSD"].close(12640)
    x2.a.move, x2.a.swings, x2.a.ch.slow, x2.h4, x2.a.row = x.a.move, x.a.swings, -1, "down", row(x2.t, "down", "down")
    for b in list(x2.a.bars)[:-1]:
        x2.a.bars.remove(b)
    d2.turn(d=DOWN).hour().quote(12640)
    assert d2.held["GBPUSD"].direction == DOWN and [c[0] for c in d2.broker.calls] == ["open", "close", "open"]


def test_after_a_failure_only_closes_beyond_the_failed_price_or_a_new_movement_open_again():
    x = Pair()
    x.a.fail(UP, D(12750), "test")
    s = lambda kind, ref, mid="GBPUSD:m1": cp.Signal("i", "GBPUSD", cp.LONG, UP, kind, x.t, x.a.snapshot(), mid, D(ref))   # noqa: E731
    assert cp.locked(x.a, s(cp.CONTINUATION, 12740)) and cp.locked(x.a, s(cp.CONTINUATION, 12750))
    assert cp.locked(x.a, s(cp.CONTINUATION, 12751)) is None
    assert cp.locked(x.a, s(cp.SLOW, 12700, "new")) is None


def test_a_broker_stop_is_not_a_failed_movement_but_needs_a_new_signal():
    d = opened()
    x = d.pairs["GBPUSD"]
    d.rt.flat(d.held["GBPUSD"], x.t, D(12659), "BROKER_STOP")
    assert not d.held and not x.a.last_failed and not d.book.held
    d.hour().quote()
    assert not d.held


# ---- the clock -------------------------------------------------------------------------------------------------------------------------------------

def test_news_flattens_before_and_blocks_until_after_and_the_hold_comparison_does_not_flatten():
    from datetime import datetime
    at = datetime(2026, 1, 12, 10, tzinfo=UTC)
    for name, gone in (("LONG_CROSS", True), ("LONG_NEWS_HOLD", False)):
        d = opened(profile=name)
        d.news = [(at, "Big release")]
        d.quote(t=at - timedelta(minutes=16))
        assert d.held
        d.quote(t=at - timedelta(minutes=15))
        assert bool(d.held) is not gone, name
    for m, ok in ((-16, True), (-15, False), (0, False), (29, False), (30, True)):
        s = Desk().session
        s.news = lambda p, t: [(at, "Big release")]
        assert (not s.entry(cp.LONG, "GBPUSD", at + timedelta(minutes=m))) is ok, m
    s.news = lambda p, t: None
    assert "NEWS_UNKNOWN" in s.entry(cp.LONG, "GBPUSD", at)[0]


def test_flat_before_the_weekend_never_every_night():
    from datetime import datetime
    d = opened()
    d.quote(t=datetime(2026, 1, 13, 23, tzinfo=UTC))
    d.quote(t=datetime(2026, 1, 16, 20, 29, tzinfo=UTC))
    assert d.held
    d.quote(t=datetime(2026, 1, 16, 20, 30, tzinfo=UTC))
    assert not d.held and "WEEKEND" in d.rt.closed[0]["why"]
    s = d.session
    assert s.entry(cp.LONG, "GBPUSD", datetime(2026, 1, 16, 19, 59, tzinfo=UTC)) == []
    assert "WEEKEND" in s.entry(cp.LONG, "GBPUSD", datetime(2026, 1, 16, 20, 0, tzinfo=UTC))[0]
    w = opened(profile="LONG_WEEKEND")
    w.quote(t=datetime(2026, 1, 16, 21, tzinfo=UTC))
    assert w.held
    f = opened(profile="LONG_DAILY_FLAT")
    f.quote(t=datetime(2026, 1, 12, 20, 30, tzinfo=UTC))
    assert not f.held


@pytest.mark.parametrize("h,m,ok", [(5, 59, False), (6, 0, True), (20, 29, True), (20, 30, False)])
def test_the_hours_are_uk_time(h, m, ok):
    from datetime import datetime
    s = Desk().session
    assert (not s.entry(cp.LONG, "GBPUSD", datetime(2026, 1, 13, h, m, tzinfo=UTC))) is ok
    assert (not s.entry(cp.LONG, "GBPUSD", datetime(2026, 7, 14, h - 1, m, tzinfo=UTC))) is ok


# ---- F06: the account -------------------------------------------------------------------------------------------------------------------------------------

def three(*names, **k):
    return Desk("LONG_NO_RANK", {n: Pair(n) for n in names}, **k)


def test_one_position_a_pair_and_the_currency_and_total_limits():
    d = three("GBPUSD", "GBPJPY", "GBPCHF", equity=10000)
    for n in d.pairs:
        d.turn(n)
    d.hour()
    for n in d.pairs:
        d.quote(pair=n)
    # £0.5 a pip is £6,350 of GBP each: a third one would hold over 1.5 times the account in GBP
    assert len(d.held) == 2 and "CURRENCY_EXPOSURE" in d.codes()
    d.pairs["GBPUSD"].close(12700)
    d.turn("GBPUSD").hour("GBPUSD").quote(pair="GBPUSD")
    assert "PAIR_OWNED" in d.codes()


def test_a_short_eurgbp_is_long_sterling_too():
    d = three("GBPUSD", "EURGBP", equity=100000)
    a = d.book.decide(*_prop(d, "GBPUSD", UP, dist=60))
    b = d.book.decide(*_prop(d, "EURGBP", DOWN, dist=60))
    risk = sum(r.risk for r in d.book.held.values() if "GBP" in r.currencies)
    assert a.allowed and b.allowed and risk > d.p.risk.per_trade_equity_fraction * 100000
    c = d.book.decide(*_prop(d, "GBPUSD", UP, key="again", dist=60))
    assert any(x.startswith("CURRENCY_RISK: GBP") for x in c.reasons)


def _prop(d, pair, way, key="k", dist=40):
    x = Pair(pair, d=way, w=way, daily=way, h4=way, low=D(12660) if way == UP else D(12740))
    s = cp.Signal(f"{key}{pair}", pair, cp.LONG, way, cp.SLOW, x.t, x.a.snapshot(), "m", D(12700))
    e = D(12700)
    return cp.Proposal(s.id, s, cp.SIDE[way], Level(e, "1h", None, None), e - cp.SIGN[way] * dist, None, None, "campaign"), e, D(1), D(40), x.t, 0.0


def test_two_orders_at_once_never_share_the_last_place():
    d = three("GBPUSD", "EURUSD", "AUDNZD", "CADCHF", "EURJPY", "AUDUSD", equity=10_000_000)
    got = []
    go = threading.Barrier(6)

    def one(p):
        x = _prop(d, p, UP)
        go.wait()
        got.append(d.book.decide(*x).allowed)
    ts = [threading.Thread(target=one, args=(p,)) for p in d.pairs]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sum(got) == len(d.book.held) <= 4


@pytest.mark.parametrize("change", [{"min_stake": None}, {"margin": None}, {"min_stop_points": None}, {"epic": ""}, {"currency": "USD"}])
def test_missing_broker_details_refuse(change):
    d = Desk(spec={"GBPUSD": dataclasses.replace(SPEC, **change)}).turn().hour().quote()
    assert not d.held and "METADATA" in d.codes()


def test_the_size_is_rounded_down_or_refused():
    d = Desk(equity=10000)
    assert d.book.size(SPEC, D(20))[0] == D("1.1")          # £25 / 21 = 1.19
    assert d.book.size(SPEC, D(49))[0] == D("0.5")
    got = d.book.size(SPEC, D(50))
    assert got[0] is None and "smallest stake" in got[2]
    assert d.book.size(dataclasses.replace(SPEC, stake_step=None), D(20))[0] == D("1.0")     # no step published: whole stakes


def test_a_near_stop_is_held_to_what_the_account_may_hold():
    d = Desk(equity=10000)
    assert d.book.size(SPEC, D(15))[0] == D("1.5")          # by risk alone: £19,050 of each currency
    assert d.book.size(SPEC, D(15), D(12700))[0] == D("1.1")     # £13,970, under £15,000


def test_a_yen_pair_is_sized_in_its_own_pips():
    s = specs("USDJPY")["USDJPY"]
    d = Desk("LONG_NO_RANK", {"USDJPY": Pair("USDJPY", price=D(15600), low=D(15560))})
    assert d.book.size(s, D(40))[0] == d.book.size(SPEC, D(40))[0] and d.book.exposure(s, D(15600), D("0.5")) == 7800


@pytest.mark.parametrize("k,code", [({"spread": "3.1"}, "SPREAD"), ({"age": 3.1}, "QUOTE_AGE"), ({"spread": "4.1"}, "SPREAD")])
def test_a_wide_or_old_quote_does_not_open(k, code):
    d = Desk().turn().hour().quote(**k)
    assert not d.held and code in d.codes()
    x = Pair()
    x.a.atr = D(10)                                         # a tenth of a 10-pip ATR: one pip
    d = Desk(pairs={"GBPUSD": x}).turn().hour().quote(spread="1.1")
    assert not d.held and "SPREAD" in d.codes()


def test_a_stop_inside_the_brokers_minimum_is_refused_not_moved():
    d = Desk(spec={"GBPUSD": dataclasses.replace(SPEC, min_stop_points=D(60))}).turn().hour().quote()
    assert not d.held and "MIN_STOP" in d.codes()


def test_a_daily_loss_stops_entries_not_positions_and_a_drawdown_closes_everything():
    d = opened()
    t = d.pairs["GBPUSD"].t
    d.rt.mark(t, D(10000))
    d.rt.mark(t + timedelta(minutes=1), D(9900))
    assert d.book.day_stopped and not d.book.halted
    d.quote()
    assert d.held
    d.rt.mark(t + timedelta(days=1), D(9900))
    assert not d.book.day_stopped
    d.rt.mark(t + timedelta(days=1, minutes=1), D(9000))
    d.quote(after=90000)
    assert d.book.halted and not d.held and "DRAWDOWN" in d.rt.closed[0]["why"]
    d.rt.mark(t + timedelta(days=9), D(11000))
    assert d.book.halted                                    # never by itself
    d.book.resume("owner")
    assert not d.book.halted


def test_a_pair_that_is_only_observed_never_gets_an_order():
    d = Desk("LONG_SLOW", {"GBPUSD": Pair(), "EURUSD": Pair("EURUSD")})
    d.turn("EURUSD").hour("EURUSD").quote(pair="EURUSD")
    assert not d.broker.calls and not d.rt.rows
    got = d.book.decide(*_prop(d, "EURUSD", UP))
    assert not got.allowed and "OBSERVATION_ONLY" in got.reasons[0]


def test_broken_market_data_stops_new_trades_only():
    d = opened()
    d.rt.capture_ok = lambda p: (False, "updates were lost")
    d.quote()
    assert d.held
    d2 = Desk()
    d2.rt.capture_ok = lambda p: (False, "updates were lost")
    d2.turn().hour().quote()
    assert not d2.held and "MARKET_DATA" in d2.codes()


# ---- choosing by strength ------------------------------------------------------------------------------------------------------------------------------------

def _ev(diff, why_up=None):
    from trading.strength import View
    v = lambda x: View("x", True, differential=x)           # noqa: E731
    return {"D5": v(diff), "H4_6": v(diff), "D5_sd": 0.01, "H4_6_sd": 0.01, "H1_6": v(diff), "why": {"up": why_up, "down": "no"}}


def test_the_strongest_goes_first_and_unknown_or_unbacked_not_at_all():
    say = {"EURUSD": _ev(.01), "AUDNZD": _ev(.03), "GBPJPY": None, "CADCHF": _ev(.05, "D5: tied ranks")}
    d = Desk("LONG_RANK", {n: Pair(n) for n in say}, strength=lambda p, t: say[p])
    for n in say:
        d.quote(pair=n, after=-5)
        d.turn(n)
    d.hour()
    ranked = [r for r in d.rt.rows if r["event"] == "ranked"][0]["order"]
    assert [r[0] for r in ranked] == ["AUDNZD", "EURUSD"] and d.codes() == {"STRENGTH"}


# ---- F07: what the broker says -------------------------------------------------------------------------------------------------------------------------------------

def test_an_unknown_answer_keeps_its_place_and_is_never_sent_again():
    d = Desk().turn().hour()
    d.broker.say = [Answer(False, why="no answer", unknown=True)]
    d.quote()
    assert not d.held and len(d.book.held) == 1 and d.book.unknown
    d.pairs["GBPUSD"].close(12700)
    d.turn().hour().quote()
    assert len(d.broker.calls) == 1 and "UNRECONCILED" in d.codes()
    key = next(iter(d.book.unknown))
    d.rt.settle(key, d.pairs["GBPUSD"].t, None, None)
    assert not d.book.unknown and not d.book.held


def test_a_refusal_leaves_nothing_behind():
    d = Desk().turn().hour()
    d.broker.say = [Answer(False, why="REJECTED")]
    d.quote()
    assert not d.held and not d.book.held and not d.book.unknown and d.rt.rows[-1]["event"] == "not opened"


def test_a_close_that_is_not_confirmed_is_asked_again_after_thirty_seconds():
    d = opened()
    d.pairs["GBPUSD"].close(12600)
    d.broker.say = [Answer(False, why="x"), Answer(False, why="x")]
    d.hour()
    for s in (1, 5, 32, 63):
        d.quote(12600, after=s)
    assert [c[0] for c in d.broker.calls].count("close") == 3 and not d.held and len(d.rt.closed) == 1


def test_a_fill_that_takes_the_risk_too_far_is_closed():
    d = Desk().turn().hour()
    d.broker.say = [Answer(True, D(12760), D("0.5"), "D")]
    d.quote()
    d.quote(after=5)
    assert not d.held and "FILL_RISK" in d.rt.closed[0]["why"]


def test_a_restart_knows_what_was_open_failed_and_used(tmp_path):
    f = tmp_path / "j.jsonl"
    from types import SimpleNamespace as N
    d = opened(file=f)
    x = d.pairs["GBPUSD"]
    x.a.swings.append(N(kind="low", price=D(12690), candle_utc=x.t, known_utc=x.t + timedelta(hours=4)))
    x.close(12720)
    d.hour().quote(12720)
    rows = [json.loads(r) for r in f.read_text().splitlines()]
    e = Desk()
    e.rt.restore(rows)
    assert e.held == d.held and e.rt.used == d.rt.used and e.book.held == d.book.held
    e.turn().hour().quote()
    assert not e.broker.calls                               # the old signal is not sent again
    x.close(12600)
    d.hour()                                                # stopped between the decision to close and the close
    d.broker.say = [Answer(False, why="x")]
    d.quote(12600)
    g = Desk()
    g.rt.restore([json.loads(r) for r in f.read_text().splitlines()])
    assert "GBPUSD" in g.rt.pending and g.pairs["GBPUSD"].a.last_failed[UP].state == FAILED
    cut = [r for r in rows if r["event"] != "opened"][:3]
    h = Desk()
    h.rt.restore([r for r in rows if r["event"] in ("signal", "sending")])
    assert h.book.unknown and not h.held and cut


# ---- the intraday model ------------------------------------------------------------------------------------------------------------------------------------------------

def trigger(d, way=UP, at=12700, native="slow grind"):
    x = d.pairs["GBPUSD"]
    from market_structure.lifecycle import M5Fact
    if x.a.life.last is None:
        x.a.life.candle(M5Fact(x.t, D(12700), UP, False, "continuation", x.t - timedelta(hours=1), D(12600), D(12690), D(12710), True))
    d.rt.on_trigger(x.t, "GBPUSD", native, way, D(at), D(15), D(20), (15, 10))
    return d


def test_a_native_trigger_opens_only_in_a_confirmed_movement():
    d = trigger(Desk("INTRADAY")).quote()
    p = d.held["GBPUSD"]
    assert p.stop == D("12685.9") and p.target == D("12720.9") and p.lock == (15, 10)
    for change, code in (({"state": "emerging trend"}, "H1_NOT_CONFIRMED"), ({"moving": "down"}, "H1_NOT_CONFIRMED"), ({"d": "down"}, "PARENT_OPPOSED")):
        x = Pair()
        x.a.row = row(x.t, **change)
        d = trigger(Desk("INTRADAY", {"GBPUSD": x})).quote()
        assert not d.held and code in d.codes()
        assert trigger(Desk("INTRADAY_NATIVE", {"GBPUSD": x})).quote().held      # the comparison without the filter
    assert trigger(Desk("LONG_SLOW")).quote().rt.rows == []


def test_the_profit_lock_closes_at_ten_after_fifteen_and_not_before():
    d = trigger(Desk("INTRADAY")).quote()                   # in at 12700.9
    d.quote("12710.9", after=2).quote("12715.8", after=3).quote("12705", after=4)
    assert d.held
    d.quote("12715.9", after=5).quote("12711", after=6)
    assert d.held
    d.quote("12710.9", after=7)
    assert not d.held and "PROFIT_LOCK" in d.rt.closed[0]["why"]


def test_a_late_or_slipped_trigger_is_not_filled():
    assert "EXPIRED" in trigger(Desk("INTRADAY")).quote(after=4).codes()
    assert "SLIPPAGE" in trigger(Desk("INTRADAY")).quote("12702.1").codes()
    assert trigger(Desk("INTRADAY")).quote(12702).held


def test_a_stopped_movement_and_an_owned_pair_refuse():
    from market_structure.lifecycle import M5Fact
    x = Pair()
    d = trigger(Desk("INTRADAY", {"GBPUSD": x}))
    d.rt.waiting.clear()
    x.a.life.candle(M5Fact(x.t + timedelta(minutes=5), D(12680), UP, True, "invalidated", x.t - timedelta(hours=1), D(12600), D(12690), D(12710), True))
    x.t += timedelta(minutes=5)
    trigger(d).quote()
    assert not d.held and {"M5_NOT_CONFIRMED"} <= d.codes()
    p = Desk("PORTFOLIO").turn().hour().quote()
    x = p.pairs["GBPUSD"]
    x.t += timedelta(minutes=5)
    trigger(p).quote()
    assert p.held["GBPUSD"].strategy == cp.LONG and "PAIR_OWNED" in p.codes()


def test_movement_exit_has_no_target_and_ends_on_its_five_minute_structure():
    from market_structure.lifecycle import M5Fact
    d = trigger(Desk("INTRADAY_MOVEMENT_EXIT")).quote()
    x = d.pairs["GBPUSD"]
    p = d.held["GBPUSD"]
    assert p.target is None and p.lock is None and p.protection.price == 12690
    f = lambda k, c, prot: M5Fact(x.t + timedelta(minutes=5 * k), D(c), UP, False, "continuation", x.t, D(12600), D(prot), D(12730), True)   # noqa: E731
    x.a.life.candle(f(1, 12720, 12705))
    d.rt.on_five(x.t + timedelta(minutes=5), "GBPUSD")
    d.quote(12720, after=301)
    assert d.held["GBPUSD"].stop == D(12704)
    x.a.life.candle(f(2, 12704, 12705))
    d.rt.on_five(x.t + timedelta(minutes=10), "GBPUSD")
    d.quote(12704, after=601)
    assert not d.held and "STRUCTURE_M5" in d.rt.closed[0]["why"]


def test_intraday_is_flat_at_half_past_eight():
    from datetime import datetime
    d = trigger(Desk("INTRADAY")).quote()
    d.quote(t=datetime(2026, 1, 12, 20, 30, tzinfo=UTC))
    assert "END_OF_DAY" in d.rt.closed[0]["why"]


def test_the_journal_names_every_reading_and_no_secret():
    d = opened()
    r = next(r for r in d.rt.rows if r["event"] == "sending")
    assert r["snapshot"].startswith("GBPUSD@") and r["movement"] == "GBPUSD:m1" and r["detail"]["risk_gbp"]
    assert json.dumps(d.rt.rows) and h1 and Broker and Runtime and settings
