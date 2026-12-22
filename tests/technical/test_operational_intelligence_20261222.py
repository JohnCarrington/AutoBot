"""The operational release (owner, 22 December 2026: "Consolidate and complete the outstanding AutoBot improvements as
one operational release"; decisions A to G): the common trading hours for the slow grind; the movement's destination
manages every trade (the trend strategies' premise restored, the rotation premise in a range, consolidation protects
and hands over to the range's edges); one validation step judges the movement, its destination and the structural
reward against the strategy's own stop; the PMA's continuous assessment protects or reduces open trades. Made-up
Market Intelligence; contacts nobody."""

from datetime import datetime, timezone
from decimal import Decimal as D
from types import SimpleNamespace as NS

from analyser import regime as RG
from analyser.journey import ZoneRef

UTC = timezone.utc


def U(h, m=0, d=22):
    return datetime(2026, 12, d, h, m, tzinfo=UTC)


# ---- 1. trading hours ------------------------------------------------------------------------------------------------

def _settings(**extra):
    import tempfile
    from pathlib import Path
    from config.settings_loader import load_settings
    from tests.functional.test_breakout_hourly_range_setup_20261220 import PROD_20261208, PROGRAMME
    sw = dict(PROD_20261208) | {k: "on" for k in PROGRAMME} | extra
    p = Path(tempfile.mkdtemp()) / "switches.env"
    p.write_text("".join(f"{k}={v}\n" for k, v in sw.items()))
    return load_settings(switches_from=p).for_pair("GBPUSD")


def test_the_slow_grind_keeps_the_common_trading_hours():
    from strategies.common import SLOW_GRIND, may_open
    s = _settings()
    assert any("outside the trading hours" in r for r in may_open(s, "GBPUSD", SLOW_GRIND, U(2, 35)))   # 22 Dec 02:35
    assert may_open(s, "GBPUSD", SLOW_GRIND, U(10, 0)) == []
    assert any("outside the trading hours" in r for r in may_open(s, "GBPUSD", SLOW_GRIND, U(20, 45)))


def test_the_ema_pullback_keeps_them_with_its_existing_switch_on():
    from strategies.common import EMA_PULLBACK, may_open
    on = _settings(EMA_PULLBACK_TRADING_HOURS="on")
    assert any("outside the trading hours" in r for r in may_open(on, "GBPUSD", EMA_PULLBACK, U(2, 48)))
    assert may_open(on, "GBPUSD", EMA_PULLBACK, U(10, 0)) == []


# ---- C: the movement's destination manages every directional trade ------------------------------------------------------

def _ctx(regime="RANGING", direction="none", journey=None, since=U(1, 0), edge=None):
    top = ZoneRef(D("12793.1"), D("12802.6"), "Major", "daily R1")
    bottom = ZoneRef(D("12748.7"), D("12756.5"), "Major", "daily S1")
    r = NS(regime=regime, direction=direction, since_utc=since, cause="", cause_detail="", range_low=D("12748.7"),
           range_high=D("12802.6"), top_zone=top, bottom_zone=bottom, last_edge=edge)
    return NS(regime=r, candle_utc=U(2, 30), journey=journey, hourly=NS(state="ranging"), points_per_pip=D(1))


def test_the_trend_strategies_get_their_premise_back_and_a_rotation_inside_a_range():
    from strategies.common import BREAKOUT, EMA_PULLBACK, SLOW_GRIND, trade_premise
    s = _settings()
    for strategy in (SLOW_GRIND, EMA_PULLBACK):
        p = trade_premise(s, strategy, "sell", _ctx())
        assert p["kind"] == RG.EDGE and p["far_edge"] == "bottom" and p["destination"]["low"] == "12748.7"
    assert trade_premise(s, BREAKOUT, "sell", _ctx()) is None          # its movement is beyond the range


def test_a_trade_with_the_journey_during_its_correction_trades_its_resumption():
    from strategies.common import SLOW_GRIND, trade_premise
    j = NS(destination=ZoneRef(D("12740.2"), D("12750"), "Major", "daily S3"), live=True, direction="down",
           at_destination=False, status="UNDER WAY")
    p = trade_premise(_settings(), SLOW_GRIND, "sell", _ctx("CORRECTION", "down", journey=j))
    assert p["kind"] == RG.JOURNEY and p["destination"]["reference"] == "daily S3"


def test_consolidation_during_a_journey_protects_and_hands_over_to_the_range():
    p = {"kind": RG.JOURNEY, "journey": "down", "side": "sell", "read_candle_utc": "2026-12-22T00:00:00Z",
         "arrived": False, "done": False, "destination": None}
    ev, why, q = RG.management_event(p, _ctx(since=U(1, 0)), None, None, D(3))
    assert ev == RG.PROTECT and "consolidation" in why
    assert q["kind"] == RG.EDGE and q["far_edge"] == "bottom" and not q["done"]
    later = _ctx(since=U(1, 0), edge=RG.EdgeEvent("bottom", "rejected", U(3, 20), D("12748.0"), 2,
                                                     ZoneRef(D("12748.7"), D("12756.5"), "Major", "S1")))
    ev2, _, _ = RG.management_event(q, later, None, None, D(3))
    assert ev2 == RG.REJECTION_EVENT                                    # then M-3 at the far edge: close


# ---- D: the trade manager's protect and reduce (existing actions) -----------------------------------------------------

def _manager(direction="sell", fill="12756.5", half_done=False):
    from trade_manager.manager import TradeManager
    m = TradeManager.__new__(TradeManager)
    calls = []
    t = NS(reference="AB1", open=True, direction=direction, fill=D(fill), half_done=half_done)
    m.trades = {"AB1": t}
    m._structure_break_even = lambda t, why: calls.append("break-even")
    m._structure_half = lambda t, price, why, at: calls.append("half")
    m._record = lambda t, d: calls.append("hold")
    return m, calls


def test_protect_moves_to_break_even_only_in_profit():
    m, calls = _manager()
    assert m.protect("AB1", "x", D("12750.0")) is True and calls == ["break-even"]
    m, calls = _manager()
    assert m.protect("AB1", "x", D("12760.0")) is False and calls == ["hold"]


def test_reduce_half_closes_once_and_protects():
    m, calls = _manager()
    m.reduce("AB1", "x", D("12750.0"), U(3))
    assert calls == ["half", "break-even"]
    m, calls = _manager(half_done=True)
    m.reduce("AB1", "x", D("12750.0"), U(3))
    assert calls == ["break-even"]


# ---- A/B: one validation step: the movement, its destination, the structural reward ----------------------------------

def _recorder(mi, reading=None):
    from trading.prospective_recording import ProspectiveRecorder
    rec = ProspectiveRecorder.__new__(ProspectiveRecorder)
    rec.s, rec.warned, rec._direction = NS(market=NS(points_per_pip="1"), switches=NS()), True, reading
    rec.e = NS(context_source=NS(last=(None, mi)))
    return rec


def _mi(edge=None):
    from tests.technical.test_pma_direction_20261221 import mi
    m = mi()
    m.barriers = ()
    m.regime = NS(regime="RANGING", range_low=D("12756.5"), range_high=D("12793.1"), last_edge=edge)
    return m


def test_an_idea_into_a_reached_range_edge_is_refused():
    edge = NS(edge="bottom", kind="testing", test=8, extreme=D("12757.8"), time_utc=U(1, 15))
    why = _recorder(_mi(edge))._structural_refusal("slow grind", "sell", D("12764.3"),
                                                     {"stop": D("12779.3"), "target": D("12744.3")})
    assert why and "already reached" in why


def test_an_idea_with_too_little_room_is_refused_and_one_with_room_is_not():
    rec = _recorder(_mi())
    why = rec._structural_refusal("EMA pullback", "sell", D("12760.0"), {"stop": D("12772.0"), "target": D("12730.0")})
    assert why and "below the 0.5 reference" in why and "the range bottom" in why            # 3.5 / 12 = 0.3
    assert rec._structural_refusal("range trade", "sell", D("12790.5"),
                                   {"stop": D("12802.5"), "target": D("12770.5")}) is None   # 20 / 12
    assert rec._structural_refusal("STP structural", "sell", D("12760.0"), {"stop": D("12772.0")}) is None


def test_the_breakout_beyond_the_edge_is_not_refused_as_reached():
    edge = NS(edge="top", kind="testing", test=3, extreme=D("12793.0"), time_utc=U(9))
    rec = _recorder(_mi(edge))
    assert rec._structural_refusal("breakout", "buy", D("12795.0"), {"stop": D("12783.0"), "target": None}) is None


# ---- A: the EMA pullback's admission is the validation step ------------------------------------------------------------

def test_the_ema_pullback_is_validated_by_the_pma_instead_of_the_analysers_table():
    from strategies.common import EMA_PULLBACK, pma_validated
    assert pma_validated(_settings(PMA_DIRECTIONAL_ASSESSMENT="on", PMA_DIRECTIONAL_VALIDATION="on"), EMA_PULLBACK)
    assert not pma_validated(_settings(PMA_DIRECTIONAL_VALIDATION="off"), EMA_PULLBACK)


# ---- D/F/G: the continuous assessment of open trades ------------------------------------------------------------------

def _reading(direction=None, confirmation="confirmed", developing_against=None):
    return {"materialising": {"direction": direction, "confirmation": confirmation, "category": "range rotation",
                              "why": "w"},
            "immediate": {"developing_against": developing_against}}


def test_an_open_trade_against_the_confirmed_movement_is_protected():
    rec = _recorder(_mi(), _reading("up"))
    acts = rec.movement_action(NS(direction="sell", premise={"kind": "edge trade"}, opened_at=U(2)), D("12760"))
    assert [a for a, _ in acts] == ["protect"]


def test_a_failing_movement_is_protected_and_a_healthy_one_left_alone():
    rec = _recorder(_mi(), _reading(None, "developing", developing_against="down"))
    assert [a for a, _ in rec.movement_action(NS(direction="sell", premise={"k": 1}, opened_at=U(2)), D("12760"))] \
        == ["protect"]
    rec = _recorder(_mi(), _reading("down"))
    assert rec.movement_action(NS(direction="sell", premise={"k": 1}, opened_at=U(2)), D("12760")) == []


def test_a_trade_without_a_premise_is_reduced_at_its_reached_destination():
    edge = NS(edge="bottom", kind="testing", test=1, extreme=D("12757.0"), time_utc=U(2, 45))
    rec = _recorder(_mi(edge), _reading("down"))
    acts = rec.movement_action(NS(direction="sell", premise=None, opened_at=U(2, 35)), D("12758"))
    assert [a for a, _ in acts] == ["reduce"]
    before = rec.movement_action(NS(direction="sell", premise=None, opened_at=U(3)), D("12758"))
    assert before == []                                 # the edge was reached before it opened
