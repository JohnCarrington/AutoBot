"""The Bollinger bounce 5m half close at the opposite band (owner, 7 December 2026; live review of 7 December 2026,
trade AB261207094038):
  1. the order sender closes Step 3's bounce (Bollinger bounce 5m) by half, once only, with every execution-integrity
     protection of a part close (IG's confirmation, the rest followed to its new deal ID, an unclear answer settled
     from IG's position, an IG refusal alerted); the hourly-band Bollinger bounce and every other strategy but the
     range trade are still refused;
  2. a half close that is not done undoes only itself in the trade manager: the best pips are kept, break-even
     moves on time, and a full close is never held back by the half close's retry wait.
Contacts nobody."""

from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from config.settings_loader import load_settings
from orders.sender import OrderSender
from strategies.common import (BOLLINGER_BOUNCE, BOLLINGER_BOUNCE_5M, BREAKOUT, EMA_PULLBACK, LEVEL_REVERSAL,
                               RANGE_TRADE, SELL, SLOW_GRIND)
from tests.technical.test_orders import FakeAlerts, Over, PretendIG, closes, events, idea, make, records
from tests.technical.test_trade_manager import CLOSE, HALF_CLOSE, WED, TradeManager, bar, trade

BB = BOLLINGER_BOUNCE_5M


@pytest.fixture
def S(pretend_switches, tmp_path):
    s = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    return Over(s, switches={k: True for k in ("slow_grind", "ema_pullback", "bollinger_bounce", "range_trade",
                                                 "breakout", "level_reversal", "bollinger_bounce_5m")},
                orders={"folder": tmp_path / "orders"}, safety={"folder": tmp_path / "safety"},
                trade_manager={"folder": tmp_path / "tm"})


# ---- 1. the order sender ---------------------------------------------------------------------------------------

def test_the_bounce_5m_closes_by_half_once_and_the_rest_is_followed_to_its_new_deal_id(S):
    sender, ig, *_ = make(S)
    r = sender.place(idea(BB), calendar=[])
    h = sender.close(r.reference, half=True, why="the opposite Bollinger band")
    assert (h.ok, h.what) == (True, "half closed")
    assert closes(ig)[-1][3] == {"dealId": r.deal_id, "direction": "BUY", "orderType": "MARKET", "size": 5.0}
    t = sender.trades[r.reference]
    rest = [p["position"]["dealId"] for p in ig.positions][0]
    assert t.status == "open" and t.size == D("5") and t.half_closed and t.deal_id == rest
    half = [x for x in records(sender) if x["event"] == "half closed"][0]
    assert (half["size"], half["remaining_size"], half["how"]) == ("5.0", "5.0", "confirmed")
    assert [p["position"]["size"] for p in ig.positions] == [5.0]          # the bot and IG agree on the rest


def test_a_second_half_close_is_refused_and_never_sent(S):
    sender, ig, *_ = make(S)
    r = sender.place(idea(BB), calendar=[])
    assert sender.close(r.reference, half=True).ok
    sent = len(closes(ig))
    again = sender.close(r.reference, half=True)
    assert not again.ok and "only once" in again.reasons[0] and len(closes(ig)) == sent
    rest = sender.close(r.reference)                                      # the rest closes in full, at its size
    assert rest.ok and closes(ig)[-1][3]["size"] == 5.0 and ig.positions == []


def test_after_a_restart_the_half_close_is_remembered_and_never_repeated(S):
    sender, ig, *_ = make(S)
    r = sender.place(idea(BB), calendar=[])
    sender.close(r.reference, half=True)
    again = OrderSender(S, ig, FakeAlerts(), now=lambda: WED, sleep=lambda s: None, quote=lambda: (D("13400"), D("13401.5")))
    again.start()
    t = again.trades[r.reference]
    assert t.half_closed and t.size == D("5") and t.status == "open"
    assert not again.close(r.reference, half=True).ok


def test_an_unclear_bounce_half_close_is_settled_from_igs_position_never_sent_again(S):
    sender, ig, *_ = make(S)
    r = sender.place(idea(BB), calendar=[])
    ig.close_answer = "timeout-done"
    h = sender.close(r.reference, half=True)
    assert (h.ok, h.what) == (True, "half closed") and len(closes(ig)) == 1
    assert sender.trades[r.reference].deal_id.startswith("DIREST") and sender.trades[r.reference].size == D("5")


def test_ig_refusing_a_bounce_half_close_keeps_the_whole_trade_and_alerts(S):
    sender, ig, alerts, *_ = make(S)
    r = sender.place(idea(BB), calendar=[])
    ig.close_answer = "reject"
    h = sender.close(r.reference, half=True)
    t = sender.trades[r.reference]
    assert h.what == "close refused" and t.size == D("10") and not t.half_closed and t.status == "open"
    assert alerts.sent[-1][0] == f"close-refused-{r.deal_id}" and "close refused" in events(sender)


@pytest.mark.parametrize("strategy", (BOLLINGER_BOUNCE, BREAKOUT, EMA_PULLBACK, SLOW_GRIND, LEVEL_REVERSAL))
def test_every_other_strategys_authorised_half_close_is_sent_once(S, strategy):
    """Specification v1.15 section 6 (before: refused by the sender's strategy-name list)."""
    sender, ig, *_ = make(S)
    r = sender.place(idea(strategy), calendar=[])
    c = sender.close(r.reference, half=True)
    assert c.ok and len(closes(ig)) == 1 and sender.trades[r.reference].size == D("5")


def test_the_range_trade_still_closes_by_half_once(S):
    sender, ig, *_ = make(S)
    r = sender.place(idea(RANGE_TRADE), calendar=[])
    assert sender.close(r.reference, half=True).ok and not sender.close(r.reference, half=True).ok


# ---- 2. the trade manager --------------------------------------------------------------------------------------

class ScriptedSender:
    """Answers half closes from a script (True: IG confirms; False: not done), full closes and stop moves with yes."""
    def __init__(self, half_answers=()):
        self.half_answers, self.closes, self.moves = list(half_answers), [], []

    def close(self, reference, *, half=False, why="", price=None):
        self.closes.append((reference, half, why))
        if half:
            ok = self.half_answers.pop(0) if self.half_answers else True
            return SimpleNamespace(ok=ok, what="half closed" if ok else "refused", level=price,
                                   reasons=[] if ok else ["IG did not confirm it"])
        return SimpleNamespace(ok=True, what="closed", level=price, reasons=[])

    def move_stop(self, reference, level, why=""):
        self.moves.append((reference, level))
        return SimpleNamespace(ok=True, what="stop moved", reasons=[])


BAND = (D("110"), D("95"))                                   # a sell at 100 reaches the lower band at 95


def live(S, sender, clock):
    m = TradeManager(S, sender, now=lambda: clock["t"], ig_confirms=True)
    tr = trade(S, BB, SELL)                                  # fill 100; closes on the buy price (sell + 1.5)
    m.add(tr)
    m.on_bar(bar(WED, 100, 100.5, 99.5, 100), BAND)          # the entry bar
    return m, tr


def test_a_refused_half_close_keeps_the_best_pips(S):
    clock = {"t": WED}
    sender = ScriptedSender([False])
    m, tr = live(S, sender, clock)
    clock["t"] = WED + timedelta(seconds=10)
    m.on_bar(bar(WED, 99, 99, 93, 94), BAND)                 # the band: half close refused; 100 - 94.5 = 5.5 up
    assert tr.best == D("5.5") and not tr.half_done and tr.half_pips is None
    clock["t"] = WED + timedelta(seconds=20)                 # inside the half close's retry wait
    m.on_bar(bar(WED, 94, 94, 92, 92.5), BAND)               # 100 - 93.5 = 6.5 up
    assert tr.best == D("6.5") and [c for c in sender.closes if c[1]] == [("REF1", True, "the opposite Bollinger band")]


def test_break_even_moves_on_time_while_the_half_close_keeps_failing(S):
    clock = {"t": WED}
    sender = ScriptedSender([False, False, False])
    m, tr = live(S, sender, clock)
    for k, row in enumerate([(99, 99, 93, 94), (94, 94, 92, 92.5), (92.5, 93, 92, 92.5)], start=1):
        clock["t"] = WED + timedelta(seconds=10 * k)
        m.on_bar(bar(WED, *row), BAND)
    assert sender.moves == [("REF1", D("100"))] and tr.stop_level == D("100")    # break-even from 6 up
    assert tr.open and not tr.half_done


def test_the_half_close_is_tried_again_only_after_the_wait_and_then_done_once(S):
    clock = {"t": WED}
    sender = ScriptedSender([False, True])
    m, tr = live(S, sender, clock)
    clock["t"] = WED + timedelta(seconds=10)
    m.on_bar(bar(WED, 99, 99, 93, 94), BAND)                 # refused
    clock["t"] = WED + timedelta(seconds=20)
    m.on_bar(bar(WED, 94, 94, 93, 94), BAND)                 # still waiting: not sent
    clock["t"] = WED + timedelta(seconds=10 + S.orders.close_retry_seconds)
    m.on_bar(bar(WED, 94, 94, 93, 94), BAND)                 # tried again: done
    clock["t"] += timedelta(seconds=10)
    m.on_bar(bar(WED, 94, 94, 92, 93), BAND)                 # the band again: never a second half close
    assert [c[1] for c in sender.closes] == [True, True] and tr.half_done and tr.half_share == D("0.5")
    rows = [r["decision"] for r in m_rows(S)]
    assert rows.count("close not done") == 1 and rows.count(HALF_CLOSE) == 1


def test_a_full_close_is_never_held_back_by_a_failed_half_close(S):
    clock = {"t": WED}
    sender = ScriptedSender([False])
    m, tr = live(S, sender, clock)
    clock["t"] = WED + timedelta(seconds=10)
    m.on_bar(bar(WED, 99, 99, 93, 94), BAND)                 # half close refused: its retry wait starts
    clock["t"] = WED + timedelta(seconds=15)                 # still inside that wait
    m.on_bar(bar(tr.close_at, 94, 94, 93.5, 94), BAND)       # the scheduled close is due
    assert sender.closes[-1] == ("REF1", False, tr.close_why) and not tr.open
    last = tr.decisions[-1]
    assert last.kind == "forced close" and last.part == D(1)  # the whole trade: no half was closed


def test_after_a_confirmed_half_close_the_rest_and_the_records_add_up(S):
    clock = {"t": WED}
    sender = ScriptedSender([True])
    m, tr = live(S, sender, clock)
    clock["t"] = WED + timedelta(seconds=10)
    m.on_bar(bar(WED, 99, 99, 93, 94), BAND)                 # half closed at the band: 95 + 1.5 = 96.5, 3.5 up
    assert tr.half_done and tr.half_pips == D("3.5")
    clock["t"] += timedelta(seconds=10)
    m.close_now("REF1", D("92"), "test close", WED)          # the rest, 8 up
    assert not tr.open and tr.decisions[-1].part == D("0.5")
    assert tr.total_pips() == D("5.75")                       # half 3.5 and half 8


def m_rows(S):
    import json
    return [json.loads(x) for x in (S.trade_manager.folder / "GBPUSD" / "decisions.jsonl").read_text().splitlines()]
