"""Functional acceptance: STP structural exit corrections (owner, 9 December 2026: D-1 to D-8; design
stp_structural_exit_corrections_design_20261209.md, section 5) on the REAL stored GBPUSD 5-minute candles of
9 December 2026, through the real trade manager with the real settings (the production switches of 8 December plus
STP structural) and each trade's real frozen plan and real fill (the order record of 9 December):

  * the 06:22 SELL AB261209062243-74ba6742: fill 13010.3, stop 14.0 (13024.3 at IG), no extended destination, the
    intermediate = the primary 13000.5;
  * the 07:07 BUY AB261209070745-68dc2060: fill 13008.2, stop 13.8 (12994.4 at IG), primary 13010.9, extended 13035.6.

Each candle is given as one bar (as a replay) or as four prices, its open, high, low and close (as live prices; a
5-minute candle cannot say whether its high or low came first, so the assertions hold for either). A pretend IG holds
the stop and applies IG's minimum stop distance (4.0 pips on 9 December). Code checks on the two named trades only: no
totals, no backtest.

  FAC-1 SELL, C1 on: the bot closes when the bid reaches 13000.5, in the 06:50 candle, at the ask: 13001.7-13002.0;
  FAC-2 BUY, C1 on: the half at 13010.9 in the 07:15 candle, as live; its final target left to IG's limit;
  FAC-3 SELL, C2 on: break-even asked once the bid is half way (13005.4, the 06:35 candle), the stop at 13010.3; the
        trade then ends at its open price (the ask came back to 13010.3 in the 07:10 candle);
  FAC-4 BUY, C3 on: no PROBLEM alert, the stop stepped, break-even complete in the 07:20 candle, one info message;
  FAC-5 a genuine refusal still alerts;
  FAC-6 all three off: the SELL is stopped at 13024.3 (-14.0) in the 07:45 candle, as live; the BUY's break-even
        gives the old "gave up" alerts, as live."""

import json
import tempfile
from datetime import datetime, timedelta, timezone
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from config.settings_loader import load_settings
from prices.store import CandleStore
from strategies.common import BUY, SELL, STP_STRUCTURAL
from tests.functional.test_range_corrections_real_candles import PROD_20261208
from tests.technical.test_trade_manager import Over
from trade_manager.manager import CLOSE, HALF_CLOSE, STOPPED_BY_IG, Bar, TradeManager, plan
from trading.engine import stp_exits

UTC = timezone.utc
FIVE = timedelta(minutes=5)
C1, C2, C3 = "STP_SPREAD_AWARE_EXITS", "STP_SINGLE_TARGET_PROTECTION", "STP_BREAK_EVEN_STEPPING"

SELL_PLAN = {"opportunity": "STP-GBPUSD-20261209-0000-129", "lineage": "STP-GBPUSD-20261209-0000-129", "test": 1,
             "key": "STP-GBPUSD-20261209-0000-129#t1", "type": None, "trade": "SELL", "zone": ["13007", "13018"],
             "zone_break": "13021", "structure_break": "13023.5", "stop_buffer_pips": "3.0", "stop_price": "13024.0",
             "intermediate": "13000.5", "primary": "13000.5", "extended": None, "planned_utc": "2026-12-09T06:22:43Z"}
BUY_PLAN = {"opportunity": "STP-GBPUSD-20261209-0700-134", "lineage": "STP-GBPUSD-20261209-0700-134", "test": 1,
            "key": "STP-GBPUSD-20261209-0700-134#t1", "type": None, "trade": "BUY", "zone": ["13000.5", "13010.5"],
            "zone_break": "12997.5", "structure_break": "12975.4", "stop_buffer_pips": "3.0", "stop_price": "12994.5",
            "intermediate": "13010.9", "primary": "13010.9", "extended": "13035.6",
            "planned_utc": "2026-12-09T07:07:45Z"}


def T(h, mi, s=0):
    return datetime(2026, 12, 9, h, mi, s, tzinfo=UTC)


def settings(tmp: Path, *on: str):
    p = Path(tempfile.mkdtemp()) / "switches.env"
    sw = dict(PROD_20261208) | {"STRATEGY_STP_STRUCTURAL": "on", "STP_OPPORTUNITIES": "on",
                                "STP_BIDIRECTIONAL": "on"} | {k: "on" for k in on}
    p.write_text("".join(f"{k}={v}\n" for k, v in sw.items()))
    base = load_settings(switches_from=p).for_pair("GBPUSD")
    return Over(base, trade_manager={"folder": tmp / "tm"})          # never the live folder


BASE = settings(Path(tempfile.mkdtemp()))
STORE = CandleStore(BASE.candles.folder, BASE.candles.compress_after_days)
pytestmark = pytest.mark.skipif(not STORE.read_range("5m", T(6, 20), T(7, 50)),
                                reason="the real 9 December candles are only on the server")


def candles(start, end):
    return [c for c in STORE.read_range("5m", start, end) if c.start >= start and c.end <= end]


def four(c):
    """A candle as four live prices: open, high, low, close (75 seconds apart)."""
    out = []
    for k, x in enumerate(("open", "high", "low", "close")):
        b, s = getattr(c, f"buy_{x}"), getattr(c, f"sell_{x}")
        out.append(Bar(c.start + timedelta(seconds=75 * k), b, b, b, b, s, s, s, s))
    return out


class IG:
    """A pretend IG for one trade: closes confirmed at the price asked; the stop it holds; its prices (the last bar
    given); IG's 4.0-pip minimum stop distance applied as orders/sender.py does. `refuse`: every allowed level is
    rejected."""
    def __init__(self, direction, stop, gap="4.0"):
        self.d, self.stop, self.gap = direction, D(stop), D(gap)
        self.bid = self.offer = None
        self.closes, self.sent, self.refuse = [], [], False
        self.alerts = SimpleNamespace(problems=[], infos=[])
        self.alerts.problem = lambda key, text: self.alerts.problems.append(text)
        self.alerts.info = lambda text, **kw: self.alerts.infos.append(text)

    def close(self, reference, *, half=False, why="", price=None):
        self.closes.append((half, price))
        return SimpleNamespace(ok=True, what="half closed" if half else "closed", level=price, reasons=[])

    def move_stop(self, reference, level, why="", room_wait=False):
        tenth = D("0.1")
        market = {"ig_bid": self.bid, "ig_offer": self.offer, "ig_min_stop_pips": self.gap}
        sell = self.d == SELL
        if sell:
            floor = self.offer + self.gap
            send = level if level >= floor else (floor / tenth).to_integral_value(ROUND_CEILING) * tenth
            closer = lambda a, b: a < b                                              # noqa: E731
        else:
            ceiling = self.bid - self.gap
            send = level if level <= ceiling else (ceiling / tenth).to_integral_value(ROUND_FLOOR) * tenth
            closer = lambda a, b: a > b                                              # noqa: E731
        if send != self.stop and not closer(send, self.stop):
            reason = f"the nearest level IG allows now, {send}, is not closer than the stop IG has, {self.stop}"
            room = room_wait and send != level and closer(level, self.stop)
            return SimpleNamespace(ok=False, what="waiting for room" if room else "stop not moved", level=send,
                                   reasons=[reason], market=market)
        if self.refuse:
            return SimpleNamespace(ok=False, what="stop not moved", level=send, reasons=["REJECTED"], market=market)
        self.stop = send
        self.sent.append(send)
        return SimpleNamespace(ok=True, what="stop moved", level=send, reasons=[], market=market)


def trade(S, p, fill, stop_pips, opened):
    d = SELL if p["trade"] == "SELL" else BUY
    return plan(S, "REF", STP_STRUCTURAL, d, opened, D(fill), D(fill), D(stop_pips), [], None,
                exits=stp_exits(S, d, D(fill), p))                   # as the engine gives them


def run(S, p, fill, stop_pips, opened, end, live, ig=None, upto=None):
    """The trade through the real trade manager over the real candles from its entry candle. `live`: four prices a
    candle with the pretend IG confirming (ig_confirms); otherwise one bar a candle (a replay). Returns the trade,
    the pretend IG and the start of the candle each decision and stop move was made in."""
    d = SELL if p["trade"] == "SELL" else BUY
    ig = ig or IG(d, (D(fill) + D(stop_pips)) if d == SELL else (D(fill) - D(stop_pips)))
    clock = {"t": opened}
    m = TradeManager(S, ig, now=lambda: clock["t"], ig_confirms=live)
    t = trade(S, p, fill, stop_pips, opened)
    m.add(t)
    seen, moves = [], []
    for c in candles(opened.replace(minute=opened.minute - opened.minute % 5, second=0), end):
        for b in (four(c) if live else [Bar.of(c)]):
            clock["t"] = b.start
            ig.bid, ig.offer = D(b.sell_close), D(b.buy_close)
            n, k = len(t.decisions), len(t.stop_moves)
            m.on_bar(b, finished=not live)
            seen += [(d_, c.start) for d_ in t.decisions[n:]]
            moves += [(x, c.start) for x in t.stop_moves[k:]]
            if not t.open:
                return t, ig, seen, moves
    return t, ig, seen, moves


def sell_run(tmp_path, live, *on, **kw):
    return run(settings(tmp_path, *on), SELL_PLAN, "13010.3", "14.0", T(6, 22, 44), T(8, 0), live, **kw)


def buy_run(tmp_path, live, *on, **kw):
    return run(settings(tmp_path, *on), BUY_PLAN, "13008.2", "13.8", T(7, 7, 45), T(11, 30), live, **kw)


# ---- FAC-1 --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("live", [False, True])
def test_fac1_the_sell_closes_at_the_ask_when_the_bid_reaches_the_primary_in_the_0650_candle(tmp_path, live):
    t, ig, seen, _ = sell_run(tmp_path, live, C1)
    (d, at), = seen
    assert d.kind == CLOSE and at == T(6, 50) and D("13001.7") <= d.price <= D("13002.0")
    assert D("8.3") <= d.pips <= D("8.6") and ig.alerts.problems == []


# ---- FAC-2 --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("live", [False, True])
def test_fac2_the_buy_halves_at_13010_9_in_the_0715_candle_and_leaves_its_final_target_to_ig(tmp_path, live):
    on = buy_run(tmp_path, live, C1)
    off = buy_run(tmp_path / "off", live)
    assert [(d.kind, d.price, at) for d, at in on[2]] == [(d.kind, d.price, at) for d, at in off[2]]
    (d, at), = [x for x in on[2] if x[0].kind == HALF_CLOSE]
    assert at == T(7, 15) and on[0].open                               # the rest still open at 11:30, as live
    if not live:                       # four prices a candle jump from the open to the high: closed at that price
        assert d.price == D("13010.9")


# ---- FAC-3 --------------------------------------------------------------------------------------------------------

def test_fac3_the_sells_break_even_is_set_half_way_and_it_ends_at_its_open_price(tmp_path):
    t, ig, seen, moves = sell_run(tmp_path, False, C2)
    assert t.break_even_after == D("4.9")
    (mv, at), = moves
    assert (D(mv["level"]), at) == (D("13010.3"), T(6, 40))             # asked after the 06:35 candle's 13004.1
    (d, at), = seen
    assert d.kind == STOPPED_BY_IG and d.pips == D("0") and at == T(7, 10)


def test_fac3_live_prices_step_it_inside_igs_minimum_and_complete_it_by_the_0640_candle(tmp_path):
    t, ig, seen, moves = sell_run(tmp_path, True, C2, C3)
    assert ig.sent[-1] == D("13010.3") and moves[0][1] == T(6, 35) and moves[-1][1] <= T(6, 40)
    assert ig.alerts.problems == [] and seen[-1][0].kind == STOPPED_BY_IG and seen[-1][1] == T(7, 10)


# ---- FAC-4 --------------------------------------------------------------------------------------------------------

def test_fac4_the_buys_break_even_steps_quietly_and_completes_in_the_0720_candle(tmp_path):
    t, ig, seen, moves = buy_run(tmp_path, True, C3)
    assert ig.alerts.problems == []
    assert ig.alerts.infos == ["AutoBot: break-even complete: the stop of STP structural buy trade REF is at its open "
                               "price 13008.2 at IG."]
    assert [D(m["level"]) for m, _ in moves] == sorted(D(m["level"]) for m, _ in moves)    # only ever closer
    assert moves[-1][1] == T(7, 20) and D(moves[-1][0]["level"]) == D("13008.2") and len(moves) >= 2
    assert t.open and t.stop_level == D("13008.2")                    # never hit afterwards (bid low 13008.5)


# ---- FAC-5 --------------------------------------------------------------------------------------------------------

def test_fac5_a_genuine_refusal_still_alerts(tmp_path):
    ig = IG(BUY, "12994.4")
    ig.refuse = True
    t, ig, seen, moves = buy_run(tmp_path, True, C3, ig=ig)
    assert ig.alerts.problems and all("in 3 attempts" in x for x in ig.alerts.problems)


# ---- FAC-6 --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("live", [False, True])
def test_fac6_all_off_the_sell_is_stopped_at_13024_3_in_the_0745_candle_as_live(tmp_path, live):
    t, ig, seen, _ = sell_run(tmp_path, live)
    (d, at), = seen
    assert d.kind == STOPPED_BY_IG and at == T(7, 45)
    if not live:                       # four prices a candle jump past the stop; IG filled it at its level
        assert d.pips == D("-14.0")


# ---- FAC-4 and FAC-6 on IG's own quotes of 9 December (the 48 recorded with the BUY's stop moves) ---------------

QUOTES = json.loads((Path(__file__).parent / "fixtures" / "stp_exit_corrections_20261209" /
                     "buy_0707_ig_quotes.json").read_text())["quotes"]


def on_igs_quotes(tmp_path, *on):
    """The BUY just after its half close (07:16:28), run on IG's own recorded quotes at their recorded times."""
    S = settings(tmp_path, *on)
    ig = IG(BUY, "12994.4")
    clock = {"t": T(7, 16, 28)}
    m = TradeManager(S, ig, now=lambda: clock["t"], ig_confirms=True)
    t = trade(S, BUY_PLAN, "13008.2", "13.8", T(7, 7, 45))
    t.half_done, t.half_pips, t.state, t.best = True, D("2.7"), HALF_CLOSE, D("2.7")
    m.add(t)
    for q in QUOTES:
        clock["t"] = datetime.strptime(q["time_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        ig.bid, ig.offer = D(q["bid"]), D(q["offer"])
        m.on_bar(Bar(clock["t"], ig.offer, ig.offer, ig.offer, ig.offer, ig.bid, ig.bid, ig.bid, ig.bid))
    return t, ig


def test_fac4_on_igs_quotes_no_problem_alert_and_break_even_complete_no_later_than_live(tmp_path):
    t, ig = on_igs_quotes(tmp_path, C3)
    assert ig.alerts.problems == [] and len(ig.alerts.infos) == 1 and "break-even complete" in ig.alerts.infos[0]
    assert t.stop_level == D("13008.2") and t.stop_moves[-1]["time_utc"] <= "2026-12-09T07:32:41Z"
    # steps short of break-even at most every 30 seconds: 5 moves sent, against 48 requests live
    assert [(m["time_utc"][11:19], m["level"]) for m in t.stop_moves] == [
        ("07:16:29", "13006.8"), ("07:17:13", "13007.2"), ("07:20:26", "13007.7"), ("07:21:37", "13008.0"),
        ("07:32:41", "13008.2")]


def test_fac6_all_off_on_igs_quotes_the_old_gave_up_alerts_come_back(tmp_path):
    t, ig = on_igs_quotes(tmp_path)
    # exactly the live record of 9 December: the same 8 stop moves at the same times and 11 "gave up" alerts
    assert [(m["time_utc"][11:19], m["level"]) for m in t.stop_moves] == [
        ("07:16:29", "13006.8"), ("07:16:31", "13007.0"), ("07:16:32", "13007.1"), ("07:17:13", "13007.2"),
        ("07:20:26", "13007.7"), ("07:21:37", "13008.0"), ("07:21:39", "13008.1"), ("07:32:41", "13008.2")]
    assert len(ig.alerts.problems) == 11 and all("in 3 attempts" in x for x in ig.alerts.problems)
