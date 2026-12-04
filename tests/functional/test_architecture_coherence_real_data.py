"""Architecture coherence on the REAL recorded GBPUSD data of 3-4 December 2026 (owner, 4 December 2026;
docs/design/architecture_coherence_20261204 IMPLEMENTATION_PLAN.md, functional acceptance tests A; expected values
resolved by hand from the recorded data before the implementation, FA_RESOLUTION.md). Reads the candle store, the
levels and the analyser's journal only; every file goes to a temporary folder; IG is never contacted. Sell price;
UK time = UTC.

The real STP tracker (planner/opportunities.py) runs with STP_OPPORTUNITIES, STP_BIDIRECTIONAL, STP_TREND_PHASE and
STP_TURNING_AREAS on, from Thu 3 December 03:00 to Fri 4 December 11:00: every hour, and at the minutes the 4 December
trades were decided; its own catch-up covers every 5-minute candle in between. Each acceptance check reads the
tracker's file as it stood then, as the trading engine would. The engine-level checks (FA-08, FA-09, FA-11, FA-19,
FA-26) are in the replay verification (tests/functional/test_architecture_coherence_replay.py)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

UTC = timezone.utc
LIVE = Path("/opt/autobot/data/candles/GBPUSD/5m/2026-12-04.csv")
pytestmark = pytest.mark.skipif(not LIVE.exists(), reason="the recorded 4 December candles are only on the server")
SW = dict(stp_opportunities=True, stp_bidirectional=True, stp_trend_phase=True, stp_turning_areas=True,
          stp_phase_admission=True)


def T(d, h, m=0):
    return datetime(2026, 12, d, h, m, tzinfo=UTC)


EXTRA = [T(4, 1, 5), T(4, 7, 5), T(4, 7, 40), T(4, 7, 45), T(4, 8, 50), T(4, 9, 25)]


@pytest.fixture(scope="module")
def journey(tmp_path_factory):
    from tests.stp.harness import Over, live_settings, live_store
    from planner.opportunities import make_keeper
    tmp = tmp_path_factory.mktemp("arch")
    s = Over(live_settings(tmp, **SW), tmp)
    store = live_store(s)
    times = []
    t = T(3, 3)
    while t <= T(4, 11):
        times.append(t)
        t += timedelta(hours=1)
    times = sorted(set(times + EXTRA))
    snaps = {}
    for t in times:
        make_keeper(s, store).run(t + timedelta(seconds=3))
        snaps[t] = json.loads((Path(s.planner.folder) / "GBPUSD" / "current.json").read_text())
    return SimpleNamespace(s=s, store=store, at=snaps, folder=Path(s.planner.folder) / "GBPUSD")


def ma(j, t):
    return j.at[t]["market_assessment"]


def admit(j, t, strategy, direction, price, decided=None):
    from stp.alignment import phase_admission
    i = SimpleNamespace(strategy=strategy, direction=direction, time=t, entry_price=D(str(price)), context={}, steps=[])
    return phase_admission(j.s, j.store, i, j.at[t], decided or t + timedelta(minutes=3))


def test_FA01_06_00_healthy_with_destination_daily_s2_next_12900_termination_candidate(journey):
    m = ma(journey, T(4, 6))
    assert (m["trend"], m["phase"]) == ("BEARISH", "HEALTHY")
    d = m["destination"]
    assert (d["zone"]["low"], d["zone"]["class"], d["status"]) == ("12912.6", "Minor", "pending")
    assert "daily S2 12912.6" in d["zone"]["levels"]
    assert m["next_destination"]["low"] == "12900"
    assert (m["termination_candidate"]["low"], m["termination_candidate"]["high"]) == ("12869.9", "12873.6")
    assert m["termination_candidate"]["class"] == "Moderate"


def test_FA02_3_dec_22_and_23_correcting_with_the_held_destination_reached_at_04_15(journey):
    for h in (22, 23):
        m = ma(journey, T(3, h))
        assert m["phase"] == "CORRECTING"
        d = m["destination"]
        assert (d["zone"]["low"], d["zone"]["class"], d["status"]) == ("12964.5", "Minor", "reached")   # daily S3
        assert d["reached_utc"] == "2026-12-03T04:20:00Z" and "04:15" in d["reached_how"]
        ev = " | ".join(m["phase_evidence"])
        assert "CORRECTION_ACTIVE" in ev and "destination 12964.5-12964.5 (Minor) reached" in ev
        assert "exhaustion False" in ev            # resolved: no 1-hour exhaustion recipe at 22:00 or 23:00


def test_FA03_01_08_slow_grind_sell_refused_per_trade_room_5_8_to_12950_phase_correcting(journey):
    ok, why, info = admit(journey, T(4, 1, 5), "slow grind", "sell", 12955.8)
    assert not ok and info["refused_by"] == "room"
    assert "room to STP destination 12950 is 5.8 pips, less than the slow grind's own 15-pip stop" in why[0]
    assert info["phase"] == "CORRECTING"
    assert ma(journey, T(4, 1, 5))["phase"] == "CORRECTING"            # the refusal does not change the phase


@pytest.mark.parametrize("t,strategy,price,room", [
    (T(4, 7, 5), "Asian range breakout", 12944.9, "32.3"),
    (T(4, 7, 40), "EMA pullback", 12936.8, "24.2"),
    (T(4, 7, 45), "slow grind", 12936.3, "23.7"),
    (T(4, 8, 50), "EMA pullback", 12940.9, "28.3")])
def test_FA04_the_morning_sells_are_admitted_with_their_room(journey, t, strategy, price, room):
    ok, why, info = admit(journey, t, strategy, "sell", price)
    assert ok and info["room_pips"] == room and info["phase"] == "HEALTHY"


def test_FA05_FA06_09_29_slow_grind_refused_ema_pullback_admitted_same_assessment(journey):
    t = T(4, 9, 25)
    ok, why, slow = admit(journey, t, "slow grind", "sell", 12925.4)
    ok2, _, ema = admit(journey, t, "EMA pullback", "sell", 12925.4)
    assert not ok and "room to STP destination 12912.6 is 12.8 pips, less than the slow grind's own 15-pip stop" in why[0]
    assert ok2
    assert slow["phase"] == ema["phase"] == "HEALTHY"
    assert slow["assessment_utc"] == ema["assessment_utc"]


def test_FA07_10_00_turning_area_and_counter_trend_buy_opportunity(journey):
    m = ma(journey, T(4, 10))
    assert {"trade": "BUY", "low": "12912.6", "high": "12922.5", "class": "Moderate"}.items() <= \
        next(x for x in m["turning_areas"] if x["low"] == "12912.6").items()
    buys = [o for o in journey.at[T(4, 10)]["opportunities"] if o["trade"] == "BUY" and o["status"] == "WAITING"
            and o["entry_zone"]["low"] == "12912.6"]
    assert buys and buys[0]["destinations"]["primary"]["zone"]["low"] == "12989.9"
    assert buys[0]["destinations"]["primary"]["zone"]["high"] == "13000"
    # resolved (FA_RESOLUTION.md): the chain's termination candidate at 10:00 is still 12869.9-12873.6
    assert m["termination_candidate"]["low"] == "12869.9"


def test_FA07_without_turning_areas_no_buy_below_the_4h_swing_low(tmp_path):
    from tests.stp.harness import Over, live_settings, live_store
    from planner.assess import plan_at
    s = Over(live_settings(tmp_path, **(SW | {"stp_turning_areas": False})), tmp_path)
    p = plan_at(s, live_store(s), T(4, 10, 0, ) + timedelta(seconds=3), trade="BUY").as_dict()
    assert p["no_recommendation"] and "4-hour swing low" in p["no_recommendation"]


def test_FA10_forecaster_targets_are_the_held_destination_not_so_far_lows(journey):
    from planner.technical import technical_at
    for t in (T(4, 8), T(4, 9)):
        f = technical_at(journey.s, journey.store, t + timedelta(seconds=3), market=ma(journey, t))
        sells = [o for o in (f.get("opportunity"), f.get("opposite_candidate"), f.get("best_candidate"))
                 if o and o.get("trade") == "SELL"]
        assert sells, f"no SELL opportunity at {t}"
        for o in sells:
            assert o["intermediate_target"]["price"] == "12912.6"
            assert "so far" not in o["intermediate_target"]["basis"]


def test_FA23_held_destination_not_moved_by_new_so_far_lows(journey):
    for t in (T(4, 7), T(4, 8), T(4, 9), T(4, 10), T(4, 11)):
        d = ma(journey, t)["destination"]
        assert (d["zone"]["low"], d["projected_utc"]) == ("12912.6", "2026-12-04T06:00:03Z")


def test_FA25_no_look_ahead(journey):
    for t, st in journey.at.items():
        m = st["market_assessment"]
        assert m["hourly_utc"] <= m["assessment_utc"]
        assert m["m5_checked_until"] <= m["assessment_utc"]
        d = m.get("destination") or {}
        if d.get("reached_utc"):
            assert d["reached_utc"] <= m["assessment_utc"]


def test_the_destination_record_is_journaled(journey):
    ev = [json.loads(x) for x in (journey.folder / "market.jsonl").read_text().splitlines()]
    kinds = [(e["event"], (e.get("zone") or {}).get("low")) for e in ev if e["event"] != "phase"]
    assert ("projected", "12964.5") in kinds and ("reached", "12964.5") in kinds
    assert ("zone broken", "12964.5") in kinds and ("replaced", "12964.5") in kinds
    rep = next(e for e in ev if e["event"] == "replaced")
    assert rep["by"]["low"] == "12912.6" and rep["time_utc"] == "2026-12-04T06:00:03Z"
