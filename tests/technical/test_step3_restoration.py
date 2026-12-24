"""The restoration of Step 3's trading behaviour on production 6e50e66 (owner, 6 December 2026). Step 3's own tests
of the Bollinger bounce's break-even and close at the opposite band (tests/technical/test_trade_manager.py at
567943c), with Step 3's bounce under its name since 19 November ("Bollinger bounce 5m") and the stop move through the
production stop-move path; every restriction added after Step 3 off if left out of .env; rule 9 counting Step 3's
bounce; the mandatory end-of-day closure (every strategy but the breakout, held to Friday as in Step 3 and in
production). Contacts nobody."""

from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from config.settings_loader import load_settings
from strategies.common import (BOLLINGER_BOUNCE_5M, BREAKOUT, BUY, EMA_PULLBACK, LEVEL_REVERSAL, RANGE_TRADE, SELL,
                               SLOW_GRIND, forced_close_at)
from tests.technical.test_orders import Over
from tests.technical.test_trade_manager import (CLOSE, HALF_CLOSE, STOPPED_BY_IG, WED, PretendSender, TradeManager,
                                                bar, bars_from, run, trade)

BB = BOLLINGER_BOUNCE_5M
# every trading restriction added after Step 3 that may be left out of .env
AFTER_STEP_3 = ("PULLBACK_ENTRY", "EMA_PULLBACK_TRADING_HOURS", "EMA_PULLBACK_ONE_AT_A_TIME", "EMA_PULLBACK_TREND_ONLY",
                "EMA_PULLBACK_SLOPE_DIRECTION", "EMA_PULLBACK_RECHECK_AT_OPEN", "EMA_PULLBACK_NO_R3_S3",
                "EMA_PULLBACK_ENTRY_PULLBACK_CANDLE", "ANALYSER_TREND_HOLDS_TO_100EMA", "EMA_PULLBACK_NO_HOURLY_GAP_MIN",
                "HOURLY_CONTEXT", "ENTRY_NEAR_EMA8", "RSI_STRETCH", "TREND_DAY_RSI_OFF", "EMERGING_LADDER",
                "COUNTER_TREND_TIRING", "COUNTER_TREND_EMERGING", "COUNTER_TREND_HOURLY_CONFIRMED",
                "TREND_ENDS_IN_CONSOLIDATION", "ANALYSER_CONSOLIDATION_FIRST", "ANALYSER_CONSOLIDATION_ENDS_ON_BREAKOUT",
                "STP_KEEPS_CONSOLIDATION", "ONE_SIGNAL_ONE_TRADE", "STP_AUTHORISES_ENTRIES")


@pytest.fixture
def S(pretend_switches, tmp_path):
    return Over(load_settings(switches_from=pretend_switches).for_pair("GBPUSD"),
                trade_manager={"folder": tmp_path / "tm"})


def test_every_restriction_added_after_step_3_is_off_if_left_out_of_env(tmp_path, pretend_switches):
    from config.switches import OPTIONAL
    text = "".join(l + "\n" for l in pretend_switches.read_text().splitlines()
                   if l.split("=")[0] not in AFTER_STEP_3 + ("OPPOSITE_POSITION_RULE",))
    p = tmp_path / "left_out.env"
    p.write_text(text)
    sw = load_settings(switches_from=p).switches
    for k in AFTER_STEP_3:
        assert OPTIONAL[k] == "off", k
        name = {"EMA_PULLBACK_NO_HOURLY_GAP_MIN": "ema_pullback_no_hourly_gap_min"}.get(k, k.lower())
        assert getattr(sw, name) is False, k
    assert OPTIONAL["OPPOSITE_POSITION_RULE"] == "off" and sw.opposite_position_rule in ("off", None, False)


# ---- Step 3's Bollinger bounce: the close at the opposite band and the break-even ---------------------------------

def test_the_bounce_closes_half_at_the_opposite_band_and_the_rest_goes_on(S):
    tr = trade(S, BB, SELL)                                      # sell at 100
    band = (D("110"), D("90"))
    (h,) = run(S, tr, [(100, 100.5, 95, 96), (96, 96, 89, 90)], band=band)
    assert (h.kind, h.price, h.pips, h.part) == (HALF_CLOSE, D("91.5"), D("8.5"), D("0.5")) and tr.open
    assert run(S, tr, [(90, 91, 88, 89)], t0=WED + timedelta(minutes=10), band=band) == []   # only once


def test_the_shares_come_from_the_settings(S):
    from trade_manager.manager import band_close_share
    assert (band_close_share(S, RANGE_TRADE), band_close_share(S, BB)) == (D(1), D("0.5"))
    assert all(band_close_share(S, n) == 0 for n in (BREAKOUT, EMA_PULLBACK, SLOW_GRIND, LEVEL_REVERSAL))


def test_a_band_close_is_priced_at_igs_tenth_of_a_pip_against_the_trade(S):
    sell = trade(S, RANGE_TRADE, SELL)
    (d,) = run(S, sell, [(100, 100.5, 95, 96), (96, 96, 89, 90)], band=(D("110"), D("90.04")))
    assert d.kind == CLOSE and d.price == D("91.6")              # 90.04 + 1.5 = 91.54: up, on the buy price


class MovingSender(PretendSender):
    """Moves a stop at IG: answers from a list (True: IG confirms; False: IG refuses), then confirms."""
    def __init__(self, answers=()):
        super().__init__()
        self.answers, self.moves = list(answers), []
        self.alerts = SimpleNamespace(infos=[], info=lambda text, key=None, html=False: self.alerts.infos.append(text))

    def move_stop(self, reference, level, why=""):
        self.moves.append((reference, level))
        ok = self.answers.pop(0) if self.answers else True
        return SimpleNamespace(ok=ok, what="stop moved" if ok else "stop not moved",
                               reasons=[] if ok else ["error.service.otc.invalid.stop"])


def test_the_bounces_break_even_comes_from_the_settings_and_only_for_the_bounce(S):
    assert trade(S, BB, BUY).break_even_after == D("6")
    for strategy in (EMA_PULLBACK, SLOW_GRIND, BREAKOUT, RANGE_TRADE, LEVEL_REVERSAL):
        assert trade(S, strategy, BUY).break_even_after is None
    off = Over(S, bounce=vars(S.bounce) | {"break_even_after_pips": D("0")})
    assert trade(off, BB, BUY).break_even_after is None


def test_a_bounce_6_pips_up_has_its_stop_moved_to_its_open_price_and_is_stopped_there_at_0(S):
    sender = MovingSender()
    m = TradeManager(S, sender, now=lambda: WED)
    tr = trade(S, BB, BUY)                                       # fill 101.5; closes on the sell price
    m.add(tr)
    for b in bars_from(WED, [(100.5, 101, 100, 100.5), (100.5, 107.5, 100.5, 107), (107, 107, 101, 101)]):
        m.on_bar(b)
    assert sender.moves == [("REF1", D("101.5"))]                # the open price (IG's level)
    assert tr.stop_level == D("101.5") and not tr.open
    last = tr.decisions[-1]
    assert (last.kind, last.price, last.pips) == (STOPPED_BY_IG, D("101.5"), D("0"))


def test_the_break_even_needs_6_up_in_an_earlier_bar(S):
    sender = MovingSender()
    m = TradeManager(S, sender, now=lambda: WED)
    tr = trade(S, BB, BUY)
    m.add(tr)
    for b in bars_from(WED, [(100.5, 101, 100, 100.5), (100.5, 107.5, 95, 96)]):   # 6 up and the old stop, one bar
        m.on_bar(b)
    assert sender.moves == [] and tr.decisions[-1].pips == D("-6")


def test_under_6_up_the_stop_is_not_moved(S):
    sender = MovingSender()
    m = TradeManager(S, sender, now=lambda: WED)
    tr = trade(S, BB, BUY)
    m.add(tr)
    for b in bars_from(WED, [(100.5, 101, 100, 100.5), (100.5, 107.4, 100.5, 107), (107, 107, 95, 96)]):
        m.on_bar(b)
    assert sender.moves == [] and tr.decisions[-1].pips == D("-6")


def test_the_stop_is_moved_once(S):
    sender = MovingSender()
    m = TradeManager(S, sender, now=lambda: WED)
    tr = trade(S, BB, SELL)                                      # fill 100; closes on the buy price
    m.add(tr)
    for b in bars_from(WED, [(100, 100.5, 99, 99.5), (99.5, 99.5, 91, 92), (92, 93, 90, 91), (91, 92, 89, 90)]):
        m.on_bar(b)
    assert sender.moves == [("REF1", D("100"))] and tr.open


def test_live_a_refused_move_keeps_the_old_stop_and_is_tried_again_after_the_wait(S):
    clock = {"t": WED}
    sender = MovingSender([False, True])
    m = TradeManager(S, sender, now=lambda: clock["t"], ig_confirms=True)
    tr = trade(S, BB, BUY)
    m.add(tr)
    m.on_bar(bar(WED, 100.5, 108, 100.5, 107))                  # 6.5 up
    clock["t"] = WED + timedelta(seconds=5)
    m.on_bar(bar(WED, 107, 107, 102, 102))                      # IG refuses: the old stop stays
    assert tr.stop_level is None and tr.open and len(sender.moves) == 1
    clock["t"] = WED + timedelta(seconds=5 + S.orders.close_retry_seconds)
    m.on_bar(bar(WED, 102, 103, 102, 102))                      # tried again: IG confirms
    assert len(sender.moves) == 2 and tr.stop_level == D("101.5")


def test_no_other_strategy_has_a_break_even(S):
    for strategy in (EMA_PULLBACK, SLOW_GRIND, BREAKOUT, RANGE_TRADE, LEVEL_REVERSAL):
        sender = MovingSender()
        m = TradeManager(S, sender, now=lambda: WED)
        tr = trade(S, strategy, BUY, stop="20")
        m.add(tr)
        for b in bars_from(WED, [(100.5, 101, 100, 100.5), (100.5, 109, 100.5, 108), (108, 108, 101, 101)]):
            m.on_bar(b)
        assert sender.moves == [], strategy


# ---- rule 9 and the end-of-day closure ------------------------------------------------------------------------------

def test_rule_9_counts_steps_3_bounce_as_a_reversal_trade():
    from safety.rules import is_reversal
    assert is_reversal(SimpleNamespace(strategy=BB, direction=BUY, state="trend", state_direction="up"))
    assert not is_reversal(SimpleNamespace(strategy=EMA_PULLBACK, direction=BUY, state="trend", state_direction="down"))


@pytest.mark.parametrize("strategy", (EMA_PULLBACK, SLOW_GRIND, BB, RANGE_TRADE, LEVEL_REVERSAL))
def test_every_strategy_is_closed_at_20_30_uk_the_first_time_after_it_opened(S, strategy):
    from datetime import datetime, timezone
    U = lambda *a: datetime(*a, tzinfo=timezone.utc)            # noqa: E731
    assert forced_close_at(S, strategy, U(2026, 11, 3, 10, 0)) == U(2026, 11, 3, 20, 30)
    assert forced_close_at(S, strategy, U(2026, 11, 3, 23, 0)) == U(2026, 11, 4, 20, 30)
    assert forced_close_at(S, strategy, U(2026, 10, 21, 10, 0)) == U(2026, 10, 21, 19, 30)   # BST


def test_the_breakout_is_closed_at_20_30_uk_every_day_like_every_strategy(S):
    """Specification v1.15 section 5.3 (owner, 23 December 2026); before, held to Friday 20:30 UK. The breakout is off."""
    from datetime import datetime, timezone
    U = lambda *a: datetime(*a, tzinfo=timezone.utc)            # noqa: E731
    assert forced_close_at(S, BREAKOUT, U(2026, 11, 3, 10, 0)) == U(2026, 11, 3, 20, 30)
    assert forced_close_at(S, BREAKOUT, U(2026, 11, 6, 10, 0)) == U(2026, 11, 6, 20, 30)
