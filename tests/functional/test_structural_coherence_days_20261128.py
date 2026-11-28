"""Phase 3 functional tests on real days (07_TEST_SPECIFICATION rev 2, FS-01 to FS-14 and FS-22 to FS-24; FS-15 to
FS-21 are synthetic, in test_structural_coherence_overlaps_20261128.py).

STP's state is Phase 2's own on the FINAL RECOVERED candles: Phase 2's offline lifecycle replay on the deployed code,
reproducing the Saturday 28 Nov maintenance's "recovered" run byte for byte (tests/structure/recovered_replay.py).
Before 25 Nov 09:15 (the single tracker) STP's state is rebuilt from its own journal (tests/structure/single_tracker.py).
The ideas are every idea that reached Trading._place in production 18-27 Nov, at their own time, entry and rejection
candle (fixture production_ideas_20261118_27.json, from the historical replay). Each test states the structural
permission (the SCA) and, where it matters, the Phase 2 authorisation / duplicate decision and the overall admission.
Only decisions are compared, never profit. IG is never contacted; everything is written to temporary folders.

One expected difference from the research pack (which used production's fadf228 STP journal): on Phase 2's lifecycle
the 27 Nov 13:05 republication of BUY 13121.3-13130.3 (production's 1305-58) is withheld (PD-2, test 1 already traded
and never re-armed), so the 13:20-14:23 SELL ideas meet no live opposing opportunity (FS-08, FS-22) and the 15:00
opportunities are numbered 1500-57 (SELL) and 1500-58 (BUY) here (production: 1500-59 / 1500-60)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from structure import coherence as sca

UTC = timezone.utc
FIX = Path(__file__).resolve().parents[1] / "structure" / "fixtures"
IDEAS = json.loads((FIX / "production_ideas_20261118_27.json").read_text())
TRACKER = datetime(2026, 11, 25, 9, 15, 3, tzinfo=UTC)
FIXTURE_END = datetime(2026, 11, 27, 18, 25, tzinfo=UTC)        # the 18:29 fixture's last candle


def P(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


def when(i: dict) -> datetime:
    """When Trading._place began for this idea (where the SCA runs)."""
    return P(i["time"]) if i["live"] else P(i["stp_time"] or i["order_time"])


@pytest.fixture(scope="module")
def recovered(tmp_path_factory):
    from tests.structure import recovered_replay as RR
    r = RR.run(tmp_path_factory.mktemp("recovered"))
    r["times"] = [P(x["written_utc"]) for x in r["snapshots"]]
    r["held"] = sca.HeldBreaks(r["settings"])
    return r


@pytest.fixture(scope="module")
def single(tmp_path_factory):
    from tests.structure.sca_helpers import settings
    from tests.structure.single_tracker import states
    s = settings(tmp_path_factory.mktemp("single"))
    return s, states(s)


def snapshot(run, T):
    k = max((n for n, w in enumerate(run["times"]) if w <= T), default=None)
    return None if k is None else run["snapshots"][k]


def the_idea(i: dict):
    from strategies.common import Idea
    ctx = {"rejection_candle": i["rejection_candle"]} if i["rejection_candle"] else {}
    return Idea("GBPUSD", i["strategy"], i["direction"], when(i), D(i["entry"]), "", "", None, "", [], True, "", ctx)


def assess(run, i: dict, state=None):
    T = when(i)
    run["store"].t = T
    st = snapshot(run, T) if state is None else state
    return sca.assess(run["settings"], run["store"], the_idea(i), st, T, held=run["held"].at(T))


def assess_single(single, i: dict):
    from prices.model import Tick
    s, at = single
    T = when(i)
    e = D(i["entry"])
    from tests.structure.sca_helpers import Store
    return sca.assess(s, Store(), the_idea(i), at(T), T, tick=Tick(T, e + 1, e))   # before 25 Nov: no S5 pair exists


def find(t: str, strategy: str, direction: str | None = None) -> dict:
    got = [i for i in IDEAS if i["time"].startswith(t) and i["strategy"] == strategy
           and (direction is None or i["direction"] == direction)]
    assert len(got) == 1, (t, strategy, got)
    return got[0]


def opp_at(a, trade: str, low: str) -> tuple:
    (f,) = [f for f in a.findings if f.trade == trade and f.zone[0] == low]
    return f.state, f.form


def gate(run, i: dict):
    """The Phase 2 STP check, as if STP_AUTHORISES_ENTRIES were on, against STP's file at the idea's time."""
    from stp.authorise import authorise
    T = when(i)
    run["store"].t = T
    st = snapshot(run, T)
    return authorise(run["settings"], run["store"], the_idea(i), T, SimpleNamespace(state_at=lambda t=None: st))


# ---- every production idea of 25-27 Nov, and the bot's winners ----------------------------------------------------

def test_every_production_idea_25_to_27_nov_gets_its_recorded_structural_state(recovered):
    ideas = [i for i in IDEAS if TRACKER <= when(i) <= FIXTURE_END]
    assert len(ideas) > 250
    wrong = [(i["time"], i["strategy"], i["expected_sca_state"], assess(recovered, i).state) for i in ideas
             if assess(recovered, i).state != i["expected_sca_state"]]
    assert wrong == []


def test_no_bot_winner_18_to_27_nov_is_refused(recovered, single):
    winners = [i for i in IDEAS if i["trade"] and i["trade"]["closed_by"] == "bot" and D(i["trade"]["pips"]) > 0]
    assert len(winners) == 25
    for i in winners:
        a = assess_single(single, i) if when(i) < TRACKER else assess(recovered, i)
        assert a.verdict == sca.PERMIT, (i["time"], i["strategy"], a.why)


def test_the_bot_trades_the_sca_refuses_are_the_eleven_identified_losers(recovered, single):
    refused = []
    for i in IDEAS:
        if not (i["trade"] and i["trade"]["closed_by"] == "bot") or when(i) > FIXTURE_END:
            continue
        a = assess_single(single, i) if when(i) < TRACKER else assess(recovered, i)
        if a.refused:
            refused.append((i["time"][:16], i["strategy"], i["trade"]["pips"]))
    assert refused == [
        ("2026-11-20T13:25", "slow grind", "-15.0"), ("2026-11-23T06:00", "level reversal", "-14.6"),
        ("2026-11-23T06:45", "EMA pullback", "-12.0"), ("2026-11-23T12:26", "Bollinger bounce 5m", "-12.0"),
        ("2026-11-23T12:30", "session sweep", "-13.5"), ("2026-11-23T13:00", "Bollinger bounce 5m", "-12.0"),
        ("2026-11-25T18:02", "slow grind", "-15.0"), ("2026-11-25T18:45", "slow grind", "-5.1"),
        ("2026-11-25T19:10", "EMA pullback", "-5.7"), ("2026-11-26T11:45", "breakout", "-6.0"),
        ("2026-11-26T11:55", "slow grind", "-15.0")]


# ---- FS-01 to FS-14 ---------------------------------------------------------------------------------------------------

def test_FS01_the_61_4_pip_session_sweep_is_neutral_and_permitted(recovered):
    i = find("2026-11-25T15:05", "session sweep")
    a = assess(recovered, i)
    assert (a.state, a.verdict) == (sca.S2, sca.PERMIT) and i["result"] == "opened"


def test_FS02_the_12_25_sweep_inside_sell_1200_29_waits_and_the_15_05_sweep_is_the_fresh_confirmation(recovered):
    a = assess(recovered, find("2026-11-25T12:25", "session sweep"))
    assert a.refused and [(f.trade, f.state, f.form) for f in a.findings if f.state] == [("SELL", "S4", "a")]
    assert assess(recovered, find("2026-11-25T15:05", "session sweep")).verdict == sca.PERMIT


def test_FS03_the_25_nov_evening_buys_into_and_past_sell_1800_35(recovered):
    a = assess(recovered, find("2026-11-25T18:02", "slow grind"))
    assert a.refused and opp_at(a, "SELL", "13115.1") == ("S4", "a")
    for t, s in (("2026-11-25T18:45", "slow grind"), ("2026-11-25T19:10:00", "EMA pullback")):
        b = assess(recovered, find(t, s))
        assert b.refused and opp_at(b, "SELL", "13115.1") == ("S4", "b"), (t, b.why)


def test_FS04_the_26_nov_contested_zone_reversals_are_permitted_and_phase_2_authorises_each_test_1(recovered):
    for t, d, own, other in (("2026-11-26T06:01", "buy", "BUY", "SELL"), ("2026-11-26T06:30", "sell", "SELL", "BUY")):
        i = find(t, "Bollinger bounce 5m", d)
        a = assess(recovered, i)
        assert (a.state, a.verdict) == (sca.S5, sca.PERMIT)
        assert opp_at(a, other, "13093") == ("S5", None) and opp_at(a, own, "13093") == ("S1", None)
        v = gate(recovered, i)
        assert v.allowed and v.stp_key.endswith("#t1")


def test_FS05_the_11_45_breakout_and_11_55_slow_grind_sells_wait(recovered):
    for t, s in (("2026-11-26T11:45", "breakout"), ("2026-11-26T11:55", "slow grind")):
        a = assess(recovered, find(t, s))
        assert a.refused
        assert sorted(f.form for f in a.findings if f.state == sca.S4) == ["a", "a", "a", "c"]


def test_FS06_FS07_the_ema_pullback_plus_30_and_the_breakout_plus_50_are_permitted(single):
    for t, s in (("2026-11-23T14:39", "EMA pullback"), ("2026-11-24T08:55", "breakout")):
        a = assess_single(single, find(t, s))
        assert (a.state, a.verdict) == (sca.S2, sca.PERMIT)


def test_FS08_on_phase_2s_lifecycle_the_13_20_to_14_23_sells_meet_no_live_opposing_opportunity(recovered):
    sells = [i for i in IDEAS if "2026-11-27T13:20" <= i["time"] <= "2026-11-27T14:24" and i["direction"] == "sell"]
    assert len(sells) >= 6
    for i in sells:
        a = assess(recovered, i)
        assert (a.state, a.verdict) == (sca.S2, sca.PERMIT), (i["time"], a.why)
        st = snapshot(recovered, when(i))
        assert not [o for o in st["opportunities"] if o["trade"] == "BUY" and o["entry_zone"]["low"] == "13121.3"]


def test_FS09_the_12_01_duplicate_is_permitted_structurally_and_refused_by_phase_2(recovered):
    i = find("2026-11-27T12:01", "Bollinger bounce 5m")
    a = assess(recovered, i)
    assert (a.state, a.verdict) == (sca.S7, sca.PERMIT)
    v = gate(recovered, i)
    assert not v.allowed and "no live STP BUY opportunity" in v.reasons[0]


def test_FS10_18_and_19_nov_no_trade_is_refused(single):
    """Specification FS-10 expected no structure refusal on 18-19 Nov. In fact STP's single tracker had a live SELL zone
    at 18 Nov 02:00 (STP-GBPUSD-20261118-0200-6), and one idea, a level reversal BUY at 02:00:46 inside it, is S4; it
    was not a trade (production's safety limit refused it). Every trade of the two days is permitted (deviation V-2 of
    the implementation report)."""
    days = [i for i in IDEAS if i["time"] < "2026-11-20" and i["result"] not in ("STP refused", "entry filter refused")]
    refused = [(i["time"], i["strategy"], i["result"]) for i in days if assess_single(single, i).refused]
    assert refused == [("2026-11-18T02:00:46Z", "level reversal", "safety refused")]
    assert all(assess_single(single, i).verdict == sca.PERMIT for i in days if i["trade"])


def test_FS11_a_planner_outage_is_unknown_never_neutral_and_permitted(recovered):
    i = find("2026-11-27T15:11", "Bollinger bounce 5m")
    st = dict(snapshot(recovered, when(i)))
    st["written_utc"] = (when(i) - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    a = assess(recovered, i, state=st)
    assert (a.state, a.verdict) == (sca.UNKNOWN, sca.PERMIT) and a.unknown.startswith("STP not current")
    assert assess(recovered, i, state={}).state == sca.UNKNOWN          # the file gone


def test_FS12_the_genuine_re_armed_test_26_nov_11_40_is_S6_and_phase_2_admits_test_2(recovered):
    i = find("2026-11-26T11:40", "Bollinger bounce 5m")
    a = assess(recovered, i)
    assert (a.state, a.verdict) == (sca.S6, sca.PERMIT) and opp_at(a, "SELL", "13093") == ("S6", None)
    v = gate(recovered, i)
    assert v.allowed and v.stp_key == "STP-GBPUSD-20261126-0000-37#t2"


def test_FS13_27_nov_01_10_to_02_00_buys(recovered):
    a = assess(recovered, find("2026-11-27T01:10", "Bollinger bounce 5m"))
    assert (a.state, a.verdict) == (sca.S5, sca.PERMIT)
    for t in ("2026-11-27T01:35", "2026-11-27T01:45", "2026-11-27T01:50"):
        for s in ("Bollinger bounce 5m", "level reversal"):
            b = assess(recovered, find(t, s))
            assert b.refused and opp_at(b, "SELL", "13093") == ("S4", "b"), (t, s)
    c = assess(recovered, find("2026-11-27T02:00", "Bollinger bounce 5m"))   # STP broke 0100-51 at the 02:00 close
    assert c.verdict == sca.PERMIT and opp_at(c, "SELL", "13093") == ("S6", None)


def test_FS14_27_nov_15_11_15_47_and_16_05(recovered):
    a = assess(recovered, find("2026-11-27T15:11", "Bollinger bounce 5m"))
    assert (a.state, a.verdict) == (sca.S5, sca.PERMIT)
    assert opp_at(a, "BUY", "13108.5") == ("S5", None) and opp_at(a, "SELL", "13108.5") == ("S1", None)
    b = assess(recovered, find("2026-11-27T15:47:10", "slow grind"))
    assert b.refused and opp_at(b, "BUY", "13108.5") == ("S4", "b")
    c = assess(recovered, find("2026-11-27T16:05", "slow grind"))
    assert (c.state, c.verdict) == (sca.S6, sca.PERMIT)


# ---- FS-22 to FS-24 ----------------------------------------------------------------------------------------------------

def test_FS22_27_nov_hour_by_hour_releases_only_at_stps_own_hourly_closes(recovered):
    """BUY 1500-58 (13108.5-13119.1, break 13105.5): every SELL past it waits through the 15:00 hour; the 16:00 close
    broke it (STP's D-20) and from then the SELLs are S6. No release at any other moment."""
    sells = [i for i in IDEAS if "2026-11-27T15:12" <= i["time"] <= "2026-11-27T16:30" and i["direction"] == "sell"]
    got = [(i["time"][11:16], assess(recovered, i).state) for i in sells]
    assert got and all(s == sca.S4 for t, s in got if t < "16:00") and all(s == sca.S6 for t, s in got if t >= "16:00")
    assert any(t < "16:00" for t, _ in got) and any(t >= "16:00" for t, _ in got)


def test_FS23_before_reconciliation_the_15_11_sell_is_unverifiable_and_after_it_is_S5(recovered, tmp_path_factory):
    """On Phase 2 as lived (the 12:00-12:10 candles missing, before the Saturday recovery), the agreeing SELL's lineage
    has the uncertain 12:00 hour: no S5, S4(d) unverifiable, as Phase 2 refuses it under D-R2. On the recovered
    candles: S5 (FS-14)."""
    from tests.stp import lifecycle_replay as R
    from tests.structure.recovered_replay import BASE, DOWN
    old = R.use_fixtures(BASE)
    try:
        s = R.settings(tmp_path_factory.mktemp("lived"))
        store = R.fixture_store()
        r = R.replay(s, datetime(2026, 11, 27, 15, 15, tzinfo=UTC), store=store, down=DOWN)
    finally:
        R.use_fixtures(old)
    lived = {"snapshots": r["snapshots"], "times": [P(x["written_utc"]) for x in r["snapshots"]], "store": store,
             "settings": s, "held": sca.HeldBreaks(s)}
    i = find("2026-11-27T15:11", "Bollinger bounce 5m")
    a = assess(lived, i)
    assert a.refused and a.unverifiable
    (f,) = [f for f in a.findings if f.state == sca.S4]
    assert f.form == "d" and any("uncertain hour" in w for w in f.unverifiable)
    assert assess(recovered, i).state == sca.S5


def test_FS24_a_structural_permit_does_not_bypass_the_safety_rules(recovered, single):
    """27 Nov 16:05 slow grind SELL: S6 (permit), but production's safety limit refused it (the 15:47 slow grind was
    open). 23 Nov 10:42 level reversal BUY: S2 (permit), refused by the safety limit. The SCA cannot change either."""
    i = find("2026-11-27T16:05", "slow grind")
    assert assess(recovered, i).verdict == sca.PERMIT and i["result"] == "safety refused"
    j = find("2026-11-23T10:42", "level reversal")
    assert assess_single(single, j).verdict == sca.PERMIT and j["result"] == "safety refused"
