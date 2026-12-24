"""STP projection techniques in the planner (owner, 16 December 2026: design 082760d, decisions A-I; off if left out).

F7 credibility (planner/projection/credibility.py), R3's DeMark marker, R5 projection zones, R6 most credible
destination, R2 TDST invalidation with C1-C3, R1 projected-intermediate candidates and exits, R3-4 risk exit, the frozen
plan, and switch-off identity. The projection engine's state is replaced here by hand-made states (the engine has its
own equivalence tests: tests/technical/test_projection_engine.py), so each rule is tested on known inputs; the real
planner runs on the recorded 15 December candles (read only; skipped where the store is absent)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from planner.projection import credibility as cred
from planner.projection import stp as P
from tests.stp.harness import live_settings, live_store

UTC = timezone.utc
STORE = Path("/opt/autobot/data/candles/GBPUSD/5m/2026-12-15.csv")
needs_store = pytest.mark.skipif(not STORE.exists(), reason="the recorded 15 December candles are not on this machine")
AT = datetime(2026, 12, 15, 10, 0, 7, tzinfo=UTC)
BASE = dict(stp_opportunities=True, stp_bidirectional=True, stp_exact_destination=True,
            stp_observed_extreme_reference=True)
ALL = dict(stp_projected_intermediate=True, stp_tdst_stop=True, stp_demark_evidence=True, stp_demark_risk_exit=True,
           stp_projection_zones=True, stp_projected_destinations=True)


def S(**on):
    return live_settings(None, **BASE, **on)


def setup9(completed, perfected=True, at_completion=True, risk=None, tdst=None, prior="down", intact=True, minutes=15):
    return {"completed_utc": completed - timedelta(minutes=minutes), "completed_bar_end_utc": completed,
            "perfected": perfected, "perfected_at_completion": at_completion, "perfected_utc": completed,
            "tdst": None if tdst is None else D(str(tdst)), "risk": None if risk is None else D(str(risk)),
            "risk_intact": intact, "size": D("20"), "prior_move": prior}


def state(fib=(), extent=None, td=None):
    """A hand-made engine state (the engine's contract, planner/projection/engine.py)."""
    return {"move_1h": {"dir": "down", "origin": {"price": D("12922.9"), "utc": datetime(2026, 12, 14, 5, tzinfo=UTC)},
                        "A": None, "B": None, "extreme": D("12813.6"), "extreme_utc": None, "atr": D("15")},
            "fib": {k: D(str(v)) for k, v in fib}, "fib_ahead": [(k, D(str(v))) for k, v in fib],
            "extent": extent or {}, "td": td or {}}


def tdst(tf, buy=None, sell=None, **sides):
    return {tf: {"buy": sides.get("buy_setup"), "sell": sides.get("sell_setup"),
                 "tdst_active": {"buy": None if buy is None else D(str(buy)), "sell": None if sell is None else D(str(sell))},
                 "cd13": [], "mid_agrees": True}}


def plan(on, st, trade="BUY", journal=None):
    from planner import assess as A
    s = S(**on)
    keep = A._projection_state
    A._projection_state = lambda *_: st
    try:
        if journal is not None:
            import planner.projection.analyser_state as AS
            k0 = AS.reader_for
            AS.reader_for = lambda _s: journal
        try:
            return A.plan_at(s, live_store(s), AT, trade=trade).as_dict()
        finally:
            if journal is not None:
                AS.reader_for = k0
    finally:
        A._projection_state = keep


# ---- F7: credibility ---------------------------------------------------------------------------------------------------

def test_f7_classes_mirror_classify_with_a_t1_source_in_place_of_a_daily_or_weekly_level():
    s = S(**ALL)
    t0 = datetime(2026, 12, 15, tzinfo=UTC)
    src = lambda p, tech, tf="1h": cred.Source(D(p), tech, tf, f"{tech} {p}", t0)          # noqa: E731
    three_t1 = cred.candidates(s, [src("100", cred.FIBONACCI), src("101", cred.TDST, "15m"), src("102", cred.TD_RISK, "5m")], D(1))
    three_no_t1 = cred.candidates(s, [src("100", cred.TDST, "15m"), src("101", cred.TD_RISK, "5m"),
                                      src("102", cred.DEMARK_TURN, "15m")], D(1))
    two = cred.candidates(s, [src("100", cred.FIBONACCI), src("103", cred.TDST, "1h")], D(1))
    one = cred.candidates(s, [src("100", cred.FIBONACCI), src("101", cred.FIBONACCI)], D(1))   # F1.000 + F1.272: one family
    assert [c.klass for c in three_t1] == ["Major"]
    assert [c.klass for c in three_no_t1] == ["Moderate"]          # no T1: never Major
    assert [c.klass for c in two] == ["Moderate"]
    assert [c.klass for c in one] == ["Minor"] and one[0].families == ["fibonacci"]


def test_f7_groups_within_the_line_up_distance_of_the_first_member_only():
    s = S(**ALL)
    src = lambda p, tech: cred.Source(D(p), tech, "1h", tech, None)                        # noqa: E731
    cs = cred.candidates(s, [src("100", cred.FIBONACCI), src("105", cred.TDST), src("106", cred.TD_RISK)], D(1))
    assert [(c.low, c.high, c.klass) for c in cs] == [(D(100), D(105), "Moderate"), (D(106), D(106), "Minor")]


def test_reversal_extent_is_a_source_only_for_corrective_plans():
    s = S(**ALL)
    st = state(extent={"1h": {"q10": D(1), "q25": D(2), "q50": D("12890"), "q75": D(4), "q90": D(5), "from_utc": AT}})
    assert [x.technique for x in cred.sources(s, st, corrective=True)] == ["reversal_extent"]
    assert cred.sources(s, st, corrective=False) == []


# ---- R3: the DeMark marker -----------------------------------------------------------------------------------------------

def journal(state_, direction):
    return lambda t: {"state": state_, "direction": direction}


def test_demark_marker_needs_a_perfected_9_at_completion_recent_with_emerging_against_the_prior_move():
    s = S(**ALL)
    end = AT - timedelta(minutes=30)
    st = state(td={"15m": {"buy": setup9(end, risk=12810, prior="down"), "sell": None}})
    m = cred.demark_marker(s, st, "BUY", journal("emerging trend", "up"), AT)
    assert m["timeframe"] == "15m" and m["risk"] == "12810" and m["prior_move"] == "down"
    assert cred.demark_marker(s, st, "BUY", journal("emerging trend", "down"), AT) is None     # with the prior move
    assert cred.demark_marker(s, st, "BUY", journal("trend", "up"), AT) is None                # not emerging
    assert cred.demark_marker(s, st, "SELL", journal("emerging trend", "up"), AT) is None      # wrong side
    late = state(td={"15m": {"buy": setup9(end, at_completion=False, risk=12810), "sell": None}})
    assert cred.demark_marker(s, late, "BUY", journal("emerging trend", "up"), AT) is None     # perfected later: not E1P
    old = state(td={"15m": {"buy": setup9(AT - timedelta(minutes=15 * 10), risk=12810), "sell": None}})
    assert cred.demark_marker(s, old, "BUY", journal("emerging trend", "up"), AT) is None      # older than 9 candles
    future = state(td={"15m": {"buy": setup9(AT + timedelta(minutes=5), risk=12810), "sell": None}})
    assert cred.demark_marker(s, future, "BUY", journal("emerging trend", "up"), AT) is None   # never from the future


def test_analyser_journal_reader_uses_the_state_after_the_candle_that_ended_at_or_before_t(tmp_path):
    import json
    from planner.projection.analyser_state import JournalReader
    p = tmp_path / "state_changes.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in [
        {"time_utc": "2026-12-15T09:00:00Z", "state": "trend", "direction": "down"},
        {"time_utc": "2026-12-15T09:30:00Z", "state": "emerging trend", "direction": "up"}]) + "\n")
    r = JournalReader(p)
    assert r.state_at(datetime(2026, 12, 15, 9, 34, tzinfo=UTC))["state"] == "trend"      # 09:30 candle not finished
    assert r.state_at(datetime(2026, 12, 15, 9, 35, tzinfo=UTC))["state"] == "emerging trend"
    assert r.state_at(datetime(2026, 12, 15, 8, 0, tzinfo=UTC)) is None


# ---- switch-off identity -----------------------------------------------------------------------------------------------

@needs_store
def test_every_switch_off_gives_the_plan_exactly_as_before_and_no_projection_record():
    from planner import assess as A
    s = S()
    called = []
    keep = A._projection_state
    A._projection_state = lambda *a: called.append(a)
    try:
        p = A.plan_at(s, live_store(s), AT, trade="BUY").as_dict()
    finally:
        A._projection_state = keep
    assert not called and "projection" not in p
    assert "source" not in p["entry_zone"] and "projection" not in p["entry_zone"]
    assert set(p["destinations"]) == {"intermediate", "primary", "extended"}


@needs_store
def test_switches_on_without_a_projection_state_change_nothing_but_the_record_and_destination_labels():
    off = plan({}, None)
    on = plan(ALL, None)
    assert on["entry_zone"] == off["entry_zone"] and on["invalidation"] == off["invalidation"]
    for k in ("intermediate", "primary", "extended"):
        assert on["destinations"][k]["price"] == off["destinations"][k]["price"]
    assert on["projection"]["available"] is False


# ---- R6: the most credible destination (15 December 10:00 BUY: primary 12869.1, extended 12891.3 today) -----------------

@needs_store
def test_r6_a_confluent_major_beyond_a_plain_major_is_the_primary_not_the_nearest():
    st = state(fib=[("F1.272", 12892.0)], td={**tdst("15m", sell=12894.0), **{"30m": {"buy": None, "sell": setup9(
        AT - timedelta(minutes=30), risk=12895.0, minutes=30), "tdst_active": {"buy": None, "sell": None}, "cd13": []}}})
    on = plan(dict(stp_projected_destinations=True), st)
    d = on["destinations"]
    assert d["structural_primary"]["price"] == "12869.1"
    assert d["primary"]["price"] == "12891.3" and d["primary"]["rank"] == "confluent Major"
    assert d["extended"]["price"] == "12916.0"
    assert on["invalidation"]["destination_first"] == "12891.3"
    assert on["projection"]["uses"]["R6"]["applied"] is True


@needs_store
def test_r6_a_lone_projection_major_does_not_displace_a_nearer_structural_major():
    st = state(fib=[("F1.272", 12880.0)], td={**tdst("15m", sell=12881.0), "30m": {"buy": None, "sell": setup9(
        AT - timedelta(minutes=30), risk=12882.0, minutes=30), "tdst_active": {"buy": None, "sell": None}, "cd13": []}})
    on = plan(dict(stp_projected_destinations=True), st)
    assert on["destinations"]["primary"]["price"] == "12869.1"            # same rank (Major): the nearer
    assert on["destinations"]["extended"]["price"] == "12880.0"
    assert on["destinations"]["extended"]["source"] == "projection"


@needs_store
def test_r6_corrective_a_confluent_major_beyond_q90_loses_the_primary_to_a_major_inside_and_is_the_extended():
    ex = {"1h": {"q10": D(1), "q25": D(2), "q50": D("12866"), "q75": D("12880"), "q90": D("12885"), "from_utc": AT}}
    st = state(fib=[("F1.272", 12892.0)], extent=ex, td={**tdst("15m", sell=12894.0), "30m": {"buy": None, "sell": setup9(
        AT - timedelta(minutes=30), risk=12895.0, minutes=30), "tdst_active": {"buy": None, "sell": None}, "cd13": []}})
    on = plan(dict(stp_projected_destinations=True), st)
    assert on["opportunity"] in cred.CORRECTIVE_LABELS
    # Owner's R6 clarification (16 December 2026): for corrective plans, inside q90 before beyond it; then the approved
    # rank; then the nearer. The confluent Major 12891.3 lies beyond q90 12885: it loses the primary to the plain Major
    # 12869.1 inside q90 and stays published, as the extended destination.
    assert on["destinations"]["primary"]["price"] == "12869.1"
    assert on["destinations"]["extended"]["price"] == "12891.3"
    ranked = {r["price"]: r for r in on["destinations"]["ranked"]}
    assert ranked["12891.3"]["beyond_reversal_q90"] is True and ranked["12869.1"]["beyond_reversal_q90"] is False
    assert ranked["12891.3"]["rank"] == "confluent Major"


def _r6(corrective):
    s = S(stp_projected_destinations=True)
    src = lambda p, tech, tf="1h": cred.Source(D(p), tech, tf, tech, None)                 # noqa: E731
    cands = cred.candidates(s, [src("130", cred.FIBONACCI), src("131", cred.TDST, "15m"), src("131.5", cred.TD_RISK, "30m")], D(1))
    st = state(extent={"1h": {"q10": D(1), "q25": D(2), "q50": D("115"), "q75": D("120"), "q90": D("125"), "from_utc": AT}})
    ctx = P.Context(st, False, corrective, None, cands)
    entry = _zone(100, 102, "Major")
    return P.destinations(s, ctx, entry, [_zone(110, 111, "Major"), _zone(129, 130, "Major")], D(1))


def test_r6_corrective_inside_q90_first_and_the_confluent_major_beyond_it_is_the_extended():
    primary, extended, ranked = _r6(corrective=True)
    assert (primary.low, primary.rank, primary.beyond_q90) == (D(110), 1, False)
    assert (extended.low, extended.rank, extended.beyond_q90) == (D(129), 0, True)
    assert [d.low for d in ranked] == [D(110), D(129)]              # nothing discarded


def test_r6_a_continuation_plan_has_no_q90_and_keeps_the_credibility_order():
    primary, extended, ranked = _r6(corrective=False)
    assert (primary.low, primary.rank, primary.beyond_q90) == (D(129), 0, False)     # the confluent Major
    assert extended is None                                                         # no Major beyond it
    assert all(d.beyond_q90 is False for d in ranked)


# ---- R5: projection zones ---------------------------------------------------------------------------------------------

def _zone(low, high, klass, source="structural"):
    from planner.zones import Zone
    return Zone(D(str(low)), D(str(high)), [], [], klass, False, source=source)


def test_r5_one_shared_ranking_a_projection_major_beats_a_structural_moderate_and_ties_go_to_the_nearer():
    from planner.assess import choose_zone
    s = S(**ALL)
    last = SimpleNamespace(price=D("12700"), kind="low")
    mod = _zone(12830, 12834, "Moderate")
    pmaj = _zone(12820, 12823, "Major", "projection")
    looked, good = choose_zone(s, [mod, pmaj], D("12840"), False, last, D("80"))
    assert good[0][0] is pmaj                                        # Major (projection) over Moderate (structural)
    smaj = _zone(12815, 12818, "Major")
    looked, good = choose_zone(s, [smaj, pmaj], D("12840"), False, last, D("80"))
    assert good[0][0] is pmaj                                        # equal class: the nearer, whatever its source


@needs_store
def test_r5_publishes_a_projection_zone_and_marks_an_overlapped_structural_zone():
    td = {**tdst("15m", buy=12825.0), "5m": {"buy": setup9(AT - timedelta(minutes=10), risk=12826.0, minutes=5),
                                             "sell": None, "tdst_active": {"buy": None, "sell": None}, "cd13": []}}
    st = state(fib=[("F1.618", 12824.0), ("F2.000", 12845.0)], td={**td, **tdst("1h", sell=12846.0),
                                                                    "30m": {"buy": setup9(AT - timedelta(minutes=30), risk=12847.0, minutes=30),
                                                                            "sell": None, "tdst_active": {"buy": None, "sell": None}, "cd13": []}})
    on = plan(dict(stp_projection_zones=True), st)
    zones = on["projection"]["uses"]["R5"]["zones"]
    assert {"low": "12824", "high": "12827", "class": "Major"} in [
        {"low": z["low"], "high": z["high"], "class": z["class"]} for z in zones] or \
        any(z["class"] == "Major" and D(z["low"]) <= D("12824") for z in zones)
    marked = on["entry_zone"].get("projection", {}).get("projected_turn")   # 12845-12847 overlaps 12839.6-12850
    assert marked and marked[0]["class"] == "Major" and on["entry_zone"]["class"] == "Major"
    assert "source" not in on["entry_zone"]                               # still the structural zone


# ---- R2: the TDST invalidation (15 December 10:00 BUY: zone break 12836.6, structure break 12810.6) ---------------------

@needs_store
def test_r2_moves_the_trades_invalidation_beyond_a_tdst_inside_the_structure_break():
    on = plan(dict(stp_tdst_stop=True), state(td=tdst("15m", buy=12825.0)))
    r2 = on["projection"]["r2"]
    assert r2["applied"] is True and r2["tdst"] == "12825.0" and r2["trade_zone_break_close"] == "12822.0"
    assert on["invalidation"]["zone_break_close"] == "12836.6"               # the published invalidation is unchanged


@needs_store
def test_r2_c1_refuses_a_tdst_at_or_beyond_the_structure_break():
    on = plan(dict(stp_tdst_stop=True), state(td=tdst("1h", buy=12805.0)))
    assert on["projection"]["r2"]["applied"] is False and on["projection"]["r2"]["reason"].startswith("C1")


@needs_store
def test_r2_c3_refuses_when_the_reward_is_less_than_the_new_risk():
    from planner import assess as A
    s = S(stp_tdst_stop=True)
    ctx = P.Context(state(td=tdst("15m", buy=12812.0)), False, False, None, [])
    got = P.r2(s, ctx, D("12836.6"), D("12810.6"), D("12839.6"), D("12852.0"), D("3"))
    assert got["applied"] is False and got["reason"].startswith("C3")


def test_r2_reports_no_tdst():
    s = S(stp_tdst_stop=True)
    ctx = P.Context(state(), False, False, None, [])
    assert P.r2(s, ctx, D("12836.6"), D("12810.6"), D("12839.6"), D("12869.1"), D("3"))["applied"] is False


# ---- R1: projected intermediate --------------------------------------------------------------------------------------

@needs_store
def test_r1_publishes_projection_candidates_between_the_entry_zone_and_the_primary():
    on = plan(dict(stp_projected_intermediate=True), state(fib=[("F0.618", 12858.0), ("F1.000", 12900.0)]))
    cands = on["projection"]["uses"]["R1"]["pi_candidates"]
    assert [c["price"] for c in cands] == ["12858.0"]                          # 12900 lies beyond the primary 12869.1


def _frozen(on, proj, trade="BUY", inv=None, dest=None):
    from strategies.stp_structural.strategy import frozen_plan
    s = S(**on)
    o = {"id": "STP-1", "trade": trade, "opportunity": "corrective reversal",
         "entry_zone": {"low": "12839.6", "high": "12850"},
         "invalidation": inv or {"zone_break_close": "12836.6", "structure_break_close": "12810.6"},
         "destinations": dest or {"intermediate": {"price": "12852.5"}, "primary": {"price": "12869.1"},
                                  "extended": {"price": "12891.3"}}, "projection": proj}
    return s, frozen_plan(s, o, "STP-1#t1", D("2.5"), AT)


def test_r1_trade_exits_thirds_with_break_even_and_protection_at_the_pi():
    from strategies.stp_structural.strategy import trade_exits
    proj = {"uses": {"R1": {"pi_candidates": [{"price": "12846", "class": "Moderate"}, {"price": "12858", "class": "Major"}]}}}
    s, p = _frozen(dict(stp_projected_intermediate=True), proj)
    ex = trade_exits(s, "buy", D("12845.0"), p)
    # 12846 is 1.0 pip from the fill (< the 2.5-pip buffer): skipped; 12858 is 13 pips away and 11.1 short of the primary
    assert ex["projected_intermediate"]["price"] == "12858" and ex["half_at_pips"] is None
    (a, b) = ex["partials"]
    assert (a["step"], a["at_pips"], a["share"], a["break_even"]) == ("projected intermediate", D("13.0"), D("0.3333"), True)
    assert a["protect"] == {"level": "12858", "beyond_pips": D("3"), "buffer_pips": D("2.5")}
    assert (b["step"], b["at_pips"], b["share"]) == ("primary", D("24.1"), D("0.3333"))
    assert ex["take_profit_pips"] == D("46.3") and ex["break_even_after"] == D("13.0")


def test_r1_without_an_extended_destination_has_one_part_and_the_rest_at_the_primary():
    from strategies.stp_structural.strategy import trade_exits
    proj = {"uses": {"R1": {"pi_candidates": [{"price": "12858", "class": "Major"}]}}}
    s, p = _frozen(dict(stp_projected_intermediate=True), proj,
                   dest={"intermediate": {"price": "12852.5"}, "primary": {"price": "12869.1"}, "extended": None})
    ex = trade_exits(s, "buy", D("12845.0"), p)
    assert [x["step"] for x in ex["partials"]] == ["projected intermediate"] and ex["take_profit_pips"] == D("24.1")


def test_r1_no_pi_keeps_d5_d6_and_off_is_exactly_as_before():
    from strategies.stp_structural.strategy import trade_exits
    s, p = _frozen(dict(stp_projected_intermediate=True), {"uses": {"R1": {"pi_candidates": []}}})
    ex = trade_exits(s, "buy", D("12845.0"), p)
    assert ex["projected_intermediate"] is None and ex["half_at_pips"] == D("24.1")
    s0, p0 = _frozen({}, {"uses": {"R1": {"pi_candidates": [{"price": "12858"}]}}})
    assert "r1" not in p0 and "partials" not in trade_exits(s0, "buy", D("12845.0"), p0)


# ---- the frozen plan: R2 and R3-4 ---------------------------------------------------------------------------------------

def test_frozen_plan_r2_uses_the_trade_zone_break_and_keeps_the_switch_off_stop():
    proj = {"r2": {"applied": True, "tdst": "12825", "timeframe": "15m", "trade_zone_break_close": "12822",
                   "reward_to_risk": "1.69"}}
    s, p = _frozen(dict(stp_tdst_stop=True), proj)
    assert p["zone_break"] == "12822" and p["stop_price"] == "12819.5"
    assert p["r2"]["published_zone_break"] == "12836.6" and p["r2"]["stop_price_switch_off"] == "12834.1"
    s0, p0 = _frozen({}, proj)
    assert p0["zone_break"] == "12836.6" and p0["stop_price"] == "12834.1" and "r2" not in p0


def test_r3_4_an_hourly_close_beyond_the_demark_risk_level_closes_the_trade():
    from prices.model import Candle
    from strategies.stp_structural.strategy import structural_break
    proj = {"demark_marker": {"timeframe": "15m", "risk": "12840", "risk_intact": True, "completed_utc": "x"}}
    s, p = _frozen(dict(stp_demark_risk_exit=True), proj)
    assert p["demark_risk"]["price"] == "12840"

    def c(start, close):
        x = D(str(close))
        return Candle("1h", start, start + timedelta(hours=1), x, x, x, x, x, x, x, x)

    opened = datetime(2026, 12, 15, 10, 5, tzinfo=UTC)
    store = SimpleNamespace(read_range=lambda tf, a, b: [c(datetime(2026, 12, 15, 10, tzinfo=UTC), 12839.9)] if tf == "1h" else [])
    why = structural_break(s, store, p, opened, datetime(2026, 12, 15, 11, 1, tzinfo=UTC))
    assert why and "DeMark risk level" in why
    s0, p0 = _frozen({}, proj)
    assert "demark_risk" not in p0 and structural_break(s0, store, p0, opened, datetime(2026, 12, 15, 11, 1, tzinfo=UTC)) is None


# ---- R3-2 / R3-3: recorded only -----------------------------------------------------------------------------------------

def test_r3_2_and_r3_3_only_record_their_evidence_and_are_off_if_left_out():
    s = S()
    ctx = P.Context(state(), False, True, {"timeframe": "15m", "risk": "12845"}, [])
    assert P.authorisation_evidence(s, ctx, _zone(12839.6, 12850, "Major"), "against") == {}
    s = S(stp_demark_corrective_authorisation=True, stp_demark_turn_confirmation=True)
    ev = P.authorisation_evidence(s, ctx, _zone(12839.6, 12850, "Major"), "against")
    assert ev == {"q2c_corrective_evidence": {"counter_h4": True, "demark_marker": True},
                  "q2d_turn_confirmation": {"demark_9_at_or_inside_zone": True}}


# ---- boundary (F6, O-2): only C3 reads the projection code -----------------------------------------------------------

def test_only_the_planner_and_stp_structural_import_the_projection_package():
    import ast
    root = Path(__file__).resolve().parents[2]
    bad = []
    for f in root.rglob("*.py"):
        rel = f.relative_to(root).as_posix()
        if rel.startswith(("tests/", "acceptance/", "research/", "docs/", ".venv/")) or "/." in rel:
            continue
        try:
            tree = ast.parse(f.read_text())
        except (SyntaxError, UnicodeDecodeError):
            continue
        for n in ast.walk(tree):
            mods = [a.name for a in n.names] if isinstance(n, ast.Import) else \
                [n.module or ""] if isinstance(n, ast.ImportFrom) else []
            if any(m.startswith("planner.projection") for m in mods) and \
                    not rel.startswith(("planner/", "strategies/stp_structural/")):
                bad.append(rel)
    assert not bad, f"outside C3: {sorted(set(bad))}"
