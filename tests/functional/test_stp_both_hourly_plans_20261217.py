"""Both hourly STP plans on the dashboard (owner, 17 December 2026): "Display both hourly STP plans on the dashboard,
clearly identifying which was published and why the other was withheld." The planner records each direction's
outcome at every hourly analysis (recorded only: nothing decides on it); the STP tab shows both. Scripted planners,
in-memory candles; nothing is written outside tmp_path."""

from datetime import timedelta
from pathlib import Path

from tests.technical.test_planner import flat_store
from tests.technical.test_stp_integration import NOW, Bi, ok, pd, state


def _outcomes(tmp):
    return {k: v.get("outcome") for k, v in state(tmp)["last_plans"].items()}


def test_both_published_each_with_its_own_id(tmp_path):
    ok(tmp_path, flat_store(NOW), Bi(SELL=[pd("SELL")], BUY=[pd("BUY", zone=(13150, 13160))])).run(NOW)
    o = _outcomes(tmp_path)
    assert o["SELL"]["published"] and o["SELL"]["status"] == "issued" and o["SELL"]["id"].startswith("STP-")
    assert o["BUY"]["published"] and o["BUY"]["status"] == "issued" and o["BUY"]["id"] != o["SELL"]["id"]


def test_a_plan_with_no_valid_entry_is_not_published_with_the_planners_reason(tmp_path):
    ok(tmp_path, flat_store(NOW), Bi(SELL=[pd("SELL")], BUY=[pd("BUY", no_rec="no Major support zone below")])).run(NOW)
    o = _outcomes(tmp_path)
    assert o["SELL"]["status"] == "issued"
    assert (o["BUY"]["published"], o["BUY"]["status"], o["BUY"]["why"]) == (False, "no recommendation",
                                                                              "no Major support zone below")


def test_the_same_plan_an_hour_later_is_kept_not_issued_again(tmp_path):
    planner = Bi(SELL=[pd("SELL"), pd("SELL")], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, flat_store(NOW), planner).run(NOW)
    first = _outcomes(tmp_path)["SELL"]["id"]
    t = NOW + timedelta(hours=1, minutes=1)
    ok(tmp_path, flat_store(t), planner).run(t)
    o = _outcomes(tmp_path)["SELL"]
    assert (o["published"], o["status"], o["id"]) == (True, "kept", first) and "already published" in o["why"]


def test_a_withheld_duplicate_records_which_it_repeats(tmp_path):
    # the duplicate path itself is the planner's own (tests/technical/test_stp_targeted.py); here only its record
    from planner import opportunities as O
    k = ok(tmp_path, flat_store(NOW), Bi(SELL=[pd("SELL")], BUY=[pd("BUY", zone=(13150, 13160))]))
    k._duplicate_of = lambda p: "STP-GBPUSD-20261117-0200-001" if p.get("trade") == "SELL" else None
    k.run(NOW)
    o = _outcomes(tmp_path)
    assert (o["SELL"]["published"], o["SELL"]["status"], o["SELL"]["duplicate_of"]) == (
        False, "withheld", "STP-GBPUSD-20261117-0200-001")
    assert o["SELL"]["why"].startswith("not issued: the same identity and primary destination")
    assert o["BUY"]["status"] == "issued"
    assert O is not None


def test_the_dashboard_shows_both_plans_with_published_and_withheld(tmp_path):
    from dashboard import stp
    from tests.technical.test_stp_integration import KS
    st = {"last_plans": {
        "SELL": {"trade": "SELL", "opportunity": "corrective reversal", "condition": "CORRECTION_ACTIVE",
                 "zone": {"low": "12775.7", "high": "12782.4", "class": "Major"}, "primary": "12750.3",
                 "outcome": {"published": False, "status": "withheld", "duplicate_of": "STP-GBPUSD-20261217-0200-177",
                             "why": "not issued: the same identity and primary destination 12750.3 as "
                                    "STP-GBPUSD-20261217-0200-177, which already reached it",
                             "time_utc": "2026-12-17T17:00:07Z"}},
        "BUY": {"trade": "BUY", "opportunity": "countertrend reversal", "condition": "CORRECTION_ACTIVE",
                "zone": {"low": "12775.7", "high": "12782.4", "class": "Major"}, "primary": "12805.1",
                "outcome": {"published": True, "status": "issued", "id": "STP-GBPUSD-20261217-1700-188",
                            "why": "Major zone containing price", "time_utc": "2026-12-17T17:00:07Z"}}}}
    plans = stp.hourly_plans(st, stp.Prices(KS(tmp_path)))
    sell, buy = plans
    assert (sell["trade"], sell["label"], sell["published"], sell["id"]) == ("SELL", "WITHHELD", False,
                                                                           "STP-GBPUSD-20261217-0200-177")
    assert "already reached it" in sell["why"] and sell["analysis_utc"] == "2026-12-17T17:00:07Z"
    assert (buy["label"], buy["published"], buy["id"]) == ("PUBLISHED", True, "STP-GBPUSD-20261217-1700-188")
    assert stp.hourly_plans({}, stp.Prices(KS(tmp_path))) is None                       # not recorded: nothing shown
    old = {"last_plans": {"SELL": {"trade": "SELL"}, "BUY": {"trade": "BUY"}}}         # before this change
    assert [p["label"] for p in stp.hourly_plans(old, stp.Prices(KS(tmp_path)))] == ["NOT RECORDED"] * 2


def test_the_script_renders_the_hourly_plans_from_the_fields_the_server_sends():
    js = (Path(__file__).resolve().parents[2] / "dashboard/static/stp/stp.js").read_text()
    body = js[js.index("function renderHourlyPlans()"):js.index("function renderOpportunities()")]
    for f in ("trade", "label", "published", "opportunity", "zone", "primary", "id", "why", "analysis_utc", "status"):
        assert "p." + f in body, f
    assert "renderHourlyPlans();" in js
