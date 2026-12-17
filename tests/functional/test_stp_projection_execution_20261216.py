"""STP projection techniques, trade execution (owner, 16 December 2026: design stp_projection_functional_design_step1
_20261216.md revision 2, 082760d; decisions A, C (C4-b) and H). Functional: through the real engine, order sender and
trade manager, with a pretend IG (nothing contacts IG).

One STP structural BUY's whole life with STP_PROJECTED_INTERMEDIATE on: it opens; a third closes at the projected
intermediate and the stop goes to break-even; an hourly close 3 pips beyond the projected intermediate moves the stop to
it less STP's stop buffer (a wick does not); the service restarts; a third closes at the primary; IG's take profit at the
extended destination closes the rest; the trade is booked once, each part at its own level and the share IG closed.
With STP_TDST_STOP on too, the stake is the constant-money-risk one (C4-b): the parts are thirds of it, and the trade is
booked in pounds at it."""

import json
from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from config.settings_loader import load_settings
from orders.sender import PART_CLOSED
from strategies.common import BUY, STP_STRUCTURAL
from tests.technical import test_trading as tt
from tests.technical.test_orders import Over
from tests.technical.test_stp_structural_20261207 import KeepsIG

WED = tt.WED
PI = "projected intermediate"
ON = ("slow_grind", "ema_pullback", "bollinger_bounce", "range_trade", "breakout", "level_reversal",
      "bollinger_bounce_5m", "stp_structural", "stp_opportunities", "stp_bidirectional", "stp_projected_intermediate")
PLAN = {"opportunity": "STP-T-2", "lineage": "STP-T-2", "test": 1, "key": "STP-T-2#t1",
        "type": "countertrend reversal", "trade": "BUY", "zone": ["13395", "13405"], "zone_break": "13392",
        "structure_break": "13350", "stop_buffer_pips": "4", "stop_price": "13388", "intermediate": "13408",
        "primary": "13420", "extended": "13440", "planned_utc": "2026-11-04T10:00:00Z",
        "r1": {"candidates": [{"price": "13410", "class": "Moderate"}], "pi_share": "0.3333", "primary_share": "0.3333",
               "stop_buffer": "4"}}
FILL = D("13400.5")                         # the pretend IG's fill: PI +9.5, primary +19.5, extended +39.5


@pytest.fixture
def S(pretend_switches, tmp_path):
    s = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    return Over(s, switches={k: True for k in ON} | {"trading": True},
                orders={"folder": tmp_path / "orders"}, trade_manager={"folder": tmp_path / "tm"},
                safety={"folder": tmp_path / "safety"}, records={"folder": tmp_path / "records"},
                trading={"pause_file": tmp_path / "control" / "pause_new_trades"},
                dashboard={"status_folder": tmp_path / "status"})


class PartIG(KeepsIG):
    """The pretend IG with its stop and limit on the position, confirming a bot's close at the level asked for, and
    keeping sizes to two decimals."""
    def __init__(self):
        super().__init__(available=95000.0)
        self.close_level, self.min_stop = None, 0.0

    def request(self, method, path, version, body=None, *, what, headers=None):
        r = super().request(method, path, version, body, what=what, headers=headers)
        if method == "POST" and path == "/positions/otc" and (headers or {}).get("_method") == "DELETE":
            ref = r.body["dealReference"]
            if self.confirms.get(ref, {}).get("dealStatus") == "ACCEPTED":
                self.confirms[ref] |= {"level": float(self.close_level), "profit": None}
        return r

    def _close(self, body):
        super()._close(body)
        for p in self.positions:
            p["position"]["size"] = round(p["position"]["size"], 2)


class Hours:
    """The candle store's hourly candles (the rest is not read here)."""
    def __init__(self):
        self.h = []

    def read_range(self, tf, a, b):
        return [c for c in self.h if a <= c.start < b] if tf == "1h" else []


def hour(start, close, low=None, high=None):
    x = D(str(close))
    return SimpleNamespace(start=start, end=start + timedelta(hours=1), sell_close=x, buy_close=x + D("1.5"),
                           sell_low=D(str(low or close)), sell_high=D(str(high or close)))


def bar(k, o, h, l, c):
    return tt.candle(WED + timedelta(minutes=5 * k), o, h, l, c)


def stp_idea(t, plan):
    i = tt.idea(STP_STRUCTURAL, t, BUY, "13400")
    i.context = {"stp_plan": dict(plan), "stop_price": D(plan["stop_price"])}
    return i


def engine(S, monkeypatch, candles, ideas, ig, clock, plan, store):
    from strategies.stp_structural import strategy as stp
    monkeypatch.setattr(stp, "entry_check", lambda *a, **k: SimpleNamespace(ok=True, plan=dict(plan), steps=[], reasons=[]))
    monkeypatch.setattr(stp, "structural_break", lambda *a, **k: None)      # STP's own breaks are not this test's
    e, ig, tracker, clock, quote = tt.make(S, monkeypatch, candles, ideas, trading_on=True, ig=ig, clock=clock)
    e.store = store
    quote["q"] = (D("13399.0"), D("13400.5"))               # the ask inside the zone
    return e, quote


def feed(e, ig, clock, quote, candles, level=None):
    for c in candles:
        clock["t"] = c.end
        quote["q"] = (c.sell_close, c.buy_close)
        ig.close_level = level
        e.on_candle(c.end)
        e.on_price(SimpleNamespace(time=c.end, sell=c.sell_close, buy=c.buy_close))


def rows(S, name):
    f = (S.records.folder if name == "trades" else S.orders.folder) / "GBPUSD" / f"{name}.jsonl"
    return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []


def the_day(S, monkeypatch, plan=PLAN, s=None):
    s = s or S
    ig, clock, store = PartIG(), {"t": WED}, Hours()
    before = [bar(0, 13399, 13401, 13398, 13399),           # the idea; opened at its close (fill 13400.5)
              bar(1, 13401, 13411, 13400, 13410)]           # the bid 13411: the PI 13410 reached
    e, quote = engine(s, monkeypatch, before, {before[0].start: [stp_idea(before[0].start, plan)]}, ig, clock, plan,
                      store)
    e.start(WED)
    feed(e, ig, clock, quote, before[:1])
    feed(e, ig, clock, quote, before[1:], level=D("13410"))
    (ref,) = [r for r, t in e.sender.trades.items() if t.strategy == STP_STRUCTURAL]
    first = e.manager.trades[ref]
    out = SimpleNamespace(ref=ref, first=first, ig=ig, after_pi=dict(first.parts_done), moves=[])
    out.moves.append(first.stop_level)                      # break-even
    # the 10:00 hour: a wick to 13420, closing 13412 (2 beyond): nothing; the 11:00 hour closes 13413.5: the stop moves
    store.h = [hour(WED, 13412, high=13420)]
    mid = [bar(11, 13410, 13412, 13409, 13411)]             # the candle ending 11:00
    feed(e, ig, clock, quote, mid)
    out.moves.append(first.stop_level)
    store.h.append(hour(WED + timedelta(hours=1), 13413.5))
    late = [bar(23, 13411, 13414, 13410, 13413)]            # the candle ending 12:00
    feed(e, ig, clock, quote, late)
    out.moves.append(first.stop_level)
    # the service restarts
    after = [bar(24, 13413, 13421, 13412, 13419),           # the bid 13421: the primary 13420, a third closed
             bar(25, 13419, 13430, 13415, 13428),
             bar(26, 13428, 13441, 13427, 13439)]           # IG's take profit 13440 closes the rest
    clock["t"] = late[-1].end
    again, quote = engine(s, monkeypatch, after, {}, ig, clock, plan, store)
    again.start(late[-1].end)
    out.rest = again.manager.trades[ref]
    out.restored = dict(out.rest.parts_done)
    out.protect = dict(out.rest.protect or {})
    feed(again, ig, clock, quote, after[:1], level=D("13420"))
    feed(again, ig, clock, quote, after[1:2])
    (pos,) = ig.positions
    ig.system_close(pos["position"]["dealId"], 13440.0, "2026-11-04T12:14:10", stop=float(pos["position"]["stopLevel"]),
                    limit=13440.0)
    feed(again, ig, clock, quote, after[2:])
    out.e, out.trades, out.orders = again, rows(s, "trades"), rows(s, "orders")
    return out


def test_thirds_through_the_engine_each_part_once_protection_restart_and_the_booking(S, monkeypatch):
    d = the_day(S, monkeypatch)
    assert d.after_pi[PI]["price"] == "13410.0" and d.after_pi[PI]["share"] == "0.333"
    assert d.moves[0] == FILL                                      # break-even after the PI part
    assert d.moves[1] == FILL                                      # the wick and a close 2 beyond: no move
    assert d.moves[2] == D("13406")                                # the PI less the stop buffer
    assert set(d.restored) == {PI} and d.protect.get("done") is True
    parts = [r for r in d.orders if r["event"] == PART_CLOSED]
    assert [(r["step"], r["size"], r["remaining_size"]) for r in parts] == [(PI, "3.33", "6.67"),
                                                                          ("primary", "3.33", "3.34")]
    assert not [r for r in d.orders if r["event"] == "half closed"]
    assert not d.rest.open and d.rest.decisions[-1].kind == "take profit hit at IG"
    mine = [r for r in d.trades if r["reference"] == d.ref]
    assert [r["event"] for r in mine] == ["opened", "closed"]                # booked once
    closed = mine[-1]
    assert [(p["step"], D(p["price"]), D(p["pips"]), D(p["share"])) for p in closed["parts"]] == [
        (PI, D("13410"), D("9.5"), D("0.333")), ("primary", D("13420"), D("19.5"), D("0.333"))]
    assert D(closed["rest"]["pips"]) == D("39.5") and D(closed["rest"]["share"]) == D("0.334")
    want = D("9.5") * D("0.333") + D("19.5") * D("0.333") + D("39.5") * D("0.334")
    assert D(closed["pips"]) == want
    assert D(closed["gbp"]) == (want * 10).quantize(D("0.01"))
    each = sum(D(p["gbp"]) for p in closed["parts"]) + D(closed["rest"]["gbp"])       # each rounded to the penny
    assert abs(each - D(closed["gbp"])) <= D("0.02")
    assert closed["half_close"]["price"] == closed["parts"][0]["price"]       # the dashboard's "half closed" flag
    assert d.e.alerts.sent == []


def test_with_the_tdst_stop_the_stake_is_constant_risk_and_the_parts_and_booking_use_it(S, monkeypatch):
    s = Over(S, switches={k: True for k in ON} | {"trading": True, "stp_tdst_stop": True})
    plan = dict(PLAN, zone_break="13389.5", stop_price="13385.5",      # beyond the TDST: 15 pips from the ask 13400.5
                r2={"tdst": "13390", "timeframe": "1h", "published_zone_break": "13398.5",
                    "stop_price_switch_off": "13394.5", "reward_to_risk": "1.3"})       # 6 pips from the ask
    d = the_day(S, monkeypatch, plan, s)
    (sending,) = [r for r in d.orders if r["event"] == "sending"]
    assert sending["body"]["size"] == 4.0 and sending["body"]["stopDistance"] == 15.0
    parts = [r for r in d.orders if r["event"] == PART_CLOSED]
    assert [(r["step"], r["size"], r["remaining_size"]) for r in parts] == [(PI, "1.33", "2.67"),
                                                                          ("primary", "1.33", "1.34")]
    (opened,) = [r for r in d.trades if r["event"] == "opened" and r["reference"] == d.ref]
    assert D(opened["size_gbp_per_pip"]) == D("4.00") and opened["stp"]["r2"]["stake_gbp_per_pip"] == "4.00"
    (closed,) = [r for r in d.trades if r["event"] == "closed" and r["reference"] == d.ref]
    want = D("9.5") * D("0.3325") + D("19.5") * D("0.3325") + D("39.5") * D("0.335")
    assert D(closed["pips"]) == want and D(closed["gbp"]) == (want * 4).quantize(D("0.01"))
