"""STP structural exit corrections (owner, 9 December 2026: D-1 to D-8; autobot_reports
stp_structural_exit_corrections_design_20261209.md): technical tests. Contacts nobody.

  * C1, STP_SPREAD_AWARE_EXITS: a SELL's destinations count as reached on the bid (the price STP draws them on) and
    the bot closes at the ask quoted then; buys unchanged; IG's take profit unchanged;
  * C2, STP_SINGLE_TARGET_PROTECTION: break-even half way to the primary on the bid, only when the plan has none;
  * C3, STP_BREAK_EVEN_STEPPING: IG's minimum stop distance is a wait, not a failure; the best level IG allows from
    the live price, steps at most every orders.close_retry_seconds, the final move at once; genuine failures alert;
  * every switch off: exactly as before; other strategies untouched."""

from datetime import timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal as D
from types import SimpleNamespace

import pytest

from config.settings_loader import load_settings
from strategies.common import BOLLINGER_BOUNCE_5M, BUY, SELL, STP_STRUCTURAL
from strategies.stp_structural.strategy import trade_exits
from tests.technical.test_orders import Over, bounce_at_ig, events, records
from tests.technical.test_trade_manager import WED, bar
from trade_manager.manager import (CLOSE, HALF_CLOSE, HOLD, STOP_MOVED, STOP_NOT_MOVED, STOP_WAITING, TAKE_PROFIT_AT_IG,
                                   Bar, TradeManager, plan)

ON = ("slow_grind", "ema_pullback", "bollinger_bounce", "range_trade", "breakout", "level_reversal",
      "bollinger_bounce_5m", "stp_structural", "stp_opportunities", "stp_bidirectional")
C1, C2, C3 = "stp_spread_aware_exits", "stp_single_target_protection", "stp_break_even_stepping"


def settings(pretend_switches, tmp_path, *on):
    s = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    return Over(s, switches={k: True for k in ON + on}, orders={"folder": tmp_path / "orders"},
                safety={"folder": tmp_path / "safety"}, trade_manager={"folder": tmp_path / "tm"})


@pytest.fixture
def OFF(pretend_switches, tmp_path):
    return settings(pretend_switches, tmp_path)


@pytest.fixture
def ALL(pretend_switches, tmp_path):
    return settings(pretend_switches, tmp_path, C1, C2, C3)


@pytest.fixture
def mk(pretend_switches, tmp_path):
    return lambda *on: settings(pretend_switches, tmp_path, *on)


# The two acceptance trades' frozen plans (9 December 2026, the order record's recovery.stp_plan).
SELL_0622 = {"opportunity": "STP-GBPUSD-20261209-0000-129", "lineage": "STP-GBPUSD-20261209-0000-129", "test": 1,
             "key": "STP-GBPUSD-20261209-0000-129#t1", "type": None, "trade": "SELL", "zone": ["13007", "13018"],
             "zone_break": "13021", "structure_break": "13023.5", "stop_buffer_pips": "3.0", "stop_price": "13024.0",
             "intermediate": "13000.5", "primary": "13000.5", "extended": None, "planned_utc": "2026-12-09T06:22:43Z"}
BUY_0707 = {"opportunity": "STP-GBPUSD-20261209-0700-134", "lineage": "STP-GBPUSD-20261209-0700-134", "test": 1,
            "key": "STP-GBPUSD-20261209-0700-134#t1", "type": None, "trade": "BUY", "zone": ["13000.5", "13010.5"],
            "zone_break": "12997.5", "structure_break": "12975.4", "stop_buffer_pips": "3.0", "stop_price": "12994.5",
            "intermediate": "13010.9", "primary": "13010.9", "extended": "13035.6",
            "planned_utc": "2026-12-09T07:07:45Z"}
BASE = ("take_profit_pips", "half_at_pips", "break_even_after", "ladder")


def stp(S, p, fill, stop="14.0", ref="REF1"):
    d = SELL if p["trade"] == "SELL" else BUY
    return plan(S, ref, STP_STRUCTURAL, d, WED, D(fill), D(fill), D(stop), [], None,
                exits=trade_exits(S, d, D(fill), p))


def tick(t, bid, ask):
    bid, ask = D(str(bid)), D(str(ask))
    return Bar(t, ask, ask, ask, ask, bid, bid, bid, bid)


class Yes:
    """Confirms every close and stop move at the level asked."""
    def __init__(self):
        self.closes, self.moves = [], []

    def close(self, reference, *, half=False, why="", price=None):
        self.closes.append((half, price))
        return SimpleNamespace(ok=True, what="half closed" if half else "closed", level=price, reasons=[])

    def move_stop(self, reference, level, why="", **kw):
        self.moves.append(level)
        return SimpleNamespace(ok=True, what="stop moved", level=level, reasons=[])


# ---- every switch off: exactly as before ------------------------------------------------------------------------------

@pytest.mark.parametrize("p, d, fill", [(SELL_0622, SELL, "13010.3"), (BUY_0707, BUY, "13008.2")])
def test_all_off_the_exits_are_exactly_as_before(OFF, p, d, fill):
    got = trade_exits(OFF, d, D(fill), p)
    assert set(got) == set(BASE)
    t = stp(OFF, p, fill)
    assert not (t.targets_on_chart or t.break_even_on_chart or t.room_wait)


def test_the_switches_are_off_if_left_out(pretend_switches):
    s = load_settings(switches_from=pretend_switches)
    for k in (C1, C2, C3):
        assert getattr(s.switches, k) is False


def test_other_strategies_never_get_the_options(ALL):
    t = plan(ALL, "B1", BOLLINGER_BOUNCE_5M, SELL, WED, D("13010"), D("13010"), D("12"), [], None)
    assert not (t.targets_on_chart or t.break_even_on_chart or t.room_wait)


# ---- C1: spread-aware structural exits ----------------------------------------------------------------------------

def test_c1_only_sells_get_targets_on_the_chart_and_the_targets_are_unchanged(mk):
    S = mk(C1)
    sell = trade_exits(S, SELL, D("13010.3"), SELL_0622)
    buy = trade_exits(S, BUY, D("13008.2"), BUY_0707)
    assert sell["targets_on_chart"] is True and "targets_on_chart" not in buy
    off = mk()
    assert {k: sell[k] for k in BASE} == trade_exits(off, SELL, D("13010.3"), SELL_0622)
    assert buy == trade_exits(off, BUY, D("13008.2"), BUY_0707)


def test_c1_the_sell_closes_at_the_ask_once_the_bid_reaches_the_primary(mk):
    S = mk(C1)
    sender = Yes()
    m = TradeManager(S, sender, now=lambda: WED, ig_confirms=True)
    t = stp(S, SELL_0622, "13010.3")
    m.add(t)
    m.on_bar(tick(WED, "13010.0", "13011.5"))
    m.on_bar(tick(WED, "13000.6", "13002.1"))                       # 0.1 short on the bid: nothing
    assert t.open and sender.closes == []
    m.on_bar(tick(WED, "13000.5", "13002.0"))                       # the bid at the primary: closed at the ask
    assert sender.closes == [(False, D("13002.0"))] and t.state == CLOSE
    assert t.decisions[-1].pips == D("8.3") and "chart's sell price" in t.decisions[-1].why


def test_c1_off_the_same_prices_leave_it_open_for_igs_limit(OFF):
    m = TradeManager(OFF, Yes(), now=lambda: WED, ig_confirms=True)
    t = stp(OFF, SELL_0622, "13010.3")
    m.add(t)
    for b, a in (("13010.0", "13011.5"), ("13000.5", "13002.0"), ("12999.8", "13001.3")):
        m.on_bar(tick(WED, b, a))
    assert t.open and t.state == HOLD


def test_c1_in_a_candle_the_close_is_the_primary_plus_the_candles_spread_or_its_open(mk):
    S = mk(C1)
    m = TradeManager(S, Yes(), now=lambda: WED)
    t = stp(S, SELL_0622, "13010.3")
    m.add(t)
    m.on_bar(bar(WED, 13010.0, 13010.5, 13009.5, 13010.0))            # the entry bar (spread 1.5)
    m.on_bar(bar(WED, 13001.6, 13002.6, 13000.2, 13000.4))            # the 06:50 candle: bid low 13000.2
    assert t.state == CLOSE and t.decisions[-1].price == D("13002.0")
    S2 = mk(C1)
    m2 = TradeManager(S2, Yes(), now=lambda: WED)
    t2 = stp(S2, SELL_0622, "13010.3", ref="REF2")
    m2.add(t2)
    m2.on_bar(bar(WED, 13010.0, 13010.5, 13009.5, 13010.0))
    m2.on_bar(bar(WED, 13000.0, 13001.0, 12999.0, 13000.4))           # opened past it: at the open's ask
    assert t2.decisions[-1].price == D("13001.5")


def test_c1_a_sell_with_an_extended_halves_at_the_primary_on_the_bid_and_closes_the_rest_at_the_extended(mk):
    S = mk(C1)
    p = dict(SELL_0622, intermediate="13005", extended="12990.5")
    sender = Yes()
    m = TradeManager(S, sender, now=lambda: WED, ig_confirms=True)
    t = stp(S, p, "13010.3")
    m.add(t)
    m.on_bar(tick(WED, "13010.0", "13011.5"))
    m.on_bar(tick(WED, "13000.5", "13002.0"))
    assert sender.closes == [(True, D("13002.0"))] and t.half_done
    m.on_bar(tick(WED, "12990.5", "12992.0"))
    assert sender.closes[-1] == (False, D("12992.0")) and t.state == CLOSE


def test_c1_a_buy_is_unchanged_half_on_the_bid_and_its_final_target_left_to_igs_limit(mk, OFF):
    rows = [("13006.8", "13008.3"), ("13010.9", "13011.8"), ("13035.6", "13036.5")]
    out = []
    for S in (mk(C1), OFF):
        sender = Yes()
        m = TradeManager(S, sender, now=lambda: WED, ig_confirms=False)
        t = stp(S, BUY_0707, "13008.2", stop="13.8")
        m.add(t)
        for b, a in rows:
            m.on_bar(tick(WED, b, a))
        out.append(([(d.kind, d.price) for d in t.decisions], sender.closes))
    assert out[0] == out[1]
    assert out[0][0][0] == (HALF_CLOSE, D("13010.9")) and out[0][0][-1][0] == TAKE_PROFIT_AT_IG


# ---- C2: single-target protection ---------------------------------------------------------------------------------

def test_c2_break_even_half_way_only_when_the_plan_has_none(mk):
    S = mk(C2)
    sell = trade_exits(S, SELL, D("13010.3"), SELL_0622)
    assert (sell["break_even_after"], sell["break_even_on_chart"]) == (D("4.9"), True)
    assert trade_exits(S, BUY, D("13008.2"), BUY_0707) == trade_exits(mk(), BUY, D("13008.2"), BUY_0707)
    before = dict(SELL_0622, intermediate="13005")                    # an intermediate before the primary: its own
    assert trade_exits(S, SELL, D("13010.3"), before)["break_even_after"] == D("5.3")
    assert "break_even_on_chart" not in trade_exits(S, SELL, D("13010.3"), before)
    behind = dict(SELL_0622, primary="13012", intermediate="13012")   # the primary not ahead of the fill: none
    assert trade_exits(S, SELL, D("13010.3"), behind)["break_even_after"] is None


def test_c2_the_stop_goes_to_the_open_price_once_half_way_on_the_bid(mk):
    S = mk(C2)
    sender = Yes()
    m = TradeManager(S, sender, now=lambda: WED, ig_confirms=True)
    t = stp(S, SELL_0622, "13010.3")
    m.add(t)
    m.on_bar(tick(WED, "13010.0", "13011.5"))
    m.on_bar(tick(WED, "13005.5", "13007.0"))                       # 4.8 on the bid: not yet
    m.on_bar(tick(WED, "13005.5", "13007.0"))
    assert sender.moves == []
    m.on_bar(tick(WED, "13005.4", "13006.9"))                       # 4.9 on the bid (only 3.4 on the ask)
    m.on_bar(tick(WED, "13005.4", "13006.9"))
    assert sender.moves == [D("13010.3")] and t.stop_level == D("13010.3")
    assert "on the chart" in t.stop_moves[-1]["why"]
    m.on_bar(tick(WED, "13009.0", "13010.5"))                       # back to the open price: out at break-even
    assert t.state == "stopped by IG" and t.decisions[-1].pips == D("-0.2")  # (the ask 13010.5; IG fills at its stop)


def test_c2_the_best_on_the_chart_survives_a_restart(mk):
    S = mk(C2)
    m = TradeManager(S, Yes(), now=lambda: WED)
    t = stp(S, SELL_0622, "13010.3")
    m.add(t)
    m.on_bar(tick(WED, "13006.0", "13007.5"))
    m2 = TradeManager(S, Yes(), now=lambda: WED)
    t2 = stp(S, SELL_0622, "13010.3")
    assert m2.restore(t2) and t2.best_chart == D("4.3")


def test_c2_off_nothing_new_is_saved(OFF):
    m = TradeManager(OFF, Yes(), now=lambda: WED)
    t = stp(OFF, SELL_0622, "13010.3")
    m.add(t)
    m.on_bar(tick(WED, "13006.0", "13007.5"))
    assert "best_chart" not in m.load_state()["REF1"] and t.best_chart is None


# ---- C3: break-even execution -------------------------------------------------------------------------------------

class RoomIG:
    """IG for stop moves: the stop it holds, its prices and a 4-pip minimum stop distance. A move inside the minimum
    gets the nearest level allowed (as orders/sender.py); with room_wait and nothing closer allowed, "waiting for
    room". `refuse`: IG rejects every level it is sent."""
    def __init__(self, stop, gap="4.0"):
        self.stop, self.gap, self.bid, self.offer = D(stop), D(gap), None, None
        self.calls, self.sent, self.refuse = 0, [], False
        self.alerts = Alerts()

    def close(self, reference, *, half=False, why="", price=None):
        return SimpleNamespace(ok=True, what="half closed" if half else "closed", level=price, reasons=[])

    def move_stop(self, reference, level, why="", room_wait=False):
        self.calls += 1
        market = {"ig_bid": self.bid, "ig_offer": self.offer, "ig_min_stop_pips": str(self.gap)}
        tenth = D("0.1")
        if level > self.bid - self.gap:                                 # a buy's stop (these tests use buys)
            send = ((self.bid - self.gap) / tenth).to_integral_value(ROUND_FLOOR) * tenth
        else:
            send = level
        if send <= self.stop:
            reason = f"the nearest level IG allows now, {send}, is not closer than the stop IG has, {self.stop}"
            what = "waiting for room" if room_wait and level > self.stop else "stop not moved"
            return SimpleNamespace(ok=False, what=what, level=send, reasons=[reason], market=market)
        if self.refuse:
            return SimpleNamespace(ok=False, what="stop not moved", level=send, reasons=["REJECTED"], market=market)
        self.stop = send
        self.sent.append(send)
        return SimpleNamespace(ok=True, what="stop moved", level=send, reasons=[], market=market)


class Alerts:
    def __init__(self):
        self.problems, self.infos = [], []

    def problem(self, key, text):
        self.problems.append(text)

    def info(self, text, **kw):
        self.infos.append(text)


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def buy_after_half(S, ig, clock):
    """The 07:07 BUY just after its half close: fill 13008.2, stop 12994.4 at IG, break-even wanted at 13008.2."""
    m = TradeManager(S, ig, now=clock, ig_confirms=True)
    t = stp(S, BUY_0707, "13008.2", stop="13.8")
    t.half_done, t.half_pips, t.state, t.best = True, D("2.7"), HALF_CLOSE, D("2.7")
    m.add(t)
    return m, t


def at(m, ig, clock, secs, bid, spread="0.9"):
    clock.t = WED + timedelta(seconds=secs)
    ig.bid, ig.offer = D(bid), D(bid) + D(spread)
    m.on_bar(tick(clock.t, bid, str(D(bid) + D(spread))))


def test_c3_steps_wait_for_room_quietly_and_break_even_completes_as_soon_as_ig_allows_it(mk):
    S = mk(C3)
    clock = Clock(WED)
    ig = RoomIG("12994.4")
    m, t = buy_after_half(S, ig, clock)
    at(m, ig, clock, 0, "13010.8")                                  # first ask: IG allows 13006.8
    assert ig.sent == [D("13006.8")] and t.stop_level == D("13006.8") and t.trail_want == D("13008.2")
    at(m, ig, clock, 2, "13011.1")                                  # more room, but a step within 30 s: not sent
    assert ig.sent == [D("13006.8")]
    calls = ig.calls
    at(m, ig, clock, 40, "13009.4")                                 # no room at all: nothing asked of IG
    assert ig.calls == calls
    at(m, ig, clock, 50, "13011.2")                                 # room and 30 s gone: the next step
    assert ig.sent[-1] == D("13007.2")
    at(m, ig, clock, 55, "13012.2")                                 # IG allows break-even: sent at once
    assert ig.sent[-1] == D("13008.2") and t.stop_level == D("13008.2") and t.trail_want is None
    assert ig.alerts.problems == []
    assert ig.alerts.infos == ["AutoBot: break-even complete: the stop of STP structural buy trade REF1 is at its "
                               "open price 13008.2 at IG."]
    at(m, ig, clock, 120, "13013.0")
    assert ig.sent[-1] == D("13008.2") and len(ig.sent) == 3           # done: nothing more


def test_c3_a_wait_is_recorded_once_with_no_attempt_and_no_alert(mk):
    S = mk(C3)
    clock = Clock(WED)
    ig = RoomIG("13007.0")
    m, t = buy_after_half(S, ig, clock)
    t.stop_level = D("13007.0")
    at(m, ig, clock, 0, "13010.8")                                  # first ask (room unknown): IG says wait
    for k in range(1, 20):
        at(m, ig, clock, 31 * k, "13010.9")                         # the same room: IG is not asked again
    assert ig.calls == 1 and t.move_attempts == 0 and ig.alerts.problems == [] and ig.alerts.infos == []
    rows = [r for r in (m.journal.read_text().splitlines()) if '"' + STOP_WAITING + '"' in r]
    assert len(rows) == 1
    assert not any('"' + STOP_NOT_MOVED + '"' in r for r in m.journal.read_text().splitlines())


def test_c3_without_igs_minimum_a_wait_is_asked_again_only_every_close_retry_seconds(mk):
    S = mk(C3)
    clock = Clock(WED)
    ig = RoomIG("13007.0")
    real = ig.move_stop

    def blind(*a, **k):                                             # IG's minimum distance could not be read
        got = real(*a, **k)
        got.market = {"ig_bid": ig.bid, "ig_offer": ig.offer, "ig_min_stop_pips": None}
        return got
    ig.move_stop = blind
    m, t = buy_after_half(S, ig, clock)
    t.stop_level = D("13007.0")
    for k in range(10):
        at(m, ig, clock, k, "13010.9")                              # ten prices in ten seconds
    assert ig.calls == 1 and ig.alerts.problems == []
    at(m, ig, clock, 31, "13010.9")
    assert ig.calls == 2


def test_c3_a_genuine_refusal_still_alerts_after_three_attempts(mk):
    S = mk(C3)
    clock = Clock(WED)
    ig = RoomIG("12994.4")
    ig.refuse = True
    m, t = buy_after_half(S, ig, clock)
    for k in range(4):
        at(m, ig, clock, 31 * k, "13013.0")                         # break-even allowed, IG rejects it
    assert len(ig.alerts.problems) == 1 and "in 3 attempts" in ig.alerts.problems[0]


def test_c3_off_the_minimum_distance_is_handled_exactly_as_before(OFF):
    clock = Clock(WED)
    ig = RoomIG("13007.0")
    m, t = buy_after_half(OFF, ig, clock)
    t.stop_level = D("13007.0")
    for k in range(3):
        at(m, ig, clock, 31 * k, "13010.9")
    assert len(ig.alerts.problems) == 1                                 # the old "gave up" alert (owner, 17 Nov)


def test_c3_the_order_sender_answers_waiting_for_room_only_when_asked(OFF):
    sender, ig, alerts, r = bounce_at_ig(OFF, bid=13395.0, offer=13396.5)    # allowed 13387.0, IG's stop 13388.5
    old = sender.move_stop(r.reference, D("13400.5"))
    assert (old.ok, old.what, old.market) == (False, "stop not moved", None) and events(sender)[-1] == "stop not moved"
    new = sender.move_stop(r.reference, D("13400.5"), room_wait=True)
    assert (new.ok, new.what, new.level) == (False, "waiting for room", D("13387.0"))
    assert events(sender)[-1] == "stop waiting for room" and new.market["ig_min_stop_pips"] == D("8.0")
    assert alerts.sent == []


def test_c3_the_order_sender_still_refuses_a_level_not_closer_than_igs_stop_whatever_the_room(OFF):
    sender, ig, alerts, r = bounce_at_ig(OFF, bid=13395.0, offer=13396.5)
    got = sender.move_stop(r.reference, D("13380.0"), room_wait=True)  # looser than IG's stop: not a room wait
    assert (got.ok, got.what) == (False, "stop not moved")


def test_c3_a_successful_move_carries_igs_minimum_distance(OFF):
    sender, ig, alerts, r = bounce_at_ig(OFF)
    got = sender.move_stop(r.reference, D("13400.5"), room_wait=True)
    assert got.ok and got.market["ig_min_stop_pips"] == D("8.0")
    assert records(sender)[-1]["event"] == "stop moved"


# ---- isolation ----------------------------------------------------------------------------------------------------

def test_the_trade_manager_still_never_names_stp():
    import inspect
    import trade_manager.manager as tm
    src = inspect.getsource(tm)
    assert "stp" not in src.lower().replace("stop", "") and "planner" not in src
