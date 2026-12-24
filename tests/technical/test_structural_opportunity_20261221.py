"""The structural opportunity assessment, RECORD ONLY (owner, 21 December 2026, proposal 1377a18 O1: "Record only first
at 0.5, Major zones only, all strategies"). Made-up Market Intelligence barriers; today's two cases from the recorded
barrier map. Contacts nobody."""

import ast
import inspect
from datetime import datetime, timezone
from decimal import Decimal as D
from types import SimpleNamespace as NS

from config.switches import OPTIONAL, SWITCHES
from pma import opportunity as O


def B(lo, hi, k="Major", ref="x"):
    return NS(low=D(lo), high=D(hi), klass=k, reference=ref)


MI_0145 = NS(barriers=(B("12791.6", "12803.2", ref="weekly pivot 12800.0"), B("12773.5", "12783.5")),
             hourly=NS(boundary=D("12809.2"), trend="down", direction="up"),
             h4=NS(invalidation=D("12820.7"), direction="BEARISH"), journey=None)


def test_01_45_slow_grind_buy_had_no_room():
    a = O.assess("buy", "12790.7", "12775.7", "12810.7", MI_0145, stp_destination="12791.6")
    assert a["obstacle"]["low"] == "12791.6" and a["room_pips"] == "0.9" and a["available_rr"] == "0.1"
    assert a["below_reference"] is True and a["own_target_beyond_obstacle"] is True and a["recorded_only"] is True
    lv = [x["level"] for x in a["information"]["opposing_protected_levels"]]
    assert lv == ["12809.2", "12820.7"] and a["information"]["stp_destination"]["ahead"] is True


def test_14_55_buy_inside_a_zone_counts_the_next_major_ahead_and_records_the_containing_one():
    mi = NS(barriers=(B("12791.6", "12803.2"), B("12809.2", "12817.7")), hourly=None, h4=None, journey=None)
    a = O.assess("buy", "12800.4", "12788.4", "12830.4", mi)
    assert a["obstacle"]["low"] == "12809.2" and a["available_rr"] == "0.7" and a["below_reference"] is False
    assert a["information"]["containing_zone"]["rr_to_far_edge"] == "0.2"


def test_moderate_zones_are_not_obstacles_and_a_nearer_own_target_is_the_reward():
    mi = NS(barriers=(B("12792", "12795", k="Moderate"), B("12830", "12840")), hourly=None, h4=None, journey=None)
    a = O.assess("buy", "12790", "12775", "12810", mi)
    assert a["obstacle"]["low"] == "12830" and a["reward_to"] == "the strategy's own target"
    assert a["available_rr"] == "1.3" and a["own_target_beyond_obstacle"] is False


def test_a_sell_looks_down_and_protected_levels_are_only_the_opposing_trends():
    mi = NS(barriers=(B("12755.5", "12765.9"), B("12791.6", "12803.2")),
            hourly=NS(boundary=D("12740"), trend="down", direction="down"), h4=None, journey=None)
    a = O.assess("sell", "12783.1", "12798.1", "12763.1", mi)
    assert a["obstacle"]["high"] == "12765.9" and a["room_pips"] == "17.2"
    assert "opposing_protected_levels" not in a["information"]      # with the hourly down trend: none opposing


def test_unknown_stop_or_no_structure_is_recorded_as_unknown():
    mi = NS(barriers=(), hourly=None, h4=None, journey=None)
    assert O.assess("buy", "12790", None, None, mi)["available_rr"] is None
    a = O.assess("buy", "12790", "12775", "12810", mi)
    assert a["reward_to"] == "the strategy's own target (no Major zone ahead)" and a["available_rr"] == "1.3"


def test_the_switch_is_off_if_left_out_and_the_module_is_a_composition():
    assert "STRUCTURAL_OPPORTUNITY_RECORD" in SWITCHES and OPTIONAL["STRUCTURAL_OPPORTUNITY_RECORD"] == "off"
    tree = ast.parse(inspect.getsource(O))
    mods = {(n.module or "") for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert mods <= {"__future__", "decimal", "typing"}


def test_record_only_nothing_deciding_reads_it():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[2]
    users = sorted(str(p.relative_to(root)) for p in root.rglob("*.py")
                   if p.parts[len(root.parts)] not in ("tests", "research", ".venv", "data", "acceptance")
                   and "pma.opportunity" in p.read_text(errors="ignore"))
    # trading/authority.py is the one decision at the order (specification v1.15 sections 3 to 5, owner, 24 December 2026);
    # acceptance/ is the replay harness and decides nothing
    assert users == ["trading/authority.py", "trading/prospective_recording.py"]
    for f in ("safety/rules.py", "strategies/common.py", "orders/sender.py", "trading/engine.py"):
        assert "structural_opportunity" not in (root / f).read_text()


def test_the_recorder_adds_it_with_the_strategys_own_distances():
    from trading.prospective_recording import ProspectiveRecorder
    from tests.functional.test_breakout_hourly_range_setup_20261220 import prod
    rec = ProspectiveRecorder.__new__(ProspectiveRecorder)
    rec.s, rec._direction, rec.warned = prod(True), None, True
    rec.e = NS(context_source=NS(last=(None, MI_0145)))
    t = datetime(2026, 12, 21, 1, 45, 53, tzinfo=timezone.utc)
    a = rec.structural_record("slow grind", t, "buy", D("12790.7"))
    assert a["risk_pips"] == "15.0" and a["own_target_pips"] == "20.0" and a["available_rr"] == "0.1"
    lr = rec.structural_record("level reversal", t, "buy", D("12790.7"))
    assert lr["risk_pips"] is None and lr["available_rr"] is None   # its stop is a price, known at the open
    lr2 = rec.structural_record("level reversal", t, "buy", D("12790.7"), D("12772.6"), D("12810.7"))
    assert lr2["risk_pips"] == "18.1"


# ---- the wiring through ProspectiveRecorder.fields (the engine's idea and open records) -----------------------------

def _wired(monkeypatch, structural=True, membership="belongs"):
    import dataclasses
    import planner.prospective as PP
    import trading.prospective_recording as R
    from tests.functional.test_breakout_hourly_range_setup_20261220 import prod

    @dataclasses.dataclass(frozen=True)
    class Att:
        record: str = "STP-GBPUSD-20261221-0130-212"
        membership: str = "belongs"
        record_destination: str | None = "12791.6"
        news: object = None
        record_pma: object = None
        strategy_pma: object = None

    monkeypatch.setattr(PP, "attach", lambda *a, **k: Att(membership=membership))
    monkeypatch.setattr(PP, "recorded_fields", lambda d, att, idea: {R.FIELD: {"record": att.record}})
    monkeypatch.setattr(R, "switched_on", lambda s, strategy=None: True)
    monkeypatch.setattr(R, "structural_on", lambda s: structural)
    rec = R.ProspectiveRecorder.__new__(R.ProspectiveRecorder)
    rec.s, rec.on, rec.directional, rec._direction, rec.warned = prod(True), True, False, None, True
    rec.e = NS(context_source=NS(last=(None, MI_0145)))
    rec.news_at = lambda t: None
    rec.current = lambda t, news, planner=None: None
    rec.progress = lambda cur: {}
    rec._assess = lambda sid: None
    rec._add_strategy = lambda *a: None
    rec._by_ref = {}
    return rec, R.FIELD


T0145 = datetime(2026, 12, 21, 1, 45, 53, tzinfo=timezone.utc)


def test_the_idea_record_carries_it_and_the_plans_destination_when_the_idea_belongs(monkeypatch):
    rec, field = _wired(monkeypatch)
    so = rec.fields("slow grind", T0145, "buy", D("12790.7"))[field]["structural_opportunity"]
    assert so["available_rr"] == "0.1" and so["below_reference"] is True
    assert so["information"]["stp_destination"]["price"] == "12791.6"


def test_an_idea_outside_a_plan_records_no_plan_destination(monkeypatch):
    rec, field = _wired(monkeypatch, membership="no anticipated movement")
    so = rec.fields("slow grind", T0145, "buy", D("12790.7"))[field]["structural_opportunity"]
    assert "stp_destination" not in so["information"] and so["available_rr"] == "0.1"


def test_the_open_record_uses_the_trades_own_prices(monkeypatch):
    rec, field = _wired(monkeypatch)
    so = rec.fields("STP structural", T0145, "buy", D("12790.7"), D("12780.7"), D("12830.0"),
                    reference="AB1")[field]["structural_opportunity"]
    assert so["risk_pips"] == "10.0" and so["own_target_pips"] == "39.3" and so["available_rr"] == "0.1"


def test_stp_structurals_idea_has_no_stop_yet(monkeypatch):
    rec, field = _wired(monkeypatch)
    so = rec.fields("STP structural", T0145, "buy", D("12790.7"))[field]["structural_opportunity"]
    assert so["risk_pips"] is None and so["available_rr"] is None


def test_off_the_record_is_unchanged(monkeypatch):
    rec, field = _wired(monkeypatch, structural=False)
    assert "structural_opportunity" not in rec.fields("slow grind", T0145, "buy", D("12790.7"))[field]


def test_the_switch_reads_the_settings():
    from trading.prospective_recording import structural_on
    assert structural_on(NS(switches=NS(structural_opportunity_record=True)))
    assert not structural_on(NS(switches=NS())) and not structural_on(NS())
