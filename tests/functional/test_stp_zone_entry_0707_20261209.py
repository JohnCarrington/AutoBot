"""MANDATORY REGRESSION TEST (owner, 14 December 2026: preserve permanently): the 9 December 2026 07:07:43 UTC BUY
(live order AB261209070745-68dc2060, D-8 key STP-GBPUSD-20261209-0700-134#t1; defect register autobot_reports 5fbe2ee,
D3-b/D5-b), through STP_STRUCTURAL_ZONE_ENTRY.

What happened live (f8760c0's rejection watcher): SELL STP-GBPUSD-20261209-0600-133, zone 13000.5-13010.5, live
06:00:06 -> COMPLETED 06:45:00; a BUY setup pierced 133's zone at 06:40 (no BUY recommendation had that zone then); BUY
STP-GBPUSD-20261209-0700-134 was published 07:00:07 with the IDENTICAL zone; the 07:05 trigger matched 134 by its
edges, bound on the 06:40 rejection candle, 20 minutes before 134 existed.

Here: the planner's own records of 133 and 134 (fixtures/stp_zone_entry_20261209/planner_records.json, copied from the
live issued.jsonl and recommendations.jsonl: publication, status changes, each at its recorded time) served as STP's
file stood at each moment; the recorded 5-minute candles of 06:00-07:30 (read only) turned into ticks (open, the
extreme reached first, the other extreme, close, both sides); the real order sender (paper), records and trade manager.

Owner requirements enforced:
  R1  every execution is bound to the recommendation ID and direction that authorised it, never by edges;
  R2  nothing predates its recommendation or is inherited from another: no BUY from 133's zone, no BUY before 07:00:07,
      every BUY bound to 134 from a post-publication tick with the ASK inside 134's zone; every SELL bound to 133 from a
      tick while 133 was live with the BID inside its zone; one trade per recommendation visit."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

import pytest

from prices.model import Tick
from tests.functional.test_stp_zone_entry_20261214 import Clock, Engine, make_settings, orders, zone_events
from tests.stp.harness import live_store

UTC = timezone.utc
FIX = Path(__file__).parent / "fixtures" / "stp_zone_entry_20261209" / "planner_records.json"
REC = json.loads(FIX.read_text())
SELL_133, BUY_134 = "STP-GBPUSD-20261209-0600-133", "STP-GBPUSD-20261209-0700-134"
PUB_133 = datetime(2026, 12, 9, 6, 0, 6, tzinfo=UTC)
END_133 = datetime(2026, 12, 9, 6, 45, tzinfo=UTC)
PUB_134 = datetime(2026, 12, 9, 7, 0, 7, tzinfo=UTC)
START, END = datetime(2026, 12, 9, 6, 0, tzinfo=UTC), datetime(2026, 12, 9, 7, 30, tzinfo=UTC)


def P(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


class Journal:
    """STP's current.json at the clock's moment, from the planner's own records (statuses as recorded)."""
    def __init__(self, clock):
        self.clock = clock

    def current(self):
        now = self.clock.t
        live, recent = [], []
        for o in REC["issued"]:
            if P(o["created_utc"]) > now:
                continue
            st = "WAITING"
            for e in REC["events"]:
                if e["id"] == o["id"] and e.get("status") and P(e["time_utc"]) <= now:
                    st = e["status"]
            o = dict(o, status=st, lineage=o["id"], lineage_created_utc=o["created_utc"])
            (live if st in ("WAITING", "ACTIVE", "BROKEN") else recent).append(o)
        # the tracker's run after each 5-minute close (06:00:06 / 07:00:07 are its recorded hourly runs)
        last = now.replace(minute=now.minute - now.minute % 5, second=0, microsecond=0)
        return {"opportunities": live, "recent": [{"id": o["id"], "status": o["status"]} for o in recent],
                "written_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "current": True,
                "m5_checked_until": last.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "validated_h1_end": now.replace(minute=0, second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "h4_checked_until": now.replace(hour=4, minute=0, second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")}


def ticks_of(c):
    """A 5-minute candle as four ticks in a plausible order (the extreme nearer the open first)."""
    up_first = (c.sell_high - c.sell_open) < (c.sell_open - c.sell_low)
    seq = [("open", 0), ("high" if up_first else "low", 70), ("low" if up_first else "high", 170), ("close", 299)]
    return [Tick(c.start + timedelta(seconds=s), buy=getattr(c, f"buy_{k}"), sell=getattr(c, f"sell_{k}"))
            for k, s in seq]


# The proposed deployment configuration (owner's decisions of 14 December 2026: OD-Z1, OD-Z4, OD-Z8); the minimum
# zone width (OD-Z3) acts in the planner, whose records are the fixture here.
DEPLOYMENT = dict(stp_exact_destination=True, stp_zone_entry_visit_departure=True,
                  stp_zone_entry_bollinger_exception=True)


@pytest.fixture(scope="module", params=["as built", "proposed deployment"])
def run(tmp_path_factory, request):
    tmp = tmp_path_factory.mktemp("z0707")
    s = make_settings(tmp, **(DEPLOYMENT if request.param == "proposed deployment" else {}))
    store = live_store(s)
    candles = store.read_range("5m", START, END)
    if len(candles) < 18:
        pytest.skip("the recorded candles of 9 December are not in this candle store")
    clock = Clock(START)
    e = Engine(s, store, clock, Journal(clock))
    seen = []
    for c in candles:
        for tk in ticks_of(c):
            clock.t = tk.time
            e.q = (tk.sell, tk.buy)
            e.zone_entry.on_tick(tk)
            seen.append(tk)
            if e.sender.trades:                      # each trade closed at once: the visit rule alone stops re-entry
                for t in e.sender.trades.values():
                    t.status = "closed"
    return s, e, seen


def test_no_buy_rests_on_sell_133_or_on_anything_before_134_was_published(run):
    s, e, _ = run
    assert e.zone_entry.disabled is None
    buys = [t for t in e.sender.trades.values() if t.direction == "buy"]
    for t in buys:
        plan = t.recovery["stp_plan"]
        assert plan["opportunity"] == BUY_134 and plan["trade"] == "BUY"
        assert P(plan["eligible_tick_utc"]) >= PUB_134
        assert D(plan["eligible_ask"]) >= D("13000.5") and D(plan["eligible_ask"]) <= D("13010.5")
        assert plan["key"].startswith(BUY_134 + "#t")


def test_every_sell_is_133_s_own_while_it_was_live_with_the_bid_inside(run):
    s, e, _ = run
    for t in e.sender.trades.values():
        if t.direction != "sell":
            continue
        plan = t.recovery["stp_plan"]
        assert plan["opportunity"] == SELL_133 and plan["trade"] == "SELL"
        assert PUB_133 <= P(plan["eligible_tick_utc"]) < END_133
        assert D("13000.5") <= D(plan["eligible_bid"]) <= D("13010.5")


def test_one_trade_per_recommendation_visit(run):
    s, e, _ = run
    keys = [t.recovery["stp_plan"]["key"] for t in e.sender.trades.values()]
    assert len(keys) == len(set(keys))


def test_the_executor_recorded_each_recommendation_s_lifecycle(run):
    s, e, _ = run
    ev133 = [d["event"] for d in zone_events(s, SELL_133)]
    ev134 = [d["event"] for d in zone_events(s, BUY_134)]
    assert ev133[0] == "published" and "ended" in ev133
    assert ev134 and ev134[0] == "published"
    first_134 = P(zone_events(s, BUY_134)[0]["time_utc"])
    assert first_134 >= PUB_134                                   # 134 was not known to the executor before
