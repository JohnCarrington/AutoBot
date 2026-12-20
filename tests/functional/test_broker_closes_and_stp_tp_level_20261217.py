"""Broker stop and take-profit closes, and the STP take profit at its destination (owner, 17 December 2026): "Implement
option B for the false broker closure alert. Correctly recognise normal broker stop-loss and take-profit closures.
Submit STP take-profit orders at the exact planned structural destination."

The 16:25 case that day: the STP buy AB261217150101-35049f02 opened at 12727.8 on a checked ask of 12728.1; its take
profit was sent as 47.6 pips (12775.7 - 12728.1), so the broker's limit was 12775.4; the broker filled it at 16:25:02,
two seconds before the bot's after-candle check, which recorded "gone at IG" and sent a PROBLEM alert. A pretend
broker; nothing here contacts it."""

import json
from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

from orders.sender import at_broker_order
from strategies.common import BUY, SLOW_GRIND
from tests.technical.test_orders import U, idea, make, records
from tests.technical.test_trading import S  # noqa: F401
from trade_manager.manager import (CLOSED_AT_IG, STOPPED_BY_IG, TAKE_PROFIT_AT_IG, TradeManager)


def test_at_broker_order_reads_the_close_against_the_positions_own_stop_and_limit():
    buy = {"ig_stop_level": D("12717.8"), "ig_limit_level": D("12775.4")}
    assert at_broker_order("buy", buy | {"ig_level": D("12775.4")}) == "take profit"      # the 16:25 case
    assert at_broker_order("buy", buy | {"ig_level": D("12775.9")}) == "take profit"      # better
    assert at_broker_order("buy", buy | {"ig_level": D("12717.8")}) == "stop"
    assert at_broker_order("buy", buy | {"ig_level": D("12716.0")}) == "stop"             # a stop can fill worse
    assert at_broker_order("buy", buy | {"ig_level": D("12750.0")}) is None
    sell = {"ig_stop_level": D("13388"), "ig_limit_level": D("13273")}
    assert at_broker_order("sell", sell | {"ig_level": D("13273")}) == "take profit"
    assert at_broker_order("sell", sell | {"ig_level": D("13389")}) == "stop"
    assert at_broker_order("sell", {"ig_level": D("13300")}) is None                      # no levels known


def _gone_at(S, level, channel="SYSTEM", at_stop=False):  # noqa: N803
    sender, ig, alerts, *_ = make(S)
    r = sender.place(idea(SLOW_GRIND), calendar=[])                      # a sell
    t = sender.trades[r.reference]
    stop, limit = float(t.level) + 15, float(t.level) - 40
    ig.system_close(r.deal_id, stop if at_stop else level(limit), "2026-11-04T16:25:02", channel, stop=stop, limit=limit)
    (g,) = sender.reconcile("after the candle")
    return sender, ig, alerts, r, t, g


def test_a_close_at_the_brokers_take_profit_found_by_the_regular_check_is_a_take_profit_with_no_alert(S):
    sender, ig, alerts, r, t, g = _gone_at(S, lambda limit: limit)
    assert (g.what, g.broker_order, g.level) == ("gone at IG", "take profit", t.level - D("40"))
    assert alerts.sent == [] and alerts.infos == []                       # no PROBLEM, and not the owner's
    (rec,) = [x for x in records(sender) if x["event"] == "gone at IG"]
    assert rec["broker_order"] == "take profit" and rec["ig_level"] == str(t.level - D("40"))
    assert "the take profit at IG" in rec["note"]


def test_a_close_at_the_brokers_stop_found_by_the_regular_check_is_a_stop_with_no_alert(S):
    sender, ig, alerts, r, t, g = _gone_at(S, None, at_stop=True)
    assert (g.what, g.broker_order) == ("gone at IG", "stop") and alerts.sent == []


def test_a_close_neither_at_the_stop_nor_the_limit_on_another_channel_still_alerts(S):
    sender, ig, alerts, r, t, g = _gone_at(S, lambda limit: limit + 20, channel="DEALER")
    assert (g.what, g.broker_order) == ("gone at IG", "")
    assert [k for k, _ in alerts.sent] == [f"gone-at-ig-{r.deal_id}"]


def test_the_owners_close_by_hand_is_unchanged(S):
    sender, ig, alerts, r, t, g = _gone_at(S, lambda limit: limit + 20)   # SYSTEM, not at either level
    assert g.what == "closed by owner" and alerts.sent == [] and len(alerts.infos) == 1


def test_after_a_restart_the_close_is_still_the_brokers_take_profit(S):
    sender, ig, alerts, r, t, g = _gone_at(S, lambda limit: limit)
    again, *_ = make(S, ig)
    assert again.gone[r.reference].broker_order == "take profit"


def test_the_trade_manager_records_the_brokers_own_order(S):
    from tests.technical.test_trade_manager import trade, WED
    from tests.technical.test_trade_manager import S as _  # noqa: F401
    m = TradeManager(S, SimpleNamespace(), now=lambda: WED)
    kinds = []
    for order, want in (("take profit", TAKE_PROFIT_AT_IG), ("stop", STOPPED_BY_IG), ("", CLOSED_AT_IG)):
        tr = trade(S, SLOW_GRIND, BUY)
        tr.reference = f"R-{order or 'none'}"
        m.add(tr)
        m.gone_at_ig(SimpleNamespace(reference=tr.reference, what="gone at IG", level=D("130"), reasons=["x"],
                                     closed_utc=WED + timedelta(minutes=5), broker_order=order))
        kinds.append((m.trades[tr.reference].state, want))
    assert all(a == b for a, b in kinds), kinds


# ---- the STP take profit at the planned destination ------------------------------------------------------------------

# The STP order itself: tests/technical/test_stp_structural_20261207.py (limitLevel = the extended destination, or the
# primary without one; the rest after a half close and a break-even move keep it).


def test_other_strategies_still_send_a_take_profit_distance(S):
    sender, ig, *_ = make(S)
    assert sender.place(idea(SLOW_GRIND), calendar=[]).ok
    body = ig.orders_sent()[-1][3]
    assert body["limitLevel"] is None and body["limitDistance"] is not None
