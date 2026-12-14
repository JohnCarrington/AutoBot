"""Functional audit of STP planning against STP Structural execution, areas 3, 4 and 8 (owner's brief of 14 December
2026). Deterministic: deployed code (f8760c0, STP code identical to 810ce30), scripted planners, in-memory candles.
Nothing here changes behaviour; each test asserts what the deployed code DOES today, so a test that starts failing
after a correction shows that correction took effect. Read with autobot_reports stp_executor_defect_register_20261214.

  A3  the planner's one-sided 3-pip allowance (planner/zones.py interacts, [rejection] near_level_within_pips):
      zone activation (approved FC-01, T-16), and the same allowance applied to the PRIMARY DESTINATION (COMPLETED,
      "destination reached before entry", and Stage B's catch-up in stp/authorise.py, which STP Structural uses).
  A4  bid/ask: the planner and the catch-up read the chart price (bid) for both directions; the executor checks the
      trigger and the quote on the executable side (SELL bid, BUY ask).
  A8  between finished candles STP Structural sees the forming candle built from the engine's once-a-second price
      samples (prices/service.py every_second -> Trading.on_price -> _forming), not from every tick."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

from planner.opportunities import ACTIVE, WAITING
from stp.authorise import authorise
from strategies.common import BUY, STP_STRUCTURAL, Idea
from strategies.stp_structural.strategy import StpStructural, entry_check
from tests.technical.test_stp_integration import (AT, NOW, REJ_SELL, Bi, auth_settings, auth_store, ev, five, idea,
                                                  ok, opp, opps, pd, src, auth_state, store_with)
from tests.technical.test_stp_structural_20261207 import (S, WED, Store, State, rejection,  # noqa: F401 (fixture)
                                                          opp as sopp)
from trading.engine import Trading


def _activate_sell(tmp):
    """A SELL opportunity, zone 13240-13250, primary 13170 (destination zone 13165-13170), made ACTIVE by a candle
    whose bid high reaches the zone exactly (13241)."""
    ok(tmp, store_with(NOW), Bi(SELL=[pd()])).run(NOW)
    t = NOW + timedelta(minutes=10)
    up = [five(NOW + timedelta(minutes=5), 13230, 13241, 13229, 13238)]
    ok(tmp, store_with(t, extra5=up), Bi(SELL=[pd()])).run(t)
    assert opps(tmp)[0]["status"] == ACTIVE
    return up


# ---- A3: the 3-pip allowance on the primary destination ----------------------------------------------------------------

def test_A3_01_completed_by_a_candle_2_9_pips_short_of_the_primary(tmp_path):
    """Live: 51 of the planner's 58 COMPLETED were recorded on a candle 0.1-3 pips short of the primary (bid); on the
    executable side (a SELL closes on the ask) 53 of 58 never reached it in that candle."""
    up = _activate_sell(tmp_path)
    t = NOW + timedelta(minutes=15)
    near = [five(NOW + timedelta(minutes=10), 13238, 13238, D("13172.9"), 13180)]   # bid low 2.9 pips above 13170
    ok(tmp_path, store_with(t, extra5=up + near), Bi(SELL=[pd()])).run(t)
    done = [e for e in ev(tmp_path) if e["event"] == "completed"]
    assert opps(tmp_path) == [] and len(done) == 1 and "13170" in done[0]["why"]


def test_A3_02_destination_before_entry_on_a_near_touch_removes_the_setup_and_the_zone_visit_finds_nothing(tmp_path):
    """Live: 32 of 39 "destination reached before entry" were 0.1-3 pips short; in 11 of those 32 the executable price
    entered the ORIGINAL zone afterwards, before the primary was actually reached (e.g. STP-GBPUSD-20261208-0700-118:
    1.2 pips short at 07:05, zone entered 07:10)."""
    ok(tmp_path, store_with(NOW), Bi(SELL=[pd()])).run(NOW)
    t = NOW + timedelta(minutes=10)
    near = [five(NOW + timedelta(minutes=5), 13200, 13200, D("13172.9"), 13180)]
    ok(tmp_path, store_with(t, extra5=near), Bi(SELL=[pd()])).run(t)
    assert opps(tmp_path) == []
    assert any("destination reached before entry" in (e.get("why") or "") for e in ev(tmp_path))
    # the zone is then visited (bid 13245, inside 13240-13250), the primary never actually touched: nothing is left
    t2 = NOW + timedelta(minutes=15)
    visit = [five(NOW + timedelta(minutes=10), 13180, 13245, 13180, 13244)]
    ok(tmp_path, store_with(t2, extra5=near + visit), Bi(SELL=[pd()])).run(t2)
    assert [o for o in opps(tmp_path) if o["status"] in (WAITING, ACTIVE)] == []


def test_A3_03_stage_b_catch_up_refuses_on_a_forming_candle_1_9_pips_short_of_the_primary(tmp_path):
    """Live: 9 Dec 06:41:09 UTC, STP-GBPUSD-20261209-0000-129 (SELL, primary 13000.5): refused "the primary destination
    13000.5 was reached by the forming 5-minute candle"; that candle's bid low was 13002.4 (1.9 pips short)."""
    partial = five(T10 := AT.replace(minute=0, second=0), 13200, 13201, D("13171.9"), 13199)
    v = authorise(auth_settings(tmp_path), auth_store(), idea("sell", REJ_SELL), AT,
                  src(auth_state(opp("SELL", (13240, 13250)))), partial=partial)
    assert not v.allowed and "primary destination 13170 was reached" in v.reasons[0] and T10 == partial.start


def test_A3_04_stage_b_catch_up_refuses_on_a_live_bid_3_pips_away_from_the_primary(tmp_path):
    tick = SimpleNamespace(time=AT, sell=D("13173"), buy=D("13174.5"))
    v = authorise(auth_settings(tmp_path), auth_store(), idea("sell", REJ_SELL), AT,
                  src(auth_state(opp("SELL", (13240, 13250)))), tick=tick)
    assert not v.allowed and "the live price" in v.reasons[0]
    tick = SimpleNamespace(time=AT, sell=D("13173.1"), buy=D("13174.6"))      # 3.1 pips: allowed
    assert authorise(auth_settings(tmp_path), auth_store(), idea("sell", REJ_SELL), AT,
                     src(auth_state(opp("SELL", (13240, 13250)))), tick=tick).allowed


# ---- A4: bid/ask ------------------------------------------------------------------------------------------------------

def test_A4_01_a_buy_zone_becomes_watch_and_wait_on_the_bid_while_the_ask_never_reached_it(tmp_path):
    """BUY zone 13150-13160. The candle's bid low 13159.5 is inside; its ask low (bid + 1) is 13160.5, outside. The
    planner records ACTIVE (and later COMPLETED rather than "destination reached before entry"). Live: 28 of 102
    activations had the executable side outside the zone in the activating candle."""
    b = dict(BUY=[pd("BUY", (13150, 13160))])
    ok(tmp_path, store_with(NOW), Bi(**b)).run(NOW)
    t = NOW + timedelta(minutes=10)
    c = [five(NOW + timedelta(minutes=5), 13170, 13171, D("13159.5"), 13165)]
    assert c[0].buy_low == D("13160.5")
    ok(tmp_path, store_with(t, extra5=c), Bi(**b)).run(t)
    assert opps(tmp_path)[0]["status"] == ACTIVE


def _buy_opp():
    return sopp(trade="BUY", destinations={"intermediate": {"price": "13410"}, "primary": {
        "price": "13425", "zone": {"low": "13425", "high": "13430"}}, "extended": None},
        invalidation={"zone_break_close": "13392", "structure_break_close": "13350"})


def _buy_idea(price):
    return Idea("GBPUSD", STP_STRUCTURAL, BUY, WED + timedelta(minutes=20), D(price), "trend", "up", None, "buy side",
                ["x"], True, "", {"rejection_candle": "2026-11-04T10:00:00Z"})


def test_A4_02_the_executor_checks_a_buy_on_the_ask_at_the_trigger_and_on_the_quote(S):           # noqa: F811
    """No defect: a BUY trigger whose bid (13404) is inside the zone 13395-13405 but whose ask (13405.5) is not, is
    refused at the trigger; 13403.5/13405 passes. (The sender's re-check is covered by the 7 December tests.)"""
    t = WED + timedelta(minutes=20)
    tick = SimpleNamespace(time=t, sell=D("13404"), buy=D("13405.5"))
    e = entry_check(S, Store(), _buy_idea("13404"), t, State(_buy_opp()), (D("13404"), D("13405.5")), rejection(), tick)
    assert not e.ok and "at the trigger: the ask 13405.5" in e.reasons[0]
    tick = SimpleNamespace(time=t, sell=D("13403.5"), buy=D("13405"))
    e = entry_check(S, Store(), _buy_idea("13403.5"), t, State(_buy_opp()), (D("13403.5"), D("13405")), rejection(),
                    tick)
    assert e.ok, e.reasons


# ---- A8: the forming candle from once-a-second samples -----------------------------------------------------------------

def _forming(ticks):
    eng = SimpleNamespace(partial=None)
    for tk in ticks:
        Trading._forming(eng, tk)
    return eng.partial


def test_A8_01_the_forming_candle_misses_a_tick_between_two_once_a_second_samples(S):                # noqa: F811
    """Every tick: bid 13388.0 (10:00:00.2), 13393.0 (10:00:00.6, a pierce of the zone bottom 13395 within 3 pips),
    13389.0 (10:00:00.9). The engine is called once a second with the LATEST tick only (prices/service.py), so its
    forming candle is built from the first and the last: the pierce is not in it, and STP Structural's live copy sees
    no pierce. IG's finished candle has every tick, so the finished-candle watcher sees it at 10:05 (delayed, not lost).
    Live 14 Dec 08:40-09:32 UTC (tick log): in 6 of 9 candles the samples missed part of the range (up to 1.5 pips);
    no live STP zone was touched in that time. Decisions 8-14 Dec: all 130 STP Structural ideas were found live; no
    idea was ever found only at the candle close."""
    t0 = WED
    every = [SimpleNamespace(time=t0 + timedelta(milliseconds=ms), sell=D(b), buy=D(b) + D("1.5"))
             for ms, b in ((200, "13388"), (600, "13393"), (900, "13389"))]
    sampled = [every[0], every[-1]]
    full, seen = _forming(every), _forming(sampled)
    assert full.sell_high == D("13393") and seen.sell_high == D("13389")
    st = {"opportunities": [sopp()]}
    live_copy, all_ticks = StpStructural(S, None), StpStructural(S, None)
    live_copy.on_candle(seen, st)
    all_ticks.on_candle(full, st)
    assert [e.kind for e in all_ticks.watcher.events if e.kind == "pierce"] == ["pierce"]
    assert [e.kind for e in live_copy.watcher.events if e.kind == "pierce"] == []
