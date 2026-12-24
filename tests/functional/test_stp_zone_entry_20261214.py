"""STP_STRUCTURAL_ZONE_ENTRY (owner, 14 December 2026: authorisation to build the executor redesign; defect register
autobot_reports 5fbe2ee). Functional tests of trading/stp_zone_entry.py through the REAL order sender (paper mode: the
safety rules, the zone re-check on its own quote, the one-trade-per-key rule, the order journal), the real trade
manager and the real records, with Trading's own _opened and _paused, on deterministic synthetic ticks and a scripted
STP file. Nothing contacts the broker; every file goes to a temporary folder.

Mandatory cases of the brief (section 10): the 9 December 07:07 inheritance (R1, R2); narrow and zero-width zones;
rapid traversal; ticks within the same second; multiple visits; continuous residence; failed validation then a valid
entry; zone amendments; overlapping and opposing recommendations; restart in every material lifecycle state; broker
rejection and unresolved orders; exact target attainment and 0.1-3 pip near misses (with STP_EXACT_DESTINATION);
analyser independence; no silent decision; the old watcher path not built."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from prices.model import Candle, Tick
from strategies.common import STP_STRUCTURAL
from tests.stp.harness import Alerts, Over, PretendIG, live_settings
from trading import stp_zone_entry as ze

UTC = timezone.utc
T0 = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)          # Tuesday, 10:00 UK: inside trading hours


def U(h, m=0, s=0, ms=0):
    return T0.replace(hour=h, minute=m, second=s, microsecond=ms * 1000)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


# ---- a candle store, an STP file, an engine around the real sender, manager and records ----------------------------

def c5(start, price, spread="1.5"):
    p, sp = D(str(price)), D(spread)
    return Candle("5m", start, start + timedelta(minutes=5), p + sp, p + 1 + sp, p - 1 + sp, p + sp, p, p + 1, p - 1, p)


class Store:
    """Quiet candles (far from every zone used here) for STP's stop buffer, the D-25 count and the catch-up."""
    def __init__(self, until, price="13100"):
        five, t = [], until - timedelta(hours=30)
        while t < until:
            five.append(c5(t, price))
            t += timedelta(minutes=5)
        self.c = {"5m": five}
        for tf, hrs in (("1h", 1), ("4h", 4)):
            g = {}
            for c in five:
                g.setdefault(c.start.replace(minute=0, hour=c.start.hour - c.start.hour % hrs), []).append(c)
            self.c[tf] = [Candle(tf, k, k + timedelta(hours=hrs), v[0].buy_open, max(x.buy_high for x in v),
                                 min(x.buy_low for x in v), v[-1].buy_close, v[0].sell_open,
                                 max(x.sell_high for x in v), min(x.sell_low for x in v), v[-1].sell_close)
                          for k, v in sorted(g.items())]

    def read_range(self, tf, a, b):
        return [c for c in self.c[tf] if a <= c.start < b]

    def days(self, tf):
        return sorted({c.start.date() for c in self.c[tf]})

    def read_day(self, tf, day):
        return [c for c in self.c[tf] if c.start.date() == day]

    def newest(self, tf):
        return self.c[tf][-1]


def opp(oid, trade, low, high, created, *, lineage=None, lineage_created=None, status="ACTIVE", primary=None, cls="Major"):
    sell = trade == "SELL"
    low, high = D(str(low)), D(str(high))
    zb = high + 3 if sell else low - 3
    primary = D(str(primary)) if primary is not None else (low - 20 if sell else high + 20)
    return {"id": oid, "trade": trade, "status": status, "created_utc": iso(created), "lineage": lineage or oid,
            "lineage_created_utc": iso(lineage_created or created), "opportunity": "corrective reversal",
            "entry_zone": {"low": str(low), "high": str(high), "class": cls, "levels": []},
            "invalidation": {"zone_break_close": str(zb), "structure_break_close": str(zb + (20 if sell else -20)),
                             "destination_first_applies": True},
            "destinations": {"intermediate": None, "extended": None,
                             "primary": {"price": str(primary), "zone": {"low": str(primary - 5 if sell else primary),
                                                                        "high": str(primary if sell else primary + 5)}}},
            "tests": {"events": [], "through_utc": None}}


class File:
    """STP's current.json as the executor reads it (FileSource.current): written now and current, as the tracker's run
    after each finished 5-minute candle leaves it."""
    def __init__(self, clock):
        self.clock, self.opps, self.recent, self.current_flag = clock, [], [], True

    def current(self):
        now = self.clock.t
        h1 = now.replace(minute=0, second=0, microsecond=0)
        return {"opportunities": json.loads(json.dumps(self.opps)), "recent": list(self.recent),
                "written_utc": iso(now), "current": self.current_flag, "not_current_reasons": [],
                "m5_checked_until": iso(now.replace(minute=now.minute - now.minute % 5, second=0, microsecond=0)),
                "validated_h1_end": iso(h1), "h4_checked_until": iso(h1.replace(hour=h1.hour - h1.hour % 4))}

    def end(self, oid, status="COMPLETED", why="price reached the primary destination"):
        self.opps = [o for o in self.opps if o["id"] != oid]
        self.recent.insert(0, {"id": oid, "status": status, "why": why, "ended_utc": iso(self.clock.t)})


class Clock:
    def __init__(self, t):
        self.t = t


def make_settings(tmp, **sw):
    base = live_settings(tmp / "env", stp_opportunities=True, stp_bidirectional=True, strategy_stp_structural=True,
                         stp_structural_zone_entry=True, **sw)
    return Over(base, tmp / "run")


class Engine:
    """The parts of trading/engine.py Trading that STP zone entry uses, around the real order sender (paper), trade
    manager and records; Trading's own _opened and _paused."""
    from trading.engine import Trading as _T
    _opened = _T._opened
    _paused = _T._paused
    _operational_pma = _T._operational_pma              # _opened reads it (7fd5056); no recorder here: False
    _prospective_later = _T._prospective_later          # _opened queues the prospective record (f70476e); no
    _prospective_flush = _T._prospective_flush          # recorder here, so prospective.on is false and nothing is queued

    def __init__(self, s, store, clock, src):
        from orders.sender import OrderSender
        from records.book import Book
        from trade_manager.manager import TradeManager
        self.s, self.store, self.clock = s, store, clock
        self.now = lambda: clock.t
        self.alerts = Alerts()
        self.calendar = []
        self.q = None
        self.sender = OrderSender(s, PretendIG(), self.alerts, now=self.now, quote=lambda: self.q, paper=True)
        self.manager = TradeManager(s, self.sender, now=self.now, ig_confirms=False)
        self.book = Book(s, paper=True)
        self.meta, self.opened, self.trading_on, self.replay, self.context_source = {}, [], False, False, None
        self.tracker = SimpleNamespace(machine=None)
        self._was_paused = None
        self._prospective_queue, self._prospective_depth = [], 0
        self.sender.start()
        self.zone_entry = ze.ZoneEntry(self, src)
        self.zone_entry.start(clock.t)

    def tick(self, t, bid, ask=None):
        bid = D(str(bid))
        ask = D(str(ask)) if ask is not None else bid + D("1.5")
        self.clock.t = t
        self.q = (bid, ask)
        self.zone_entry.on_tick(Tick(t, buy=ask, sell=bid))


@pytest.fixture
def world(tmp_path):
    def make(t0=U(10), store_until=None, **sw):
        clock = Clock(t0)
        s = make_settings(tmp_path, **sw)
        store = Store(store_until or t0.replace(minute=0))
        src = File(clock)
        return SimpleNamespace(s=s, clock=clock, store=store, src=src,
                               engine=lambda: Engine(s, store, clock, src))
    return make


def orders(s):
    p = Path(s.orders.folder) / "GBPUSD" / "paper_orders.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def sent(s):
    return [r for r in orders(s) if r.get("event") == "sending" or r.get("kind") == "sending" or "body" in r]


def opened(s):
    return [r for r in orders(s) if (r.get("event") or r.get("kind") or r.get("what")) == "opened"
            or r.get("result") == "opened"]


def decisions(s):
    p = Path(s.records.folder) / "GBPUSD" / "paper" / "decisions.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def zone_events(s, oid=None):
    return [d for d in decisions(s) if d["kind"] == ze.KIND and (oid is None or d.get("opportunity") == oid)]


def trades(e):
    return [t for t in e.sender.trades.values()]


def close_all(e):
    for t in e.sender.trades.values():
        t.status = "closed"


# ---- the basics: executable side, both edges, never outside --------------------------------------------------------

def test_a_sell_opens_when_the_bid_is_inside_and_binds_the_recommendation(world):
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    e.tick(U(10, 0, 1), "13051.0")                             # bid 0.1 above the zone
    assert trades(e) == []
    e.tick(U(10, 0, 2), "13050.0")                             # bid at the top edge: inside
    [t] = trades(e)
    plan = t.recovery["stp_plan"]
    assert (t.direction, plan["opportunity"], plan["trade"], plan["version"], plan["key"]) == \
        ("sell", "STP-S1", "SELL", 1, "STP-S1#t1")
    assert plan["zone"] == ["13040", "13050"] and plan["entry"] == "zone entry"
    assert t.level == D("13050.0")                              # the paper fill: the bid quoted


def test_a_buy_is_judged_on_the_ask_not_the_bid(world):
    w = world()
    w.src.opps = [opp("STP-B1", "BUY", 13000, 13010, U(9))]
    e = w.engine()
    e.tick(U(10, 0, 1), "13009.0", "13010.5")                  # bid inside, ask 0.5 above: no
    assert trades(e) == []
    e.tick(U(10, 0, 2), "13008.5", "13010.0")                  # ask at the top edge
    [t] = trades(e)
    assert t.direction == "buy" and t.level == D("13010.0") and t.recovery["stp_plan"]["opportunity"] == "STP-B1"


def test_the_low_edge_counts_and_below_it_never_opens(world):
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    e.tick(U(10, 0, 1), "13039.9")
    assert trades(e) == []
    e.tick(U(10, 0, 2), "13040.0")
    assert len(trades(e)) == 1


# ---- R1/R2: the 9 December 07:07 case (mandatory regression) --------------------------------------------------------

def test_0707_a_sell_recommendation_never_makes_a_buy_and_nothing_counts_before_publication(world):
    """9 Dec 2026: SELL 133 (zone 13000.5-13010.5) live 06:00:06-06:45; BUY 134 with the IDENTICAL zone published
    07:00:07; live, a BUY setup started at 133's zone at 06:40 was credited to 134 and opened 07:07:43. Here: while
    only SELL 133 is live, no BUY whatever the ask; 133's own SELL is its own (bid inside); after 133 ends and before
    134 is published nothing; a tick stamped before 07:00:07 never counts for 134; the first tick after publication
    with the ask inside opens a BUY bound to 134 and to nothing else (the owner's default: already inside at
    publication = eligible on the first fresh post-publication tick)."""
    w = world(t0=U(6, 40), store_until=U(6))
    w.src.opps = [opp("STP-GBPUSD-20261209-0600-133", "SELL", "13000.5", "13010.5", U(6, 0, 6))]
    e = w.engine()
    e.tick(U(6, 40, 1), "13012.0", "13006.0")                   # ask inside the zone, bid above: no BUY, no SELL
    assert trades(e) == []
    e.tick(U(6, 40, 2), "13004.0", "13005.5")                   # the bid inside 133: 133's own SELL
    [s133] = trades(e)
    assert (s133.direction, s133.recovery["stp_plan"]["opportunity"]) == ("sell", "STP-GBPUSD-20261209-0600-133")
    w.clock.t = U(6, 45)
    w.src.end("STP-GBPUSD-20261209-0600-133")
    close_all(e)
    e.tick(U(6, 59, 59), "13005.0", "13006.5")                  # nothing live: nothing
    w.src.opps = [opp("STP-GBPUSD-20261209-0700-134", "BUY", "13000.5", "13010.5", U(7, 0, 7))]
    e.tick(U(7, 0, 6), "13005.0", "13006.5")                    # read now, but stamped before publication: not used
    assert len(trades(e)) == 1
    e.tick(U(7, 0, 8), "13005.0", "13006.5")                    # first post-publication tick, ask inside
    b = [t for t in trades(e) if t.direction == "buy"]
    assert len(b) == 1
    plan = b[0].recovery["stp_plan"]
    assert plan["opportunity"] == "STP-GBPUSD-20261209-0700-134" and plan["trade"] == "BUY"
    assert plan["key"] == "STP-GBPUSD-20261209-0700-134#t1" and plan["eligible_tick_utc"] >= "2026-12-15T07:00:07"


def test_eligibility_is_never_inherited_between_recommendations_with_identical_edges(world):
    """Two BUY recommendations with identical edges, different IDs and lineages: each binds only to itself; the
    oldest lineage first; the other's visit is its own (not consumed by the first)."""
    w = world()
    w.src.opps = [opp("STP-OLD", "BUY", 13000, 13010, U(8)), opp("STP-NEW", "BUY", 13000, 13010, U(9))]
    e = w.engine()
    e.tick(U(10, 0, 1), "13004.0", "13005.5")
    [t] = trades(e)
    assert t.recovery["stp_plan"]["opportunity"] == "STP-OLD"
    close_all(e)
    e.tick(U(10, 0, 2), "13004.0", "13005.5")                   # OLD's visit used; NEW's is its own
    assert [x.recovery["stp_plan"]["opportunity"] for x in trades(e)] == ["STP-OLD", "STP-NEW"]


# ---- narrow and zero-width zones; rapid traversal; the same second ----------------------------------------------

def test_a_zero_width_zone_opens_only_on_its_exact_price(world):
    """Live 11 Dec: STP-GBPUSD-20261211-0100-147 SELL 12917.3-12917.3. The executor never widens it."""
    w = world()
    w.src.opps = [opp("STP-Z", "SELL", "12917.3", "12917.3", U(9))]
    e = w.engine()
    for k, bid in enumerate(["12917.4", "12917.2", "12917.5", "12917.1"]):    # around it, never on it
        e.tick(U(10, 0, 1, 100 * k), bid)
    assert trades(e) == []
    e.tick(U(10, 0, 2), "12917.3")
    assert len(trades(e)) == 1


def test_a_narrow_zone_crossed_between_two_ticks_is_not_entered(world):
    """0.8-pip SELL zone 12917.3-12918.1 (live 11 Dec, 148/149): the bid jumps 12916.9 -> 12918.5 in one tick."""
    w = world()
    w.src.opps = [opp("STP-N", "SELL", "12917.3", "12918.1", U(9))]
    e = w.engine()
    e.tick(U(10, 0, 1, 0), "12916.9")
    e.tick(U(10, 0, 1, 40), "12918.5")
    e.tick(U(10, 0, 1, 80), "12919.2")
    assert trades(e) == []


def test_a_rapid_traversal_opens_on_the_one_tick_inside(world):
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13042, U(9))]
    e = w.engine()
    for k, bid in enumerate(["13036.0", "13041.0", "13047.0"]):     # through a 2-pip zone in 3 ticks, 20 ms apart
        e.tick(U(10, 0, 1, 20 * k), bid)
    [t] = trades(e)
    assert t.recovery["stp_plan"]["eligible_bid"] == "13041.0"


def test_ticks_within_the_same_second_are_each_evaluated(world):
    """Not once-a-second samples (defect register D10): the first tick of the second is just outside, the second,
    in the same second, inside."""
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    e.tick(U(10, 0, 1, 100), "13050.1")
    e.tick(U(10, 0, 1, 600), "13049.9")
    [t] = trades(e)
    assert t.recovery["stp_plan"]["eligible_tick_utc"] == "2026-12-15T10:00:01.600Z"


# ---- visits ---------------------------------------------------------------------------------------------------

def test_continuous_residence_makes_one_order(world):
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    for k in range(200):
        e.tick(U(10, 0, 1) + timedelta(milliseconds=250 * k), str(D("13045") + D(k % 7) / 10))
    assert len(trades(e)) == 1 and len(sent(w.s)) == 1


def test_a_closed_trade_makes_no_new_entry_in_the_same_visit_but_a_new_visit_does(world):
    w = world()
    o = opp("STP-S1", "SELL", 13040, 13050, U(9))
    w.src.opps = [o]
    e = w.engine()
    e.tick(U(10, 0, 1), "13045")
    close_all(e)                                                 # stopped, still in the zone
    e.tick(U(10, 20), "13046")                                   # same visit (D-25 test 1): nothing
    e.tick(U(10, 40), "13030")                                   # out
    e.tick(U(10, 50), "13044")                                   # back within the same hour: still test 1
    assert len(trades(e)) == 1
    states = [d["event"] for d in zone_events(w.s, "STP-S1")]
    assert ze.CONSUMED in states and ze.REVISIT in states
    # the planner's D-25 count: hour 10 a test, hour 11 wholly clear (re-armed): a new visit from 12:00
    o["tests"] = {"events": [[iso(U(10)), "test"], [iso(U(11)), "rearm"]], "through_utc": iso(U(12))}
    w.src.opps = [o]
    e.tick(U(12, 5), "13043")
    keys = [t.recovery["stp_plan"]["key"] for t in trades(e)]
    assert keys == ["STP-S1#t1", "STP-S1#t2"]


def test_a_visit_is_the_lineage_s_a_successor_does_not_reopen_its_predecessor_s_visit(world):
    w = world()
    w.src.opps = [opp("STP-A", "SELL", 13040, 13050, U(8))]
    e = w.engine()
    e.tick(U(10, 0, 1), "13045")
    close_all(e)
    w.src.opps = [opp("STP-A2", "SELL", 13041, 13051, U(10, 5), lineage="STP-A", lineage_created=U(8))]
    w.src.end("STP-A", "SUPERSEDED", "superseded")
    w.src.opps = [opp("STP-A2", "SELL", 13041, 13051, U(10, 5), lineage="STP-A", lineage_created=U(8))]
    e.tick(U(10, 6), "13045")
    assert len(trades(e)) == 1                                   # same lineage, same visit: STP-A#t1 used


# ---- failed validation then a valid entry (D4) ------------------------------------------------------------------

def test_a_temporary_refusal_does_not_use_the_visit(world, tmp_path):
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    pause = Path(w.s.trading.pause_file)
    pause.parent.mkdir(parents=True, exist_ok=True)
    pause.write_text("")
    e.tick(U(10, 0, 1), "13045")                                 # inside, paused: refused (recorded), not used
    e.tick(U(10, 0, 2), "13045.2")
    assert trades(e) == [] and len(sent(w.s)) == 0
    refusals = [d for d in zone_events(w.s, "STP-S1") if d["event"] == ze.REFUSED]
    assert len(refusals) == 1                                     # recorded once, not once per tick
    pause.unlink()
    e.tick(U(10, 0, 3), "13045.4")
    assert len(trades(e)) == 1


def test_outside_trading_hours_then_the_first_permissible_tick(world):
    w = world(t0=U(5, 50), store_until=U(5))
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(4))]
    e = w.engine()
    e.tick(U(5, 59, 59), "13045")                                # 05:59:59 UK: before 06:00
    assert trades(e) == []
    e.tick(U(6, 0, 0), "13045")
    assert len(trades(e)) == 1


def test_a_same_direction_position_is_a_temporary_refusal(world):
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(8)), opp("STP-S2", "SELL", 13060, 13070, U(9))]
    e = w.engine()
    e.tick(U(10, 0, 1), "13045")
    e.tick(U(10, 3), "13065")                                     # S2 inside, S1's SELL still open: one each way
    assert len(trades(e)) == 1
    assert any(d["event"] == ze.REFUSED and "each way" in d["why"] for d in zone_events(w.s, "STP-S2"))
    close_all(e)
    e.tick(U(10, 4), "13065")
    assert [t.recovery["stp_plan"]["opportunity"] for t in trades(e)] == ["STP-S1", "STP-S2"]


def test_a_stale_stp_file_is_a_temporary_refusal(world):
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    w.src.current_flag = False
    e.tick(U(10, 0, 1), "13045")
    assert trades(e) == []
    w.src.current_flag = True
    e.tick(U(10, 0, 2), "13045")
    assert len(trades(e)) == 1


# ---- broker rejection and unresolved orders -------------------------------------------------------------------

def test_a_broker_rejection_is_retried_no_sooner_than_the_retry_interval(world):
    from orders.sender import Result
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    real = e.sender.place
    calls = []

    def reject_once(idea, **kw):
        calls.append(idea.time)
        if len(calls) == 1:
            return Result(False, "refused", "REF1", reasons=["IG refused it: MARKET_CLOSED_WITH_EDITS (retry)"])
        return real(idea, **kw)
    e.sender.place = reject_once
    e.tick(U(10, 0, 1), "13045")
    e.tick(U(10, 0, 5), "13045")                                  # within close_retry_seconds: not sent again
    e.tick(U(10, 0, 30), "13045")                                 # 29 s: not yet
    assert len(calls) == 1 and trades(e) == []
    e.tick(U(10, 0, 31) + timedelta(milliseconds=1), "13045")
    assert len(calls) == 2 and len(trades(e)) == 1


def test_an_unclear_order_is_never_sent_again_and_survives_a_restart(world):
    """An order sent and not settled (unclear, not found) keeps its key: the visit is pending/consumed, never resent."""
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    from orders.sender import Result

    def unclear(idea, **kw):
        """As the sender leaves an order whose answer never came: its "sending" row written, still unresolved."""
        ref = "AB-UNCLEAR"
        row = {"reference": ref, "strategy": STP_STRUCTURAL, "direction": idea.direction, "size": "1",
               "stop_pips": "10", "stop_distance": "10", "take_profit_pips": None, "idea_time": iso(idea.time),
               "idea_price": str(idea.entry_price), "recovery": {"stp_plan": idea.context["stp_plan"]},
               "stp_key": idea.context["stp_plan"]["key"]}
        e.sender._record("sending", **row)
        e.sender.unresolved[ref] = e.sender._pending_of(row | {"time_utc": iso(e.now())})
        return Result(False, "unclear", ref, reasons=["no clear answer from IG"])
    e.sender.place = unclear
    e.tick(U(10, 0, 1), "13045")
    e.tick(U(10, 0, 40), "13045")
    assert [d["event"] for d in zone_events(w.s, "STP-S1")][-1] == ze.PENDING
    e2 = w.engine()                                               # restart: the journal still has it unsettled
    calls = []
    e2.sender.place = lambda idea, **kw: calls.append(idea) or Result(False, "x")
    e2.tick(U(10, 2), "13045")
    assert calls == []


# ---- zone amendments (R6) ---------------------------------------------------------------------------------------

def test_an_amendment_keeps_the_id_and_updates_eligibility_at_once(world):
    w = world()
    o = opp("STP-R", "BUY", "13010.9", "13021.2", U(9))
    w.src.opps = [o]
    e = w.engine()
    e.tick(U(10, 0, 1), "13025.0", "13026.5")                      # outside
    o["entry_zone"]["low"], o["entry_zone"]["high"] = "13012.6", "13021.1"   # STP revises the edges, same ID
    w.src.opps = [o]
    e.tick(U(10, 0, 2), "13010.0", "13011.5")                      # inside the OLD zone, outside the new: no
    assert trades(e) == []
    e.tick(U(10, 0, 3), "13012.0", "13013.5")                      # inside the new zone
    [t] = trades(e)
    plan = t.recovery["stp_plan"]
    assert plan["opportunity"] == "STP-R" and plan["version"] == 2 and plan["zone"] == ["13012.6", "13021.1"]
    am = [d for d in zone_events(w.s, "STP-R") if d["event"] == "amended"]
    assert am and am[0]["zone_from"] == ["13010.9", "13021.2"] and am[0]["zone_to"] == ["13012.6", "13021.1"]


# ---- overlapping and opposing recommendations ---------------------------------------------------------------

def test_overlapping_same_direction_binds_the_recommendation_whose_zone_holds_the_price(world):
    """D1: SELL A (older lineage) 13050-13060, SELL B (newer) 13040-13050. The bid 13046 is inside B only: B binds."""
    w = world()
    w.src.opps = [opp("STP-A", "SELL", 13050, 13060, U(8), lineage_created=U(1)), opp("STP-B", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    e.tick(U(10, 0, 1), "13046")
    [t] = trades(e)
    assert t.recovery["stp_plan"]["opportunity"] == "STP-B"


def test_both_zones_holding_the_price_the_oldest_lineage_binds(world):
    w = world()
    w.src.opps = [opp("STP-B", "SELL", 13040, 13050, U(9)), opp("STP-A", "SELL", 13045, 13060, U(8), lineage_created=U(1))]
    e = w.engine()
    e.tick(U(10, 0, 1), "13047")
    [t] = trades(e)
    assert t.recovery["stp_plan"]["opportunity"] == "STP-A"


def test_opposing_overlapping_recommendations_suspend_entry_until_resolved(world):
    """9 Dec: SELL 129 and BUY 130 both 13007-13018."""
    w = world()
    w.src.opps = [opp("STP-129", "SELL", 13007, 13018, U(9)), opp("STP-130", "BUY", 13007, 13018, U(9))]
    e = w.engine()
    e.tick(U(10, 0, 1), "13010", "13011.5")
    assert trades(e) == []
    assert any(d["event"] == ze.SUSPENDED for d in zone_events(w.s, "STP-130"))
    w.src.end("STP-129")
    e.tick(U(10, 0, 2), "13010", "13011.5")
    [t] = trades(e)
    assert t.direction == "buy" and t.recovery["stp_plan"]["opportunity"] == "STP-130"


def test_opposite_recommendations_that_do_not_overlap_trade_independently(world):
    w = world()
    w.src.opps = [opp("STP-S", "SELL", 13060, 13070, U(9), primary=12900),
                  opp("STP-B", "BUY", 13000, 13010, U(9), primary=13200)]
    e = w.engine()
    e.tick(U(10, 0, 1), "13005", "13006.5")
    e.tick(U(10, 0, 2), "13065", "13066.5")
    assert sorted(t.direction for t in trades(e)) == ["buy", "sell"]


def test_overlapping_opposite_zones_suspend_only_when_both_are_eligible_at_the_tick(world):
    """Owner, 14 December 2026 (review of f5a12c8): suspension needs BOTH directions eligible at the same tick, each on
    its own executable price. SELL 13010-13020 and BUY 13000-13012 overlap at 13010-13012. Bid 13015 / ask 13016.5:
    only the SELL's price is inside its zone, so the SELL trades (f5a12c8 suspended it for the overlap alone)."""
    w = world()
    w.src.opps = [opp("STP-S", "SELL", 13010, 13020, U(9)), opp("STP-B", "BUY", 13000, 13012, U(9))]
    e = w.engine()
    e.tick(U(10, 0, 1), "13015", "13016.5")
    [t] = trades(e)
    assert t.direction == "sell" and t.recovery["stp_plan"]["opportunity"] == "STP-S"
    assert not any(d["event"] == ze.SUSPENDED for d in zone_events(w.s))


def test_identical_opposite_zones_the_spread_decides_which_side_is_eligible(world):
    """SELL and BUY both 13007-13018 (9 Dec 129/130). Bid 13017.5 / ask 13019: the ask is above the BUY zone, only the
    SELL is eligible: it trades. Later bid 13005.5 / ask 13007: the bid is below the SELL zone, only the BUY is
    eligible: it trades."""
    w = world()
    w.src.opps = [opp("STP-129", "SELL", 13007, 13018, U(9), primary=12900),
                  opp("STP-130", "BUY", 13007, 13018, U(9), primary=13200)]
    e = w.engine()
    e.tick(U(10, 0, 1), "13017.5", "13019")
    [t] = trades(e)
    assert t.direction == "sell" and t.recovery["stp_plan"]["opportunity"] == "STP-129"
    close_all(e)
    e.tick(U(10, 0, 2), "13005.5", "13007")
    assert sorted((t.direction, t.recovery["stp_plan"]["opportunity"]) for t in trades(e)) == [
        ("buy", "STP-130"), ("sell", "STP-129")]
    assert not any(d["event"] == ze.SUSPENDED for d in zone_events(w.s))


def test_both_eligible_suspends_both_and_entry_follows_when_one_side_leaves(world):
    """Both executable prices inside their zones at one tick: neither trades and both are recorded suspended (once).
    The next tick has the ask above the BUY zone: only the SELL is eligible, and it trades at once."""
    w = world()
    w.src.opps = [opp("STP-S", "SELL", 13007, 13018, U(9), primary=12900),
                  opp("STP-B", "BUY", 13007, 13018, U(9), primary=13200)]
    e = w.engine()
    for sec in range(1, 6):
        e.tick(U(10, 0, sec), "13010", "13011.5")
    assert trades(e) == []
    for oid in ("STP-S", "STP-B"):
        assert sum(d["event"] == ze.SUSPENDED for d in zone_events(w.s, oid)) == 1
    e.tick(U(10, 0, 6), "13017.8", "13019.3")
    [t] = trades(e)
    assert t.direction == "sell" and t.recovery["stp_plan"]["opportunity"] == "STP-S"


def test_an_opposite_recommendation_whose_visit_is_consumed_is_not_eligible_and_does_not_suspend(world):
    """The SELL traded this visit (key used); with it closed, the BUY at a price inside both zones is the only
    eligible side: it trades. A used visit is not eligible, so it suspends nothing."""
    w = world()
    w.src.opps = [opp("STP-S", "SELL", 13007, 13018, U(9), primary=12900),
                  opp("STP-B", "BUY", 13007, 13018, U(9), primary=13200)]
    e = w.engine()
    e.tick(U(10, 0, 1), "13017.5", "13019")
    close_all(e)
    e.tick(U(10, 0, 2), "13010", "13011.5")
    assert sorted(t.direction for t in trades(e)) == ["buy", "sell"]
    assert any(d["event"] == ze.CONSUMED for d in zone_events(w.s, "STP-S"))


def test_an_opposite_recommendation_waiting_for_a_broker_retry_is_still_eligible_and_suspends(world):
    """A temporary refusal leaves a recommendation eligible: a SELL whose order the broker refused (retry pending) and a
    BUY inside its zone at the same tick: suspended, no BUY."""
    from orders.sender import Result
    w = world()
    w.src.opps = [opp("STP-S", "SELL", 13007, 13018, U(9), primary=12900)]
    e = w.engine()
    real = e.sender.place
    e.sender.place = lambda idea, **kw: Result(False, "refused", "REF1", reasons=["IG refused it (test)"])
    e.tick(U(10, 0, 1), "13010", "13011.5")
    e.sender.place = real
    w.src.opps.append(opp("STP-B", "BUY", 13007, 13018, U(9), primary=13200))
    e.tick(U(10, 0, 5), "13010", "13011.5")
    assert trades(e) == []
    assert any(d["event"] == ze.SUSPENDED for d in zone_events(w.s, "STP-B"))


def test_an_opposite_recommendation_that_fails_stp_s_own_checks_does_not_suspend_a_valid_one(world):
    """OD-Z5 (owner, 14 December 2026): each recommendation's own validity is checked BEFORE the conflict. SELL
    13007-13018 (primary 12995) and BUY 13007-13018. Earlier in the forming candle the bid reached 12990, past the
    SELL's primary: by STP's catch-up the SELL has ended, so at bid 13010 / ask 13011.5 only the BUY is eligible and it
    trades (a068678 suspended it)."""
    w = world()
    w.src.opps = [opp("STP-S", "SELL", 13007, 13018, U(9), primary=12995),
                  opp("STP-B", "BUY", 13007, 13018, U(9), primary=13200)]
    e = w.engine()
    e.tick(U(10, 0, 1), "12990", "12991.5")
    e.tick(U(10, 0, 2), "13010", "13011.5")
    [t] = trades(e)
    assert t.direction == "buy" and t.recovery["stp_plan"]["opportunity"] == "STP-B"
    assert any("primary destination" in d["why"] for d in zone_events(w.s, "STP-S") if d["event"] == ze.REFUSED)
    assert not any(d["event"] == ze.SUSPENDED for d in zone_events(w.s))


def test_an_exhausted_opposite_recommendation_does_not_suspend_a_valid_one(world, monkeypatch):
    """The SELL is refused by the Bollinger extreme exception on this tick: not eligible, so the BUY trades. When the
    exception no longer holds, both are eligible and both suspend."""
    import strategies.stp_structural.extremes as ex
    w = world()
    w.src.opps = [opp("STP-S", "SELL", 13007, 13018, U(9), primary=12900),
                  opp("STP-B", "BUY", 13007, 13018, U(9), primary=13200)]
    e = w.engine()
    monkeypatch.setattr(ex, "extreme_exception", lambda s, st, d, t, n: "exhaustion evident (test)" if d == "sell" else None)
    e.tick(U(10, 0, 1), "13010", "13011.5")
    [t] = trades(e)
    assert t.direction == "buy"
    assert any("Bollinger extreme exception" in d["why"] for d in zone_events(w.s, "STP-S") if d["event"] == ze.REFUSED)


def test_a_stale_stp_file_suspends_nothing_and_opens_nothing(world):
    """A stale file makes every recommendation ineligible: no suspension is recorded, no order is sent."""
    w = world()
    w.src.opps = [opp("STP-S", "SELL", 13007, 13018, U(9), primary=12900),
                  opp("STP-B", "BUY", 13007, 13018, U(9), primary=13200)]
    w.src.current_flag = False
    e = w.engine()
    e.tick(U(10, 0, 1), "13010", "13011.5")
    assert trades(e) == []
    assert not any(d["event"] == ze.SUSPENDED for d in zone_events(w.s))
    assert all(any("STP not current" in d["why"] for d in zone_events(w.s, oid) if d["event"] == ze.REFUSED)
               for oid in ("STP-S", "STP-B"))


def test_a_destination_passed_earlier_in_the_forming_candle_ends_the_recommendation_before_its_zone(world):
    """STP's catch-up on the candle built from every tick: SELL 13060-13070, primary 13040; the bid at 13005 earlier in
    the same 5-minute candle passed the primary, so at 13065 there is no entry (STP's destination-first rule)."""
    w = world()
    w.src.opps = [opp("STP-S", "SELL", 13060, 13070, U(9))]
    e = w.engine()
    e.tick(U(10, 0, 1), "13005", "13006.5")
    e.tick(U(10, 0, 2), "13065", "13066.5")
    assert trades(e) == []
    assert any("primary destination" in d["why"] for d in zone_events(w.s, "STP-S") if d["event"] == ze.REFUSED)


def test_broken_and_ended_recommendations_authorise_nothing(world):
    w = world()
    w.src.opps = [opp("STP-X", "SELL", 13040, 13050, U(9), status="BROKEN")]
    e = w.engine()
    e.tick(U(10, 0, 1), "13045")
    w.src.end("STP-X", "INVALIDATED", "confirmed break held")
    e.tick(U(10, 0, 2), "13045")
    assert trades(e) == []
    ev = [d["event"] for d in zone_events(w.s, "STP-X")]
    assert ze.SUSPENDED in ev and ze.ENDED in ev


# ---- restart in every material lifecycle state (R8) --------------------------------------------------------------

def test_restart_published_first_seen_is_kept(world):
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    first = e.zone_entry.book["STP-S1"]["first_seen_utc"]
    w.clock.t = U(10, 30)
    e2 = w.engine()
    assert e2.zone_entry.book["STP-S1"]["first_seen_utc"] == first


def test_restart_new_recommendation_counts_from_the_restart_not_before(world):
    w = world()
    e = w.engine()
    w.clock.t = U(10, 30)
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(10, 0, 5))]       # published while the bot was down
    e2 = w.engine()
    assert e2.zone_entry.book["STP-S1"]["first_seen_utc"].startswith("2026-12-15T10:30:00")
    e2.tick(U(10, 30, 1), "13045")                                   # a live tick after the restart
    assert len(trades(e2)) == 1


def test_restart_awaiting_and_refused_states_need_a_live_tick(world):
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    w.src.current_flag = False
    e.tick(U(10, 0, 1), "13045")                                     # refused (STP not current)
    w.src.current_flag = True
    e2 = w.engine()                                                   # restart: nothing sent at start-up
    assert trades(e2) == [] and len(sent(w.s)) == 0
    e2.tick(U(10, 0, 9), "13045")
    assert len(trades(e2)) == 1


def test_restart_with_the_position_open_or_the_visit_consumed_makes_no_new_entry(world):
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    e.tick(U(10, 0, 1), "13045")
    e2 = w.engine()                                                   # restart with the position open
    e2.tick(U(10, 1), "13045")
    assert len(trades(e2)) == 1 and [d["event"] for d in zone_events(w.s, "STP-S1")][-1] == ze.OPEN
    ref = next(iter(e2.sender.trades))
    e2.sender._record("closed", reference=ref, level="13040", closed_utc=iso(U(10, 2)), reason="test")
    e3 = w.engine()                                                   # restart after it closed: consumed
    e3.tick(U(10, 3), "13045")
    assert len([t for t in e3.sender.trades.values()]) == 1
    assert [d["event"] for d in zone_events(w.s, "STP-S1")][-1] == ze.CONSUMED


def test_restart_after_the_recommendation_ended(world):
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    w.engine()
    w.src.end("STP-S1", "COMPLETED")
    e2 = w.engine()
    assert e2.zone_entry.book["STP-S1"]["ended"] == "COMPLETED"
    e2.tick(U(10, 1), "13045")
    assert trades(e2) == []


def test_a_damaged_state_file_counts_everything_from_now(world):
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    e.zone_entry.path.write_text("{not json")
    w.clock.t = U(10, 10)
    e2 = w.engine()
    assert e2.zone_entry.book["STP-S1"]["first_seen_utc"].startswith("2026-12-15T10:10")


# ---- exact target attainment and near misses (D6, STP_EXACT_DESTINATION) -------------------------------------------

@pytest.mark.parametrize("exact,short,opens", [(True, "2.5", True), (True, "0.1", True), (True, "0", False),
                                               (False, "2.5", False), (False, "3.1", True)])
def test_a_near_miss_of_the_primary_earlier_in_the_candle(world, exact, short, opens):
    """SELL zone 13040-13050, primary 13020. Earlier in the same 5-minute candle the bid went to 13020 + short; with
    STP_EXACT_DESTINATION a near miss (0.1-3.0) does not end it, the primary itself does; off, within 3 pips does."""
    w = world(stp_exact_destination=exact)
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9), primary=13020)]
    e = w.engine()
    e.tick(U(10, 0, 1), str(D("13020") + D(short)))
    e.tick(U(10, 0, 2), "13045")
    assert (len(trades(e)) == 1) is opens


# ---- independence, records, the old path ------------------------------------------------------------------------

def test_the_market_analyser_s_admission_is_never_consulted(world, monkeypatch):
    import strategies.common as common

    def boom(*a, **k):
        raise AssertionError("allowed() must not be called by STP zone entry")
    monkeypatch.setattr(common, "allowed", boom)
    monkeypatch.setattr(common, "regime_admission", boom)
    w = world(regime_admission=True, market_context=True)
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    e.tick(U(10, 0, 1), "13045")
    assert len(trades(e)) == 1


def test_every_state_change_is_recorded_and_nothing_once_per_tick(world):
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    for k in range(50):
        e.tick(U(10, 0, 1) + timedelta(milliseconds=100 * k), "13060")      # waiting, 50 ticks
    e.tick(U(10, 0, 7), "13045")
    ev = [d["event"] for d in zone_events(w.s, "STP-S1")]
    assert ev[:2] == [ze.PUBLISHED, ze.AWAITING] and ev.count(ze.AWAITING) == 1
    assert ze.INSIDE in ev and ev[-1] == ze.OPEN
    idea = [d for d in decisions(w.s) if d["kind"] == "idea" and d.get("zone_entry")]
    assert idea and idea[0]["opportunity"] == "STP-S1" and idea[0]["stp_key"] == "STP-S1#t1"


def test_the_bollinger_extreme_hook_is_consulted_and_its_refusal_is_temporary(world, monkeypatch):
    import strategies.stp_structural.extremes as ex
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    monkeypatch.setattr(ex, "extreme_exception", lambda *a: "exhaustion evident (test)")
    e.tick(U(10, 0, 1), "13045")
    assert trades(e) == []
    assert any("Bollinger extreme exception" in d["why"] for d in zone_events(w.s, "STP-S1") if d["event"] == ze.REFUSED)
    monkeypatch.setattr(ex, "extreme_exception", lambda *a: None)
    e.tick(U(10, 0, 2), "13045")
    assert len(trades(e)) == 1


def test_a_problem_stops_only_the_zone_entry_with_an_alert(world, monkeypatch):
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    monkeypatch.setattr(e.zone_entry, "_sync", lambda *a: 1 / 0)
    e.tick(U(10, 0, 1), "13045")
    assert e.zone_entry.disabled and e.alerts.sent and e.alerts.sent[0][0] == "stp-zone-entry-stopped"


def test_switch_on_the_watcher_is_not_built_and_the_engine_takes_every_tick(tmp_path):
    """On: the zone entry is built and the runner's STP structural rejection watcher is not (no candle idea, no
    per-candle "fired"); off: exactly as before; a candle replay never builds the zone entry. On the recorded candles
    of 11 December (read only)."""
    from tests.stp.harness import live_store
    from trading.engine import Trading
    t = datetime(2026, 12, 11, 10, tzinfo=UTC)
    s = make_settings(tmp_path)
    store = live_store(s)
    if not store.read_range("5m", t - timedelta(hours=1), t):
        pytest.skip("the recorded candles are not in this candle store")
    eng = Trading(s, store, PretendIG(), Alerts(), trading_on=False, now=lambda: t)
    eng.tracker.week_open = eng2_open = datetime(2026, 12, 6, 22, tzinfo=UTC)
    eng.runner._fresh()
    eng.runner._new_week()                                  # where the runner builds its strategies for the week
    assert eng.zone_entry is not None and eng.runner.stp_structural is None
    s2 = Over(live_settings(tmp_path / "env2", stp_opportunities=True, stp_bidirectional=True,
                            strategy_stp_structural=True), tmp_path / "run2")
    eng2 = Trading(s2, live_store(s2), PretendIG(), Alerts(), trading_on=False, now=lambda: t)
    eng2.tracker.week_open = eng2_open
    eng2.runner._fresh()
    eng2.runner._new_week()
    assert eng2.zone_entry is None and eng2.runner.stp_structural is not None       # off: exactly as before
    eng3 = Trading(s, store, PretendIG(), Alerts(), trading_on=False, now=lambda: t, replay_end=t)
    assert eng3.zone_entry is None                                                     # never in a candle replay


def test_the_price_service_hands_every_tick_to_the_engine_when_only_zone_entry_is_on():
    from prices.service import _tick_hook
    feed = SimpleNamespace(on_each_tick=None)
    got = []
    eng = SimpleNamespace(ticks=None, zone_entry=object(), on_tick=lambda t: got.append(t))
    _tick_hook({"engine": eng}, feed, Alerts())
    feed.on_each_tick("t1")
    assert got == ["t1"]
    feed2 = SimpleNamespace(on_each_tick=None)
    _tick_hook({"engine": SimpleNamespace(ticks=None, zone_entry=None)}, feed2, Alerts())
    assert feed2.on_each_tick is None


def test_restart_while_suspended_by_an_opposite_recommendation(world):
    """Suspension is worked out afresh on every tick from STP's file: after a restart it holds while the conflict
    does, and ends with it."""
    w = world()
    w.src.opps = [opp("STP-129", "SELL", 13007, 13018, U(9)), opp("STP-130", "BUY", 13007, 13018, U(9))]
    e = w.engine()
    e.tick(U(10, 0, 1), "13010", "13011.5")
    e2 = w.engine()
    e2.tick(U(10, 0, 5), "13010", "13011.5")
    assert trades(e2) == []
    w.src.end("STP-130", "INVALIDATED", "test")
    e2.tick(U(10, 0, 6), "13010", "13011.5")
    [t] = trades(e2)
    assert t.direction == "sell" and t.recovery["stp_plan"]["opportunity"] == "STP-129"


def test_restart_with_a_refused_order_waiting_for_its_retry(world):
    """The retry time of a refused submission is kept across a restart (never sooner than close_retry_seconds)."""
    from orders.sender import Result
    w = world()
    w.src.opps = [opp("STP-S1", "SELL", 13040, 13050, U(9))]
    e = w.engine()
    e.sender.place = lambda idea, **kw: Result(False, "refused", "REF1", reasons=["IG refused it (test)"])
    e.tick(U(10, 0, 1), "13045")
    e2 = w.engine()
    e2.tick(U(10, 0, 10), "13045")
    assert trades(e2) == []
    e2.tick(U(10, 0, 32), "13045")
    assert len(trades(e2)) == 1
