"""F07, F08 and F11 of the multi-currency specification (24 December 2026, section 12): the portfolio's orders through the real
order sender and safety rules with a pretend broker, and that nothing of it can act without a loaded profile."""
import json
from datetime import datetime, timedelta
from decimal import Decimal as D

import pytest

from config import profile as pf
from orders.sender import OrderSender
from safety.rules import decide, order_for
from tests.technical.portfolio_kit import UTC, Desk, Pair
from tests.technical.test_orders import EPIC, FakeAlerts, S, PretendIG  # noqa: F401
from trading import campaign as cp
from trading.portfolio_runtime import SenderBroker

NOW = datetime(2026, 1, 12, 9, 0, 1, tzinfo=UTC)


def rig(S, ig, profile="LONG_SLOW", quote=(12700.0, 12700.9), tmp=None):
    d = Desk(profile, file=tmp)
    ig.min_stop = 4.0
    S.sections["portfolio_profile"] = d.p
    sender = OrderSender(S, ig, FakeAlerts(), now=lambda: NOW, sleep=lambda x: None, quote=lambda: quote)
    sender.start()
    d.rt.broker = SenderBroker({"GBPUSD": sender}, d.p)
    ig.journal = sender.journal
    real = ig._fill

    def fill(ref, body, confirm=True):                      # at the asked price, not the pretend broker's fixed one
        real(ref, body, confirm)
        ig.positions[-1]["position"]["level"] = level = quote[1] if body["direction"] == "BUY" else quote[0]
        if confirm:
            ig.confirms[ref]["level"] = level
    ig._fill = fill
    return d, sender


def bodies(ig):
    return [c[3] for c in ig.orders_sent()]


def test_the_sender_opens_it_with_the_structural_stop_the_reserved_size_and_no_limit(S):
    ig = PretendIG()
    d, sender = rig(S, ig)
    d.turn().hour().quote()
    assert "GBPUSD" in d.held, (d.rt.rows[-1], d.reasons())
    b = bodies(ig)[0]
    assert b["direction"] == "BUY" and b["size"] == 0.5 and b["stopDistance"] == 41.9 and b.get("limitDistance") is None
    assert b["guaranteedStop"] is False and len(sender.trades) == 1


def test_a_native_trade_keeps_its_own_stop_and_target(S):
    from tests.technical.test_portfolio_runtime_20261224 import trigger
    ig = PretendIG()
    d, _ = rig(S, ig, "INTRADAY")
    trigger(d).quote()
    b = bodies(ig)[0]
    assert b["stopDistance"] == 15 and b["limitDistance"] == 20


@pytest.mark.parametrize("answer,left,unknown", [
    ({"dealStatus": "REJECTED", "reason": "INSUFFICIENT_FUNDS"}, 0, 0), ("http-400", 0, 0), ("timeout", 1, 1), ("timeout-but-done", 1, 0)])
def test_every_answer_leaves_the_right_place_taken(S, answer, left, unknown):
    ig = PretendIG()
    d, _ = rig(S, ig)
    ig.post_open = answer
    d.turn().hour().quote()
    assert (len(d.book.held), len(d.book.unknown)) == (left, unknown), d.rt.rows[-1]
    assert bool(d.held) == (answer == "timeout-but-done") and len(bodies(ig)) == 1
    d.quote(after=5)
    assert len(bodies(ig)) == 1                             # never sent again


def test_a_close_and_a_stop_move_count_only_when_the_broker_confirms(S):
    from types import SimpleNamespace as N
    ig = PretendIG()
    d, _ = rig(S, ig)
    d.turn().hour().quote()
    x = d.pairs["GBPUSD"]
    ig.positions[0]["position"] |= {"stopLevel": 12659.0, "limitLevel": None}
    ig.positions[0]["market"] |= {"bid": 12720.0, "offer": 12720.9}
    ig.move_answer = "reject"
    x.a.swings.append(N(kind="low", price=D(12690), candle_utc=x.t, known_utc=x.t + timedelta(hours=4)))
    x.close(12720)
    d.hour().quote(12720)
    assert d.held["GBPUSD"].stop == 12659 and d.held["GBPUSD"].protection.price == 12660
    ig.move_answer = "accept"
    d.quote(12720, after=40)
    assert d.held["GBPUSD"].stop == 12689 and ig.positions[0]["position"]["stopLevel"] == 12689
    ig.close_answer = "reject"
    x.close(12600)
    d.hour().quote(12600)
    assert "GBPUSD" in d.held and d.book.held
    ig.close_answer = "accept"
    d.quote(12600, after=40)
    assert not d.held and not d.book.held and not ig.positions


def idea_of(d):
    x = d.pairs["GBPUSD"]
    s = cp.Signal("k", "GBPUSD", cp.LONG, "up", cp.SLOW, x.t, x.a.snapshot(), "m", D(12700))
    p, why = cp.propose_long(d.p, x.a, s, D(12700), D("12700.9"))
    assert p, why
    return SenderBroker({}, d.p)._idea(p, D("0.5"), D("12700.9"), NOW)


def test_without_a_profile_or_reservation_the_safety_rules_refuse(S):
    from safety.rules import AccountFunds
    d = Desk("LONG_SLOW")
    funds = AccountFunds(D(20000), NOW)
    idea = idea_of(d)

    def ask(i):
        return decide(S, order_for(S, i), [], funds, NOW, False)
    assert "no portfolio profile is loaded" in ask(idea).reasons[0]
    S.sections["portfolio_profile"] = pf.load("LONG_CROSS")     # another profile's order
    assert not ask(idea).allowed
    S.sections["portfolio_profile"] = d.p
    assert ask(idea).allowed, ask(idea).reasons
    big = idea_of(d)
    big.context["portfolio"]["size"] = "10.5"
    assert not ask(big).allowed
    bare = idea_of(d)
    bare.context = {}
    assert not decide(S, order_for(S, bare), [], funds, NOW, False).allowed


def test_the_live_service_has_no_way_to_load_a_profile():
    from pathlib import Path
    root = Path(__file__).parents[2]
    for folder in ("prices", "trading", "orders", "safety", "ig", "dashboard"):
        for f in (root / folder).glob("*.py"):
            text = f.read_text()
            assert "config.profile" not in text and "from config import profile" not in text, f
            assert "portfolio_profile =" not in text, f


def test_what_is_written_down_holds_no_secret_and_reads_back(S, tmp_path):
    ig = PretendIG()
    d, _ = rig(S, ig, tmp=tmp_path / "j.jsonl")
    d.turn().hour().quote()
    text = (tmp_path / "j.jsonl").read_text()
    assert [json.loads(x)["event"] for x in text.splitlines()] == ["signal", "sending", "opened"]
    assert not any(w in text.lower() for w in ("password", "api_key", "token", "accountid"))
    assert Pair and EPIC
