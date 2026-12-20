"""STP planning cadence and visit corrections (owner, 18 December 2026; stp_planning_cadence_spec_20261218.md approved
with C-1 "No", C-2 "Until midnight, unless a materially new structural opportunity is identified. A new recommendation
ID or additional session level does not constitute a new opportunity", C-3 "Overlapping zones only", and the midnight
fallback removed: "I do not want the original defect reproduced through the fallback").

Planner part: STP_INTRA_HOUR_PLANNING (items 1, 2), STP_NO_REISSUE_AFTER_DESTINATION (item 3) and
STP_ROLLOVER_AFTER_DAILY_CANDLE (item 6), each off if left out; item 5 (hourly and 4-hour rules unchanged). Scripted
planners, in-memory candles; nothing is written outside tmp_path."""

from datetime import timedelta

from planner.keeper import INVALIDATED, SUPERSEDED, WAITING
from planner.opportunities import BROKEN
from prices.calendar import Boundaries, MarketHours
from tests.technical.test_planner import C, T
from tests.technical.test_stp_integration import NOW, KS, Bi, ev, five, hour, ok, opps, pd, state, store_with

ON = dict(stp_intra_hour_planning=True)
Q = timedelta(minutes=15)


def _events(tmp, at):
    return [e for e in ev(tmp) if e["time_utc"].startswith(at.strftime("%Y-%m-%dT%H:%M"))]


def _other(zone=(13295, 13305)):
    return pd("SELL", zone=zone, levels=[("daily R3", "13300.0", True), ("hourly swing high", "13301.0", True)])


# ---- items 1 and 2: 15-minute evaluations, add only ----------------------------------------------------------------

def test_off_nothing_is_evaluated_inside_the_hour(tmp_path):
    planner = Bi(SELL=[pd(), _other()], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, store_with(NOW), planner).run(NOW)
    ok(tmp_path, store_with(NOW + Q), planner).run(NOW + Q)
    assert planner.calls == {"SELL": 1, "BUY": 1}
    assert len(opps(tmp_path)) == 1 and "cadence" not in ev(tmp_path)[0]


def test_on_a_new_zone_inside_the_hour_is_added_at_the_15_minute_evaluation(tmp_path):
    planner = Bi(SELL=[pd(), _other()], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, store_with(NOW), planner, **ON).run(NOW)
    ok(tmp_path, store_with(NOW + Q), planner, **ON).run(NOW + Q)
    o = opps(tmp_path)
    assert [x["entry_zone"]["low"] for x in o] == ["13240", "13295"] and o[1]["created_utc"] == "2026-11-17T09:15:00Z"
    assert o[1]["id"].startswith("STP-GBPUSD-20261117-0915")
    analyses = [e for e in ev(tmp_path) if e["event"] == "analysis"]
    assert [e["cadence"] for e in analyses] == ["hourly", "hourly", "15-minute", "15-minute"]
    out = state(tmp_path)["last_plans"]["SELL"]["outcome"]
    assert (out["status"], out["cadence"], out["id"]) == ("issued", "15-minute", o[1]["id"])
    assert state(tmp_path)["last_plans_cadence"] == {"cadence": "15-minute", "time_utc": "2026-11-17T09:15:00Z"}


def test_on_the_same_opportunity_is_kept_exactly_as_it_is_inside_the_hour(tmp_path):
    planner = Bi(SELL=[pd(), pd(zone=(13238, 13248), primary=13160)], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, store_with(NOW), planner, **ON).run(NOW)
    before = opps(tmp_path)[0]
    ok(tmp_path, store_with(NOW + Q), planner, **ON).run(NOW + Q)
    after = opps(tmp_path)[0]
    assert after["entry_zone"] == before["entry_zone"] and after["destinations"] == before["destinations"]
    assert [e["event"] for e in _events(tmp_path, NOW + Q)] == ["analysis", "analysis"]     # no supported/changed
    out = state(tmp_path)["last_plans"]["SELL"]["outcome"]
    assert out["status"] == "kept" and "until the hourly re-plan" in out["why"]
    ok(tmp_path, store_with(NOW + timedelta(hours=1)), planner, **ON).run(NOW + timedelta(hours=1))
    assert any(e["event"] == "changed" for e in ev(tmp_path))                       # the hourly re-plan updates it


def test_on_a_moved_zone_is_superseded_only_at_the_hourly_re_plan(tmp_path):
    planner = Bi(SELL=[pd(), pd(zone=(13270, 13280))], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, store_with(NOW), planner, **ON).run(NOW)
    ok(tmp_path, store_with(NOW + Q), planner, **ON).run(NOW + Q)
    assert [x["entry_zone"]["low"] for x in opps(tmp_path)] == ["13240"]
    assert not [e for e in ev(tmp_path) if e["event"] in ("superseded", SUPERSEDED.lower())]
    ok(tmp_path, store_with(NOW + timedelta(hours=1)), planner, **ON).run(NOW + timedelta(hours=1))
    assert [x["entry_zone"]["low"] for x in opps(tmp_path)] == ["13270"]
    assert any(e["event"] == "superseded" for e in ev(tmp_path))


def test_on_c1_a_new_identity_overlapping_a_tracked_opportunity_is_not_added(tmp_path):
    overlapping = pd("SELL", zone=(13245, 13255), levels=[("daily R3", "13252.0", True)])
    planner = Bi(SELL=[pd(), overlapping], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, store_with(NOW), planner, **ON).run(NOW)
    first = opps(tmp_path)[0]["id"]
    ok(tmp_path, store_with(NOW + Q), planner, **ON).run(NOW + Q)
    assert [x["id"] for x in opps(tmp_path)] == [first]
    out = state(tmp_path)["last_plans"]["SELL"]["outcome"]
    assert out["status"] == "kept" and out["id"] == first and out["why"].startswith(f"overlaps live {first}")
    ok(tmp_path, store_with(NOW + timedelta(hours=1)), planner, **ON).run(NOW + timedelta(hours=1))
    assert len(opps(tmp_path)) == 2                                                  # the hourly re-plan as before


def test_on_d1_inside_the_hour_ends_nothing_and_the_5_minute_check_still_does(tmp_path):
    reached = pd(no_rec="the primary destination 13170 is already reached")
    reached.update(trade="SELL", destination_reached={"primary": "13170", "how": "made up"})   # as plan_at(trade="SELL")
    planner = Bi(SELL=[pd(), reached], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, store_with(NOW), planner, **ON).run(NOW)
    ok(tmp_path, store_with(NOW + Q), planner, **ON).run(NOW + Q)
    assert len(opps(tmp_path)) == 1                                                  # at the hour it would end it
    down = [five(NOW + Q, 13200, 13200, 13169, 13170)]
    t = NOW + Q + timedelta(minutes=5)
    ok(tmp_path, store_with(t, extra5=down), planner, **ON).run(t)
    assert opps(tmp_path) == [] and any("destination reached before entry" in (e.get("why") or "") for e in ev(tmp_path))


def test_on_one_evaluation_per_boundary_and_a_late_run_takes_only_the_latest(tmp_path):
    planner = Bi(SELL=[pd()], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, store_with(NOW), planner, **ON).run(NOW)
    for m in (5, 10):
        ok(tmp_path, store_with(NOW + timedelta(minutes=m)), planner, **ON).run(NOW + timedelta(minutes=m))
    assert planner.calls == {"SELL": 1, "BUY": 1}                                    # before 09:15: nothing
    for m in (15, 20):
        ok(tmp_path, store_with(NOW + timedelta(minutes=m)), planner, **ON).run(NOW + timedelta(minutes=m))
    assert planner.calls == {"SELL": 2, "BUY": 2}                                    # 09:15 once
    t = NOW + timedelta(minutes=50)
    ok(tmp_path, store_with(t), planner, **ON).run(t)
    assert planner.calls == {"SELL": 3, "BUY": 3}                                    # 09:30 skipped, 09:45 once
    assert state(tmp_path)["intra_hour_done_utc"] == "2026-11-17T09:45:00Z"


def test_on_no_evaluation_before_the_boundarys_5_minute_candle_is_stored(tmp_path):
    planner = Bi(SELL=[pd()], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, store_with(NOW), planner, **ON).run(NOW)
    t = NOW + timedelta(minutes=16)
    ok(tmp_path, store_with(NOW + timedelta(minutes=10)), planner, **ON).run(t)      # 09:10-09:15 not stored yet
    assert planner.calls == {"SELL": 1, "BUY": 1}


def test_item5_no_hourly_4_hour_or_rollover_rule_runs_inside_the_hour(tmp_path, monkeypatch):
    from planner.opportunities import OpportunityKeeper
    seen = []
    for name in ("hourly", "four_hour", "rollover"):
        monkeypatch.setattr(OpportunityKeeper, name, lambda self, *a, _n=name, **k: seen.append(_n))
    planner = Bi(SELL=[pd(), _other()], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, store_with(NOW), planner, **ON).run(NOW)
    seen.clear()
    for m in (15, 30, 45):
        ok(tmp_path, store_with(NOW + timedelta(minutes=m)), planner, **ON).run(NOW + timedelta(minutes=m))
    assert seen == []


def test_item5_hourly_breaks_restorations_and_tests_are_identical_with_the_switch_on(tmp_path):
    def run(tmp, sw):
        planner = Bi(SELL=[pd()])
        ok(tmp, store_with(NOW), planner, **sw).run(NOW)
        extra = []
        for k, close in enumerate([13253, 13249], start=1):
            t0 = NOW + timedelta(hours=k)
            extra.append(hour(t0 - timedelta(hours=1), 13245, max(13245, close) + 1, min(13245, close) - 1, close))
            for m in (0, 15, 30, 45):
                t = t0 + timedelta(minutes=m)
                ok(tmp, store_with(t, 13245, extra1=extra), planner, **sw).run(t)
        return [(e["time_utc"], e["event"]) for e in ev(tmp) if e["event"] in
                ("broken", "failed breakout", "closed beyond", "wick sweep", "reclaim", "test", "invalidated")]
    assert run(tmp_path / "off", {}) == run(tmp_path / "on", ON)
    assert ("2026-11-17T10:00:00Z", "broken") in run(tmp_path / "again", ON)


# ---- item 3: no re-issue after "destination reached before entry" ------------------------------------------------

def _reached_then(tmp, again, **sw):
    """A SELL issued at 09:00 reaches its primary 13170 at 09:10 without the zone; at 10:00 `again` is proposed."""
    planner = Bi(SELL=[pd(), again], BUY=[pd("BUY", no_rec="none")])
    ok(tmp, store_with(NOW), planner, **sw).run(NOW)
    down = [five(NOW + timedelta(minutes=10), 13200, 13200, 13169, 13170)]
    t = NOW + timedelta(hours=1)
    ok(tmp, store_with(t, extra5=down), planner, **sw).run(t)
    return opps(tmp)


NO = dict(stp_no_reissue_after_destination=True)
WITH_SESSION = pd(levels=[("daily R2", "13243.7", True), ("hourly swing high", "13243.2", True),
                          ("London session high", "13244.0", True)])   # 180 -> 181 -> 182: a session level added


def test_off_the_same_zone_and_primary_with_a_new_identity_is_issued_again(tmp_path):
    assert len(_reached_then(tmp_path, WITH_SESSION)) == 1


def test_on_the_same_zone_and_primary_is_withheld_even_with_an_added_session_level(tmp_path):
    assert _reached_then(tmp_path, WITH_SESSION, **NO) == []
    t = NOW + timedelta(hours=2)                                                     # proposed again: one record only
    ok(tmp_path, store_with(t), Bi(SELL=[WITH_SESSION], BUY=[pd("BUY", no_rec="none")]), **NO).run(t)
    assert opps(tmp_path) == []
    d = [e for e in ev(tmp_path) if e["event"] == "duplicate"]
    assert len(d) == 1 and d[0]["rule"] == "destination reached before entry" and "until the 00:00 UK re-plan" in d[0]["why"]
    out = state(tmp_path)["last_plans"]["SELL"]["outcome"]
    assert (out["published"], out["status"]) == (False, "withheld")


def test_on_the_same_identity_is_withheld_too(tmp_path):
    assert _reached_then(tmp_path, pd(), **NO) == []


def test_on_a_different_primary_or_a_zone_that_does_not_overlap_is_a_new_opportunity(tmp_path):
    assert len(_reached_then(tmp_path / "a", pd(primary=13150), **NO)) == 1
    assert len(_reached_then(tmp_path / "b", _other(), **NO)) == 1


def test_on_the_hourly_d1_path_counts_the_same(tmp_path):
    reached = pd(no_rec="already reached")
    reached.update(trade="SELL", destination_reached={"primary": "13170", "how": "made up"})   # as plan_at(trade="SELL")
    planner = Bi(SELL=[pd(), reached, WITH_SESSION], BUY=[pd("BUY", no_rec="none")])
    for k in range(3):
        t = NOW + timedelta(hours=k)
        ok(tmp_path, store_with(t), planner, **NO).run(t)
    assert opps(tmp_path) == []
    assert any(e["event"] == "invalidated" and "destination reached before entry" in e["why"] for e in ev(tmp_path))


def test_on_the_block_ends_at_the_00_00_uk_re_plan(tmp_path):
    late = T(2026, 11, 17, 22, 0)
    planner = Bi(SELL=[pd(), WITH_SESSION, WITH_SESSION], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, store_with(late), planner, **NO).run(late)
    down = [five(late + timedelta(minutes=10), 13200, 13200, 13169, 13170)]
    t = late + timedelta(hours=1)
    ok(tmp_path, store_with(t, extra5=down), planner, **NO).run(t)
    assert opps(tmp_path) == []
    t = T(2026, 11, 18, 0, 0)
    ok(tmp_path, store_with(t, extra5=down), planner, **NO).run(t)
    assert len(opps(tmp_path)) == 1 and "reached_before_entry" not in state(tmp_path)


def test_on_an_opportunity_that_was_in_its_zone_first_is_not_blocked(tmp_path):
    # COMPLETED (zone first, then the destination) is the existing FC-05 rule's, unchanged; only "before entry" counts
    planner = Bi(SELL=[pd(), WITH_SESSION], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, store_with(NOW), planner, **NO).run(NOW)
    path = [five(NOW + timedelta(minutes=5), 13200, 13241, 13200, 13238),
            five(NOW + timedelta(minutes=10), 13238, 13238, 13169, 13170)]
    t = NOW + timedelta(hours=1)
    ok(tmp_path, store_with(t, extra5=path), planner, **NO).run(t)
    assert any(e["event"] == "completed" for e in ev(tmp_path)) and len(opps(tmp_path)) == 1


# ---- item 6: the midnight sequence (no fallback) ---------------------------------------------------------------------

W = dict(stp_rollover_after_daily_candle=True)
LATE = T(2026, 11, 17, 23, 0)
MIDNIGHT = T(2026, 11, 18, 0, 0)


def _day_candles(tmp):
    b = Boundaries(KS(tmp).candles, MarketHours(KS(tmp).market_hours))
    ds, de = b.regular("1d", LATE)
    ws, we = b.regular("1w", b.regular("1w", MIDNIGHT)[0] - timedelta(seconds=1))
    return (C("1d", ds, (de - ds).total_seconds() / 3600, 13200, 13260, 13150, 13210),
            C("1w", ws, (we - ws).total_seconds() / 3600, 13300, 13400, 13100, 13200))


def _store(t, tmp, with_day=True, with_week=True, extra1=()):
    st = store_with(t, extra1=extra1)
    d, w = _day_candles(tmp)
    st.by_tf["1d"] = [d] if with_day else []
    st.by_tf["1w"] = [w] if with_week else []
    return st


def test_off_the_midnight_re_plan_runs_at_once_as_before(tmp_path):
    planner = Bi(SELL=[pd(), pd()], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, _store(LATE, tmp_path, False), planner).run(LATE)
    ok(tmp_path, _store(MIDNIGHT, tmp_path, False), planner).run(MIDNIGHT)
    assert planner.calls == {"SELL": 2, "BUY": 2}


def test_on_without_the_previous_days_candle_nothing_is_re_planned_and_stp_is_not_current(tmp_path):
    planner = Bi(SELL=[pd(), pd()], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, _store(LATE, tmp_path, False), planner, **W).run(LATE)
    ok(tmp_path, _store(MIDNIGHT, tmp_path, False), planner, **W).run(MIDNIGHT)
    assert planner.calls == {"SELL": 1, "BUY": 1}
    st = state(tmp_path)
    assert not st["current"] and any("previous day's daily candle" in r for r in st["not_current_reasons"])
    assert st["validated_h1_end"] == "2026-11-17T23:00:00Z"
    waits = [e for e in ev(tmp_path) if e["event"] == "rollover waiting"]
    assert len(waits) == 1 and "no re-plan without the new day's levels" in waits[0]["why"]


def test_on_it_re_plans_as_soon_as_the_candle_is_stored(tmp_path):
    planner = Bi(SELL=[pd(), pd()], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, _store(LATE, tmp_path, False), planner, **W).run(LATE)
    ok(tmp_path, _store(MIDNIGHT, tmp_path, False), planner, **W).run(MIDNIGHT)
    t = MIDNIGHT + timedelta(minutes=5)
    ok(tmp_path, _store(t, tmp_path), planner, **W).run(t)
    assert planner.calls == {"SELL": 2, "BUY": 2}
    st = state(tmp_path)
    assert st["current"] and st["last_replan_uk_day"] == "2026-11-18" and "day_wait" not in st
    assert [e["time_utc"] for e in ev(tmp_path) if e["event"] == "analysis"][-1] == "2026-11-18T00:05:00Z"


def test_on_the_weekly_candle_is_waited_for_too(tmp_path):
    planner = Bi(SELL=[pd(), pd()], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, _store(LATE, tmp_path), planner, **W).run(LATE)
    ok(tmp_path, _store(MIDNIGHT, tmp_path, with_week=False), planner, **W).run(MIDNIGHT)
    assert planner.calls == {"SELL": 1, "BUY": 1}
    assert any("previous week's weekly candle" in r for r in state(tmp_path)["not_current_reasons"])


def test_on_with_both_candles_stored_at_00_00_nothing_changes(tmp_path):
    planner = Bi(SELL=[pd(), pd()], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, _store(LATE, tmp_path), planner, **W).run(LATE)
    ok(tmp_path, _store(MIDNIGHT, tmp_path), planner, **W).run(MIDNIGHT)
    assert planner.calls == {"SELL": 2, "BUY": 2} and state(tmp_path)["current"]


def test_on_no_fallback_after_30_minutes_only_a_warning(tmp_path):
    planner = Bi(SELL=[pd(), pd()], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, _store(LATE, tmp_path, False), planner, **W).run(LATE)
    for m in range(0, 65, 5):
        t = MIDNIGHT + timedelta(minutes=m)
        ok(tmp_path, _store(t, tmp_path, False), planner, **W).run(t)
    assert planner.calls == {"SELL": 1, "BUY": 1}                                    # never re-planned without it
    warn = [e for e in ev(tmp_path) if e["event"] == "rollover still waiting"]
    assert len(warn) == 1 and warn[0]["time_utc"] == "2026-11-18T00:30:00Z" and "WARNING" in warn[0]["why"]
    assert not state(tmp_path)["current"]


def test_on_the_hourly_checks_run_on_time_while_waiting_and_only_once(tmp_path):
    planner = Bi(SELL=[pd(), pd(no_rec="x")], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, _store(LATE, tmp_path, False), planner, **W).run(LATE)
    brk = [hour(LATE, 13245, 13255, 13244, 13254)]                                   # closes 13254: a confirmed break
    ok(tmp_path, _store(MIDNIGHT, tmp_path, False, extra1=brk), planner, **W).run(MIDNIGHT)
    assert opps(tmp_path)[0]["status"] == BROKEN                                     # on time, while waiting
    t = MIDNIGHT + timedelta(minutes=5)
    ok(tmp_path, _store(t, tmp_path, extra1=brk), planner, **W).run(t)
    assert [e["event"] for e in ev(tmp_path)].count("broken") == 1
    assert opps(tmp_path)[0]["status"] == BROKEN and planner.calls["SELL"] == 2


def test_on_nothing_waits_outside_the_rollover(tmp_path):
    planner = Bi(SELL=[pd(), pd()], BUY=[pd("BUY", no_rec="none")])
    ok(tmp_path, store_with(NOW), planner, **W).run(NOW)
    t = NOW + timedelta(hours=1)
    ok(tmp_path, store_with(t), planner, **W).run(t)                                 # no daily candle in this store
    assert planner.calls == {"SELL": 2, "BUY": 2} and opps(tmp_path)[0]["status"] == WAITING
    assert INVALIDATED  # (imported for the other tests' readers)
