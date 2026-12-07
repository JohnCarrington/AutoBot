"""Functional: STP structural (owner, 7 December 2026; design revision 3) through the real engine, strategies, order
sender (paper mode, IG never contacted) and trade manager, one recorded 5-minute candle at a time from the week's open
(tests/stp/harness.py replay_day, as trading/replay_check.py), with STP's own published opportunities
(fixtures/stp_structural_20261207/opportunities.json, copied from the live issued.jsonl) served as STP's file would
have served them while they were live. Code checks on named cases only: no totals, no backtest.

  1. STP-GBPUSD-20261207-0900-108 (SELL, zone 13007.6-13018): the confirmed rejection triggers at 09:15 with the bid
     inside the zone: one order, its stop at the zone break plus STP's buffer, its take profit at the extended
     destination, the half at the primary;
  2. STP-GBPUSD-20261203-1000-95 (SELL, zone 12981.2-12991.8): the confirmed rejection triggers at 10:45 at 12977.8,
     below the zone: no order, recorded "outside the entry zone", and no later order from that setup;
  3. STP-GBPUSD-20261207-1000-110 (BUY, zone 12989.3-13000.5), the 11:00 trigger: with an ask of 13000.5 the order is
     sent; with an ask of 13000.6 it is refused (the same bid and zone);
  4. example 1 with the price moving out of the zone between the trigger and the send: nothing is sent;
  5. reconciliation: the bot's trades, the order journal and the trade manager agree in every run;
  6. every other strategy's ideas, decisions and orders are identical with STP structural on and off."""

import json
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

import pytest

from prices.model import parse_iso
from strategies.common import STP_STRUCTURAL
from tests.stp.harness import Over, live_settings, live_store, replay_day

UTC = timezone.utc
FIX = Path(__file__).parent / "fixtures" / "stp_structural_20261207" / "opportunities.json"
OPPS = json.loads(FIX.read_text())


def U(*a):
    return datetime(*a, tzinfo=UTC)


class Served:
    """STP's file as the tracker would have written it at each moment: the named opportunities, each live (Watch &
    Wait) from its creation until STP ended it, written now and marked current, with nothing after the tracker's last
    step for the catch-up to find."""
    def __init__(self, ids, clock):
        self.ids, self.clock = ids, clock

    def version(self):
        return self.clock()

    def state_at(self, t=None):
        now = self.clock()
        live = []
        for i in self.ids:
            o = deepcopy(OPPS[i])
            if parse_iso(o["created_utc"]) <= now < parse_iso(o["_live_until_utc"]):
                live.append(o | {"status": "ACTIVE", "lineage": i, "lineage_created_utc": o["created_utc"]})
        h1 = now.replace(minute=0, second=0, microsecond=0)
        h4 = h1.replace(hour=h1.hour - h1.hour % 4)
        return {"opportunities": live, "written_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "current": True,
                "m5_checked_until": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "validated_h1_end": h1.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "h4_checked_until": h4.strftime("%Y-%m-%dT%H:%M:%SZ")}


def settings(tmp_path, on=True):
    base = live_settings(tmp_path / "env", stp_opportunities=True, stp_bidirectional=True, strategy_stp_structural=on)
    return Over(base, tmp_path / "run")


def run(tmp_path, ids, end, on=True, quote=None, move_at_send=None):
    """The week up to `end` with STP structural on (or off). `quote`: the (bid, ask) the pretend IG gives for STP
    structural's checks; `move_at_send`: the (bid, ask) it gives from the moment the order sender is asked."""
    from trading import engine as eng
    s = settings(tmp_path, on)
    store = live_store(s)
    if not store.read_range("5m", end - timedelta(hours=1), end):
        pytest.skip("the recorded candles are not in this candle store")
    real_place = eng.Trading._place

    def place(self, idea, td):
        if idea.strategy == STP_STRUCTURAL and quote is not None:
            self.sender.quote = lambda: quote
        if idea.strategy == STP_STRUCTURAL and move_at_send is not None:
            sender_place = self.sender.place

            def moved(i, **kw):
                self.sender.quote = lambda: move_at_send
                return sender_place(i, **kw)
            self.sender.place = moved
        return real_place(self, idea, td)

    eng.Trading._place = place
    try:
        holder = {}

        def hook(engine):
            holder["e"] = engine
            if engine.runner.stp_structural_source is not None:
                src = Served(ids, lambda: holder["clock"]())
                engine.runner.stp_structural_source = src
        out = replay_day_with(s, store, end, hook, holder)
    finally:
        eng.Trading._place = real_place
    return s, out


def replay_day_with(s, store, end, hook, holder):
    """tests/stp/harness.py replay_day, with the served STP file given to STP structural (its source and its watcher)."""
    from trading.engine import Trading
    from prices.calendar import MarketHours
    from tests.stp.harness import Alerts, PretendIG
    hours = MarketHours(s.market_hours)
    week_open, week_close = hours.session(end - timedelta(minutes=1))
    clock = {"t": week_open, "processing": week_open}
    holder["clock"] = lambda: clock["processing"]
    engine = Trading(s, store, PretendIG(), Alerts(), trading_on=False, now=lambda: clock["t"], replay_end=week_close)
    hook(engine)
    engine.start(week_open)
    if engine.runner.stp_structural is not None:
        engine.runner.stp_structural.source = engine.runner.stp_structural_source
    for c in store.read_range("5m", week_open, end):
        if c.end > end:
            break
        clock["t"], clock["processing"] = c.start, c.end
        engine.on_candle(c.end)
    return {"engine": engine}


def rows(s, name):
    p = Path(getattr(s, name).folder) / "GBPUSD"
    f = {"records": "paper/decisions.jsonl", "orders": "paper_orders.jsonl", "trade_manager": "decisions.jsonl"}[name]
    path = p / f
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


def stp_orders(s):
    return [r for r in rows(s, "orders") if r.get("strategy") == STP_STRUCTURAL or "stp_key" in r]


# ---- 1. a SELL with the bid inside the zone ------------------------------------------------------------------------

def test_example_1_sell_inside_the_zone_is_sent_with_its_structural_stop_and_targets(tmp_path):
    s, out = run(tmp_path, ["STP-GBPUSD-20261207-0900-108"], U(2026, 12, 7, 9, 30))
    sending = [r for r in rows(s, "orders") if r["event"] == "sending" and r["strategy"] == STP_STRUCTURAL]
    assert len(sending) == 1
    r = sending[0]
    plan = r["recovery"]["stp_plan"]
    assert plan["opportunity"] == "STP-GBPUSD-20261207-0900-108" and plan["zone"] == ["13007.6", "13018"]
    bid = D(r["checked_quote"]["bid"])
    assert D("13007.6") <= bid <= D("13018")                                    # the bid, inside the zone
    assert D(plan["stop_price"]) == D("13021") + D(plan["stop_buffer_pips"])   # zone break + STP's buffer
    assert D(r["stop_distance"]) == D(plan["stop_price"]) - bid
    assert D(r["take_profit_pips"]) == (bid - D("12981.9"))                     # the extended destination
    mt = out["engine"].manager.trades[r["reference"]]
    assert mt.half_at_pips == (mt.fill - D("13000.5"))                          # the half at the primary
    assert mt.break_even_after == mt.half_at_pips                               # intermediate = primary: with it


# ---- 2. a late confirmation below the zone ---------------------------------------------------------------------------

def test_example_3_late_confirmation_outside_the_zone_is_not_sent_or_chased(tmp_path):
    s, out = run(tmp_path, ["STP-GBPUSD-20261203-1000-95"], U(2026, 12, 3, 11, 30))
    refused = [r for r in rows(s, "records") if r.get("kind") == "STP structural refused"]
    first = [r for r in refused if r.get("idea_time", "").startswith("2026-12-03T10:45")]
    assert first and "outside the entry zone 12981.2-12991.8" in first[0]["why"] and "not chased" in first[0]["why"]
    assert stp_orders(s) == []                                                  # nothing sent, then or later
    assert not [t for t in out["engine"].manager.trades.values() if t.strategy == STP_STRUCTURAL]


# ---- 3. a BUY checked on the ask ---------------------------------------------------------------------------------

@pytest.mark.parametrize("ask, sent", [(D("13000.5"), True), (D("13000.6"), False)])
def test_example_2_buy_is_checked_on_the_ask_at_the_zone_top(tmp_path, ask, sent):
    s, out = run(tmp_path, ["STP-GBPUSD-20261207-1000-110"], U(2026, 12, 7, 11, 5), quote=(D("12999.1"), ask))
    sending = [r for r in rows(s, "orders") if r["event"] == "sending" and r["strategy"] == STP_STRUCTURAL]
    assert bool(sending) is sent
    if not sent:
        refused = [r for r in rows(s, "records") if r.get("kind") == "STP structural refused"]
        assert refused and "the ask 13000.6 is outside the entry zone 12989.3-13000.5" in refused[0]["why"]


# ---- 4. price moves out of the zone during the send ------------------------------------------------------------------

def test_price_moving_out_of_the_zone_at_the_send_opens_nothing(tmp_path):
    s, out = run(tmp_path, ["STP-GBPUSD-20261207-0900-108"], U(2026, 12, 7, 9, 30),
                 quote=(D("13009.0"), D("13010.5")), move_at_send=(D("13006.0"), D("13007.5")))
    ev = [r for r in rows(s, "orders") if r.get("strategy") == STP_STRUCTURAL]
    assert [r["event"] for r in ev] == ["safety refused"]
    assert ev[0]["side"] == "bid" and ev[0]["executable_price"] == "13006.0" and ev[0]["entry_zone"] == ["13007.6", "13018"]
    assert not [r for r in rows(s, "orders") if r["event"] == "sending" and r["strategy"] == STP_STRUCTURAL]


# ---- 5. reconciliation -------------------------------------------------------------------------------------------

def test_the_bot_the_journal_and_the_trade_manager_agree(tmp_path):
    s, out = run(tmp_path, ["STP-GBPUSD-20261207-0900-108"], U(2026, 12, 7, 10, 0))
    e = out["engine"]
    opened = [r for r in rows(s, "orders") if r["event"] == "opened" and r["strategy"] == STP_STRUCTURAL]
    assert len(opened) == 1
    ref = opened[0]["reference"]
    t, mt = e.sender.trades[ref], e.manager.trades[ref]
    assert t.recovery["stp_plan"]["key"].startswith("STP-GBPUSD-20261207-0900-108#t")
    assert (t.status == "open") == mt.open
    halves = [r for r in rows(s, "orders") if r["event"] == "half closed" and r["reference"] == ref]
    assert len(halves) == (1 if mt.half_done else 0) and t.half_closed == mt.half_done
    assert not e.sender.unresolved                                              # nothing sent and unaccounted for
    keys = [r.get("stp_key") for r in rows(s, "orders") if r["event"] == "sending" and r.get("stp_key")]
    assert len(keys) == len(set(keys))                                          # one trade per key


# ---- 6. the other strategies are unaffected ------------------------------------------------------------------------

def test_every_other_strategy_is_identical_with_stp_structural_on_and_off(tmp_path):
    end = U(2026, 12, 7, 12, 0)
    ids = ["STP-GBPUSD-20261207-0900-108", "STP-GBPUSD-20261207-1000-110"]
    s_on, out_on = run(tmp_path / "on", ids, end, on=True)
    s_off, out_off = run(tmp_path / "off", ids, end, on=False)
    assert [r for r in rows(s_on, "orders") if r.get("strategy") == STP_STRUCTURAL]     # it did act
    refs = lambda s: {r["reference"] for r in rows(s, "orders") if r.get("strategy") == STP_STRUCTURAL}   # noqa: E731
    on_refs = refs(s_on)
    strip = lambda rs: [{k: v for k, v in r.items() if k not in ("reference", "deal_id", "dealReference", "body")}  # noqa: E731
                        for r in rs if r.get("strategy") != STP_STRUCTURAL and "stp_key" not in r
                        and r.get("reference") not in on_refs]       # its half close and close rows name no strategy
    dec = lambda s, mine: [{k: v for k, v in r.items() if k not in ("reference",)} for r in rows(s, "records")  # noqa: E731
                           if r.get("strategy") != STP_STRUCTURAL and r.get("reference") not in mine]
    assert strip(rows(s_on, "orders")) == strip(rows(s_off, "orders"))
    assert dec(s_on, on_refs) == dec(s_off, set())
    tm = lambda s, mine: [{k: v for k, v in r.items() if k != "reference"} for r in rows(s, "trade_manager")  # noqa: E731
                          if r.get("reference") not in mine]
    assert tm(s_on, on_refs) == tm(s_off, set())
