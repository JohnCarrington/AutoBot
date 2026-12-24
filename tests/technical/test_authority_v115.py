"""The one decision every order asks (trading/authority.py): what it lets through and what it refuses, both ways, for every
strategy on the same facts. The engine is a stand-in holding facts; the rules are the real ones."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace as NS

import pytest

from market_structure.lifecycle import EXHAUSTION, FAILED_MOVEMENT, Stop
from strategies.common import (BOLLINGER_BOUNCE, DIRECT_MOVEMENT, EMA_PULLBACK, LEVEL_REVERSAL, RANGE_TRADE, SLOW_GRIND,
                               STP_STRUCTURAL)
from trading.authority import Authority

pytestmark = pytest.mark.shared_assessment
T = datetime(2026, 12, 22, 10, 2, tzinfo=timezone.utc)
SEVEN = (EMA_PULLBACK, DIRECT_MOVEMENT, RANGE_TRADE, SLOW_GRIND, STP_STRUCTURAL, BOLLINGER_BOUNCE, LEVEL_REVERSAL)
OTHER = {"up": "down", "down": "up"}


def side(direction):
    return "buy" if direction == "up" else "sell"


@pytest.fixture
def desk(pretend_switches):
    from config.settings_loader import load_settings
    s = load_settings(switches_from=".env.example").for_pair("GBPUSD")
    object.__setattr__(s.switches, "counter_trend_room_check", True)

    class Pr:
        reading, mi = {}, NS(regime=None, hourly=None, barriers=(), price="13000", h4=None, daily=None)
        def direction_now(self): return self.reading
        def _context(self): return self.mi
        def warm_status(self): return {"state": "ready"}
        _ms = None
    e = NS(s=s, prospective=Pr(), tracker=NS(history=[]), partial=None, runner=None, store=None)
    a = Authority(e)
    a.loaded = a.rebuilt = True
    a.missing = lambda: []
    a.rows = {"1d": {"direction": None}, "1w": {"direction": None}, "1h": {}, "5m": {}, "4h": {}}
    a.h4 = NS(reading=lambda: {"ready": True, "direction": a.h4_way, "as_of": "x", "protected": "13000"})
    a.h4_way = None
    a.h1 = NS(candidate=lambda: a.h1_way, early_at=T, as_dict=dict)
    a.h1_way = None
    a.chart = NS(band_at=lambda t, p: NS(upper=D(13100), lower=D(12900)))
    a.guard = NS(last=candle(13000, 13000), ready=lambda f: False)
    return a


def candle(o, c):
    lo, hi = sorted((D(o), D(c)))
    return NS(o=D(o), c=D(c), h=hi, l=lo, candle=NS(start=T - timedelta(minutes=7), end=T - timedelta(minutes=2)))


def confirmed(d):
    return {"materialising": {"direction": d, "confirmation": "confirmed", "why": "HH/HL", "category": "x"}, "immediate": {}}


def ask(a, strategy, d, stop=12, tp=100, **ctx):
    ctx.setdefault("edge_entry", True)                      # the trigger is asked on its own below
    idea = NS(strategy=strategy, direction=side(d), entry_price=D(13000), context=ctx)
    return a(idea, T, (D(13000), D(13001)), D(stop), tp), idea


@pytest.mark.parametrize("d", ["up", "down"])
@pytest.mark.parametrize("strategy", SEVEN)
def test_a_supported_movement_is_let_through_and_not_ready_never_is(desk, strategy, d):
    desk.e.prospective.reading = confirmed(d)
    why, idea = ask(desk, strategy, d)
    assert why is None and idea.context["execution_assessment"]["passed"]
    desk.missing = lambda: ["the Daily structure"]
    assert ask(desk, strategy, d)[0] == "not ready: the Daily structure"


@pytest.mark.parametrize("d", ["up", "down"])
@pytest.mark.parametrize("strategy", SEVEN)
def test_no_strategy_continues_a_stopped_movement(desk, strategy, d):
    desk.e.prospective.reading = confirmed(d)
    for kind in (EXHAUSTION, FAILED_MOVEMENT):
        desk.life.stops = {d: Stop(d, kind, T - timedelta(minutes=30), D(13010), "x")}
        assert "no fresh evidence" in ask(desk, strategy, d)[0]
        assert ask(desk, strategy, OTHER[d])[0] is None or strategy in (
            EMA_PULLBACK, DIRECT_MOVEMENT, RANGE_TRADE, SLOW_GRIND, STP_STRUCTURAL)     # refused as contradicted, not as stopped
        assert "no fresh evidence" not in (ask(desk, strategy, OTHER[d])[0] or "")


@pytest.mark.parametrize("d", ["up", "down"])
def test_a_later_confirmed_rejection_is_its_own_opportunity_and_an_earlier_one_is_not(desk, d):
    at = T - timedelta(minutes=30)
    desk.life.stops = {d: Stop(d, EXHAUSTION, at, D(13010), "x")}
    for strategy in (LEVEL_REVERSAL, BOLLINGER_BOUNCE, RANGE_TRADE):
        assert ask(desk, strategy, d, setup_known_utc=at + timedelta(minutes=5))[0] is None
        assert "no fresh evidence" in ask(desk, strategy, d, setup_known_utc=at)[0]
    for strategy in (EMA_PULLBACK, SLOW_GRIND):
        assert "no fresh evidence" in ask(desk, strategy, d, setup_known_utc=at + timedelta(minutes=5))[0]


@pytest.mark.parametrize("d", ["up", "down"])
def test_a_confirmed_opposite_movement_refuses_what_joins_one(desk, d):
    desk.e.prospective.reading = confirmed(OTHER[d])
    for strategy in (EMA_PULLBACK, SLOW_GRIND, RANGE_TRADE, DIRECT_MOVEMENT):
        assert "confirmed movement is" in ask(desk, strategy, d)[0]
    assert ask(desk, DIRECT_MOVEMENT, d, direct_basis="rotation")[0] is None
    for strategy in (LEVEL_REVERSAL, BOLLINGER_BOUNCE):     # their own confirmed rejection is the developing turn
        assert ask(desk, strategy, d)[0] is None


@pytest.mark.parametrize("d", ["up", "down"])
def test_a_bare_crossing_is_refused_and_each_kind_of_evidence_supports_one(desk, d):
    k = 1 if d == "up" else -1
    assert "a crossing alone" in ask(desk, DIRECT_MOVEMENT, d, direct_basis="ordinary")[0]
    desk.h1_way = d
    assert ask(desk, DIRECT_MOVEMENT, d, direct_basis="ordinary")[0] is None
    desk.h1_way = OTHER[d]
    assert "a crossing alone" in ask(desk, DIRECT_MOVEMENT, d, direct_basis="ordinary")[0]
    desk.h1_way = None
    desk.e.prospective.reading = {"materialising": {"direction": None, "confirmation": "developing"}, "immediate": {"developing_against": OTHER[d], "protected": str(13000 - k)}}
    assert ask(desk, DIRECT_MOVEMENT, d, direct_basis="ordinary")[0] is None        # beyond the broken protection
    desk.e.prospective.reading["immediate"]["protected"] = str(13000 + k)
    assert "a crossing alone" in ask(desk, DIRECT_MOVEMENT, d, direct_basis="ordinary")[0]


@pytest.mark.parametrize("d", ["up", "down"])
def test_stp_needs_more_than_its_zone_being_reached(desk, d):
    k = 1 if d == "up" else -1
    plan = {"zone": ["12990", "13010"]}
    assert "nothing yet supports" in ask(desk, STP_STRUCTURAL, d, stp_plan=plan)[0]
    desk.guard.last = candle(13000 - 3 * k, 13000 - k)      # closed the trade's way inside the zone, price past the close
    assert ask(desk, STP_STRUCTURAL, d, stp_plan=plan)[0] is None
    desk.guard.last = candle(13000 + 3 * k, 13000 - k)      # closed the other way
    assert "nothing yet supports" in ask(desk, STP_STRUCTURAL, d, stp_plan=plan)[0]


@pytest.mark.parametrize("d", ["up", "down"])
@pytest.mark.parametrize("strategy", SEVEN)
def test_fix_b_asks_every_strategy_with_its_own_stop(desk, strategy, d):
    desk.e.prospective.reading = confirmed(d)
    desk.rows["1d"]["direction"] = OTHER[d]
    entry = 13001 if d == "up" else 13000
    k = 1 if d == "up" else -1
    desk.chart = NS(band_at=lambda t, p: NS(upper=D(entry + 18), lower=D(entry - 18)))
    assert ask(desk, strategy, d, stop=12)[0] is None                                   # exactly 1.5 times
    assert "counter-trend" in ask(desk, strategy, d, stop=D("12.1"))[0]
    desk.swings = [("swing", D(entry + 17 * k))]
    assert "counter-trend" in ask(desk, strategy, d, stop=12)[0]
    desk.rows["1d"]["direction"] = d
    assert ask(desk, strategy, d, stop=12)[0] is None                                   # with the trend: not asked


@pytest.mark.parametrize("strategy,limit", [(SLOW_GRIND, None), (EMA_PULLBACK, 2)])
def test_the_trigger_must_still_be_reached_on_the_quote_the_order_gets(desk, strategy, limit):
    desk.e.prospective.reading = confirmed("up")
    idea = NS(strategy=strategy, direction="buy", entry_price=D(13001), context={})
    assert "no longer reaches" in desk(idea, T, (D(13000), D(13001)), D(12), 30)
    idea.entry_price = D(12997)
    got = desk(idea, T, (D(13000), D(13001)), D(12), 30)
    assert ("slippage" in got) if limit else got is None


def test_an_error_in_the_judgement_is_a_refusal(desk):
    desk.e.prospective.direction_now = lambda: 1 / 0
    assert "could not be judged" in ask(desk, SLOW_GRIND, "up")[0]


def test_the_judgement_reads_the_same_facts_the_same_way_twice_and_changes_none(desk):
    desk.e.prospective.reading = confirmed("up")
    before = (dict(desk.life.stops), dict(desk.rows))
    assert ask(desk, SLOW_GRIND, "up")[0] == ask(desk, SLOW_GRIND, "up")[0]
    assert (dict(desk.life.stops), dict(desk.rows)) == before


# ---- a trade whose movement failed (section 4.4): no entry on the same premise, through a restart too ------------------------------

@pytest.mark.parametrize("d", ["up", "down"])
@pytest.mark.parametrize("past", [False, True])
def test_no_entry_on_a_failed_premise_until_fresh_evidence_also_after_a_restart(desk, tmp_path, d, past):
    import json
    from market_structure.lifecycle import Lifecycle, M5Fact
    f = tmp_path / "decisions.jsonl"
    desk.e.book = NS(decisions_file=f, decision=lambda kind, t, **k: f.open("a").write(json.dumps(
        {"time_utc": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "kind": kind} | k) + "\n"))
    five = timedelta(minutes=5)
    far, step = D(13020) if d == "up" else D(12980), 1 if d == "up" else -1
    facts = [M5Fact(T + i * five, far - step * 5, direction=d, established=T - five, extreme=far, phase="correction") for i in range(3)]
    desk.life = Lifecycle()
    for x in facts[:2]:
        desk.life.candle(x)
    beyond = far + step * 10                                # a failed passage 10 past the leg's own furthest price
    desk.trade_failed(facts[1].at, d, "R1" if past else "protected M5 swing 13000", beyond if past else None)
    desk.life.candle(facts[2])
    kept = desk.life.as_dict()["stopped"]
    assert "no fresh evidence" in desk.life.refusal(d) and desk.life.refusal(OTHER[d]) is None
    # the restart: the same facts from the stored candles, the failure from the journal
    rows = [{"at": x.at, "fact": x} for x in facts]
    desk.e.prospective._ms = NS(past=rows)
    desk._fact = lambda raw: raw["fact"]
    desk._rebuild()
    assert desk.life.as_dict()["stopped"] == kept
    frozen = beyond if past else far
    for n, (price, valid) in enumerate(((frozen, False), (frozen + step, True))):               # at the frozen price; past it
        desk.life.candle(M5Fact(T + (4 + n) * five, price, direction=d, established=T - five, extreme=far, phase="continuation"))
        assert (desk.life.refusal(d) is None) == valid


@pytest.mark.parametrize("d,upper,lower,why", [                                # the quote 13000 / 13001, a 12-pip stop
    ("up", 13006, 12990, "5.0 pips to the strategy's own target is less than half"), ("up", 13007, 12990, None), ("up", 13001, 12990, "already reached"),
    ("down", 13010, 12994, "5.0 pips to the strategy's own target is less than half"), ("down", 13010, 12993, None), ("down", 13010, 12999, "already reached"),
])
def test_the_range_trades_reward_is_to_the_opposite_band_it_closes_at_never_its_safety_target(desk, d, upper, lower, why):
    desk.e.prospective.reading = confirmed(d)
    desk.e.tracker.history = [(NS(upper=D(upper), lower=D(lower), candle=NS(start=T)), None)]
    got, idea = ask(desk, RANGE_TRADE, d)
    assert got is None if why is None else why in got, got
    if why is None:
        assert idea.context["execution_assessment"]["reward"]["reward_pips"] == "6"
    assert ask(desk, SLOW_GRIND, d)[0] is None                                  # its own rule: the range trade's only
