"""STP projection techniques, trade execution (owner, 16 December 2026: design stp_projection_functional_design_step1
_20261216.md revision 2, 082760d; decisions A, B, C (C4-b) and H). Technical acceptance tests; contacts nobody.

  * R1 (STP_PROJECTED_INTERMEDIATE): the trade manager's ordered part steps (a third at the projected intermediate with
    break-even, the protection of the rest on an hourly close beyond it, a third at the primary, the rest to the take
    profit), each once, restart-safe, retried on its own timer; the order sender's part closes by step name (rounded
    down to the broker's stake step, skipped under its smallest stake, never twice after an unclear answer or a
    restart), journalled as "part closed"; total_pips weights every part.
  * R2 with C4-b (STP_TDST_STOP): the constant-money-risk stake, rounding down, the under-minimum fallback, and safety
    rule 6's one exception.
  * Switch-off identity: with every new switch off, the manager's decisions and the order sender's calls are exactly
    as before."""

import json
from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from config.settings_loader import load_settings
from orders.sender import PART_CLOSED, PART_SKIPPED, Trade
from safety.rules import AccountFunds, Order, decide, order_for
from strategies.common import BREAKOUT, BUY, SELL, STP_STRUCTURAL
from strategies.stp_structural.strategy import trade_exits
from tests.technical.test_orders import Over, idea, make, records
from tests.technical.test_stp_structural_20261207 import (BUY_PLAN, SELL_PLAN, KeepsIG, close_posts, place,
                                                         stp_idea)
from tests.technical.test_trade_manager import WED, bar
from trade_manager.manager import (CLOSE_NOT_DONE, HALF_CLOSE, PART_SKIPPED as M_SKIPPED, STOP_MOVED,
                                   TAKE_PROFIT_AT_IG, TradeManager, plan)

ON = ("slow_grind", "ema_pullback", "bollinger_bounce", "range_trade", "breakout", "level_reversal",
      "bollinger_bounce_5m", "stp_structural", "stp_opportunities", "stp_bidirectional")
PI = "projected intermediate"
R1 = {"candidates": [{"price": "13392", "class": "Moderate"}], "pi_share": "0.3333", "primary_share": "0.3333",
      "stop_buffer": "4"}
R1_PLAN = dict(SELL_PLAN, r1=R1)                   # fill 13400: PI 8 pips, primary 20, extended 40


@pytest.fixture
def S(pretend_switches, tmp_path):
    s = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    return Over(s, switches={k: True for k in ON}, orders={"folder": tmp_path / "orders"},
                safety={"folder": tmp_path / "safety"}, trade_manager={"folder": tmp_path / "tm"})


def on(S, **more):
    sw = {k: True for k in ON} | {"stp_projected_intermediate": True} | more
    return Over(S, switches=sw)


class Parts:
    """A sender confirming everything at the manager's price, recording every call with its keywords."""
    def __init__(self, answers=None):
        self.closes, self.moves, self.answers = [], [], dict(answers or {})

    def close(self, reference, **kw):
        self.closes.append(kw)
        got = self.answers.get(kw.get("step"))
        if callable(got):
            got = got()
        if got is not None:
            return got
        what = "part closed" if kw.get("step") else ("half closed" if kw.get("half") else "closed")
        return SimpleNamespace(ok=True, what=what, level=kw.get("price"), reasons=[],
                               part_share=kw.get("share"))

    def move_stop(self, reference, level, **kw):
        self.moves.append(level)
        return SimpleNamespace(ok=True, what="stop moved", reasons=[])


def r1_trade(S, p=R1_PLAN, fill="13400", ref="R"):
    sell = p["trade"] == "SELL"
    return plan(S, ref, STP_STRUCTURAL, SELL if sell else BUY, WED, D(fill), D(fill), D("12"), [], None,
                exits=trade_exits(S, SELL if sell else BUY, D(fill), p))


def hour(start, close, low=None, high=None):
    x = D(str(close))
    return SimpleNamespace(start=start, end=start + timedelta(hours=1), sell_close=x, buy_close=x + D("1.5"),
                           sell_low=D(str(low if low is not None else close)),
                           sell_high=D(str(high if high is not None else close)))


def manager(S, sender, clock):
    return TradeManager(S, sender, now=lambda: clock["t"], ig_confirms=True)


def steps_sent(sender):
    return [c.get("step") for c in sender.closes if c.get("step")]


# ---- switch-off identity -------------------------------------------------------------------------------------------

def run_old_day(S, p):
    sender, clock = Parts(), {"t": WED}
    m = manager(S, sender, clock)
    t = r1_trade(S, p)
    m.add(t)
    for b in (bar(WED, 13400, 13400.5, 13399.5, 13400), bar(WED, 13399, 13399, 13390, 13391),
              bar(WED, 13391, 13391, 13388, 13389), bar(WED, 13389, 13389, 13378, 13379),
              bar(WED, 13379, 13380, 13377, 13378), bar(WED, 13378, 13378, 13357, 13358)):
        m.on_bar(b)
    return t, sender, m


def test_switch_off_the_r1_block_changes_nothing_in_the_managers_decisions_or_the_senders_calls(S):
    plain_t, plain_s, _ = run_old_day(S, SELL_PLAN)
    r1_t, r1_s, m = run_old_day(S, R1_PLAN)                      # the plan carries r1, the switch is off
    assert [(d.kind, d.price, d.pips, d.part, d.why) for d in plain_t.decisions] == \
        [(d.kind, d.price, d.pips, d.part, d.why) for d in r1_t.decisions]
    assert plain_s.closes == r1_s.closes == [{"half": True, "why": plain_t.decisions[0].why, "price": D("13380")}]
    assert plain_s.moves == r1_s.moves and r1_t.partials is None and r1_t.protect is None
    assert r1_t.total_pips() == D("20") * D("0.5") + D("40") * D("0.5")
    assert trade_exits(S, SELL, D("13400"), R1_PLAN) == trade_exits(S, SELL, D("13400"), SELL_PLAN)


def test_switch_off_the_saved_state_and_decision_rows_are_as_before(S):
    sender, clock = Parts(), {"t": WED}
    m = manager(S, sender, clock)
    t = r1_trade(S, R1_PLAN)
    m.add(t)
    m.on_bar(bar(WED, 13400, 13400.5, 13399.5, 13400))
    saved = json.loads(m.state_file.read_text())["R"]
    assert "parts" not in saved and "protect" not in saved
    m.hourly_protection("R", [hour(WED, 13380)])                 # nothing armed: nothing happens
    assert sender.moves == [] and t.stop_level is None
    rows = [json.loads(x) for x in m.journal.read_text().splitlines()] if m.journal.exists() else []
    assert all("step" not in r for r in rows)


def test_switch_off_the_order_senders_place_and_close_are_as_before_with_an_r2_plan(S):
    p = dict(SELL_PLAN, r2={"tdst": "13411", "timeframe": "1h", "published_zone_break": "13402",
                           "stop_price_switch_off": "13406", "reward_to_risk": "1.3"})
    sender, ig, *_ = make(S, ig=KeepsIG(), quote=(D("13400"), D("13401.5")))
    calls = []
    sender.quote = lambda: calls.append(1) or (D("13400"), D("13401.5"))
    assert not place(sender, p, paused=True).ok and calls == []    # the safety rules first, the quote not read
    r = place(sender, p)
    assert r.ok and len(calls) == 1
    body = ig.orders_sent()[-1][3]
    assert body["size"] == 10.0 and body["stopDistance"] == 12.0     # the plan's stop 13412 from the bid, £10
    rec = [x for x in records(sender) if x["event"] == "sending"][-1]
    assert "applied_at_entry" not in rec["recovery"]["stp_plan"]["r2"]
    n = len(ig.calls)
    assert sender.close(r.reference, half=True).ok
    assert ig.calls[n][:2] == ("POST", "/positions/otc") and ig.calls[n][3]["size"] == 5.0
    assert [x["event"] for x in records(sender) if x["event"] in ("half closed", PART_CLOSED)] == ["half closed"]


# ---- R1: thirds with an extended destination ---------------------------------------------------------------------

def test_the_exits_carry_the_part_steps(S):
    s = on(S)
    ex = trade_exits(s, SELL, D("13400"), R1_PLAN)
    assert [(p["step"], p["at_pips"], p["share"]) for p in ex["partials"]] == [(PI, D("8"), D("0.3333")),
                                                                               ("primary", D("20"), D("0.3333"))]
    t = r1_trade(s)
    assert t.half_at_pips is None and t.break_even_after == D("8") and t.take_profit_pips == D("40")
    assert t.partials[0]["protect"] == {"level": "13392", "beyond_pips": D("3"), "buffer_pips": D("4")}


def thirds_day(s, sender=None, clock=None):
    sender, clock = sender or Parts(), clock or {"t": WED}
    m = manager(s, sender, clock)
    t = r1_trade(s)
    m.add(t)
    m.on_bar(bar(WED, 13400, 13400.5, 13399.5, 13400))           # the entry bar
    return m, t, sender, clock


def test_thirds_pi_then_break_even_then_protection_on_an_hourly_close_then_primary_then_take_profit(S):
    s = on(S)
    m, t, sender, clock = thirds_day(s)
    m.on_bar(bar(WED, 13399, 13399, 13394, 13395))               # 5 up (buy 13395.5): nothing
    assert sender.closes == []
    clock["t"] = WED + timedelta(minutes=10)
    m.on_bar(bar(WED, 13395, 13395, 13390, 13391))               # buy 13391.5: 8.5 up, the PI 13392 reached
    assert sender.closes == [{"half": True, "why": t.decisions[-1].why, "price": D("13392"), "step": PI,
                              "share": D("0.3333")}]
    assert t.parts_done[PI]["pips"] == "8" and t.state == HALF_CLOSE and t.open
    assert sender.moves == [D("13400")] and t.stop_level == D("13400")            # break-even at once
    assert t.protect and t.protect["target"] == "13396" and not t.protect["done"]
    # an hourly wick beyond the PI never moves the stop; a close 3 pips beyond it does
    h0 = WED + timedelta(minutes=10)
    m.hourly_protection("R", [hour(h0, 13390, low=13380)])        # closes 13390: only 2 beyond
    assert sender.moves == [D("13400")]
    m.hourly_protection("R", [hour(h0 + timedelta(hours=1), 13389)])            # 13392 - 3: at it
    assert sender.moves == [D("13400"), D("13396")] and t.stop_level == D("13396") and t.protect["done"]
    m.hourly_protection("R", [hour(h0 + timedelta(hours=2), 13370)])
    assert len(sender.moves) == 2                                  # done once
    m.on_bar(bar(WED, 13389, 13389, 13378, 13379))               # buy 13379.5: the primary 13380
    assert steps_sent(sender) == [PI, "primary"] and t.parts_done["primary"]["price"] == "13380"
    assert t.stop_level == D("13396")                              # the stop stays where step 2 left it
    m.on_bar(bar(WED, 13378, 13378, 13357, 13358))               # the extended 13360: the take profit at IG
    assert t.state == TAKE_PROFIT_AT_IG and steps_sent(sender) == [PI, "primary"]
    assert t.decisions[-1].part == D("0.3334")
    assert t.total_pips() == D("8") * D("0.3333") + D("20") * D("0.3333") + D("40") * D("0.3334")


def test_an_hourly_candle_finished_before_the_part_never_counts(S):
    s = on(S)
    clock = {"t": WED + timedelta(hours=2)}
    m, t, sender, clock = thirds_day(s, clock=clock)
    m.on_bar(bar(WED, 13395, 13395, 13390, 13391))
    m.hourly_protection("R", [hour(WED, 13380)])                  # ended at 11:00, armed at 12:00
    assert sender.moves == [D("13400")]


def test_the_protection_is_never_backwards(S):
    s = on(S)
    m, t, sender, clock = thirds_day(s)
    m.on_bar(bar(WED, 13395, 13395, 13390, 13391))
    t.stop_level = D("13394")                                     # tighter already (say, moved by hand)
    m.hourly_protection("R", [hour(WED + timedelta(minutes=30), 13385)])
    assert sender.moves == [D("13400")] and t.stop_level == D("13394") and t.protect["done"]


def test_a_buy_mirrors_the_protection(S):
    s = on(S)
    p = dict(BUY_PLAN, r1=dict(R1, candidates=[{"price": "13408"}]))      # fill 13400: PI +8, primary +20
    sender, clock = Parts(), {"t": WED}
    m = manager(s, sender, clock)
    t = r1_trade(s, p)
    m.add(t)
    m.on_bar(bar(WED, 13400, 13400.5, 13399.5, 13400))
    m.on_bar(bar(WED, 13400, 13409, 13400, 13408))               # the bid reaches 13408
    assert steps_sent(sender) == [PI] and t.protect["target"] == "13404"
    m.hourly_protection("R", [hour(WED + timedelta(minutes=10), 13410.9)])      # 2.9 beyond: no
    m.hourly_protection("R", [hour(WED + timedelta(minutes=70), 13411)])        # 3 beyond: the stop to 13404
    assert sender.moves == [D("13400"), D("13404")]


def test_without_an_extended_destination_pi_then_the_take_profit_at_the_primary(S):
    s = on(S)
    p = dict(R1_PLAN, extended=None)
    ex = trade_exits(s, SELL, D("13400"), p)
    assert [x["step"] for x in ex["partials"]] == [PI] and ex["take_profit_pips"] == D("20")
    sender, clock = Parts(), {"t": WED}
    m = manager(s, sender, clock)
    t = r1_trade(s, p)
    m.add(t)
    m.on_bar(bar(WED, 13400, 13400.5, 13399.5, 13400))
    m.on_bar(bar(WED, 13395, 13395, 13390, 13391))
    m.on_bar(bar(WED, 13389, 13389, 13378, 13379))               # the primary: IG's take profit
    assert steps_sent(sender) == [PI] and t.state == TAKE_PROFIT_AT_IG
    assert t.total_pips() == D("8") * D("0.3333") + D("20") * D("0.6667")


def test_a_bar_through_both_targets_closes_both_parts_in_order(S):
    s = on(S)
    m, t, sender, clock = thirds_day(s)
    m.on_bar(bar(WED, 13399, 13399, 13377, 13378))               # buy 13378.5: past the PI and the primary
    assert steps_sent(sender) == [PI, "primary"] and t.open
    assert [d.price for d in t.decisions if d.step] == [D("13392"), D("13380")]


def test_spread_aware_sell_counts_the_pi_on_the_bid_and_closes_at_the_ask(S):
    s = on(S, stp_spread_aware_exits=True)
    m, t, sender, clock = thirds_day(s)
    m.on_bar(bar(WED, 13395, 13395, 13392, 13393))               # the bid 13392 (the ask 13393.5)
    assert steps_sent(sender) == [PI] and sender.closes[0]["price"] == D("13393.5")
    assert t.parts_done[PI]["pips"] == "6.5"
    off = on(S)
    m2, t2, sender2, _ = thirds_day(off)
    m2.on_bar(bar(WED, 13395, 13395, 13392, 13393))               # without it: the ask 13393.5 is short of it
    assert sender2.closes == []


def test_a_bar_opening_past_the_pi_closes_at_its_open(S):
    s = on(S)
    m, t, sender, clock = thirds_day(s)
    m.on_bar(bar(WED, 13389, 13390, 13388, 13389))               # opens with the ask 13390.5
    assert sender.closes[0]["price"] == D("13390.5")


# ---- R1: restarts between the steps -----------------------------------------------------------------------------------

def restart(s, m, sender, clock, p=R1_PLAN):
    again = TradeManager(s, sender, now=lambda: clock["t"], ig_confirms=True)
    t = r1_trade(s, p)
    t.bars = 1
    assert again.restore(t, m.load_state())
    if m.trades["R"].stop_level is not None:                     # the order sender's record of the moved stop
        t.stop_level = m.trades["R"].stop_level
    again.add(t)
    return again, t


def test_a_restart_between_every_pair_of_steps_never_repeats_a_step(S):
    s = on(S)
    m, t, sender, clock = thirds_day(s)
    m, t = restart(s, m, sender, clock)                            # entry | PI
    m.on_bar(bar(WED, 13395, 13395, 13390, 13391))
    assert steps_sent(sender) == [PI]
    m, t = restart(s, m, sender, clock)                            # PI | protection
    assert PI in t.parts_done and t.protect and t.state == HALF_CLOSE
    m.on_bar(bar(WED, 13391, 13392, 13390, 13391))               # the PI again: never sent twice
    assert steps_sent(sender) == [PI]
    h = WED + timedelta(minutes=30)
    m.hourly_protection("R", [hour(h, 13390)])                     # read, not beyond
    m, t = restart(s, m, sender, clock)                            # the candle read is kept
    assert t.protect["last_hour"] == h.strftime("%Y-%m-%dT%H:%M:%SZ")
    m.hourly_protection("R", [hour(h, 13389), hour(h + timedelta(hours=1), 13389)])
    assert sender.moves == [D("13400"), D("13396")]               # only the new candle counted
    m, t = restart(s, m, sender, clock)                            # protection | primary
    assert t.protect["done"] and t.stop_level == D("13396")
    m.on_bar(bar(WED, 13389, 13389, 13378, 13379))
    assert steps_sent(sender) == [PI, "primary"]
    m, t = restart(s, m, sender, clock)                            # primary | take profit
    m.on_bar(bar(WED, 13379, 13379, 13379, 13379))               # the primary again: nothing
    assert steps_sent(sender) == [PI, "primary"]
    m.on_bar(bar(WED, 13378, 13378, 13357, 13358))
    assert t.state == TAKE_PROFIT_AT_IG
    assert t.total_pips() == D("8") * D("0.3333") + D("20") * D("0.3333") + D("40") * D("0.3334")


# ---- R1: the broker does not confirm a part ------------------------------------------------------------------------

def test_a_part_not_confirmed_is_taken_back_and_tried_again_on_its_own_timer(S):
    s = on(S)
    answers = {PI: SimpleNamespace(ok=False, what="close not done", reasons=["no clear answer"])}
    sender = Parts(answers)
    m, t, sender, clock = thirds_day(s, sender)
    m.on_bar(bar(WED, 13395, 13395, 13390, 13391))
    assert steps_sent(sender) == [PI] and PI not in t.parts_done and t.state == "hold"
    assert t.part_retry_at[PI] > clock["t"] and [d for d in t.decisions if d.step] == []
    rows = [json.loads(x) for x in m.journal.read_text().splitlines()]
    assert rows[-1]["decision"] == CLOSE_NOT_DONE and rows[-1]["step"] == PI
    m.on_bar(bar(WED, 13391, 13391, 13389, 13390))               # reached again inside the wait: not sent
    assert steps_sent(sender) == [PI] and PI not in t.parts_done
    m.on_bar(bar(WED, 13390, 13390, 13377, 13378))               # the primary waits for the PI too
    assert steps_sent(sender) == [PI] and t.open
    clock["t"] += timedelta(seconds=int(s.orders.close_retry_seconds))
    del sender.answers[PI]
    m.on_bar(bar(WED, 13390, 13390, 13377, 13378))
    assert steps_sent(sender) == [PI, PI, "primary"] and set(t.parts_done) == {PI, "primary"}


def test_a_full_close_in_the_bar_of_a_part_not_done_closes_the_whole_trade(S):
    s = on(S)
    sender = Parts({PI: SimpleNamespace(ok=False, what="close not done", reasons=[])})
    m, t, sender, clock = thirds_day(s, sender)
    m.on_bar(bar(WED, 13395, 13395, 13357, 13358))               # PI, primary and the take profit in one bar
    assert t.state == TAKE_PROFIT_AT_IG and t.decisions[-1].part == D("1") and t.total_pips() == D("40")


# ---- R1: the broker's smallest stake -----------------------------------------------------------------------------------

def test_a_part_under_the_smallest_stake_is_skipped_recorded_and_its_protection_still_applies(S):
    s = on(S)
    sender = Parts({PI: SimpleNamespace(ok=False, what=PART_SKIPPED, reasons=["under the smallest stake"])})
    m, t, sender, clock = thirds_day(s, sender)
    m.on_bar(bar(WED, 13395, 13395, 13390, 13391))
    assert t.parts_done[PI] == {"skipped": True, "why": "under the smallest stake"} and t.state == "hold"
    assert sender.moves == [D("13400")] and t.protect is not None and PI not in t.part_retry_at
    rows = [json.loads(x) for x in m.journal.read_text().splitlines()]
    assert rows[-2]["decision"] == M_SKIPPED and rows[-1]["decision"] == STOP_MOVED
    m.on_bar(bar(WED, 13391, 13391, 13389, 13390))
    assert steps_sent(sender) == [PI]                              # never asked again
    m.on_bar(bar(WED, 13389, 13389, 13357, 13358))
    assert steps_sent(sender) == [PI, "primary"] and t.state == TAKE_PROFIT_AT_IG
    assert t.total_pips() == D("20") * D("0.3333") + D("40") * D("0.6667")


def test_the_part_sizes_are_rounded_down_and_never_under_the_smallest_stake(S):
    sender, *_ = make(on(S))
    t = Trade("R", STP_STRUCTURAL, "sell", D("10"), D("12"), WED, "DI1", D("13400"))
    assert sender._part_size(t, D("0.3333")) == (D("3.33"), "")
    t.size = D("6.67")
    assert sender._part_size(t, D("0.3333")) == (D("3.33"), "")
    t = Trade("R", STP_STRUCTURAL, "sell", D("4"), D("12"), WED, "DI1", D("13400"))          # a C4-b stake
    assert sender._part_size(t, D("0.3333")) == (D("1.33"), "")
    small = Trade("R", STP_STRUCTURAL, "sell", D("1.2"), D("12"), WED, "DI1", D("13400"))
    size, why = sender._part_size(small, D("0.3333"))                # 0.39 < 0.5
    assert size is None and "under the broker's smallest stake" in why
    left = Trade("R", STP_STRUCTURAL, "sell", D("1"), D("12"), WED, "DI1", D("13400"))
    size, why = sender._part_size(left, D("0.6"))                     # 0.6 sent would leave 0.4
    assert size is None and "would leave" in why


# ---- R1: the order sender's part closes ----------------------------------------------------------------------------

class RoundIG(KeepsIG):
    """IG keeps sizes to two decimals."""
    def _close(self, body):
        super()._close(body)
        for p in self.positions:
            p["position"]["size"] = round(p["position"]["size"], 2)


def opened(S, ig=None, p=R1_PLAN):
    s = on(S)
    sender, ig, alerts, *_ = make(s, ig=ig or RoundIG(), quote=(D("13400"), D("13401.5")))
    r = place(sender, p)
    assert r.ok
    return s, sender, ig, alerts, r.reference


def test_each_part_is_sent_once_by_step_and_journalled_as_a_part_close(S):
    s, sender, ig, alerts, ref = opened(S)
    r = sender.close(ref, half=True, step=PI, share=D("0.3333"), why="PI")
    assert r.ok and r.what == PART_CLOSED and r.part_share == D("0.333")
    assert close_posts(ig)[-1][3]["size"] == 3.33
    r2 = sender.close(ref, half=True, step="primary", share=D("0.3333"), why="primary")
    assert r2.ok and close_posts(ig)[-1][3]["size"] == 3.33 and len(close_posts(ig)) == 2
    t = sender.trades[ref]
    assert t.size == D("3.34") and t.opened_size == D("10") and not t.half_closed
    assert t.as_open_trade(D("10")).size_gbp_per_pip == D("3.340")
    rows = [x for x in records(sender) if x["event"] == PART_CLOSED]
    assert [(x["step"], x["size"], x["remaining_size"], x["part_share"]) for x in rows] == [
        (PI, "3.33", "6.67", "0.333"), ("primary", "3.33", "3.34", "0.333")]
    again = sender.close(ref, half=True, step=PI, share=D("0.3333"))   # asked again: booked, not sent
    assert again.ok and len(close_posts(ig)) == 2
    # the rest keeps its stop and its take profit at the extended destination (sent as that level: owner, 17 Dec)
    rest = next(p["position"] for p in ig.positions if p["position"]["dealId"] == t.deal_id)
    assert rest["limitLevel"] == 13360.0 and not [c for c in ig.calls if c[0] == "PUT"]


def test_after_a_restart_the_parts_and_the_remaining_share_come_from_the_journal(S):
    s, sender, ig, alerts, ref = opened(S)
    assert sender.close(ref, half=True, step=PI, share=D("0.3333")).ok
    again, *_ = make(s, ig=ig)
    t = again.trades[ref]
    assert set(t.parts) == {PI} and t.size == D("6.67") and t.opened_size == D("10")
    assert t.parts[PI]["share"] == D("0.333") and t.parts[PI]["level"] == D("13390")
    assert t.as_open_trade(D("10")).size_gbp_per_pip == D("6.670")


@pytest.mark.parametrize("which", [PI, "primary"])
def test_an_unclear_part_carried_out_late_at_ig_is_never_sent_again(S, which):
    s, sender, ig, alerts, ref = opened(S)
    if which == "primary":
        assert sender.close(ref, half=True, step=PI, share=D("0.3333")).ok
    before = sender.trades[ref].size
    ig.close_answer = "timeout"
    first = sender.close(ref, half=True, step=which, share=D("0.3333"))
    assert not first.ok and first.what == "close not done"
    posts = len(close_posts(ig))
    deal = sender.trades[ref].deal_id
    ig._close({"dealId": deal, "size": 3.33})                     # ... IG carries it out late: a new deal
    ig.close_answer = "accept"
    again = sender.close(ref, half=True, step=which, share=D("0.3333"))
    assert again.ok and again.what == PART_CLOSED and len(close_posts(ig)) == posts
    t = sender.trades[ref]
    assert t.size == before - D("3.33") and t.deal_id != deal and which in t.parts
    assert [x["how"] for x in records(sender) if x["event"] == PART_CLOSED and x["step"] == which] == [
        "an earlier part close found done at IG: not sent again"]


@pytest.mark.parametrize("which", [PI, "primary"])
def test_a_part_done_at_ig_before_a_restart_is_never_sent_again(S, which):
    s, sender, ig, alerts, ref = opened(S)
    if which == "primary":
        assert sender.close(ref, half=True, step=PI, share=D("0.3333")).ok
    t = sender.trades[ref]
    sender._record("close sending", reference=ref, deal_id=t.deal_id, size=D("3.33"), half=False, part=True,
                   step=which, part_share=D("0.3333"), size_before=t.size, size_after=t.size - D("3.33"), why="x")
    ig.positions[-1]["position"]["size"] = float(t.size - D("3.33"))   # IG did it (kept the deal ID)
    again, *_ = make(s, ig=ig)                                     # a restart: start-up takes IG's size
    posts = len(close_posts(ig))
    r = again.close(ref, half=True, step=which, share=D("0.3333"))
    assert r.ok and len(close_posts(ig)) == posts and which in again.trades[ref].parts
    third, *_ = make(s, ig=ig)
    assert which in third.trades[ref].parts
    assert third.close(ref, half=True, step=which, share=D("0.3333")).ok and len(close_posts(ig)) == posts


def test_a_part_sent_but_not_done_before_a_restart_is_sent_once(S):
    s, sender, ig, alerts, ref = opened(S)
    t = sender.trades[ref]
    sender._record("close sending", reference=ref, deal_id=t.deal_id, size=D("3.33"), half=False, part=True,
                   step=PI, part_share=D("0.3333"), size_before=t.size, size_after=t.size - D("3.33"), why="x")
    again, *_ = make(s, ig=ig)
    assert again.close(ref, half=True, step=PI, share=D("0.3333")).ok and len(close_posts(ig)) == 1


def test_a_position_neither_before_nor_after_a_part_is_held_and_alerted(S):
    s, sender, ig, alerts, ref = opened(S)
    ig.close_answer = "timeout"
    assert not sender.close(ref, half=True, step=PI, share=D("0.3333")).ok
    posts = len(close_posts(ig))
    ig.positions[-1]["position"]["size"] = 8.0                     # the owner closed 2 by hand
    ig.close_answer = "accept"
    r = sender.close(ref, half=True, step=PI, share=D("0.3333"))
    assert not r.ok and len(close_posts(ig)) == posts and PI not in sender.trades[ref].parts
    assert [k for k, _ in alerts.sent if k.startswith("stp-part-held-")]


def test_a_part_ig_refused_is_sent_again(S):
    s, sender, ig, alerts, ref = opened(S)
    ig.close_answer = "reject"
    assert not sender.close(ref, half=True, step=PI, share=D("0.3333")).ok
    ig.close_answer = "accept"
    calls = len(ig.calls)
    assert sender.close(ref, half=True, step=PI, share=D("0.3333")).ok
    assert ig.calls[calls][:2] == ("POST", "/positions/otc")       # IG refused it: sent again, no read first


def test_a_part_under_the_smallest_stake_is_not_sent_and_is_recorded(S):
    s, sender, ig, alerts, ref = opened(S)
    s2 = Over(s, stp_projection={"min_stake_gbp_per_pip": D("4")})
    sender.s = s2
    r = sender.close(ref, half=True, step=PI, share=D("0.3333"))
    assert not r.ok and r.what == PART_SKIPPED and close_posts(ig) == []
    rec = [x for x in records(sender) if x["event"] == PART_SKIPPED][-1]
    assert rec["step"] == PI and "smallest stake" in rec["reason"]


def test_only_an_stp_trade_is_closed_by_part_steps(S):
    s = on(S)
    sender, ig, *_ = make(s, ig=KeepsIG())
    r = sender.place(idea(BREAKOUT, SELL), calendar=[])
    got = sender.close(r.reference, half=True, step=PI, share=D("0.3333"))
    assert not got.ok and close_posts(ig) == []


def test_the_engine_booking_reads_parts_in_the_corrected_figures(S):
    from records.book import corrected_figures
    row = {"open_price": "13400", "direction": "sell", "size_gbp_per_pip": "10",
           "parts": [{"pips": "8", "gbp": "26.66", "share": "0.3333"}, {"pips": "20", "gbp": "66.66", "share": "0.3333"}],
           "half_close": {"pips": "8", "gbp": "26.66"}, "rest": {"pips": "40"}}
    out = corrected_figures(row, "13370")                          # the rest at 30 pips instead
    assert D(out["rest"]["gbp"]) == (D("30") * 10 * D("0.3334")).quantize(D("0.01"))
    assert D(out["pips"]) == (D("8") * D("0.3333") + D("20") * D("0.3333") + D("30") * D("0.3334")).quantize(D("0.1"))
    assert D(out["gbp"]) == D("26.66") + D("66.66") + D("100.02")


# ---- R2 / C4-b: constant money risk ------------------------------------------------------------------------------

R2_PLAN = dict(SELL_PLAN, zone_break="13411", stop_price="13415",
               r2={"tdst": "13410", "timeframe": "1h", "published_zone_break": "13402",
                   "stop_price_switch_off": "13406", "reward_to_risk": "1.3"})


def tdst_on(S, **more):
    return Over(S, switches={k: True for k in ON} | {"stp_tdst_stop": True}, **more)


def test_c4b_golden_case_six_and_fifteen_pips_gives_four_pounds_and_the_same_money_risk(S):
    s = tdst_on(S)
    sender, ig, *_ = make(s, ig=KeepsIG(), quote=(D("13400"), D("13401.5")))
    i = stp_idea(R2_PLAN)
    rec = {"stp_plan": dict(R2_PLAN)}
    r = sender.place(i, calendar=[], recovery=rec)
    assert r.ok
    body = ig.orders_sent()[-1][3]
    assert body["size"] == 4.0 and body["stopDistance"] == 15.0      # £4.00 a pip, the TDST stop 15 pips away
    r2 = i.context["stp_plan"]["r2"]
    assert r2["applied_at_entry"] is True and r2["stake_gbp_per_pip"] == "4.00"
    assert (D(r2["d_on_pips"]), D(r2["d_off_pips"])) == (D("15"), D("6"))
    assert D(r2["money_risk_gbp"]) == D("60") == D(r2["money_risk_switch_off_gbp"])    # 4 x 15 = 10 x 6
    assert rec["stp_plan"] is i.context["stp_plan"]
    sent_rec = [x for x in records(sender) if x["event"] == "sending"][-1]
    assert sent_rec["recovery"]["stp_plan"]["r2"]["stake_gbp_per_pip"] == "4.00"
    assert sender.trades[r.reference].size == D("4") and sender.open_trades()[0].size_gbp_per_pip == D("4")


def test_c4b_the_stake_is_rounded_down_to_the_step(S):
    s = tdst_on(S)
    p = dict(R2_PLAN, r2=dict(R2_PLAN["r2"], stop_price_switch_off="13407"))      # d_off 7: 10 x 7 / 15 = 4.666
    sender, ig, *_ = make(s, ig=KeepsIG(), quote=(D("13400"), D("13401.5")))
    i = stp_idea(p)
    assert sender.place(i, calendar=[], recovery={"stp_plan": dict(p)}).ok
    assert ig.orders_sent()[-1][3]["size"] == 4.66 and i.context["stp_plan"]["r2"]["stake_gbp_per_pip"] == "4.66"


def test_c4b_under_the_smallest_stake_reverts_the_stop_the_zone_break_and_the_stake_with_the_reason(S):
    s = tdst_on(S, stp_projection={"min_stake_gbp_per_pip": D("5")})
    sender, ig, *_ = make(s, ig=KeepsIG(), quote=(D("13400"), D("13401.5")))
    i = stp_idea(R2_PLAN)
    rec = {"stp_plan": dict(R2_PLAN)}
    assert sender.place(i, calendar=[], recovery=rec).ok
    body = ig.orders_sent()[-1][3]
    assert body["size"] == 10.0 and body["stopDistance"] == 6.0       # the normal stake, the switch-off stop
    p = i.context["stp_plan"]
    assert (p["zone_break"], p["stop_price"]) == ("13402", "13406") and i.context["stop_price"] == D("13406")
    assert p["r2"]["applied_at_entry"] is False and "under the broker's smallest stake" in p["r2"]["reason"]
    assert rec["stp_plan"] == p
    sent_rec = [x for x in records(sender) if x["event"] == "sending"][-1]
    assert sent_rec["recovery"]["stp_plan"]["zone_break"] == "13402" and sent_rec["stop_distance"] == "6.0"


def test_c4b_a_quote_outside_the_zone_is_refused_before_anything_is_sent(S):
    s = tdst_on(S)
    sender, ig, *_ = make(s, ig=KeepsIG(), quote=(D("13406"), D("13407.5")))
    assert not sender.place(stp_idea(R2_PLAN), calendar=[], recovery={"stp_plan": dict(R2_PLAN)}).ok
    assert ig.orders_sent() == []


def rule6(s, strategy, size, p=R2_PLAN):
    i = stp_idea(p) if strategy == STP_STRUCTURAL else idea(strategy, SELL)
    o = Order(i, D(size), order_for(s, i).stop_pips)
    d = decide(s, o, [], AccountFunds(D("50000"), WED), WED, False, [])
    return [x for x in d.reasons if x.startswith("the size is")]


def test_rule_6_accepts_the_smaller_stp_stake_only_with_the_switch_on_and_an_r2_plan(S):
    s = tdst_on(S)
    assert rule6(s, STP_STRUCTURAL, "4") == [] and rule6(s, STP_STRUCTURAL, "10") == []
    assert rule6(s, STP_STRUCTURAL, "0") and rule6(s, STP_STRUCTURAL, "10.01")
    assert rule6(S, STP_STRUCTURAL, "4") == ["the size is £4 a pip, not £10"]             # the switch off
    assert rule6(s, STP_STRUCTURAL, "4", SELL_PLAN)                                       # no r2 in the plan
    assert rule6(s, BREAKOUT, "4") == ["the size is £4 a pip, not £10"]                   # any other strategy


def test_rule_7_counts_the_real_stake(S):
    s = tdst_on(S, safety={"max_total_risk_gbp": 65})
    i = stp_idea(R2_PLAN)
    small = Order(i, D("4"), D("15"))                              # £60 at risk
    assert not [x for x in decide(s, small, [], AccountFunds(D("50000"), WED), WED, False, []).reasons
                if x.startswith("total risk")]
    big = Order(i, D("10"), D("15"))
    assert [x for x in decide(s, big, [], AccountFunds(D("50000"), WED), WED, False, []).reasons
            if x.startswith("total risk")]


def test_the_trade_closed_message_lists_every_part_close_by_step():
    """R1 (082760d decision A): the Telegram message shows each part, not only the first under "Half close"."""
    from datetime import datetime, timezone
    from decimal import Decimal as D
    from alerts.trades import PartClose, TradeClosed, closed_text
    from tests.technical.test_alerts import trade
    at = datetime(2026, 12, 15, 11, tzinfo=timezone.utc)
    pi = PartClose(at, D("128580"), D("13"), D("43.33"), "projected intermediate")
    pr = PartClose(at, D("128691"), D("24.1"), D("80.33"), "primary")
    rest = PartClose(at, D("128913"), D("46.3"), D("154.35"), "take profit")
    text = closed_text(TradeClosed(trade(), D("128913"), at, "take profit", D("278.01"), D("27.8"), None, pi, rest,
                                   parts=(("projected intermediate", pi), ("primary", pr))))
    assert "Part close (projected intermediate)" in text and "Part close (primary)" in text
    assert "Half close" not in text and "Rest" in text
    without = closed_text(TradeClosed(trade(), D("128913"), at, "take profit", D("1"), D("1"), None, pi, rest))
    assert "Half close" in without and "Part close" not in without
