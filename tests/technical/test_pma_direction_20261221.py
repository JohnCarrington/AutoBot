"""The PMA's continuous directional assessment and P6 (owner, 21 December 2026: proposal 60f9272 P1-P6 approved: "Keep
refusing when unresolved; approve the 5-minute structure; display only"; "publish the common PMA assessment for all
eight strategies. Retain operational PMA validation for Slow Grind and Range Trade only"; "A correction must not be
mistaken for a trend reversal"; "Directional confirmation must not replace STP's entry-zone requirements or the
strategies' own setup rules"; "Unresolved ordinary opportunities continue to admit. Unresolved opposing positions remain
refused under the revised opposite-position rule"; "Open-position reassessments are display only").

Made-up structure and Market Intelligence readings; contacts nobody."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace as NS

import pytest

from config.switches import OPTIONAL as DEFAULTS, SWITCHES
from pma import direction as P
from safety.rules import AccountFunds, OpenTrade, decide, order_for
from strategies.common import BUY, EMA_PULLBACK, LSR, RANGE_TRADE, SELL, SLOW_GRIND, STP_STRUCTURAL, Idea
from tests.technical.test_opposite_position import go, idea, rule12, settings  # noqa: F401
from tests.technical.test_trading import U

UTC = timezone.utc
T = U(2026, 11, 4, 10, 0)


# ---- made-up readings ------------------------------------------------------------------------------------------------

def mi(h4_dir="BEARISH", cond="CORRECTION_ACTIVE", state="ranging", hdir="none", trend=None, consolidation=False):
    return NS(as_of=T, h4=NS(direction=h4_dir, condition=cond, invalidation=D("12820.7")),
              hourly=NS(state=state, direction=hdir, trend=trend, upper=D("12793.1"), lower=D("12756.5"),
                        consolidation=consolidation))


def ob(leg="up", phase="continuation", reading="up", breach=False, invalidated=False, quality="ok", price="12786.0"):
    lg = None if leg is None else NS(direction=leg, invalidated=invalidated, breach=breach,
                                     protected=NS(price=D("12782.5")), extreme=D("12802.6"),
                                     established=datetime(2026, 12, 21, 14, 50, tzinfo=UTC))
    f = NS(leg=lg, structure=NS(direction=reading), last_price=D(price),
           last_observed=datetime(2026, 12, 21, 14, 55, tzinfo=UTC), quality=quality)
    return NS(ctx=NS(frames={"5m": f}), phases=NS(now=lambda tf: phase))


def r(o, m=None):
    return P.reading(o, m if m is not None else mi(), T)


# ---- P1: the immediate movement (the shared 5-minute structure) ---------------------------------------------------------

def test_an_intact_confirmed_leg_is_the_movement_materialising():
    a = r(ob())
    m = a["materialising"]
    assert (m["direction"], m["confirmation"], m["category"], m["destination"]) == ("up", "confirmed", P.ROTATION,
                                                                                    "12793.1")
    assert m["relation_to_hourly"] is None and m["relation_to_prevailing"] == "against"
    assert a["immediate"]["protected"] == "12782.5"


@pytest.mark.parametrize("o, conf", [
    (ob(breach=True), "developing"),                                   # a tick beyond the protected swing
    (ob(phase="breach_held"), "developing"),                           # held at the M5 close, no confirmed break yet
    (ob(phase="failed_extension_swing"), "developing"),                # a failed extension is evidence only
    (ob(reading="mixed"), "unresolved"),                               # the structure no longer reads up
    (ob(leg=None), "unresolved"),
    (ob(invalidated=True), "unresolved"),
    (ob(quality="gap"), "unresolved"),
])
def test_developments_and_mixed_structure_are_not_a_materialising_movement(o, conf):
    a = r(o)
    assert a["materialising"]["direction"] is None and a["materialising"]["confirmation"] == conf
    assert P.verdict(a, "buy")["outcome"] == P.verdict(a, "sell")["outcome"] == "unresolved"


def test_a_retracement_inside_an_intact_leg_is_still_that_leg():
    assert r(ob(phase="correction"))["materialising"]["direction"] == "up"
    assert r(ob(phase="reclaimed"))["materialising"]["direction"] == "up"   # a breach closed back inside


# ---- P1: the layers and their categories (existing rules only) -----------------------------------------------------------

@pytest.mark.parametrize("state, hdir, cons, cat", [
    ("established up trend", "up", False, P.CORRECTION),               # against the 4-hour down trend: a correction
    ("established down trend", "down", False, P.CONTINUATION),
    ("temporary correction", "up", False, P.CORRECTION),
    ("developing reversal", "up", False, P.BREAK),                     # the hourly invalidation, not yet a reversal
    ("emerging trend", "up", False, P.NEW_TREND),
    ("ranging", "none", False, P.ROTATION),
    ("ranging", "none", True, P.CONSOLIDATION),
    ("not enough structure", "none", False, P.UNRESOLVED_CAT),
])
def test_the_hourly_category_is_the_classifiers_own_state(state, hdir, cons, cat):
    a = r(ob(), mi(state=state, hdir=hdir, consolidation=cons))
    assert a["hourly"]["category"] == cat


def test_a_correction_is_never_called_a_reversal():
    a = r(ob(leg="up"), mi(state="established up trend", hdir="up"))
    assert a["hourly"]["category"] == P.CORRECTION and a["hourly"]["relation_to_prevailing"] == "against"
    assert P.REVERSAL not in (a["hourly"]["category"], a["immediate"]["category"], a["prevailing"]["category"])


@pytest.mark.parametrize("cond, cat", [("CONTINUATION", P.CONTINUATION), ("CORRECTION_ACTIVE", P.CORRECTION),
                                       ("EXHAUSTION", P.EXHAUSTION), ("CORRECTION_LIKELY", P.EXHAUSTION),
                                       ("REVERSAL_RISK", P.UNRESOLVED_CAT), ("INDETERMINATE", P.UNRESOLVED_CAT)])
def test_the_prevailing_category_is_market_intelligences_4_hour_condition(cond, cat):
    assert r(ob(), mi(cond=cond))["prevailing"]["category"] == cat


def test_no_directional_4_hour_layer_is_unresolved_and_never_decides():
    a = r(ob(), mi(h4_dir="TRANSITIONAL"))
    assert a["prevailing"]["direction"] is None and a["prevailing"]["category"] == P.UNRESOLVED_CAT
    assert P.verdict(a, "buy")["outcome"] == "supported"              # the 5-minute movement decides alone


@pytest.mark.parametrize("o, m, cat", [
    (ob(leg="down", reading="down"), mi(state="established up trend", hdir="up"), P.CORRECTION),
    (ob(leg="up", phase="opposite_established"), mi(state="established up trend", hdir="up"), P.RESUMPTION),
    (ob(leg="up"), mi(state="established up trend", hdir="up"), P.CONTINUATION),
    (ob(leg="up"), mi(state="ranging"), P.ROTATION),
    (ob(phase="failed_extension_swing"), mi(), P.FAILED_EXTENSION),
    (ob(breach=True), mi(), P.BREAK),
    (ob(reading="mixed"), mi(), P.ROTATION),             # unresolved inside the range: rotation context
    (ob(reading="mixed"), mi(state="established up trend", hdir="up"), P.UNRESOLVED_CAT),
])
def test_the_immediate_category_relative_to_the_hourly_movement(o, m, cat):
    assert r(o, m)["immediate"]["category"] == cat


def test_higher_timeframe_direction_never_decides_a_verdict():
    # a 5-minute up leg against both the hourly and the 4-hour down trend: still supported for a buy
    a = r(ob(leg="up"), mi(h4_dir="BEARISH", state="established down trend", hdir="down"))
    assert a["materialising"]["relation_to_hourly"] == "against" == a["materialising"]["relation_to_prevailing"]
    assert P.verdict(a, "buy")["outcome"] == "supported" and P.verdict(a, "sell")["outcome"] == "contradicted"


def test_no_reading_is_unresolved():
    assert P.verdict(None, "buy")["outcome"] == "unresolved"


def test_the_module_calculates_no_structure_of_its_own():
    import ast
    import inspect
    tree = ast.parse(inspect.getsource(P))
    mods = {(n.module or "") for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert mods <= {"__future__", "datetime", "decimal", "typing"}               # reads what it is given; imports no engine


# ---- P6: safety rule 12, OPPOSITE_POSITION_RULE=pma -------------------------------------------------------------------

SELL_OPEN = OpenTrade(LSR, SELL, T - timedelta(minutes=40), D(18), D(10))
STP_SELL_OPEN = OpenTrade(STP_STRUCTURAL, SELL, T - timedelta(minutes=40), D(8), D(10))


def go_pma(S, i, open_trades, reading_):
    v = (lambda d: P.verdict(reading_, d)) if reading_ is not ... else None
    return decide(S, order_for(S, i), list(open_trades), AccountFunds(D(20000), T - timedelta(minutes=30)), T, False,
                  [], pma_verdict=v)


def test_the_switch_takes_pma_and_the_new_switches_are_off_if_left_out():
    assert SWITCHES["OPPOSITE_POSITION_RULE"][1]("pma") == "pma"
    for k in ("PMA_DIRECTIONAL_ASSESSMENT", "PMA_DIRECTIONAL_VALIDATION"):
        assert k in SWITCHES and DEFAULTS[k] == "off"


def test_acceptance_14_55_ema_pullback_buy_is_admitted_once_the_up_movement_is_confirmed(pretend_switches):
    # 21 Dec 14:55:48: M5 up structure established at 14:50 (protected 12782.5), the hourly emerging up from its range
    S = settings(pretend_switches, "pma")
    a = r(ob(leg="up", phase="opposite_established"), mi(state="emerging trend", hdir="up"))
    assert rule12(go_pma(S, idea(EMA_PULLBACK, BUY), [SELL_OPEN], a)) == []
    assert rule12(go(settings(pretend_switches, "all"), idea(EMA_PULLBACK, BUY), [SELL_OPEN]))   # "all": refused


def test_acceptance_14_20_slow_grind_buy_stays_refused_while_the_structure_is_unresolved(pretend_switches):
    # 21 Dec 14:20:11: no confirmed up structure since 12:30 (mixed by 14:25), the hourly ranging
    S = settings(pretend_switches, "pma")
    for o in (ob(reading="mixed"), ob(leg="down", reading="down", breach=True), ob(leg=None)):
        why = rule12(go_pma(S, idea(SLOW_GRIND, BUY), [SELL_OPEN], r(o)))
        assert why and "PMA unresolved" in why[0]


def test_a_confirmed_movement_in_the_open_positions_direction_keeps_the_refusal(pretend_switches):
    S = settings(pretend_switches, "pma")
    why = rule12(go_pma(S, idea(SLOW_GRIND, BUY), [SELL_OPEN], r(ob(leg="down", reading="down"))))
    assert why and "PMA contradicted" in why[0]


def test_no_assessment_refuses_as_all(pretend_switches):
    S = settings(pretend_switches, "pma")
    assert "no PMA directional assessment" in rule12(go_pma(S, idea(SLOW_GRIND, BUY), [SELL_OPEN], ...))[0]

    def broken(d):
        raise RuntimeError("x")
    d = decide(S, order_for(S, idea(SLOW_GRIND, BUY)), [SELL_OPEN], AccountFunds(D(20000), T - timedelta(minutes=30)),
               T, False, [], pma_verdict=broken)
    assert "no PMA directional assessment" in rule12(d)[0]


def test_stp_stays_left_out_both_ways_and_the_same_direction_is_never_checked(pretend_switches):
    S = settings(pretend_switches, "pma")
    unresolved = r(ob(reading="mixed"))
    assert rule12(go_pma(S, idea(SLOW_GRIND, BUY), [STP_SELL_OPEN], unresolved)) == []
    assert rule12(go_pma(S, idea(SLOW_GRIND, SELL), [SELL_OPEN], unresolved)) == []


def test_the_other_modes_ignore_the_pma(pretend_switches):
    a = r(ob(leg="up"))
    assert rule12(go_pma(settings(pretend_switches, "all"), idea(SLOW_GRIND, BUY), [SELL_OPEN], a))
    assert rule12(go_pma(settings(pretend_switches, None), idea(SLOW_GRIND, BUY), [SELL_OPEN], a)) == []


# ---- P3: the validation verdict, and P4 ------------------------------------------------------------------------------

def _rec(direction_reading, on=True):
    from trading.prospective_recording import ProspectiveRecorder
    rec = ProspectiveRecorder.__new__(ProspectiveRecorder)
    rec.s = NS(switches=NS(pma_directional_assessment=on, pma_directional_validation=on))
    rec.directional, rec._direction, rec.replay, rec.source = on, direction_reading, True, None
    rec.state_at = lambda t, planner=None: None
    rec.snapshot = lambda: None
    rec.progress = lambda cur: {}
    rec.warned = True
    return rec


def test_p3_the_validation_verdict_is_the_directional_assessments():
    up = r(ob(leg="up"))
    rec = _rec(up)
    v = rec.validation(SLOW_GRIND, T, BUY, D("12794.5"))
    assert v["basis"] == "PMA directional assessment" and v["outcome"] == "supported"
    assert rec.validation(RANGE_TRADE, T, SELL, D("12794.5"))["outcome"] == "contradicted"
    # unresolved continues to admit (pma_validation.unresolved, unchanged): the verdict stays "unresolved"
    assert _rec(r(ob(reading="mixed"))).validation(SLOW_GRIND, T, BUY, D("1"))["outcome"] == "unresolved"


def test_p4_an_anticipated_stp_movement_neither_supports_nor_refuses():
    # no confirmed structure: whatever the planner anticipates, the verdict is unresolved (membership is context only)
    v = _rec(r(ob(reading="mixed"))).validation(SLOW_GRIND, T, SELL, D("12792.9"))
    assert v["outcome"] == "unresolved" and v["basis"] == "PMA directional assessment"


def test_p3_off_leaves_the_existing_validation():
    rec = _rec(r(ob()), on=False)
    rec.s = NS(switches=NS(pma_directional_assessment=True, pma_directional_validation=False))
    from trading.prospective_recording import directional_validation_on
    assert not directional_validation_on(rec.s)


# ---- the common record (all eight strategies) and P5 (display only) ----------------------------------------------------

def test_the_record_carries_the_common_assessment_for_the_ideas_direction():
    rec = _rec(r(ob(leg="up"), mi(state="emerging trend", hdir="up")))
    f = rec.directional_record("sell")
    assert f["verdict"]["outcome"] == "contradicted" and f["materialising"]["direction"] == "up"
    assert f["hourly"]["category"] == P.NEW_TREND and f["prevailing"]["direction"] == "down"
    assert _rec(None).directional_record("buy") is None


def test_p5_every_open_position_is_read_display_only():
    rec = _rec(r(ob(leg="up")))
    rec.live, rec.pma = frozenset(), NS(states={})
    opened = datetime(2026, 12, 21, 11, 8, 53, tzinfo=UTC)
    rec.e = NS(sender=NS(trades={"a": NS(reference="AB1", deal_id="D1", strategy=LSR, direction=SELL,
                                         opened_at=opened, status="open"),
                                 "b": NS(reference="AB2", deal_id="D2", strategy=SLOW_GRIND, direction=SELL,
                                         opened_at=opened, status="closed")}))
    body = rec._directional_body()
    assert [p["reference"] for p in body["positions"]] == ["AB1"]          # a trade taken over at a restart included
    assert body["positions"][0]["reading"]["outcome"] == "contradicted"
    assert body["direction"]["materialising"]["direction"] == "up"


def test_nothing_outside_the_recorder_reads_the_assessment_but_rule_12_and_the_validation_step():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[2]
    users = sorted(str(p.relative_to(root)) for p in root.rglob("*.py")
                   if p.parts[len(root.parts)] not in ("tests", "research", ".venv", "data", "acceptance")
                   and ("pma.direction" in p.read_text(errors="ignore") or "from pma import direction" in
                        p.read_text(errors="ignore")))
    # trading/authority.py is the one decision at the order (specification v1.15 sections 3 to 5, owner, 24 December 2026);
    # acceptance/ is the replay harness and decides nothing
    assert users == ["trading/authority.py", "trading/prospective_recording.py"]
    src = (root / "safety/rules.py").read_text()                       # rule 12 is given a callable; imports no PMA
    assert "from pma" not in src and "import pma" not in src and "from trading" not in src


# ---- interpreted within the hourly and 4-hour structure (owner, 21 December 2026) -------------------------------------

def _edge(edge, kind="rejected", test=3):
    return NS(regime="RANGING", range_low=D("12756.5"), range_high=D("12793.1"),
              last_edge=NS(edge=edge, kind=kind, test=test, extreme=D("12798.1"),
                           time_utc=datetime(2026, 12, 21, 14, 5, tzinfo=UTC)))


def test_range_rotation_heads_for_the_opposite_edge():
    up, down = r(ob(leg="up")), r(ob(leg="down", reading="down"))
    assert (up["materialising"]["category"], up["materialising"]["destination"]) == (P.ROTATION, "12793.1")
    assert (down["materialising"]["category"], down["materialising"]["destination"]) == (P.ROTATION, "12756.5")
    assert P.verdict(down, "sell")["outcome"] == "supported"          # a sell at the top once M5 turns down


def test_price_beyond_the_range_while_the_hourly_still_ranges_is_an_unconfirmed_breakout():
    a = r(ob(leg="up", price="12796.8"))                                # 14:50 today: above 12793.1, hourly ranging
    assert a["materialising"]["confirmation"] == "developing" and a["materialising"]["category"] == P.BREAK
    assert P.verdict(a, "buy")["outcome"] == P.verdict(a, "sell")["outcome"] == "unresolved"
    # once the hourly classifier reads the breakout (emerging trend), the same leg is the new trend, confirmed
    b = r(ob(leg="up", price="12796.8"), mi(state="emerging trend", hdir="up"))
    assert b["materialising"]["category"] == P.NEW_TREND and P.verdict(b, "buy")["outcome"] == "supported"


def test_a_failed_breakout_back_inside_is_rotation_away_from_the_rejected_edge():
    m = mi()
    m.regime = _edge("top")
    a = r(ob(leg="down", reading="down", price="12789.0"), m)
    assert a["materialising"]["category"] == P.ROTATION and "after its rejection (test 3)" in a["materialising"]["why"]
    assert P.verdict(a, "sell")["outcome"] == "supported" and P.verdict(a, "buy")["outcome"] == "contradicted"


def test_a_correction_of_the_hourly_trend_is_supported_for_its_own_direction_and_never_a_reversal():
    a = r(ob(leg="up", price="12700"), mi(state="established down trend", hdir="down"))
    assert a["materialising"]["category"] == P.CORRECTION and a["materialising"]["relation_to_hourly"] == "against"
    assert P.verdict(a, "buy")["outcome"] == "supported"
    assert P.REVERSAL not in (a["materialising"]["category"], a["hourly"]["category"])


def test_resumption_after_an_hourly_correction_and_the_break_in_a_developing_reversal():
    a = r(ob(leg="down", reading="down", price="12700"), mi(state="temporary correction", hdir="up", trend="down"))
    assert a["materialising"]["category"] == P.RESUMPTION and a["materialising"]["relation_to_hourly"] == "with"
    b = r(ob(leg="up", price="12700"), mi(state="developing reversal", hdir="up", trend="down"))
    assert b["materialising"]["category"] == P.BREAK


def test_the_4_hour_relation_is_stated_and_never_decides():
    a = r(ob(leg="up", price="12700"), mi(h4_dir="BEARISH", state="established up trend", hdir="up"))
    assert "within a 4-hour temporary correction of the down trend" in a["materialising"]["why"]
    assert P.verdict(a, "buy")["outcome"] == "supported"


def test_without_a_frame_price_the_edge_is_read_from_market_intelligences_price():
    o = ob(leg="up")
    o.ctx.frames["5m"].last_price = None
    m = mi()
    m.price = D("12796.8")                                              # 14:50 today: above the 12793.1 top
    a = r(o, m)
    assert a["materialising"]["confirmation"] == "developing" and P.verdict(a, "buy")["outcome"] == "unresolved"
