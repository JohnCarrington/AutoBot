"""Technical tests for the trade manager (design sections 3 and 4), with made-up bars and a pretend order
sender. Nothing here contacts IG. Prices in points (GBPUSD: 1 point = 1 pip); buy prices 1.5 above sell."""

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from config.settings_loader import load_settings
from strategies.common import (BOLLINGER_BOUNCE, BREAKOUT, BUY, EMA_PULLBACK, LEVEL_REVERSAL, RANGE_TRADE, SELL,
                               SLOW_GRIND)
from trade_manager.manager import (CLOSE, FORCED_CLOSE, HALF_CLOSE, STOP_MOVED, STOP_NOT_MOVED, STOPPED_BY_IG, TAKE_PROFIT_AT_IG, Bar, Rejection,
                                   TradeManager, plan, step)

U = lambda *a: datetime(*a, tzinfo=timezone.utc)  # noqa: E731
WED = U(2026, 11, 4, 10, 0)
SPREAD = D("1.5")
BOE_CAL = [{"time_utc": "2026-11-05T12:00:00Z", "country": "GB", "event": "BoE Interest Rate Decision",
            "estimate": 4.0, "prev": 3.75, "actual": None, "impact": "high", "unit": "%"}]       # expected up


class Over:
    def __init__(self, base, **sections):
        self.base, self.sections = base, {}
        for name, values in sections.items():
            items = {k: v for k, v in vars(getattr(base, name)).items() if not k.startswith("_")}
            self.sections[name] = SimpleNamespace(**(items | values))

    def __getattr__(self, name):
        return self.sections[name] if name in self.sections else getattr(self.base, name)


@pytest.fixture
def S(pretend_switches, tmp_path):
    return Over(load_settings(switches_from=pretend_switches).for_pair("GBPUSD"),
                trade_manager={"folder": tmp_path / "tm"})


def bar(t, o, h, l, c):
    o, h, l, c = (D(str(x)) for x in (o, h, l, c))
    return Bar(t, o + SPREAD, h + SPREAD, l + SPREAD, c + SPREAD, o, h, l, c)


def trade(S, strategy, direction=BUY, t=WED, entry="100", stop=None, calendar=(), trend_day=None):
    entry = D(entry)
    fill = entry + SPREAD if direction == BUY else entry
    from strategies.common import stop_loss_pips
    st = D(stop) if stop is not None else D(stop_loss_pips(S, strategy))
    return plan(S, "REF1", strategy, direction, t, entry, fill, st, list(calendar), trend_day)


def bars_from(t0, rows):
    return [bar(t0 + timedelta(minutes=5 * k), *r) for k, r in enumerate(rows)]


def run(S, tr, rows, t0=None, band=None, rejections=None):
    out = []
    for k, b in enumerate(bars_from(t0 or tr.opened_at, rows)):
        out += step(S, tr, b, band, (rejections or {}).get(k, []))
        if not tr.open:
            break
    return out


# ---- the stop and take profit at IG ------------------------------------------------------------------

def test_the_stop_at_ig_is_recorded_not_sent(S):
    tr = trade(S, BOLLINGER_BOUNCE, BUY)                         # fill 101.5 (buy); closes on the sell price
    (d,) = run(S, tr, [(100.5, 101, 100, 100.5), (100.5, 100.5, 95, 96)])
    assert (d.kind, d.price, d.pips) == (STOPPED_BY_IG, D("95.5"), D("-6"))


def test_a_bar_opening_past_the_stop_fills_at_its_open(S):
    tr = trade(S, BREAKOUT, SELL)                                # fill 100 (sell); closes on the buy price
    (d,) = run(S, tr, [(100, 100.5, 99, 99.5), (111, 112, 110, 111)])   # stop 12 (owner, 10 November 2026; Step 3)
    assert d.kind == STOPPED_BY_IG and d.price == D("112.5") and d.pips == D("-12.5")


def test_the_entry_bar_counts_the_stop_only_if_it_opened_past_the_entry_or_closed_beyond_the_stop(S):
    tr = trade(S, BOLLINGER_BOUNCE, SELL)                        # sell at 100, stop 6 (buy price 106)
    assert run(S, tr, [(101, 107, 99, 100)]) == [] and tr.open   # opened above the entry: not past it
    tr = trade(S, BOLLINGER_BOUNCE, SELL)
    assert run(S, tr, [(100, 107, 99, 105)])[0].kind == STOPPED_BY_IG   # closed beyond the stop (105 + 1.5)
    tr = trade(S, BOLLINGER_BOUNCE, SELL)
    assert run(S, tr, [(99.5, 107, 99, 100)])[0].kind == STOPPED_BY_IG  # opened past (below) the entry


@pytest.mark.parametrize("strategy,tp", [(EMA_PULLBACK, 30), (SLOW_GRIND, 20), (BREAKOUT, 50), (LEVEL_REVERSAL, 20),
                                         (BOLLINGER_BOUNCE, 100), (RANGE_TRADE, 100)])
def test_each_strategys_take_profit_at_ig(S, strategy, tp):
    tr = trade(S, strategy, SELL, stop="10")
    assert tr.take_profit_pips == tp
    d = run(S, tr, [(100, 100.5, 99, 99.5)] + [(99.5, 99.5, 100 - tp - 2, 100 - tp)])[-1]
    assert d.kind == TAKE_PROFIT_AT_IG and d.pips == tp


def test_100_pips_on_a_big_news_day_and_in_a_trend_days_direction(S):
    thu = U(2026, 11, 5, 9, 0)
    assert trade(S, EMA_PULLBACK, t=thu, calendar=BOE_CAL).take_profit_pips == 100
    assert trade(S, SLOW_GRIND, t=thu, calendar=BOE_CAL).take_profit_pips == 100
    assert trade(S, EMA_PULLBACK, SELL, trend_day="down").take_profit_pips == 100
    assert trade(S, EMA_PULLBACK, BUY, trend_day="down").take_profit_pips == 30
    assert trade(S, BREAKOUT, t=thu, calendar=BOE_CAL).take_profit_pips == 50


# ---- the slow grind's lock -----------------------------------------------------------------------------

def test_the_slow_grinds_lock_closes_back_at_10_up_after_15_up(S):
    tr = trade(S, SLOW_GRIND, SELL)                              # sell at 100; 15 up = buy price 85
    rows = [(100, 100, 98, 99), (99, 99, 83, 84), (84, 92, 84, 91)]   # 15+ up, then back to 10 up (buy 90)
    (d,) = run(S, tr, rows)
    assert (d.kind, d.price, d.pips) == (CLOSE, D("90"), D("10")) and "profit lock" in d.why


def test_the_lock_needs_15_up_in_an_earlier_bar(S):
    tr = trade(S, SLOW_GRIND, SELL)
    assert run(S, tr, [(100, 100, 98, 99), (99, 99.5, 83, 91)]) == []          # 15 up and back in one bar: not yet
    assert tr.best == D("15.5")                                     # (on the buy price)


def test_only_the_slow_grind_has_a_lock(S):
    for name in (EMA_PULLBACK, BREAKOUT, BOLLINGER_BOUNCE, RANGE_TRADE, LEVEL_REVERSAL):
        tr = trade(S, name, SELL, stop="20")
        assert run(S, tr, [(100, 100, 98, 99), (99, 99, 83, 84), (84, 92, 84, 91)]) == [], name


# ---- EMA_PULLBACK_TP100_LOCK: the slow grind's lock on an EMA pullback with take profit 100 (owner, 6 Dec 2026)

def _with_lock(S, on):
    return Over(S, switches={"ema_pullback_tp100_lock": on})


LOCK_ROWS = [(100, 100, 98, 99), (99, 99, 83, 84), (84, 92, 84, 91)]   # sell at 100: 15+ up, then back to 10 up


def test_tp100_lock_on_closes_a_news_day_ema_pullback_back_at_10_up(S):
    thu = U(2026, 11, 5, 9, 0)
    tr = trade(_with_lock(S, True), EMA_PULLBACK, SELL, t=thu, calendar=BOE_CAL)
    assert tr.take_profit_pips == 100 and tr.lock == (15, 10)          # the 100 take profit stays
    (d,) = run(_with_lock(S, True), tr, LOCK_ROWS, t0=thu)
    assert (d.kind, d.price, d.pips) == (CLOSE, D("90"), D("10")) and "profit lock" in d.why


def test_tp100_lock_on_a_trend_day_in_its_direction(S):
    tr = trade(_with_lock(S, True), EMA_PULLBACK, SELL, trend_day="down")
    assert tr.take_profit_pips == 100 and tr.lock == (15, 10)


def test_tp100_lock_leaves_an_ordinary_ema_pullback_alone(S):
    tr = trade(_with_lock(S, True), EMA_PULLBACK, SELL)               # take profit 30: no lock
    assert tr.take_profit_pips == 30 and tr.lock is None
    tr = trade(_with_lock(S, True), EMA_PULLBACK, BUY, trend_day="down")
    assert tr.take_profit_pips == 30 and tr.lock is None


def test_tp100_lock_off_is_as_before(S):
    thu = U(2026, 11, 5, 9, 0)
    tr = trade(_with_lock(S, False), EMA_PULLBACK, SELL, t=thu, calendar=BOE_CAL)
    assert tr.take_profit_pips == 100 and tr.lock is None
    assert run(_with_lock(S, False), tr, LOCK_ROWS, t0=thu) == []


def test_tp100_lock_is_off_if_left_out(pretend_switches):
    assert load_settings(switches_from=pretend_switches).switches.ema_pullback_tp100_lock is False


def test_tp100_lock_only_for_the_ema_pullback(S):
    thu = U(2026, 11, 5, 9, 0)
    for name in (BREAKOUT, BOLLINGER_BOUNCE, RANGE_TRADE, LEVEL_REVERSAL):
        assert trade(_with_lock(S, True), name, SELL, t=thu, calendar=BOE_CAL, stop="20").lock is None, name
    assert trade(_with_lock(S, True), SLOW_GRIND, SELL, t=thu, calendar=BOE_CAL).lock == (15, 10)


# ---- the range trade's half close ------------------------------------------------------------------------

def test_the_range_trade_closes_in_full_at_the_opposite_band(S):
    """Owner, 11 November 2026 (Step 3; restored 6 December 2026)."""
    tr = trade(S, RANGE_TRADE, SELL)                             # sell at 100
    band = (D("110"), D("90"))                                   # the lower band 90 (sell price)
    (d,) = run(S, tr, [(100, 100.5, 95, 96), (96, 96, 89, 90)], band=band)
    assert (d.kind, d.price, d.pips, d.part, d.why) == (CLOSE, D("91.5"), D("8.5"), D("1"), "the opposite Bollinger band")
    assert not tr.open and tr.total_pips() == D("8.5") and not tr.half_done


def test_no_other_strategy_closes_at_the_opposite_band(S):
    for name in (BREAKOUT, EMA_PULLBACK, SLOW_GRIND, LEVEL_REVERSAL, BOLLINGER_BOUNCE):   # the bounce: 15 November 2026
        tr = trade(S, name, SELL, stop="20")
        assert all(d.why != "the opposite Bollinger band"
                   for d in run(S, tr, [(100, 100.5, 95, 96), (96, 96, 89, 90)], band=(D("110"), D("90"))))


# ---- the close on a rejection at a level ---------------------------------------------------------------------

def test_a_rejection_at_a_level_against_the_trade_closes_it(S):
    tr = trade(S, RANGE_TRADE, SELL)
    rej = {1: [Rejection(BUY, D("97.0"), "S2 96.8")]}            # a bounce up: against a sell
    (d,) = run(S, tr, [(100, 100.5, 98, 99), (99, 99.5, 96.5, 97.5)], rejections=rej)
    assert (d.kind, d.price, d.pips) == (CLOSE, D("98.5"), D("1.5")) and "S2 96.8" in d.why     # closed on the buy price


def test_not_in_the_entry_bar_and_not_one_in_the_trades_direction(S):
    tr = trade(S, RANGE_TRADE, SELL)
    assert run(S, tr, [(100, 100.5, 98, 99)], rejections={0: [Rejection(BUY, D("99"))]}) == []
    tr = trade(S, RANGE_TRADE, SELL)
    assert run(S, tr, [(100, 100.5, 98, 99), (99, 99.5, 97, 98)], rejections={1: [Rejection(SELL, D("98"))]}) == []


@pytest.mark.parametrize("strategy,closes", [(BOLLINGER_BOUNCE, False), (RANGE_TRADE, True), (EMA_PULLBACK, False),
                                             (BREAKOUT, False), (SLOW_GRIND, False), (LEVEL_REVERSAL, False)])
def test_only_the_strategies_the_design_says(S, strategy, closes):
    tr = trade(S, strategy, SELL, stop="10")
    ds = run(S, tr, [(100, 100.5, 98, 99), (99, 99.5, 97, 98)], rejections={1: [Rejection(BUY, D("97.5"))]})
    assert bool(ds and ds[0].kind == CLOSE) is closes


def test_the_expected_news_direction_takes_precedence_on_a_big_news_day(S):
    thu = U(2026, 11, 5, 8, 0)                                   # BoE expected up: a buy is kept open
    tr = trade(S, RANGE_TRADE, BUY, t=thu, calendar=BOE_CAL)
    assert tr.news_direction == BUY
    assert run(S, tr, [(100, 101, 99.5, 100.5), (100.5, 101, 99, 100)], rejections={1: [Rejection(SELL, D("99.5"))]}) == []
    tr = trade(S, RANGE_TRADE, SELL, t=thu, calendar=BOE_CAL)   # a sell against it is closed
    ds = run(S, tr, [(100, 100.5, 98, 99), (99, 99.5, 97, 98)], rejections={1: [Rejection(BUY, D("97.5"))]})
    assert ds[0].kind == CLOSE


# ---- the scheduled closes ------------------------------------------------------------------------------

@pytest.mark.parametrize("strategy", (BOLLINGER_BOUNCE, RANGE_TRADE, SLOW_GRIND, LEVEL_REVERSAL))
def test_closed_at_20_30_uk_every_day(S, strategy):
    t0 = U(2026, 11, 4, 20, 20)
    tr = trade(S, strategy, SELL, t=t0, stop="30")
    ds = run(S, tr, [(100, 100.5, 99, 99.5), (99.5, 100, 99, 99.6), (99.6, 99.8, 99, 99.2)])
    (d,) = ds
    assert (d.kind, d.price, d.why) == (FORCED_CLOSE, D("101.1"), "20:30 UK close") and tr.decisions[-1].pips == D("-1.1")


def test_the_ema_pullback_is_closed_at_20_30_uk_every_day(S):
    """Mandatory end-of-day closure (production's since 21 November 2026; kept, owner, 6 December 2026)."""
    tr = trade(S, EMA_PULLBACK, SELL, t=U(2026, 11, 4, 20, 20), stop="30")
    assert tr.close_at == U(2026, 11, 4, 20, 30)
    assert run(S, tr, [(100, 100.5, 99, 99.5)] * 3)[0].kind == FORCED_CLOSE


def test_the_breakout_is_held_overnight_and_closed_at_20_30_uk_on_friday(S):
    """As in Step 3 and in production."""
    tr = trade(S, BREAKOUT, SELL, t=U(2026, 11, 4, 20, 20), stop="30")
    assert tr.close_at == U(2026, 11, 6, 20, 30)
    assert run(S, tr, [(100, 100.5, 99, 99.5)] * 5) == [] and tr.open
    tr = trade(S, BREAKOUT, SELL, t=U(2026, 11, 6, 20, 20), stop="30")
    assert run(S, tr, [(100, 100.5, 99, 99.5)] * 3)[0].kind == FORCED_CLOSE


@pytest.mark.parametrize("strategy,closed", [(BOLLINGER_BOUNCE, True), (RANGE_TRADE, True), (LEVEL_REVERSAL, True),
                                             (EMA_PULLBACK, False), (BREAKOUT, False), (SLOW_GRIND, False)])
def test_closed_15_minutes_before_big_news_only_for_the_strategies_the_design_says(S, strategy, closed):
    t0 = U(2026, 11, 5, 11, 30)                                  # BoE 12:00: closed at 11:45
    tr = trade(S, strategy, SELL, t=t0, stop="30", calendar=BOE_CAL)
    ds = run(S, tr, [(100, 100.5, 99, 99.5)] * 5)
    if closed:
        assert ds[0].kind == FORCED_CLOSE and ds[0].why == "closed 15 minutes before big news"
        assert tr.decisions[-1] and len([d for d in ds]) == 1 and tr.bars == 4      # the 11:45 bar
    else:
        assert ds == []


def test_the_scheduled_close_comes_first_in_its_bar(S):
    tr = trade(S, BOLLINGER_BOUNCE, SELL, t=U(2026, 11, 4, 20, 25))
    ds = run(S, tr, [(100, 100.5, 99, 99.5), (99.5, 120, 80, 99)])     # the 20:30 bar would hit the stop and the take profit
    assert ds[0].kind == FORCED_CLOSE and ds[0].price == D("101")


# ---- the manager and the order sender ------------------------------------------------------------------

class PretendSender:
    def __init__(self):
        self.closes = []

    def close(self, reference, *, half=False, why="", price=None):
        self.closes.append((reference, half, why))
        return SimpleNamespace(what="half closed" if half else "closed", ok=True)


def test_the_manager_tells_the_order_sender_only_its_own_closes_and_records_every_decision(S):
    sender = PretendSender()
    m = TradeManager(S, sender, now=lambda: WED)
    band = (D("110"), D("90"))
    rng = trade(S, RANGE_TRADE, SELL)
    rng.reference = "RANGE1"
    bo = trade(S, BREAKOUT, SELL)
    bo.reference = "BREAK1"
    m.add(rng)
    m.add(bo)
    for b in bars_from(WED, [(100, 100.5, 95, 96), (96, 96, 89, 90), (90, 92, 48, 50), (50, 107, 50, 106)]):
        m.on_bar(b, band)
    assert sender.closes == [("RANGE1", False, "the opposite Bollinger band")]  # the take profit and stop are IG's
    rows = [json.loads(x) for x in (S.trade_manager.folder / "GBPUSD" / "decisions.jsonl").read_text().splitlines()]
    assert [(r["reference"], r["decision"]) for r in rows] == [("RANGE1", CLOSE), ("BREAK1", TAKE_PROFIT_AT_IG)]
    assert rows[0]["order_sender"] == "closed"


def test_forced_closes_and_the_lock_go_to_the_order_sender(S):
    sender = PretendSender()
    m = TradeManager(S, sender, now=lambda: WED)
    sg = trade(S, SLOW_GRIND, SELL)
    sg.reference = "SG1"
    bb = trade(S, BOLLINGER_BOUNCE, SELL, t=U(2026, 11, 4, 20, 25), stop="30")
    bb.reference = "BB1"
    m.add(sg)
    for b in bars_from(WED, [(100, 100, 98, 99), (99, 99, 83, 84), (84, 92, 84, 91)]):
        m.on_bar(b)
    m.add(bb)
    for b in bars_from(U(2026, 11, 4, 20, 25), [(100, 100.5, 99, 99.5), (99.5, 100, 99, 99.6)]):
        m.on_bar(b)
    assert [(r, h) for r, h, _ in sender.closes] == [("SG1", False), ("BB1", False)]
    assert "profit lock" in sender.closes[0][2] and sender.closes[1][2] == "20:30 UK close"


def test_a_closed_trade_takes_no_more_decisions(S):
    tr = trade(S, BOLLINGER_BOUNCE, BUY)
    run(S, tr, [(100.5, 101, 100, 100.5), (100.5, 100.5, 95, 96)])
    assert step(S, tr, bar(WED + timedelta(minutes=10), 96, 120, 90, 100)) == []


# ---- watching a level, and IG's own closes -----------------------------------------------------------

from trade_manager.manager import HOLD, WATCHING  # noqa: E402


def test_watching_a_level_while_a_rejection_setup_runs_against_the_trade(S):
    m = TradeManager(S, PretendSender(), now=lambda: WED)
    tr = trade(S, RANGE_TRADE, SELL)
    m.add(tr)
    bs = bars_from(WED, [(100, 100.5, 99, 99.5), (99.5, 100, 98.5, 99), (99, 99.5, 98, 98.5)])
    m.on_bar(bs[0], watching=set())
    assert tr.decision == HOLD
    m.on_bar(bs[1], watching={BUY})                    # a bounce up setting up at a level: against the sell
    assert tr.decision == WATCHING and tr.open
    m.on_bar(bs[2], watching=set())
    assert tr.decision == HOLD
    rows = [json.loads(x)["decision"] for x in (S.trade_manager.folder / "GBPUSD" / "decisions.jsonl").read_text().splitlines()]
    assert rows == [WATCHING, HOLD]


def test_not_watching_for_a_setup_the_same_way_or_a_strategy_without_the_level_close(S):
    m = TradeManager(S, PretendSender(), now=lambda: WED)
    bb, ep = trade(S, RANGE_TRADE, SELL), trade(S, EMA_PULLBACK, SELL)
    bb.reference, ep.reference = "BB", "EP"
    m.add(bb)
    m.add(ep)
    m.on_bar(bar(WED, 100, 100.5, 99, 99.5), watching={SELL})
    assert bb.decision == HOLD
    m.on_bar(bar(WED + timedelta(minutes=5), 99.5, 100, 99, 99.5), watching={BUY})
    assert bb.decision == WATCHING and ep.decision == HOLD


class IGSender(PretendSender):
    def __init__(self, ig_closed):
        super().__init__()
        self.ig_closed, self.asked = ig_closed, []

    def closed_at_ig(self, reference, kind, price=None):
        self.asked.append((reference, kind))
        return SimpleNamespace(ok=self.ig_closed, what="closed at IG" if self.ig_closed else "still open at IG")


def test_igs_stop_is_passed_to_the_order_sender(S):
    sender = IGSender(True)
    m = TradeManager(S, sender, now=lambda: WED)
    tr = trade(S, BOLLINGER_BOUNCE, BUY)
    m.add(tr)
    for b in bars_from(WED, [(100.5, 101, 100, 100.5), (100.5, 100.5, 95, 96)]):
        m.on_bar(b)
    assert sender.asked == [("REF1", STOPPED_BY_IG)] and sender.closes == [] and not tr.open


def test_live_a_trade_stays_open_until_ig_has_closed_it(S):
    sender = IGSender(False)
    m = TradeManager(S, sender, now=lambda: WED, ig_confirms=True)
    tr = trade(S, BOLLINGER_BOUNCE, BUY)
    m.add(tr)
    for b in bars_from(WED, [(100.5, 101, 100, 100.5), (100.5, 100.5, 95, 96)]):
        m.on_bar(b)
    assert tr.open and sender.asked == [("REF1", STOPPED_BY_IG)]
    m.closed_at_ig("REF1")
    assert not tr.open


def test_only_some_trades_can_be_stepped(S):
    m = TradeManager(S, PretendSender(), now=lambda: WED)
    a, b = trade(S, BREAKOUT, SELL), trade(S, EMA_PULLBACK, SELL)
    a.reference, b.reference = "A", "B"
    m.add(a)
    m.add(b)
    m.on_bar(bar(WED, 100, 100.5, 99, 99.5), only=["B"])
    assert (a.bars, b.bars) == (0, 1)


# ---- live: a close is never recorded unless IG confirms it (owner, 10 November 2026) -------------------

from trade_manager.manager import CLOSE_NOT_DONE, CLOSED_AT_IG  # noqa: E402


class AnswerSender(PretendSender):
    """Answers each close from a script: "refused", "closed", or a gone-at-IG result."""
    def __init__(self, answers):
        super().__init__()
        self.answers = list(answers)

    def close(self, reference, *, half=False, why="", price=None):
        self.closes.append((reference, half, why))
        a = self.answers.pop(0)
        if a == "refused":
            return SimpleNamespace(ok=False, what="close refused",
                                   reasons=["error.service.marketdata.position.notional.details.null.error"])
        if a == "closed":
            return SimpleNamespace(ok=True, what="half closed" if half else "closed", reasons=[])
        return a


def tm_rows(S):
    return [json.loads(x) for x in (S.trade_manager.folder / "GBPUSD" / "decisions.jsonl").read_text().splitlines()]


def test_live_a_close_ig_refuses_leaves_the_trade_open_and_is_tried_again(S):
    clock = {"t": U(2026, 11, 10, 20, 30)}
    sender = AnswerSender(["refused", "closed"])
    m = TradeManager(S, sender, now=lambda: clock["t"], ig_confirms=True)
    tr = trade(S, BOLLINGER_BOUNCE, BUY, t=U(2026, 11, 10, 20, 25), stop="30")
    tr.bars = 1
    m.add(tr)
    m.on_bar(bar(U(2026, 11, 10, 20, 30), 100, 100.5, 99.5, 100))          # 20:30: the forced close
    assert tr.open and tr.state == HOLD and tr.decisions == [] and tr.close_attempts == 1
    (row,) = tm_rows(S)
    assert row["decision"] == CLOSE_NOT_DONE and "notional.details.null" in row["why"] and "stays open" in row["why"]
    clock["t"] = U(2026, 11, 10, 20, 30, 10)                                 # 10 seconds later: not yet again
    m.on_bar(bar(clock["t"], 100, 100, 100, 100))
    assert len(sender.closes) == 1 and tr.open
    clock["t"] = U(2026, 11, 10, 20, 30, 31)                                 # after close_retry_seconds (30)
    m.on_bar(bar(clock["t"], 100, 100, 100, 100))
    assert len(sender.closes) == 2 and not tr.open and tr.state == FORCED_CLOSE
    assert [r["decision"] for r in tm_rows(S)] == [CLOSE_NOT_DONE, FORCED_CLOSE]


def test_live_a_refused_half_close_is_undone_and_tried_again(S):
    clock = {"t": WED}
    sender = AnswerSender(["refused", "closed"])
    half = Over(S, range_trade={"close_percent_at_opposite_band": 50})
    m = TradeManager(half, sender, now=lambda: clock["t"], ig_confirms=True)
    tr = trade(half, RANGE_TRADE, SELL)                          # set to close by half at the opposite band
    tr.bars = 1
    m.add(tr)
    band = (D("110"), D("90"))
    m.on_bar(bar(WED + timedelta(minutes=5), 96, 96, 89, 90), band)
    assert not tr.half_done and tr.half_pips is None and tr.state == HOLD and tr.decisions == []
    clock["t"] = WED + timedelta(minutes=10)
    m.on_bar(bar(clock["t"], 90, 91, 89, 90), band)
    assert tr.half_done and tr.state == HALF_CLOSE and [d.kind for d in tr.decisions] == [HALF_CLOSE]


def test_live_a_trade_ig_already_closed_is_finished_at_igs_level_and_time(S):
    gone = SimpleNamespace(ok=True, what="gone at IG", reference="REF1", level=D("13335.2"),
                           closed_utc=U(2026, 11, 10, 17, 56, 27), reasons=["IG refused the close because it had already closed it"])
    sender = AnswerSender([gone])
    m = TradeManager(S, sender, now=lambda: U(2026, 11, 10, 20, 30), ig_confirms=True)
    tr = plan(S, "REF1", SLOW_GRIND, SELL, U(2026, 11, 10, 15, 19), D("13373.2"), D("13373.0"), D("15"), [])
    tr.bars = 1
    m.add(tr)
    m.on_bar(bar(U(2026, 11, 10, 20, 30), 13346, 13346, 13346, 13346))
    assert not tr.open and tr.state == CLOSED_AT_IG
    d = tr.decisions[-1]
    assert (d.price, d.pips, d.at) == (D("13335.2"), D("37.8"), U(2026, 11, 10, 17, 56, 27))
    assert tr.total_pips() == D("37.8") and tm_rows(S)[-1]["order_sender"] == "gone at IG"


def test_the_regular_check_finishes_a_trade_ig_closed(S):
    m = TradeManager(S, PretendSender(), now=lambda: WED, ig_confirms=True)
    tr = trade(S, EMA_PULLBACK, BUY)
    m.add(tr)
    found = SimpleNamespace(what="gone at IG", reference="REF1", level=tr.fill - D("4"), closed_utc=WED, reasons=["x"])
    assert m.gone_at_ig(found) and not tr.open and tr.total_pips() == D("-4")
    assert not m.gone_at_ig(found)                                           # only once


def test_live_igs_stop_is_recorded_at_igs_level(S):
    class Confirmed(IGSender):
        def closed_at_ig(self, reference, kind, price=None):
            self.asked.append((reference, kind))
            return SimpleNamespace(ok=True, what="closed at IG", level=D("94.0"), closed_utc=WED + timedelta(minutes=7))
    m = TradeManager(S, Confirmed(True), now=lambda: WED, ig_confirms=True)
    tr = trade(S, BOLLINGER_BOUNCE, BUY)                                    # fill 101.5
    m.add(tr)
    for b in bars_from(WED, [(100.5, 101, 100, 100.5), (100.5, 100.5, 95, 96)]):
        m.on_bar(b)
    d = tr.decisions[-1]
    assert not tr.open and (d.kind, d.price, d.pips, d.at) == (STOPPED_BY_IG, D("94.0"), D("-7.5"), WED + timedelta(minutes=7))
    assert tm_rows(S)[-1]["price"] == "94.0"


# ---- the Bollinger bounce's break-even (owner, 13 November 2026) ----------------------------------------------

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


def decisions(S):
    return [json.loads(x) for x in (S.trade_manager.folder / "GBPUSD" / "decisions.jsonl").read_text().splitlines()]


def test_only_the_bounce_trails_and_from_the_settings(S):
    assert trade(S, BOLLINGER_BOUNCE, BUY).trail_from == D("12")
    for strategy in (EMA_PULLBACK, SLOW_GRIND, BREAKOUT, RANGE_TRADE, LEVEL_REVERSAL):
        assert trade(S, strategy, BUY).trail_from is None
    assert trade(Over(S, bounce={"trail_from_pips": D("15")}), BOLLINGER_BOUNCE, BUY).trail_from == D("15")


def test_live_a_refused_trail_move_keeps_the_old_stop_and_is_tried_again_after_the_wait(S):
    clock = {"t": WED}
    sender = MovingSender([False, True])
    m = TradeManager(S, sender, now=lambda: clock["t"], ig_confirms=True)
    for b in bars_from(WED - timedelta(minutes=15), [(100, 100.5, 99.5, 100)] * 3):
        m.candle_finished(b)
    tr = trade(S, BOLLINGER_BOUNCE, SELL)                        # fill 100; stop 6 (the pretend STOP_LOSS_PIPS)
    m.add(tr)
    m.on_bar(bar(WED, 100, 100, 87, 88), finished=True)          # 11.5 up on the buy price: not yet
    assert sender.moves == []
    m.on_bar(bar(WED + timedelta(minutes=5), 88, 88, 86, 87), finished=True)    # 12.5 up: the trail
    assert sender.moves == [("REF1", D("102.1"))] and tr.stop_level is None   # buy highs 102, 101.5, 89.5
    clock["t"] = WED + timedelta(seconds=10)
    m.on_bar(bar(clock["t"], 87, 87, 87, 87))                    # before orders.close_retry_seconds: not tried
    assert len(sender.moves) == 1
    clock["t"] = WED + timedelta(seconds=5 + S.orders.close_retry_seconds)
    m.on_bar(bar(clock["t"], 87, 87, 87, 87))                    # tried again: IG confirms
    assert len(sender.moves) == 2 and tr.stop_level == D("102.1")
    assert [r["decision"] for r in decisions(S)] == [STOP_NOT_MOVED, STOP_MOVED]
    assert "error.service.otc.invalid.stop" in decisions(S)[0]["why"]
    assert sender.alerts.infos and "102.1" in sender.alerts.infos[0]


def test_a_refused_trail_move_leaves_the_trade_to_its_old_stop(S):
    sender = MovingSender([False] * 5)
    m = TradeManager(S, sender, now=lambda: WED, ig_confirms=True)
    for b in bars_from(WED - timedelta(minutes=15), [(100, 100.5, 99.5, 100)] * 3):
        m.candle_finished(b)
    tr = trade(S, BOLLINGER_BOUNCE, SELL)
    m.add(tr)
    m.on_bar(bar(WED, 100, 100, 86, 87), finished=True)
    m.on_bar(bar(WED + timedelta(minutes=5), 87, 102, 87, 101), finished=True)  # buy high 103.5: past the 102.1 asked
    assert tr.stop_level is None and tr.open                    # IG refused it: still the old stop at 106

# ---- live profit-lock chronology: the tick/finished-candle discrepancy, 3 and 10 Dec 2026 ---------------

def _profit_bar(t, tr, o, h, l, c):
    """Build an OHLC bar from closing-side profit pips (one point per pip), with a fixed spread."""
    vals = [tr.fill + D(str(p)) * (1 if tr.direction == BUY else -1) for p in (o, h, l, c)]
    prices = [vals[0], max(vals), min(vals), vals[3]]
    return bar(t, *(v if tr.direction == BUY else v - SPREAD for v in prices))


def _profit_tick(t, tr, pips):
    return _profit_bar(t, tr, pips, pips, pips, pips)


@pytest.mark.parametrize("direction", [BUY, SELL])
@pytest.mark.parametrize("strategy,close_pips", [
    (EMA_PULLBACK, "23.4"), (SLOW_GRIND, "22.1"),
    (EMA_PULLBACK, "19.0"), (SLOW_GRIND, "14.6"),
])
def test_profit_lock_does_not_reuse_the_arming_candles_earlier_prices(S, direction, strategy, close_pips):
    # Synthetic sequences model the reported 3/10 Dec incidents, not reconstructed historical ticks.
    # The price began below +10, then rose past +15 and never revisited +10 before the candle finished.
    s = _with_lock(S, True)
    tr = trade(s, strategy, direction, trend_day="up" if direction == BUY else "down")
    assert tr.lock == (15, 10) and tr.take_profit_pips == 100
    sender = PretendSender()
    m = TradeManager(s, sender, ig_confirms=True)
    m.add(tr)
    start = WED + timedelta(minutes=5)
    peak = max(D("16"), D(close_pips))
    m.on_bar(_profit_tick(WED, tr, 0))
    m.on_bar(_profit_tick(start, tr, 5))
    m.on_bar(_profit_tick(start + timedelta(seconds=30), tr, peak))
    m.on_bar(_profit_tick(start + timedelta(seconds=299), tr, close_pips))
    m.on_bar(_profit_bar(start, tr, 5, peak, 5, close_pips), finished=True)
    assert tr.open and sender.closes == []
    assert tr.best == peak
    # A real later retracement must still lock in the profit.
    (pair,) = m.on_bar(_profit_tick(start + timedelta(minutes=5, seconds=1), tr, 10))
    assert pair[1].kind == CLOSE and pair[1].pips == D("10")
    assert len(sender.closes) == 1 and "profit lock" in sender.closes[0][2]


@pytest.mark.parametrize("direction", [BUY, SELL])
def test_profit_lock_still_closes_on_a_genuine_later_tick_in_the_same_candle(S, direction):
    tr = trade(S, SLOW_GRIND, direction)
    m = TradeManager(S, PretendSender(), ig_confirms=True)
    m.add(tr)
    m.on_bar(_profit_tick(WED, tr, 0))
    m.on_bar(_profit_tick(WED + timedelta(seconds=1), tr, 15))
    (pair,) = m.on_bar(_profit_tick(WED + timedelta(seconds=2), tr, 10))
    assert pair[1].kind == CLOSE and pair[1].pips == D("10")


def test_profit_lock_does_not_read_a_late_older_tick_or_finished_candle(S):
    tr = trade(S, SLOW_GRIND, SELL, trend_day="down")
    m = TradeManager(S, PretendSender(), ig_confirms=True)
    m.add(tr)
    m.on_bar(_profit_tick(WED, tr, 0))
    m.on_bar(_profit_tick(WED + timedelta(minutes=10, seconds=10), tr, 16))
    m.on_bar(_profit_tick(WED + timedelta(minutes=10, seconds=9), tr, 5))
    m.on_bar(_profit_bar(WED + timedelta(minutes=5), tr, 5, 8, 3, 7), finished=True)
    assert tr.open and m.sender.closes == []


def test_profit_lock_armed_by_a_finished_candle_cannot_reuse_prices_inside_it(S):
    tr = trade(S, SLOW_GRIND, SELL, trend_day="down")
    m = TradeManager(S, PretendSender(), ig_confirms=True)
    m.add(tr)
    m.on_bar(_profit_tick(WED, tr, 0))
    start = WED + timedelta(minutes=5)
    m.on_bar(_profit_bar(start, tr, 5, 17, 5, 15), finished=True)
    m.on_bar(_profit_tick(start + timedelta(seconds=10), tr, 5))  # delayed, before the candle ended
    m.on_bar(_profit_bar(start, tr, 5, 17, 5, 15), finished=True)  # duplicate finished candle
    assert tr.open and m.sender.closes == []
    (pair,) = m.on_bar(_profit_tick(start + timedelta(minutes=5), tr, 10))
    assert pair[1].kind == CLOSE


@pytest.mark.parametrize("legacy", [False, True])
def test_profit_lock_arming_time_survives_restart(S, legacy):
    clock = {"t": WED}
    tr = trade(S, SLOW_GRIND, SELL, trend_day="down")
    m = TradeManager(S, PretendSender(), now=lambda: clock["t"], ig_confirms=True)
    m.add(tr)
    m.on_bar(_profit_tick(WED, tr, 0))
    start = WED + timedelta(minutes=5)
    clock["t"] = start + timedelta(seconds=30, milliseconds=123)
    m.on_bar(_profit_tick(clock["t"], tr, 17))
    saved = m.load_state()
    if legacy:
        saved[tr.reference].pop("lock_eligible_from", None)
    clock["t"] += timedelta(seconds=20)
    restored = trade(S, SLOW_GRIND, SELL, trend_day="down")
    again = TradeManager(S, PretendSender(), now=lambda: clock["t"], ig_confirms=True)
    assert again.restore(restored, saved)
    again.add(restored)
    again.on_bar(_profit_bar(start, restored, 5, 17, 5, 16), finished=True)
    assert restored.open and again.sender.closes == []
    (pair,) = again.on_bar(_profit_tick(start + timedelta(minutes=5, seconds=1), restored, 10))
    assert pair[1].kind == CLOSE


@pytest.mark.parametrize("kind", [STOPPED_BY_IG, TAKE_PROFIT_AT_IG])
def test_profit_lock_guard_leaves_ig_stop_and_target_checks_active(S, kind):
    tr = trade(S, SLOW_GRIND, SELL)
    sender = IGSender(True)
    m = TradeManager(S, sender, ig_confirms=True)
    m.add(tr)
    m.on_bar(_profit_tick(WED, tr, 0))
    start = WED + timedelta(minutes=5)
    m.on_bar(_profit_tick(start + timedelta(seconds=10), tr, 15))
    low, high = (-tr.stop_pips, 15) if kind == STOPPED_BY_IG else (5, tr.take_profit_pips)
    (pair,) = m.on_bar(_profit_bar(start, tr, 5, high, low, 15), finished=True)
    assert pair[1].kind == kind and sender.asked == [(tr.reference, kind)]
    assert sender.closes == []
