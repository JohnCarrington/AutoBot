"""Prospective-movement record (planner/prospective.py): roadmap 7.4 architecture tests (a)-(d) and the STP
news-invariance test (owner approval of F-14..F-17, 20 Dec 2026: context and recording only)."""
from __future__ import annotations

import ast
import copy
import dataclasses
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from planner import prospective as R

ROOT = Path(__file__).resolve().parents[2]
UTC = timezone.utc
# C3 internals (the planner and STP's own execution) may import the planner as before.
C3 = ("planner/", "stp/", "strategies/stp_structural/", "trading/stp_zone_entry.py")
# Existing importers of planner internals outside C3 before the record existed (20 Dec 2026). Frozen: no new entry.
LEGACY = {"analyser/context.py", "analyser/context_hourly.py", "analyser/journey.py", "analyser/regime.py",
          "dashboard/server.py", "prices/service.py", "structure_watch/recorder.py"}
# The shared market structure (market_structure/htf.py, roadmap 7.3 and F-15: "planner/structure.py as the core the
# shared module reuses", register C-11) reads the planner's own structure rules, and only these; never the projection
# package or the prospective-movement record (it is producer-only, roadmap 7.4).
SHARED_STRUCTURE = {"market_structure/htf.py": {"planner.structure", "planner.assess", "planner.measure"},
                    # the shared swing rule only: no plan, zone or state
                    "trading/authority.py": {"planner.structure"}}

PLAN = {
    "id": "STP-GBPUSD-20261218-1000-13", "created_utc": "2026-12-18T10:00:03Z", "trade": "SELL",
    "opportunity": "countertrend reversal", "expected_movement": "UP into resistance, then DOWN",
    "reference_entry": {"price": "12792.2", "level": "weekly S2"}, "reachability": "PLAUSIBLE",
    "entry_zone": {"low": "12792.2", "high": "12803.2", "class": "Major"},
    "invalidation": {"zone_break_close": "12806.2", "structure_break_close": "12866.3",
                     "structure_reference": {"kind": "high", "price": "12863.3"}},
    "destinations": {"primary": {"price": "12776.2"}, "intermediate": {"price": "12778.7"},
                     "extended": {"price": "12750"},
                     "ranked": [{"price": "12776.2", "source": "structural", "rank": "Major"},
                                {"price": "12767.8", "source": "projection", "rank": "Moderate"}]},
    "observations": {"reward_to_invalidation": "1.1", "daily_structure": "lower highs and lower lows"},
    "projection": {"uses": {"R1": {"on": True, "pi_candidates": [{"price": "12767.8", "class": "Moderate",
                                                                  "families": ["reversal_extent", "tdst"]}]}},
                   "r2": {"applied": True, "reward_to_risk": "1.66"}},
    "six_factors": {"2_higher_timeframe_direction": "BEARISH"}, "dominant_direction": "BEARISH",
    "condition": "CORRECTION_ACTIVE", "h4_last_swing": {"kind": "high", "price": "12863.3"},
}


def _imports(tree):
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            yield from (a.name for a in n.names)
        elif isinstance(n, ast.ImportFrom):
            mod = n.module or ""
            if mod == "planner":
                yield from (f"planner.{a.name}" for a in n.names)
            else:
                yield mod


def _sources():
    for f in ROOT.rglob("*.py"):
        rel = f.relative_to(ROOT).as_posix()
        if rel.startswith(("tests/", "research/", "docs/", ".venv/", "data/", "acceptance/")) or "/." in rel:
            continue
        try:
            yield rel, ast.parse(f.read_text())
        except (SyntaxError, UnicodeDecodeError):
            continue


def test_a_the_record_module_is_the_only_planner_import_outside_c3():
    bad = []
    for rel, tree in _sources():
        if rel.startswith(C3) or rel in LEGACY:
            continue
        for m in _imports(tree):
            if m in SHARED_STRUCTURE.get(rel, ()):
                continue
            if (m == "planner" or m.startswith("planner.")) and m != "planner.prospective":
                bad.append((rel, m))
    assert not bad, bad


# LEVEL_2_DECISION_USE (owner, 21 December 2026: PMA_VALIDATION_<STRATEGY>, "Move beyond recording-only integration"):
# the ONE decision read of the recorder's PMA and the planner's record. The engine hands the strategy runner the
# recorder's validation method, and only while a PMA_VALIDATION switch is on; strategies/ reach it only through that
# callable (StrategyRunner.pma_validation -> strategies.common.check/allowed `validate`), never by import.
LEVEL_2_DECISION_USE = {"trading/engine.py": ("if prospective.validation_on(settings):",
                                              "self.runner.pma_validation = self.prospective.validation")}
# P6_DECISION_USE (owner, 21 December 2026: "Unresolved opposing positions remain refused under the revised
# opposite-position rule"): the SECOND named read. Safety rule 12 (OPPOSITE_POSITION_RULE=pma) is given the recorder's
# directional verdict as one callable on the order sender, only while that mode and PMA_DIRECTIONAL_ASSESSMENT are on;
# safety/ never imports the recorder or pma.
P6_DECISION_USE = {"trading/engine.py": ("and prospective.directional_on(settings)):",
                                         "self.sender.pma_verdict = self.prospective.directional_verdict")}


def test_level_2_decision_use_is_the_one_named_read_path():
    src = (ROOT / "trading/engine.py").read_text()
    guard, wire = LEVEL_2_DECISION_USE["trading/engine.py"]
    assert src.count(wire) == 1 and src.count(guard) == 1
    assert src.index(guard) < src.index(wire) < src.index(guard) + len(guard) + 60   # the assignment is under the guard
    for rel, tree in _sources():
        if rel.startswith("strategies/"):
            bad = [m for m in _imports(tree) if m.startswith(("trading", "pma", "planner.prospective"))]
            assert not bad, (rel, bad)
    rp = (ROOT / "strategies/replay.py").read_text()
    assert "self.pma_validation: Any = None" in rp             # None until the engine sets it


def test_p6_decision_use_is_the_second_named_read_path():
    src = (ROOT / "trading/engine.py").read_text()
    guard, wire = P6_DECISION_USE["trading/engine.py"]
    assert src.count(wire) == 1 and src.count(guard) == 1
    assert src.index(guard) < src.index(wire) < src.index(guard) + len(guard) + 60   # the assignment is under the guard
    assert 'getattr(settings.switches, "opposite_position_rule", "off") == "pma"' in src[src.index(guard) - 120:
                                                                                         src.index(guard)]
    for rel, tree in _sources():
        if rel.startswith("safety/"):
            bad = [m for m in _imports(tree) if m.startswith(("trading", "pma", "planner.prospective"))]
            assert not bad, (rel, bad)
    assert "self.pma_verdict: Callable[[str], dict] | None = None" in (ROOT / "orders/sender.py").read_text()


def test_level_2_decision_use_is_unreachable_while_every_switch_is_off(pretend_switches, monkeypatch):
    from types import SimpleNamespace
    from config.settings_loader import load_settings
    from strategies.common import PMA_VALIDATED, pma_validation_on
    from trading import prospective_recording as pr
    s = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    assert not pma_validation_on(s) and not pr.validation_on(s)
    assert not any(pma_validation_on(s, x) for x in PMA_VALIDATED)
    rec = pr.ProspectiveRecorder(SimpleNamespace(s=s, replay=False))
    assert rec.on is False and rec.pma is None


def test_a_the_pma_reads_no_planner_internals():
    for rel, tree in _sources():
        if rel.startswith("pma/"):
            assert not [m for m in _imports(tree) if m.startswith("planner")], rel


def test_b_the_record_is_immutable_and_reading_a_plan_never_changes_it():
    plan = copy.deepcopy(PLAN)
    r = R.from_plan(plan)
    assert plan == PLAN
    with pytest.raises(dataclasses.FrozenInstanceError):
        r.destination = "1"
    with pytest.raises(dataclasses.FrozenInstanceError):
        r.turning_locations[0].price = "1"
    for f in dataclasses.fields(r):
        assert not isinstance(getattr(r, f.name), (list, dict, set)), f.name
    assert r.producer == "planner (C3)" and r.direction == "down" and r.destination == "12776.2"
    assert r.invalidation_close == "12806.2" and r.reward_to_invalidation == "1.1" and r.tdst_reward_to_risk == "1.66"
    assert [x.provenance for x in r.turning_locations] == ["structural", "projection"]


IDEA = {"time_utc": "2026-12-18T10:30:00Z", "kind": "idea", "strategy": "level reversal", "direction": "sell",
        "entry_price": "12800.0", "allowed": True, "blocked_by": "", "stop_price": "12806.0",
        "take_profit_price": "12780.0"}


def _att(rec):
    return R.attach("level reversal", datetime(2026, 12, 18, 10, 30, tzinfo=UTC), "sell", "12800.0",
                    {"down": rec, "up": None}, stop="12806.0", target="12780.0")


def test_c_switch_off_ideas_and_trades_are_byte_identical_with_or_without_a_record():
    rec = R.from_plan(PLAN)
    for a in (_att(rec), _att(None), None):
        out = R.recorded_fields(IDEA, a, switch_on=False)
        assert out is IDEA
        assert json.dumps(out, sort_keys=True) == json.dumps(IDEA, sort_keys=True)


def test_d_switch_on_admission_stop_and_tp_identical_only_recorded_fields_differ():
    rec = R.from_plan(PLAN)
    before = copy.deepcopy(IDEA)
    out = R.recorded_fields(IDEA, _att(rec), switch_on=True)
    assert IDEA == before
    assert set(out) - set(IDEA) == {"prospective"}
    assert {k: out[k] for k in IDEA} == IDEA
    p = out["prospective"]
    assert p["record"] == PLAN["id"] and p["reward_to_risk"] == "3.3"
    assert p["membership"] == R.BELONGS and p["rr_state"] == "available"
    assert p["rr_available"] == "3.8"                     # |12776.2-12800| / |12800-12806.2| = 3.84
    assert p["rr_planned"] == "1.1"                       # the planner's own, at the plan
    assert (p["stop_vs_invalidation"], p["target_vs_destination"]) == ("stop inside invalidation",
                                                                       "target short of destination")
    none = R.recorded_fields(IDEA, _att(None), switch_on=True)["prospective"]
    assert none["record"] == R.NO_ANTICIPATED_MOVEMENT and none["news"] == ()


def test_stp_news_invariance():
    """STP's recommendations, plans and orders cannot depend on the news field: no C3 module imports the record
    (or the PMA), and the record built with or without news differs only in its news field."""
    for rel, tree in _sources():
        if rel.startswith(C3) and rel != "planner/prospective.py":
            ms = list(_imports(tree))
            assert "planner.prospective" not in ms and not [m for m in ms if m.startswith("pma")], rel
    news = (R.NewsForecast("2026-12-18T12:00:00+00:00", "up", "forecast above previous", ()),)
    a, b = R.from_plan(copy.deepcopy(PLAN)), R.from_plan(copy.deepcopy(PLAN), news)
    assert dataclasses.replace(b, news=()) == a and b.news == news and b.news[0].kind == "forecast"


def test_reward_to_risk_is_the_existing_formula():
    assert R.reward_to_risk("100", "90", "130") == "3.0"
    assert R.reward_to_risk("100", "100", "130") is None
    assert R.reward_to_risk("100", None, "130") is None


# ---- membership and forward R:R (owner, 20 December 2026: independent review items 1 and 3) -----------------------

AT = datetime(2026, 12, 18, 10, 30, tzinfo=UTC)


def _member(entry, plan=PLAN, at=AT, progress=None, **kw):
    rec = R.from_plan(dict(plan, **kw))
    return R.attach("level reversal", at, "sell", entry, {"down": [rec], "up": []},
                    progress={rec.identity: progress} if progress else None)


@pytest.mark.parametrize("entry, why", [
    ("12800.0", R.BELONGS),                    # inside the SELL zone, above the destination
    ("12790.0", R.BELONGS),                    # below the zone on the way to the destination: on the path
    ("12805.0", R.DIRECTION_ONLY),             # above the zone (approach side), below the invalidation
    ("12806.2", R.BEYOND_INVALIDATION),        # at the invalidation
    ("12810.0", R.BEYOND_INVALIDATION),
    ("12776.2", R.BEYOND_DESTINATION),         # at the destination
    ("12770.0", R.BEYOND_DESTINATION),
])
def test_membership_is_the_order_of_the_movement_own_levels(entry, why):
    assert _member(entry).membership == why


def test_membership_time_lifecycle_and_progress():
    assert _member("12800.0", at=datetime(2026, 12, 18, 9, 0, tzinfo=UTC)).membership == R.NOT_YET_ACTIVE
    assert _member("12800.0", status="INVALIDATED").membership == R.MOVEMENT_INVALIDATED
    assert _member("12800.0", status="BROKEN").membership == R.MOVEMENT_INVALIDATED
    assert _member("12800.0", status="COMPLETED").membership == R.DESTINATION_REACHED
    assert _member("12800.0", progress={"destination_reached": True}).membership == R.DESTINATION_REACHED
    none = R.attach("level reversal", AT, "buy", "12800.0", {"down": [R.from_plan(PLAN)], "up": []})
    assert (none.record, none.membership, none.rr_state) == (R.NO_ANTICIPATED_MOVEMENT, R.NO_ANTICIPATED_MOVEMENT,
                                                             None)


def test_the_first_member_among_several_live_movements_is_chosen():
    old = R.from_plan(dict(PLAN, id="OLD", created_utc="2026-12-18T08:00:00Z"))
    new = R.from_plan(dict(PLAN, id="NEW", entry_zone={"low": "12750", "high": "12760", "class": "Minor"},
                           destinations={"primary": {"price": "12700"}}, invalidation={"zone_break_close": "12765"}))
    a = R.attach("level reversal", AT, "sell", "12800.0", {"down": [new, old]})
    assert (a.record, a.membership) == ("OLD", R.BELONGS)
    b = R.attach("level reversal", AT, "sell", "12900.0", {"down": [new, old]})
    assert (b.record, b.membership) == ("NEW", R.BEYOND_INVALIDATION)     # none: the most recent, with its reason


def test_forward_rr_three_states_never_negative_or_stale():
    ok = _member("12800.0")
    assert (ok.rr_state, ok.rr_available, ok.rr_planned) == ("available", "3.8", "1.1")
    passed = _member("12770.0")
    assert (passed.rr_state, passed.rr_available) == ("destination reached", None)
    reached = _member("12800.0", progress={"destination_reached": True})
    assert (reached.rr_state, reached.rr_available) == ("destination reached", None)
    inv = _member("12800.0", status="INVALIDATED")
    assert (inv.rr_state, inv.rr_available) == ("invalidated", None)
    assert inv.rr_planned == "1.1"                        # the plan's own figure stays as it was
    beyond = _member("12810.0")
    assert (beyond.rr_state, beyond.rr_available) == ("beyond invalidation", None)
