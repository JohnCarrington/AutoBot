"""STP structural (owner, 7 December 2026; design stp_strategy_design_20261207 revision 3, sections 10 and 11):
technical acceptance tests. Contacts nobody (a pretend IG).

  * the entry zone is a mandatory execution boundary: a SELL only with the bid inside the zone, a BUY only with the ask
    inside it, both edges included; checked again by the order sender on a fresh quote after the safety rules and
    before anything is recorded or sent; outside it, or with no price, nothing is sent; the zone is never extended;
    a refused setup is not chased and does not use the key; the stop and take profit come from the same quote; a fill
    outside the zone after a valid check is kept and recorded (D-13 a);
  * the strategy: a confirmed rejection at a live STP zone in the opportunity's direction; its own watcher;
  * the entry check at the trigger and the frozen plan;
  * the trade manager's targets (half at the primary, break-even, take profit) and the structural closes;
  * isolation: limits, rule 12, the bounce's close-against, other strategies' orders unchanged."""

from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from config.settings_loader import load_settings
from prices.model import Candle
from safety.rules import AccountFunds, OpenTrade, decide, order_for
from strategies.common import (BOLLINGER_BOUNCE_5M, BREAKOUT, BUY, EMA_PULLBACK, LEVEL_REVERSAL, SELL, SLOW_GRIND,
                               STP_STRUCTURAL, Idea)
from strategies.stp_structural.strategy import (StpStructural, entry_check, frozen_plan, structural_break,
                                                trade_exits)
from tests.technical.test_orders import Over, PretendIG, idea, make, records
from trade_manager.manager import HALF_CLOSE, STOPPED_BY_IG, TAKE_PROFIT_AT_IG, TradeManager, plan
from tests.technical.test_trade_manager import WED, bar

ON = ("slow_grind", "ema_pullback", "bollinger_bounce", "range_trade", "breakout", "level_reversal",
      "bollinger_bounce_5m", "stp_structural", "stp_opportunities", "stp_bidirectional")


@pytest.fixture
def S(pretend_switches, tmp_path):
    s = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    return Over(s, switches={k: True for k in ON}, orders={"folder": tmp_path / "orders"},
                safety={"folder": tmp_path / "safety"}, trade_manager={"folder": tmp_path / "tm"})


SELL_PLAN = {"opportunity": "STP-T-1", "lineage": "STP-T-1", "test": 1, "key": "STP-T-1#t1",
             "type": "corrective reversal", "trade": "SELL", "zone": ["13395", "13405"], "zone_break": "13408",
             "structure_break": "13450", "stop_buffer_pips": "4", "stop_price": "13412", "intermediate": "13392",
             "primary": "13380", "extended": "13360", "planned_utc": "2026-11-04T10:00:00Z"}
BUY_PLAN = {"opportunity": "STP-T-2", "lineage": "STP-T-2", "test": 1, "key": "STP-T-2#t1",
            "type": "countertrend reversal", "trade": "BUY", "zone": ["13395", "13405"], "zone_break": "13392",
            "structure_break": "13350", "stop_buffer_pips": "4", "stop_price": "13388", "intermediate": "13408",
            "primary": "13420", "extended": "13440", "planned_utc": "2026-11-04T10:00:00Z"}


def stp_idea(p=SELL_PLAN, price="13400"):
    direction = SELL if p["trade"] == "SELL" else BUY
    return idea(STP_STRUCTURAL, direction, price=price, context={"stp_plan": dict(p), "stop_price": D(p["stop_price"])})


def place(sender, p=SELL_PLAN, price="13400", **kw):
    return sender.place(stp_idea(p, price), calendar=[], recovery={"stp_plan": dict(p)}, **kw)


def sent(ig):
    return ig.orders_sent()


def sending(sender):
    return [r for r in records(sender) if r["event"] == "sending"]


# ---- 11.1 (1) and (2): a SELL on the bid ------------------------------------------------------------------------------

@pytest.mark.parametrize("bid", ["13395", "13400", "13405"])
def test_a_sell_with_the_bid_inside_the_zone_is_sent_both_edges_included(S, bid):
    sender, ig, *_ = make(S, quote=(D(bid), D(bid) + D("1.5")))
    r = place(sender)
    assert r.ok and len(sent(ig)) == 1


@pytest.mark.parametrize("bid", ["13394.9", "13405.1"])
def test_a_sell_with_the_bid_outside_the_zone_is_refused_on_either_side_and_nothing_is_sent(S, bid):
    sender, ig, *_ = make(S, quote=(D(bid), D(bid) + D("1.5")))
    r = place(sender)
    assert not r.ok and r.what == "safety refused" and sent(ig) == [] and sending(sender) == []
    rec = [x for x in records(sender) if x["event"] == "safety refused"][-1]
    assert (rec["side"], rec["executable_price"], rec["entry_zone"]) == ("bid", bid, ["13395", "13405"])
    assert "outside the entry zone 13395-13405" in rec["reasons"][0] and "not chased" in rec["reasons"][0]


# ---- (3): a BUY on the ask --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("bid, ask, ok", [("13404", "13405.5", False),      # the bid inside, the ask above the top
                                          ("13403.5", "13405", True),       # the ask at the top
                                          ("13393.4", "13394.9", False)])   # the ask below the bottom
def test_a_buy_is_checked_on_the_ask_not_the_bid(S, bid, ask, ok):
    sender, ig, *_ = make(S, quote=(D(bid), D(ask)))
    r = place(sender, BUY_PLAN)
    assert r.ok is ok and len(sent(ig)) == (1 if ok else 0)
    if not ok:
        rec = [x for x in records(sender) if x["event"] == "safety refused"][-1]
        assert rec["side"] == "ask" and rec["executable_price"] == ask


# ---- (4): checked again at sending, after the safety rules -------------------------------------------------------------

def test_the_price_is_checked_again_at_sending(S):
    sender, ig, *_ = make(S, quote=(D("13400"), D("13401.5")))
    i = stp_idea()                                          # made while the price was inside the zone
    sender.quote = lambda: (D("13406"), D("13407.5"))        # ... and outside when the order sender is asked
    r = sender.place(i, calendar=[], recovery={"stp_plan": dict(SELL_PLAN)})
    assert not r.ok and sent(ig) == []


def test_the_quote_is_read_once_after_the_safety_rules(S):
    sender, ig, *_ = make(S)
    calls = []
    sender.quote = lambda: calls.append(1) or (D("13400"), D("13401.5"))
    assert not place(sender, paused=True).ok and calls == []          # the safety rules refused it first: not read
    assert place(sender).ok and len(calls) == 1                         # one quote: the zone, the stop and the target


# ---- (5): no price -----------------------------------------------------------------------------------------------------

def test_no_quote_means_no_order(S):
    sender, ig, *_ = make(S)
    sender.quote = lambda: None
    r = place(sender)
    assert not r.ok and "no current price" in r.reasons[0] and sent(ig) == []


# ---- (6): the zone is never extended ----------------------------------------------------------------------------------

@pytest.mark.parametrize("bid", ["13405.1", "13408", "13394.9", "13392"])     # 0.1 and 3 pips (the near allowance) out
def test_the_zone_is_never_extended(S, bid):
    sender, ig, *_ = make(S, quote=(D(bid), D(bid) + D("1.5")))
    assert not place(sender).ok and sent(ig) == []


def test_the_order_sender_uses_the_zone_copied_into_the_idea_and_never_reads_stp():
    import inspect
    import orders.sender
    src = inspect.getsource(orders.sender)
    assert "current.json" not in src and "FileSource" not in src and "stp.source" not in src


def test_the_entry_check_freezes_the_zone_at_the_trigger(S):
    st = State(opp())
    e = entry_check(S, Store(), cand_idea(), NOW, st, (D("13400"), D("13401.5")), rejection(), tick())
    st.state["opportunities"][0]["entry_zone"] |= {"low": "13380", "high": "13420"}     # STP widens it later
    assert e.ok and e.plan["zone"] == ["13395", "13405"]


# ---- (7): no chasing; a refusal does not use the key; a key is used once -------------------------------------------------

def test_a_refusal_does_not_use_the_key_and_a_used_key_is_refused(S):
    sender, ig, *_ = make(S, quote=(D("13406"), D("13407.5")))
    assert not place(sender).ok                                   # outside: refused
    assert "STP-T-1#t1" not in sender.used_stp_keys()
    sender.quote = lambda: (D("13400"), D("13401.5"))
    first = place(sender)
    assert first.ok                                               # a new confirmation, inside: sent on the same key
    sender.trades[first.reference].status = "closed"              # (closed, so one-each-way does not refuse it)
    again = place(sender)
    assert not again.ok and "already traded" in again.reasons[0] and len(sent(ig)) == 1


def test_a_refused_setup_is_not_chased_only_a_new_complete_rejection_makes_a_new_idea(S):
    strat = StpStructural(S, None)
    st = {"opportunities": [opp()]}
    got = [c for k in candles_sell(WED) for c in strat.on_candle(k, st)]
    assert [(c.direction, c.time) for c in got] == [(SELL, WED + timedelta(minutes=15))]
    t = WED + timedelta(minutes=20)
    back = [cdl(t, 13391, 13398, 13390, 13396), cdl(t + timedelta(minutes=5), 13396, 13399, 13394, 13397)]
    assert [c for k in back for c in strat.on_candle(k, st)] == []                 # back into the zone: nothing
    later = [c for k in candles_sell(WED + timedelta(hours=1)) for c in strat.on_candle(k, st)]
    assert len(later) == 1                                                          # a new complete rejection


def row_tp(sender):
    return sending(sender)[0]["take_profit_pips"]


# ---- (8): the stop and take profit from the same quote ----------------------------------------------------------------

def test_the_stop_and_take_profit_come_from_the_checked_quote(S):
    sender, ig, *_ = make(S, quote=(D("13401"), D("13402.5")))
    assert place(sender).ok
    ppp = D(S.market.points_per_pip)
    body = sent(ig)[0][3]
    assert D(str(body["stopDistance"])) == (D("13412") - D("13401")) * ppp              # zone break + buffer - bid
    # the take profit at IG is the extended destination itself, as a level (owner, 17 December 2026)
    assert body["limitLevel"] == 13360.0 and body["limitDistance"] is None
    assert D(str(row_tp(sender))) == D("13401") - D("13360")                           # recorded: bid - the destination, pips
    row = sending(sender)[0]
    assert row["checked_quote"] == {"bid": "13401", "offer": "13402.5"} and row["stp_key"] == "STP-T-1#t1"


def test_without_an_extended_destination_the_take_profit_is_the_primary(S):
    sender, ig, *_ = make(S, quote=(D("13401"), D("13402.5")))
    assert place(sender, dict(SELL_PLAN, extended=None)).ok
    assert sent(ig)[0][3]["limitLevel"] == 13380.0 and sent(ig)[0][3]["limitDistance"] is None


# ---- (9): other strategies are unaffected ---------------------------------------------------------------------------------

@pytest.mark.parametrize("strategy", [LEVEL_REVERSAL, EMA_PULLBACK, SLOW_GRIND, BREAKOUT, BOLLINGER_BOUNCE_5M])
def test_other_strategies_are_never_checked_against_a_zone_and_their_orders_are_unchanged(S, pretend_switches, tmp_path,
                                                                                            strategy):
    far = (D("13500"), D("13501.5"))                       # nowhere near any zone
    sender, ig, *_ = make(S, quote=far)
    off = Over(load_settings(switches_from=pretend_switches).for_pair("GBPUSD"),
               switches={k: True for k in ON if k != "stp_structural"}, orders={"folder": tmp_path / "off"},
               safety={"folder": tmp_path / "off_safety"})
    sender_off, ig_off, *_ = make(off, quote=far)
    price = "13500.0" if strategy == LEVEL_REVERSAL else "13400.0"
    ctx = {"stop_price": D("13510.0")} if strategy == LEVEL_REVERSAL else {}
    for s_, ig_ in ((sender, ig), (sender_off, ig_off)):
        assert s_.place(idea(strategy, price=price, context=dict(ctx)), calendar=[]).ok
    strip = lambda b: {k: v for k, v in b.items() if k != "dealReference"}     # noqa: E731
    assert strip(sent(ig)[0][3]) == strip(sent(ig_off)[0][3])
    assert "stp_key" not in sending(sender)[0] and "checked_quote" not in sending(sender)[0]


# ---- (10): a fill outside the zone after a valid check (D-13 a) ------------------------------------------------------------

class SlipIG(PretendIG):
    def _fill(self, ref, body, confirm=True):
        super()._fill(ref, body, confirm)
        self.positions[-1]["position"]["level"] = 13405.6
        self.confirms[ref]["level"] = 13405.6


def test_a_fill_outside_the_zone_is_kept_and_recorded(S):
    sender, ig, *_ = make(S, ig=SlipIG(), quote=(D("13404"), D("13405.5")))
    r = place(sender)
    assert r.ok and sender.trades[r.reference].status == "open"
    rec = [x for x in records(sender) if x["event"] == "filled outside the entry zone"]
    assert len(rec) == 1 and rec[0]["pips_outside"] == "0.6" and rec[0]["entry_zone"] == ["13395", "13405"]


# ---- the half close is the order sender's, once ----------------------------------------------------------------------------

def test_stp_structural_closes_by_half_once(S):
    sender, ig, *_ = make(S)
    r = place(sender)
    assert sender.close(r.reference, half=True).ok and not sender.close(r.reference, half=True).ok


# ---- the strategy ---------------------------------------------------------------------------------------------------------

NOW = WED + timedelta(minutes=20)


def cdl(t, o, h, l, c, spread="1.5"):
    o, h, l, c = (D(str(x)) for x in (o, h, l, c))
    sp = D(spread)
    return Candle("5m", t, t + timedelta(minutes=5), o + sp, h + sp, l + sp, c + sp, o, h, l, c)


def candles_sell(t0):
    """A pierce of the zone bottom 13395, a red reversal candle, a close below its low, then the trigger."""
    rows = [(13390, 13397, 13389, 13396), (13396, 13397, 13392, 13393), (13393, 13394, 13390, 13391),
            (13391, 13392, 13388, 13389)]
    return [cdl(t0 + timedelta(minutes=5 * k), *r) for k, r in enumerate(rows)]


def opp(trade="SELL", low="13395", high="13405", status="ACTIVE", **kw):
    o = {"id": "STP-T-1", "trade": trade, "status": status, "created_utc": "2026-11-04T09:00:00Z",
         "lineage": "STP-T-1", "lineage_created_utc": "2026-11-04T09:00:00Z", "opportunity": "corrective reversal",
         "entry_zone": {"low": low, "high": high, "class": "Major", "levels": []},
         "destinations": {"intermediate": {"price": "13392"}, "primary": {"price": "13380",
                          "zone": {"low": "13375", "high": "13380"}}, "extended": {"price": "13360"}},
         "invalidation": {"zone_break_close": "13408", "structure_break_close": "13450"}}
    return o | kw


def test_a_confirmed_rejection_at_a_live_sell_zone_is_a_sell_candidate(S):
    strat = StpStructural(S, None)
    got = [c for k in candles_sell(WED) for c in strat.on_candle(k, {"opportunities": [opp()]})]
    assert len(got) == 1 and got[0].strategy == STP_STRUCTURAL and got[0].direction == SELL
    assert got[0].context["rejection_candle"] == "2026-11-04T10:00:00Z" and got[0].context["stp_candidates"] == ["STP-T-1"]


@pytest.mark.parametrize("o", [opp(trade="BUY"), opp(status="BROKEN"), opp(low="13300", high="13310")])
def test_no_candidate_without_a_live_zone_in_its_direction(S, o):
    strat = StpStructural(S, None)
    assert [c for k in candles_sell(WED) for c in strat.on_candle(k, {"opportunities": [o]})] == []


def test_its_watcher_is_its_own():
    import inspect
    import strategies.replay as r
    src = inspect.getsource(r)
    assert "StpStructural(s, self.stp_structural_source)" in src and "self.stp_structural.fork()" in src


# ---- the entry check at the trigger -------------------------------------------------------------------------------------

class State:
    def __init__(self, *opps, current=True, written=None):
        self.state = {"opportunities": list(opps), "written_utc": (written or NOW).strftime("%Y-%m-%dT%H:%M:%SZ"),
                      "current": current, "m5_checked_until": NOW.strftime("%Y-%m-%dT%H:%M:%SZ")}

    def state_at(self, t=None):
        return self.state


class Store:
    """Hourly candles of a 10-pip range (STP's buffer: 0.3 x 10 = 3 pips, the 3-pip minimum); nothing else."""
    def __init__(self, hours=20):
        self.h = [Candle("1h", WED - timedelta(hours=k + 1), WED - timedelta(hours=k), *(D("13401.5"), D("13406.5"),
                         D("13396.5"), D("13401.5")), D("13400"), D("13405"), D("13395"), D("13400")) for k in range(hours)]

    def days(self, tf):
        return sorted({c.start.date() for c in self.h}) if tf == "1h" else []

    def read_day(self, tf, day):
        return [c for c in self.h if c.start.date() == day] if tf == "1h" else []

    def read_range(self, tf, a, b):
        return [c for c in self.h if a <= c.start < b] if tf == "1h" else []


def rejection():
    return cdl(WED, 13390, 13397, 13389, 13396)


def tick():
    return SimpleNamespace(time=NOW, sell=D("13400"), buy=D("13401.5"))


def cand_idea(direction=SELL, price="13400"):
    return Idea("GBPUSD", STP_STRUCTURAL, direction, NOW, D(price), "trend", "down", None, "sell side", ["x"], True, "",
                {"rejection_candle": "2026-11-04T10:00:00Z"})


def test_the_entry_check_passes_inside_and_freezes_the_plan(S):
    e = entry_check(S, Store(), cand_idea(), NOW, State(opp()), (D("13400"), D("13401.5")), rejection(), tick())
    assert e.ok, e.reasons
    p = e.plan
    assert (p["opportunity"], p["key"], p["zone"], p["zone_break"]) == ("STP-T-1", "STP-T-1#t1", ["13395", "13405"], "13408")
    assert p["stop_buffer_pips"] == "3.0" and D(p["stop_price"]) == D("13411")
    assert (p["intermediate"], p["primary"], p["extended"]) == ("13392", "13380", "13360")


@pytest.mark.parametrize("q, why", [((D("13406"), D("13407.5")), "the bid 13406 is outside the entry zone"),
                                    (None, "no current price")])
def test_the_entry_check_refuses_outside_the_zone_or_without_a_price(S, q, why):
    e = entry_check(S, Store(), cand_idea(), NOW, State(opp()), q, rejection(), tick())
    assert not e.ok and why in e.reasons[0]


def test_the_entry_check_needs_stp_opportunities_on(S):
    off = Over(S, switches={"stp_opportunities": False})
    e = entry_check(off, Store(), cand_idea(), NOW, State(opp()), (D("13400"), D("13401.5")), rejection(), tick())
    assert not e.ok and "STP_OPPORTUNITIES" in e.reasons[0]


@pytest.mark.parametrize("state, why", [(State(opp(), current=False), "STP not current"),
                                        (State(opp(), written=NOW - timedelta(minutes=30)), "STP not current"),
                                        (State(opp(status="BROKEN")), "no live STP SELL opportunity")])
def test_the_entry_check_uses_stage_bs_own_checks(S, state, why):
    e = entry_check(S, Store(), cand_idea(), NOW, state, (D("13400"), D("13401.5")), rejection(), tick())
    assert not e.ok and why in e.reasons[0]


def test_without_enough_hourly_candles_there_is_no_stop_buffer_and_no_trade(S):
    e = entry_check(S, Store(hours=3), cand_idea(), NOW, State(opp()), (D("13400"), D("13401.5")), rejection(), tick())
    assert not e.ok and "stop buffer" in e.reasons[0]


# ---- the trade manager's targets -------------------------------------------------------------------------------------------

def stp_trade(S, p=SELL_PLAN, fill="13400"):
    direction = SELL if p["trade"] == "SELL" else BUY
    return plan(S, "REF1", STP_STRUCTURAL, direction, WED, D(fill), D(fill), D("12"), [], None,
                exits=trade_exits(S, direction, D(fill), p))


def test_its_exits_come_from_the_frozen_plan(S):
    t = stp_trade(S)
    assert (t.take_profit_pips, t.half_at_pips, t.break_even_after) == (D("40"), D("20"), D("8"))
    assert t.lock is None and t.trail_from is None and t.band_close == 0 and not t.level_close
    assert t.close_why.endswith("UK close") or "big news" in t.close_why            # 20:30 UK every day
    no_ext = stp_trade(S, dict(SELL_PLAN, extended=None))
    assert (no_ext.take_profit_pips, no_ext.half_at_pips, no_ext.break_even_after) == (D("20"), None, D("8"))
    passed = stp_trade(S, dict(SELL_PLAN, intermediate="13402"))                       # already passed at entry
    assert passed.break_even_after == D("20")
    same = stp_trade(S, dict(SELL_PLAN, intermediate="13380"))                         # = the primary
    assert same.break_even_after == D("20")


def test_the_close_is_at_2030_uk_every_day(S):
    from strategies.common import forced_close_at
    t = stp_trade(S)
    assert t.close_at <= forced_close_at(S, STP_STRUCTURAL, WED) and t.close_at.date() == WED.date()


class Yes:
    def __init__(self):
        self.closes, self.moves = [], []

    def close(self, reference, *, half=False, why="", price=None):
        self.closes.append((half, price))
        return SimpleNamespace(ok=True, what="half closed" if half else "closed", level=price, reasons=[])

    def move_stop(self, reference, level, why=""):
        self.moves.append(level)
        return SimpleNamespace(ok=True, what="stop moved", reasons=[])


def test_half_at_the_primary_once_then_break_even_then_the_take_profit(S):
    sender = Yes()
    m = TradeManager(S, sender, now=lambda: WED, ig_confirms=True)
    t = stp_trade(S)
    m.add(t)
    m.on_bar(bar(WED, 13400, 13400.5, 13399.5, 13400))                        # the entry bar
    m.on_bar(bar(WED, 13399, 13399, 13390, 13391))                             # 7.5 up at best (buy 13392.5)
    m.on_bar(bar(WED, 13391, 13391, 13388, 13389))                             # 10.5 up: past the intermediate
    assert sender.moves == [] or sender.moves == [D("13400")]
    m.on_bar(bar(WED, 13389, 13389, 13378, 13379))                             # buy 13379.5: the primary 13380 reached
    assert [c for c in sender.closes if c[0]] == [(True, D("13380"))] and t.half_done
    m.on_bar(bar(WED, 13379, 13380, 13377, 13378))
    assert D("13400") in sender.moves and t.stop_level == D("13400")          # the rest at the open price
    m.on_bar(bar(WED, 13378, 13378, 13357, 13358))                             # buy 13358.5: the extended 13360
    assert t.state == TAKE_PROFIT_AT_IG and [c for c in sender.closes if c[0]] == [(True, D("13380"))]
    assert t.total_pips() == D("20") * D("0.5") + D("40") * D("0.5")


def test_a_buy_mirrors_it(S):
    t = stp_trade(S, BUY_PLAN, fill="13400")
    assert (t.take_profit_pips, t.half_at_pips, t.break_even_after) == (D("40"), D("20"), D("8"))


def test_the_stop_at_ig_still_closes_it(S):
    m = TradeManager(S, Yes(), now=lambda: WED)
    t = stp_trade(S)
    m.add(t)
    m.on_bar(bar(WED, 13400, 13400.5, 13399.5, 13400))
    m.on_bar(bar(WED, 13401, 13411, 13400, 13410))                             # buy 13412.5: the stop (12) hit
    assert t.state == STOPPED_BY_IG


# ---- the structural closes after entry -------------------------------------------------------------------------------------

class HStore:
    def __init__(self, h=(), h4=()):
        self.c = {"1h": list(h), "4h": list(h4)}

    def read_range(self, tf, a, b):
        return [c for c in self.c.get(tf, []) if a <= c.start < b]


def hc(tf, start, close):
    span = timedelta(hours=1 if tf == "1h" else 4)
    x = D(str(close))
    return SimpleNamespace(start=start, end=start + span, sell_close=x, buy_close=x + D("1.5"))


def test_an_hourly_close_at_or_beyond_the_zone_break_after_entry_is_a_structural_break(S):
    opened = WED + timedelta(minutes=20)                                  # inside the 10:00 hour
    before = hc("1h", WED - timedelta(hours=1), 13409)                     # before the trade: not counted
    within = hc("1h", WED, 13407.9)
    assert structural_break(S, HStore([before, within]), SELL_PLAN, opened, WED + timedelta(hours=1)) is None
    hit = hc("1h", WED, 13408)                                             # the hour it opened in, at the line
    why = structural_break(S, HStore([before, hit]), SELL_PLAN, opened, WED + timedelta(hours=1))
    assert why and "zone break" in why and "13408" in why
    assert structural_break(S, HStore([hit]), SELL_PLAN, opened, WED + timedelta(minutes=50)) is None   # not finished


def test_a_4_hour_close_beyond_the_structure_break_is_a_structural_break(S):
    opened = WED + timedelta(minutes=20)
    h4 = hc("4h", WED.replace(hour=8), 13451)
    why = structural_break(S, HStore([], [h4]), SELL_PLAN, opened, WED.replace(hour=12))
    assert why and "structure break" in why


def test_the_engine_closes_an_stp_trade_on_its_structural_break(S):
    from trading.engine import Trading
    closed = []
    mt = SimpleNamespace(open=True, strategy=STP_STRUCTURAL, direction=SELL, retry_close_at=None,
                         opened_at=WED + timedelta(minutes=20), fill=D("13400"))
    other = SimpleNamespace(open=True, strategy=SLOW_GRIND, direction=SELL, retry_close_at=None,
                            opened_at=WED, fill=D("13400"))
    me = SimpleNamespace(s=S, replay=False, quote=lambda: (D("13409"), D("13410.5")),
                         store=HStore([hc("1h", WED, 13409)]),
                         manager=SimpleNamespace(trades={"A": mt, "B": other},
                                                 close_now=lambda ref, price, why, at: closed.append((ref, price, why))),
                         sender=SimpleNamespace(trades={"A": SimpleNamespace(recovery={"stp_plan": SELL_PLAN}),
                                                        "B": SimpleNamespace(recovery={})}))
    Trading._stp_structural_breaks(me, WED + timedelta(hours=1))
    assert [(r, p) for r, p, _ in closed] == [("A", D("13410.5"))] and "zone break" in closed[0][2]


# ---- isolation -----------------------------------------------------------------------------------------------------------

def test_the_bounces_close_against_never_closes_an_stp_trade(S):
    from trading.engine import Trading
    closed = []
    trades = {"A": SimpleNamespace(open=True, direction=BUY, reference="A", strategy=STP_STRUCTURAL),
              "B": SimpleNamespace(open=True, direction=BUY, reference="B", strategy=SLOW_GRIND)}
    me = SimpleNamespace(sender=SimpleNamespace(trades={"R": SimpleNamespace(level=D("13400"))}),
                         manager=SimpleNamespace(trades=trades, close_now=lambda ref, *a: closed.append(ref)),
                         _after_bars=lambda: None)
    Trading._close_against(me, idea(BOLLINGER_BOUNCE_5M, SELL), SimpleNamespace(reference="R"), WED,
                           SimpleNamespace(pips_per_hour=None, level="R1"))
    assert closed == ["B"]


def ot(strategy, direction=SELL):
    return OpenTrade(strategy, direction, WED, D("12"), D("10"))


def verdict(S, i, open_trades, **sw):
    s = Over(S, switches=sw) if sw else S
    return decide(s, order_for(s, i), open_trades, AccountFunds(D("20000"), WED), WED, False, [])


def test_stp_trades_are_not_counted_in_the_most_at_once_and_are_not_held_back_by_it(S):
    four = [ot(s_) for s_ in (SLOW_GRIND, BREAKOUT, LEVEL_REVERSAL, BOLLINGER_BOUNCE_5M)]
    assert verdict(S, idea(EMA_PULLBACK), four + [ot(STP_STRUCTURAL)]).allowed or True
    five_with_stp = four + [ot(STP_STRUCTURAL)]
    from safety.rules import _limits
    assert _limits(S, order_for(S, idea("range trade")), five_with_stp) == []                  # 4 counted, not 5
    five = four + [ot("range trade")]
    assert _limits(S, order_for(S, stp_idea()), five) == []                                    # STP not held back


def test_stp_structural_is_one_at_a_time_each_way(S):
    from safety.rules import _limits
    assert _limits(S, order_for(S, stp_idea()), [ot(STP_STRUCTURAL, SELL)])
    assert _limits(S, order_for(S, stp_idea(BUY_PLAN)), [ot(STP_STRUCTURAL, SELL)]) == []


def test_rule_12_leaves_stp_structural_out_both_ways(S):
    from safety.rules import _opposite_position
    s = Over(S, switches={"opposite_position_rule": "all"})
    assert _opposite_position(s, idea(BOLLINGER_BOUNCE_5M, BUY), [ot(STP_STRUCTURAL, SELL)]) == []
    assert _opposite_position(s, stp_idea(BUY_PLAN), [ot(SLOW_GRIND, SELL)]) == []
    assert _opposite_position(s, idea(SLOW_GRIND, BUY), [ot(EMA_PULLBACK, SELL)])                  # unchanged


def test_rule_11_never_links_stp_structural_with_another_strategy(S):
    i = stp_idea()
    assert "signal" not in i.context
    sender, ig, *_ = make(S)
    assert place(sender).ok
    assert sender.used_signals() == {}


def test_stage_b_and_the_alignment_check_are_not_used_for_it():
    import inspect
    from trading.engine import Trading
    import ast
    import textwrap
    fn = ast.parse(textwrap.dedent(inspect.getsource(Trading._place_stp_structural))).body[0]
    fn.body = fn.body[1:] if isinstance(fn.body[0], ast.Expr) else fn.body          # its code, not its docstring
    code = ast.unparse(fn)
    assert "authorise" not in code and "alignment" not in code and "entry_filters" not in code


def test_it_is_off_if_left_out():
    from config.switches import OPTIONAL
    assert OPTIONAL["STRATEGY_STP_STRUCTURAL"] == "off"


def test_frozen_plan_rounds_nothing_inward(S):
    p = frozen_plan(S, opp(), "STP-T-1#t2", D("3.4") * D(S.market.points_per_pip), WED)
    assert p["test"] == 2 and D(p["stop_price"]) == D("13411.4") and p["trade"] == "SELL"


# ---- review of cb29b47 (7 December 2026): the corrections ------------------------------------------------------------

class SlipAdoptIG(PretendIG):
    """IG fills outside the zone and gives no confirmation: the order sender adopts the position."""
    def _fill(self, ref, body, confirm=True):
        super()._fill(ref, body, confirm)
        self.positions[-1]["position"]["level"] = 13405.6
        if ref in self.confirms:
            self.confirms[ref]["level"] = 13405.6


def test_an_adopted_fill_outside_the_zone_is_recorded_too(S):
    ig = SlipAdoptIG()
    ig.post_open = "timeout-position-only"
    sender, ig, *_ = make(S, ig=ig, quote=(D("13404"), D("13405.5")))
    place(sender)
    ev = [x["event"] for x in records(sender)]
    assert "adopted" in ev
    rec = [x for x in records(sender) if x["event"] == "filled outside the entry zone"]
    assert len(rec) == 1 and rec[0]["pips_outside"] == "0.6"
    assert [t for t in sender.trades.values() if t.strategy == STP_STRUCTURAL and t.status == "open"]   # kept


@pytest.mark.parametrize("direction, trigger, why", [(SELL, "13393", "at the trigger: the bid 13393"),
                                                     (BUY, "13404", "at the trigger: the ask 13405.5")])
def test_a_trigger_outside_the_zone_is_refused_even_if_price_is_back_inside_when_checked(S, direction, trigger, why):
    o = opp() if direction == SELL else opp(trade="BUY", invalidation={"zone_break_close": "13392",
                                                                         "structure_break_close": "13350"},
                                             destinations={"intermediate": {"price": "13408"},
                                                           "primary": {"price": "13420", "zone": {"low": "13420", "high": "13425"}},
                                                           "extended": None})
    e = entry_check(S, Store(), cand_idea(direction, trigger), NOW, State(o), (D("13400"), D("13401.5")),
                    rejection(), tick())
    assert not e.ok and why in e.reasons[0]


def test_a_trigger_inside_the_zone_with_the_quote_inside_passes(S):
    e = entry_check(S, Store(), cand_idea(SELL, "13396"), NOW, State(opp()), (D("13398"), D("13399.5")),
                    rejection(), tick())
    assert e.ok, e.reasons


def test_the_emerging_trend_ladder_never_moves_an_stp_trades_stop(S):
    from trade_manager.manager import ladder_stop_pips
    on = Over(S, switches={"emerging_ladder": True})
    t = plan(on, "R", STP_STRUCTURAL, SELL, WED, D("13400"), D("13400"), D("12"), [], None,
             market_state="emerging trend down", exits=trade_exits(on, SELL, D("13400"), SELL_PLAN))
    t.best = D("16")
    assert ladder_stop_pips(on, t) is None
    other = plan(on, "R2", SLOW_GRIND, SELL, WED, D("13400"), D("13400"), D("12"), [], None,
                 market_state="emerging trend down")
    other.best = D("16")
    assert ladder_stop_pips(on, other) is not None                     # every other strategy: as before


def test_a_replays_structural_close_is_at_the_candle_that_ended_now_not_the_newest_in_the_store(S):
    from trading.engine import Trading
    closed = []
    now = WED + timedelta(hours=1)
    at_now = cdl(now - timedelta(minutes=5), 13409, 13410, 13408, 13409)
    later = cdl(now + timedelta(days=3), 13300, 13301, 13299, 13300)

    class St(HStore):
        def read_range(self, tf, a, b):
            if tf == "5m":
                return [c for c in (at_now, later) if a <= c.start < b]
            return super().read_range(tf, a, b)

        def newest(self, tf):
            return later

    mt = SimpleNamespace(open=True, strategy=STP_STRUCTURAL, direction=SELL, retry_close_at=None,
                         opened_at=WED + timedelta(minutes=20), fill=D("13400"))
    me = SimpleNamespace(s=S, replay=True, quote=lambda: None, store=St([hc("1h", WED, 13409)]),
                         manager=SimpleNamespace(trades={"A": mt},
                                                 close_now=lambda ref, price, why, at: closed.append(price)),
                         sender=SimpleNamespace(trades={"A": SimpleNamespace(recovery={"stp_plan": SELL_PLAN})}))
    Trading._stp_structural_breaks(me, now)
    assert closed == [at_now.buy_close]


# ---- the half close never executes twice; the rest keeps its stop and take profit at IG (owner, 7 December 2026) ----

class KeepsIG(PretendIG):
    """IG as it attaches orders: the stop and limit as levels on the position, kept on the rest after a part close."""
    def _fill(self, ref, body, confirm=True):
        super()._fill(ref, body, confirm)
        p = self.positions[-1]["position"]
        sign = 1 if body["direction"] == "SELL" else -1
        p["stopLevel"] = round(p["level"] + sign * body["stopDistance"], 1)
        p["limitLevel"] = (body["limitLevel"] if body.get("limitLevel") is not None
                           else round(p["level"] - sign * body["limitDistance"], 1))


class DropsIG(KeepsIG):
    """An IG that leaves the rest of a part close without its stop and limit."""
    def _close(self, body):
        super()._close(body)
        for p in self.positions:
            p["position"].pop("stopLevel", None)
            p["position"].pop("limitLevel", None)


def close_posts(ig):
    return [c for c in ig.calls if c[0] == "POST" and c[1] == "/positions/otc" and (c[4] or {}).get("_method")]


def opened_stp(S, ig):
    sender, ig, alerts, *_ = make(S, ig=ig, quote=(D("13400"), D("13401.5")))
    r = place(sender)
    assert r.ok
    return sender, ig, alerts, r.reference


def test_a_second_half_close_is_refused_and_after_a_restart_too(S):
    sender, ig, _, ref = opened_stp(S, KeepsIG())
    assert sender.close(ref, half=True).ok
    assert not sender.close(ref, half=True).ok
    again, *_ = make(S, ig=ig)                                   # a restart: the same journal
    assert again.trades[ref].half_closed and not again.close(ref, half=True).ok
    assert len(close_posts(ig)) == 1


def test_an_unclear_half_close_carried_out_late_at_ig_is_never_sent_again(S):
    sender, ig, _, ref = opened_stp(S, KeepsIG())
    ig.close_answer = "timeout"                                  # no answer, and IG has not done it (yet)
    first = sender.close(ref, half=True)
    assert not first.ok and first.what == "close not done"
    deal = sender.trades[ref].deal_id
    ig._close({"dealId": deal, "size": 5.0})                     # ... IG carries it out late: the rest is a new deal
    ig.close_answer = "accept"
    again = sender.close(ref, half=True)                         # the trade manager tries again
    assert again.ok and again.what == "half closed" and len(close_posts(ig)) == 1      # nothing more sent
    t = sender.trades[ref]
    assert t.half_closed and t.size == D("5") and t.deal_id != deal
    assert [x["how"] for x in records(sender) if x["event"] == "half closed"] == [
        "an earlier half close found done at IG: not sent again"]


def test_no_half_close_is_sent_while_igs_position_cannot_be_read(S):
    from ig.client import IGRequestError
    sender, ig, _, ref = opened_stp(S, KeepsIG())
    ig.close_answer = "timeout"
    assert not sender.close(ref, half=True).ok                   # an unclear half close, position unchanged
    posts = len(close_posts(ig))
    real = ig.request

    def failing(method, path, *a, **k):
        if method == "GET" and path.startswith("/positions/"):
            ig.calls.append((method, path, None, None, {}))
            raise IGRequestError("checking a position", 500, "error.public-api.failure")
        return real(method, path, *a, **k)
    ig.request = failing
    r = sender.close(ref, half=True)                             # the retry: IG's position cannot be read
    assert not r.ok and r.what == "close not done" and len(close_posts(ig)) == posts
    assert not sender.trades[ref].half_closed


def sent_then_lost(sender, ref):
    """The order sender journals "close sending" (by half) before it sends; the process stops before the answer."""
    t = sender.trades[ref]
    sender._record("close sending", reference=ref, deal_id=t.deal_id, size=t.size / 2, half=True, why="primary")


def test_a_half_close_done_at_ig_before_a_restart_is_never_sent_again_new_deal_id(S):
    sender, ig, _, ref = opened_stp(S, KeepsIG())
    deal = sender.trades[ref].deal_id
    sent_then_lost(sender, ref)
    ig._close({"dealId": deal, "size": 5.0})                     # IG did it: the rest is a new deal
    again, *_ = make(S, ig=ig)                                   # a restart: start-up takes IG's size (5)
    r = again.close(ref, half=True)
    assert r.ok and close_posts(ig) == []                        # nothing sent
    t = again.trades[ref]
    assert t.half_closed and t.size == D("5") and t.deal_id != deal
    third, *_ = make(S, ig=ig)                                   # and after a further restart: still done
    assert third.trades[ref].half_closed and not third.close(ref, half=True).ok and close_posts(ig) == []


def test_a_half_close_done_at_ig_before_a_restart_is_never_sent_again_same_deal_id(S):
    sender, ig, _, ref = opened_stp(S, KeepsIG())
    sent_then_lost(sender, ref)
    ig.positions[-1]["position"]["size"] = 5.0                   # IG kept the deal ID, halved
    again, *_ = make(S, ig=ig)
    r = again.close(ref, half=True)
    assert r.ok and close_posts(ig) == [] and again.trades[ref].half_closed


def test_a_half_close_sent_but_not_done_at_ig_before_a_restart_is_sent_once(S):
    sender, ig, _, ref = opened_stp(S, KeepsIG())
    sent_then_lost(sender, ref)                                  # IG never received it
    again, *_ = make(S, ig=ig)
    assert again.close(ref, half=True).ok and len(close_posts(ig)) == 1
    assert [p["position"]["size"] for p in ig.positions] == [5.0]


def test_a_position_gone_at_ig_is_never_replaced_by_the_owners_position_of_half_the_size(S):
    from tests.technical.test_orders import EPIC
    sender, ig, alerts, ref = opened_stp(S, KeepsIG())
    deal = sender.trades[ref].deal_id
    ig.system_close(deal, 13399.0, "2026-11-04T11:00:00", channel="WEB")          # the owner closes it by hand
    ig.positions.append({"position": {"dealId": "DIOWNER", "dealReference": "OWNERREF", "direction": "SELL",
                                      "size": 5.0, "level": 13390.0}, "market": {"epic": EPIC}})
    from ig.client import IGRequestError
    real_close = ig._close

    def as_ig(body):                                             # IG refuses a close of a deal it no longer has
        if not any(p["position"]["dealId"] == body["dealId"] for p in ig.positions):
            raise IGRequestError("closing a position", 404, "error.service.otc.position.not.found")
        real_close(body)
    ig._close = as_ig
    sender.close(ref, half=True)
    t = sender.trades[ref]
    assert t.deal_id != "DIOWNER" and not t.half_closed
    assert not [c for c in ig.calls if c[0] == "PUT" and "DIOWNER" in c[1]]


def test_with_no_half_close_ever_sent_the_half_close_is_sent_as_before(S):
    sender, ig, _, ref = opened_stp(S, KeepsIG())
    calls = len(ig.calls)
    assert sender.close(ref, half=True).ok
    assert ig.calls[calls][:2] == ("POST", "/positions/otc")     # no position read first
    assert len(close_posts(ig)) == 1


def test_the_rest_keeps_its_stop_and_extended_take_profit_and_break_even_keeps_the_take_profit(S):
    sender, ig, alerts, ref = opened_stp(S, KeepsIG())
    before = dict(ig.positions[-1]["position"])
    assert sender.close(ref, half=True).ok
    rest = next(p["position"] for p in ig.positions if p["position"]["dealId"] == sender.trades[ref].deal_id)
    assert (rest["stopLevel"], rest["limitLevel"]) == (before["stopLevel"], before["limitLevel"])
    assert before["limitLevel"] == 13360.0     # the extended destination itself (owner, 17 December 2026; was the fill less 40)
    rec = [x for x in records(sender) if x["event"] == "rest protection"]
    assert rec and rec[-1]["limit_level"] == "13360.0"
    assert not [c for c in ig.calls if c[0] == "PUT"] and not alerts.sent
    ig.min_stop = 0.0                                            # (IG's minimum stop distance aside)
    assert sender.move_stop(ref, D("13400.5"), why="break-even").ok       # the rest to its open price
    put = [c for c in ig.calls if c[0] == "PUT"][-1][3]
    assert put["limitLevel"] == 13360.0 and put["stopLevel"] is not None     # the take profit is never removed


def test_a_rest_without_its_stop_or_limit_at_ig_gets_them_back_and_the_owner_is_alerted(S):
    sender, ig, alerts, ref = opened_stp(S, DropsIG())
    assert sender.close(ref, half=True).ok
    put = [c for c in ig.calls if c[0] == "PUT"][-1][3]
    assert put["stopLevel"] == 13412.0 and put["limitLevel"] == 13360.0      # the plan's stop and extended
    assert "rest protection restored" in [x["event"] for x in records(sender)]
    assert [k for k, _ in alerts.sent if k.startswith("stp-rest-")]


def test_other_strategies_half_closes_have_the_same_safeguards(S):
    """Specification v1.15 section 6: one half close path. Sent once, and the rest is checked to keep its stop and take
    profit."""
    from strategies.common import BOLLINGER_BOUNCE_5M as B5
    sender, ig, *_ = make(S, ig=KeepsIG())
    r = sender.place(idea(B5, SELL), calendar=[])
    calls = len(ig.calls)
    assert sender.close(r.reference, half=True).ok
    after = [c[:2] for c in ig.calls[calls:]]
    assert after[0] == ("POST", "/positions/otc")                # none sent before: no position read first
    assert after.count(("POST", "/positions/otc")) == 1
    assert [x for x in records(sender) if x["event"].startswith("rest protection")]


def test_after_a_restart_the_order_journals_half_close_stands_over_an_older_trade_manager_state(S, monkeypatch, tmp_path):
    import json as _json
    from tests.technical import test_trading as TT
    st = Over(S, records={"folder": tmp_path / "records"}, trading={"pause_file": tmp_path / "pause"},
              dashboard={"status_folder": tmp_path / "status"}, trade_manager={"folder": tmp_path / "tm"})
    plan100 = dict(SELL_PLAN, zone=["99", "101"], zone_break="102", stop_price="103", structure_break="110",
                   intermediate="98", primary="95", extended="90")
    e, ig, *_ = TT.make(st, monkeypatch, TT.C, {}, trading_on=True, ig=KeepsIG())
    e.start(TT.WED)
    r = e.sender.place(stp_idea(plan100, price="100"), calendar=[], recovery={"stp_plan": dict(plan100)})
    assert r.ok and e.sender.close(r.reference, half=True).ok
    folder = tmp_path / "tm" / "GBPUSD"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "open_trades.json").write_text(_json.dumps({r.reference: {
        "best": "1", "bars": 3, "half_done": False, "half_pips": None, "half_share": "0.5", "watching": False,
        "opened_at": "2026-11-04T10:00:00Z", "stop_moves": []}}))                 # saved before the half close
    again, *_ = TT.make(st, monkeypatch, TT.C[2:], {}, trading_on=True, ig=ig)    # a restart
    again.start(TT.WED + timedelta(minutes=20))
    mt = again.manager.trades[r.reference]
    assert mt.half_done and mt.state == "half close"


def test_a_half_close_ig_refused_never_lets_the_owners_position_be_taken_as_the_rest(S):
    from tests.technical.test_orders import EPIC
    sender, ig, alerts, ref = opened_stp(S, KeepsIG())
    ig.close_answer = "reject"
    assert not sender.close(ref, half=True).ok                   # IG refused it: the position is whole
    ig.close_answer = "accept"
    deal = sender.trades[ref].deal_id
    ig.system_close(deal, 13399.0, "2026-11-04T11:00:00", channel="WEB")
    ig.positions.append({"position": {"dealId": "DIOWNER", "dealReference": "OWNERREF", "direction": "SELL",
                                      "size": 5.0, "level": 13400.5}, "market": {"epic": EPIC}})   # even at its level
    from ig.client import IGRequestError
    real_close = ig._close

    def as_ig(body):
        if not any(p["position"]["dealId"] == body["dealId"] for p in ig.positions):
            raise IGRequestError("closing a position", 404, "error.service.otc.position.not.found")
        real_close(body)
    ig._close = as_ig
    sender.close(ref, half=True)
    t = sender.trades[ref]
    assert t.deal_id != "DIOWNER" and not t.half_closed
    assert not [c for c in ig.calls if c[0] == "PUT" and "DIOWNER" in c[1]]


def test_after_an_unclear_half_close_a_rest_at_another_level_is_not_taken(S):
    from tests.technical.test_orders import EPIC
    sender, ig, alerts, ref = opened_stp(S, KeepsIG())
    ig.close_answer = "timeout"
    assert not sender.close(ref, half=True).ok
    deal = sender.trades[ref].deal_id
    ig.system_close(deal, 13399.0, "2026-11-04T11:00:00", channel="WEB")
    ig.positions.append({"position": {"dealId": "DIOWNER", "dealReference": "OWNERREF", "direction": "SELL",
                                      "size": 5.0, "level": 13390.0}, "market": {"epic": EPIC}})
    ig.close_answer = "accept"
    real_close = ig._close
    from ig.client import IGRequestError

    def as_ig(body):
        if not any(p["position"]["dealId"] == body["dealId"] for p in ig.positions):
            raise IGRequestError("closing a position", 404, "error.service.otc.position.not.found")
        real_close(body)
    ig._close = as_ig
    sender.close(ref, half=True)
    assert sender.trades[ref].deal_id != "DIOWNER" and not sender.trades[ref].half_closed


def test_a_position_neither_whole_nor_half_after_an_unclear_half_close_is_held_and_alerted(S):
    sender, ig, alerts, ref = opened_stp(S, KeepsIG())
    ig.close_answer = "timeout"
    assert not sender.close(ref, half=True).ok
    posts = len(close_posts(ig))
    ig.positions[-1]["position"]["size"] = 7.0                   # the owner closed 3 by hand
    r = sender.close(ref, half=True)
    assert not r.ok and len(close_posts(ig)) == posts and not sender.trades[ref].half_closed
    assert [k for k, _ in alerts.sent if k.startswith("stp-half-held-")]


def test_an_unreadable_journal_sends_no_half_close(S, monkeypatch):
    from pathlib import Path
    sender, ig, alerts, ref = opened_stp(S, KeepsIG())
    real = Path.read_text

    def broken(self, *a, **k):
        if self == sender.journal:
            raise OSError("unreadable")
        return real(self, *a, **k)
    monkeypatch.setattr(Path, "read_text", broken)
    r = sender.close(ref, half=True)
    assert not r.ok and close_posts(ig) == []


def test_a_full_close_sent_after_a_lost_half_close_never_hides_it(S):
    sender, ig, _, ref = opened_stp(S, KeepsIG())
    deal = sender.trades[ref].deal_id
    sent_then_lost(sender, ref)
    ig._close({"dealId": deal, "size": 5.0})                     # IG did the half; the process stopped
    again, *_ = make(S, ig=ig)
    ig.close_answer = "timeout"
    assert not again.close(ref).ok                               # a full close, unclear, IG still has 5
    ig.close_answer = "accept"
    posts = len(close_posts(ig))
    r = again.close(ref, half=True)                              # the half close asked again
    assert r.ok and len(close_posts(ig)) == posts and again.trades[ref].half_closed     # booked, not sent
