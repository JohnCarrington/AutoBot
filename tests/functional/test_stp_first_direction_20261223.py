"""STP_FIRST_DIRECTION_ONLY, BOLLINGER_BOUNCE_PLANNER_ZONES and LEVEL_REVERSAL_PLANNER_ZONES (owner, 23 December 2026;
stp/live_zones.py), each off if left out.

"STP structural should work in the first direction and the reversal should require the Bollinger bounce strategy or
level reversal strategy."; "Hourly Bollinger should be on but limited to working with the planner."

STP structural through the REAL order sender (paper), trade manager and records, as the sequential movement's tests;
the bounce and the level reversal through the strategies' own runner on the real candles of Friday 13 November 2026.
Nothing contacts the broker."""

from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from config.settings_loader import load_settings
from stp import live_zones as pz
from stp.source import ReplaySource
from strategies.common import BOLLINGER_BOUNCE, BOLLINGER_BOUNCE_5M, EMA_PULLBACK, LEVEL_REVERSAL, STP_STRUCTURAL, Idea
from tests.functional.test_bounce_real_candles import BASE, T, store
from tests.functional.test_stp_sequential_movement_20261219 import SFile, fp_world, m_open, moves, open_dirs, sweep
from tests.functional.test_stp_zone_entry_20261214 import Clock, Engine, Store, U, make_settings, opp, zone_events
from trading import stp_zone_entry as ze

SEQ = dict(stp_sequential_movement=True)
ON = SEQ | dict(stp_first_direction_only=True)
CT = "countertrend reversal"


class LiveEngine(Engine):
    """The shared test engine with what _opened also asks since 22 December 2026: no operational PMA here."""
    from trading.engine import Trading as _T
    _after_bars = _T._after_bars

    @staticmethod
    def _operational_pma():
        return False


@pytest.fixture
def world(tmp_path):
    def make(t0=U(10), **sw):
        clock = Clock(t0)
        s = make_settings(tmp_path, **sw)
        st, src = Store(t0.replace(minute=0)), SFile(clock)
        return SimpleNamespace(s=s, clock=clock, store=st, src=src, engine=lambda: LiveEngine(s, st, clock, src))
    return make


def ct(o, label=CT):
    return o | {"opportunity": label}


def buy_then_sell(world, label=CT, **sw):
    """The 23 December shape: BUY A "corrective reversal" (13040-13050, primary 13070) opened at 10:01; SELL X
    (13065-13075) holds A's primary."""
    w = world(**(sw or ON))
    w.src.opps = [opp("A", "BUY", 13040, 13050, U(9), primary=13070), ct(opp("X", "SELL", 13065, 13075, U(9)), label)]
    w.src.choose(U(9), BUY="A", SELL="X")
    e = w.engine()
    e.tick(U(10, 1), "13043.5")
    assert open_dirs(e) == [("buy", "A")]
    return w, e


def reversal(e, w, t, bid, strategy=BOLLINGER_BOUNCE, direction="sell", **ctx):
    """Another strategy's trade opened through the engine's own _opened, as after its order."""
    w.clock.t = t
    bid = D(str(bid))
    e.q = (bid, bid + D("1.5"))
    entry = bid if direction == "sell" else bid + D("1.5")
    if strategy == LEVEL_REVERSAL:
        ctx["stop_price"] = entry + (10 if direction == "sell" else -10)
    idea = Idea("GBPUSD", strategy, direction, t, entry, "ranging", "none", None, "none", ["made-up"],
                context=ctx)
    r = e.sender.place(idea, paused=False, trend_day=None, calendar=[], day=None)
    assert r.ok, r.reasons
    e._opened(idea, r, t, None)
    e._after_bars()
    return r


# ---- the switches ----------------------------------------------------------------------------------------------------

def test_each_switch_is_off_if_left_out_and_reads_on(pretend_switches, tmp_path):
    names = ("stp_first_direction_only", "bollinger_bounce_planner_zones", "level_reversal_planner_zones")
    base = load_settings(switches_from=pretend_switches)
    assert not any(getattr(base.switches, n) for n in names) and pz.source_for(base) is None
    p = tmp_path / "on.env"
    p.write_text(pretend_switches.read_text() + "".join(f"{n.upper()}=on\n" for n in names))
    assert all(getattr(load_settings(switches_from=p).switches, n) for n in names)


# ---- STP_FIRST_DIRECTION_ONLY: what is entered -----------------------------------------------------------------------

def test_off_the_handover_is_as_before(world):
    w, e = buy_then_sell(world, **SEQ)
    e.tick(U(10, 20), "13065")
    assert open_dirs(e) == [("sell", "X")]
    assert "traded" not in e.zone_entry.mv
    assert [m["event"] for m in moves(w.s)].count("concluded") == 1


def test_on_the_countertrend_sell_never_opens_and_the_buy_is_kept(world):
    w, e = buy_then_sell(world)
    for k, bid in enumerate(("13065", "13070", "13075")):
        e.tick(U(10, 20 + k), bid)
    assert open_dirs(e) == [("buy", "A")] and len(m_open(e)) == 1
    assert e.zone_entry.mv["origin"] == "A" and moves(w.s, "concluded") == []
    [n] = [x for x in zone_events(w.s, "X") if x["event"] == ze.NOT_FIRST]
    assert CT in n["why"]


def test_on_it_never_opens_first_either_nor_without_the_sequential_movement(world):
    for sw in (ON, dict(stp_first_direction_only=True)):
        w = world(**sw)
        w.src.opps = [ct(opp("X", "BUY", 13065, 13075, U(9)))]    # the quiet store is above it: it would qualify
        w.src.choose(U(9), BUY="X", SELL=None)
        e = w.engine()
        e.tick(U(10, 1), "13066")
        assert open_dirs(e) == []


@pytest.mark.parametrize("label", ["corrective reversal", "healthy-trend pullback", None])
def test_on_any_other_label_or_none_is_handed_over_as_before(world, label):
    w, e = buy_then_sell(world, label)
    e.tick(U(10, 20), "13065")
    assert open_dirs(e) == [("sell", "X")]


def test_the_label_is_the_planners_at_that_moment(world):
    """23 December, 0245-242: no label at 02:45, "countertrend reversal" from 04:00."""
    w = world(**ON)
    w.src.opps = [ct(opp("X", "BUY", 13065, 13075, U(9)))]
    w.src.choose(U(9), BUY="X", SELL=None)
    e = w.engine()
    e.tick(U(10, 1), "13066")
    assert open_dirs(e) == []
    w.src.opps = [ct(opp("X", "BUY", 13065, 13075, U(9)), "corrective reversal")]
    e.tick(U(10, 2), "13066")
    assert open_dirs(e) == [("buy", "X")]


@pytest.mark.parametrize("first_only", [False, True])
def test_a_failed_passage_at_a_countertrend_plan_does_not_close_the_buy(world, first_only):
    w, e, ob = fp_world(world, **SEQ, stp_sequential_failed_passage=True, stp_first_direction_only=first_only)
    ob["opportunity"] = CT
    sweep(ob, U(11), "13064", "13060", "13062")
    w.src.choose(U(12, 0, 3), SELL="OB")
    e.tick(U(12, 0, 5), "13050")
    assert bool(m_open(e)) is first_only
    assert len(moves(w.s, "failed passage not used")) == (1 if first_only else 0)
    assert (e.zone_entry.mv["dir"], e.zone_entry.mv["origin"]) == (("BUY", "A") if first_only else ("SELL", "OB"))


# ---- what closes the first-direction trade, and the movement's end --------------------------------------------------

def test_the_movement_ends_when_its_trade_closes_and_the_next_plan_can_open(world):
    w, e = buy_then_sell(world)
    w.src.opps.append(opp("B", "BUY", 13055, 13060, U(9, 30), primary=13090))
    w.src.choose(U(10, 2), BUY="B", SELL="X")
    e.tick(U(10, 3), "13056.5")                             # inside B, but aligned with A's movement
    assert open_dirs(e) == [("buy", "A")]
    [(_, ref)] = m_open(e)
    e.manager.close_now(ref, D("13060"), "its own exit", U(10, 4))
    e._after_bars()
    e.tick(U(10, 5), "13056.5")
    assert [m["origin"] for m in moves(w.s, "ended")] == ["A"]
    assert open_dirs(e) == [("buy", "B")] and e.zone_entry.mv["origin"] == "B"


def test_a_movement_without_a_trade_yet_is_not_ended(world):
    w, e = buy_then_sell(world)
    e.zone_entry.mv.pop("traded", None)
    e.manager.trades.clear()
    e.tick(U(10, 5), "13055")
    assert e.zone_entry.mv["origin"] == "A" and moves(w.s, "ended") == []


def test_after_a_restart_a_saved_movement_whose_trade_closed_meanwhile_ends(world):
    w, e = buy_then_sell(world)
    e.zone_entry.mv.pop("traded", None)                     # as a movement saved before the switch was on
    e.zone_entry._dirty = True
    e.zone_entry._save()
    [(_, ref)] = m_open(e)
    e.manager.close_now(ref, D("13060"), "its own exit", U(10, 4))
    w.clock.t = U(10, 6)
    again = w.engine()
    again.tick(U(10, 6, 1), "13055")
    assert again.zone_entry.mv is None and [m["origin"] for m in moves(w.s, "ended")] == ["A"]


@pytest.mark.parametrize("strategy,ctx", [(BOLLINGER_BOUNCE, {"pierce_extreme": D("13070")}),
                                          (BOLLINGER_BOUNCE_5M, {"setup_high": D("13075")}),
                                          (LEVEL_REVERSAL, {"level": D("13065")})])
def test_a_reversal_opened_at_the_zone_closes_the_buy_only(world, strategy, ctx):
    w, e = buy_then_sell(world)
    [(_, ref)] = m_open(e)
    r = reversal(e, w, U(10, 30), "13062", strategy, **ctx)
    assert m_open(e) == {("sell", r.reference)}
    last = e.manager.trades[ref].decisions[-1]
    assert last.why.startswith(f"the reversal opened: {strategy} sell") and "of X" in last.why
    assert last.price == D("13062")                         # a buy closes at the bid
    e.tick(U(10, 31), "13062")
    assert e.zone_entry.mv is None


@pytest.mark.parametrize("change", ["outside", "same way", "other strategy", "stale", "ended plan", "off"])
def test_what_does_not_close_the_buy(world, change):
    w, e = buy_then_sell(world, **(SEQ if change == "off" else ON))
    strategy, direction, ctx = BOLLINGER_BOUNCE, "sell", {"pierce_extreme": D("13070")}
    if change == "outside":
        ctx = {"pierce_extreme": D("13075.1")}
    if change == "same way":
        direction = "buy"
    if change == "other strategy":
        strategy = EMA_PULLBACK
    if change == "stale":
        w.src.current_flag = False
    if change == "ended plan":
        w.src.end("X")
    reversal(e, w, U(10, 30), "13062", strategy, direction, **ctx)
    assert any(mt.open and mt.strategy == STP_STRUCTURAL for mt in e.manager.trades.values())


def test_a_problem_in_the_check_never_touches_the_trade_that_opened(world, monkeypatch):
    w, e = buy_then_sell(world)
    monkeypatch.setattr(pz, "reversal_zone", lambda *a: 1 / 0)
    r = reversal(e, w, U(10, 30), "13062", pierce_extreme=D("13070"))
    assert e.manager.trades[r.reference].open and len(m_open(e)) == 2


# ---- the planner's zone at the pierce and at the opening ------------------------------------------------------------

S = SimpleNamespace(analyser=SimpleNamespace(out_of_date_after_minutes=10))
PIERCE, OPENS = T(2026, 11, 13, 14, 50), T(2026, 11, 13, 15, 5)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def plan(low="13245", high="13255", trade="SELL", label=CT, status="ACTIVE", created=T(2026, 11, 13, 9, 0, 6),
         history=None, levels=(), oid="P"):
    return {"id": oid, "trade": trade, "status": status, "opportunity": label, "created_utc": iso(created),
            "entry_zone": {"low": low, "high": high, "class": "Major", "levels": list(levels)},
            "history": history if history is not None else [
                {"time_utc": iso(created), "event": "created", "status": "CANDIDATE",
                 "plan": {"zone": {"low": low, "high": high}}},
                {"time_utc": iso(created), "event": "waiting", "status": "WAITING"}]}


def state(*plans, written=T(2026, 11, 13, 15), current=True):
    return {"opportunities": list(plans), "written_utc": iso(written), "current": current}


def verdict(st, furthest="13250.9", direction="sell"):
    return pz.bounce_zone(S, st, direction, D(furthest), PIERCE, OPENS)


def test_the_bounce_needs_its_furthest_point_inside_the_zone_edges_included():
    for x, ok in (("13245", True), ("13255", True), ("13244.9", False), ("13255.1", False)):
        assert (verdict(state(plan()), x)[0] is not None) is ok, x


@pytest.mark.parametrize("p", [plan(trade="BUY"), plan(label="corrective reversal"), plan(label=None),
                               plan(status="BROKEN"), plan(created=T(2026, 11, 13, 14, 55, 3))])
def test_the_wrong_direction_label_or_a_plan_not_live_is_refused(p):
    o, why = verdict(state(p))
    assert o is None and "not inside the zone" in why


def test_live_at_the_opening_but_broken_at_the_pierce_is_refused():
    h = plan()["history"]
    broken = {"time_utc": iso(T(2026, 11, 13, 14)), "event": "broken", "status": "BROKEN"}
    back = {"time_utc": iso(T(2026, 11, 13, 15)), "event": "failed breakout", "status": "ACTIVE"}
    assert verdict(state(plan(history=h + [broken, back])))[0] is None
    assert verdict(state(plan(history=h + [broken, back | {"time_utc": iso(PIERCE)}])))[0] is not None


def test_the_zone_is_the_one_in_force_at_the_pierce():
    h = plan(low="13252", high="13260")["history"] + [
        {"time_utc": iso(T(2026, 11, 13, 15, 0, 6)), "event": "changed", "plan": {"zone": {"low": "13245", "high": "13255"}}}]
    assert verdict(state(plan(history=h)))[0] is None


@pytest.mark.parametrize("st", [None, {}, state(plan(), written=OPENS - timedelta(minutes=11)), state(plan(), current=False)])
def test_no_bounce_when_the_planners_data_is_out_of_date(st):
    o, why = verdict(st)
    assert o is None and "no planner zone for the bounce" in why


# ---- the strategies' runner on the real candles of 13 November -------------------------------------------------------

real = pytest.mark.skipif(not (BASE.candles.folder / "5m").is_dir(), reason="the real candle store is only on the server")


_RUNS: dict = {}                                       # each week replayed once: off; on with a plan at the zone; on without
P = plan("13245", "13255", levels=[{"price": "13248", "fixed": True}, {"price": "13249", "fixed": False}])
BOTH = ("bollinger_bounce_planner_zones", "level_reversal_planner_zones")


def ideas(name, pretend_switches, tmp_path, st, on=()):
    if name in _RUNS:
        return _RUNS[name]
    from strategies import replay
    p = tmp_path / "sw.env"
    p.write_text(pretend_switches.read_text() + "".join(f"{k.upper()}=on\n" for k in on))
    s = load_settings(switches_from=p).for_pair("GBPUSD")
    # a planner file written every five minutes, always the same plans
    snaps = [st | {"written_utc": iso(T(2026, 11, 13) + timedelta(minutes=5 * k))} for k in range(288)]
    with pytest.MonkeyPatch.context() as m:
        m.setattr(pz, "source_for", lambda _: ReplaySource(snaps) if on else None)
        got = replay.run(s, store(), T(2026, 11, 13, 12), T(2026, 11, 13, 21)).ideas
    _RUNS[name] = got
    return got


def shape(xs):
    return [(i.time, i.strategy, i.direction, i.entry_price, i.allowed, i.blocked_by, tuple(i.steps),
             json.dumps(i.context, default=str)) for i in xs]


def zone_level(i):
    return i.strategy == LEVEL_REVERSAL and i.context["level_name"].startswith("STP zone level")


def sell_at_1505(xs):
    [x] = [i for i in xs if i.strategy == BOLLINGER_BOUNCE and i.time == OPENS]
    return x


@real
def test_at_a_planner_zone_the_bounce_opens_and_the_level_reversal_has_its_levels(pretend_switches, tmp_path):
    off = ideas("off", pretend_switches, tmp_path, state(P))
    on = ideas("zone", pretend_switches, tmp_path, state(P), BOTH)
    a, b = sell_at_1505(off), sell_at_1505(on)
    assert a.allowed and "pierce_extreme" not in a.context
    assert b.allowed and b.context["stp_zone_plan"] == "P" and b.entry_price == a.entry_price == D("13242.3")
    extra = [i for i in on if zone_level(i)]
    assert extra and {i.context["level"] for i in extra} <= {D("13245"), D("13248"), D("13255")}
    for i in extra:                                         # its own stop: 6 pips beyond the furthest point
        assert i.context["stop_price"] == i.context["furthest"] + (6 if i.direction == "sell" else -6)
    rest = lambda xs: [i for i in xs if i.strategy != BOLLINGER_BOUNCE and not zone_level(i)]     # noqa: E731
    assert rest(off) and shape(rest(on)) == shape(rest(off))


@real
def test_away_from_every_planner_zone_only_the_bounce_changes_and_is_refused(pretend_switches, tmp_path):
    off = ideas("off", pretend_switches, tmp_path, state(P))
    on = ideas("none", pretend_switches, tmp_path, state(), BOTH)
    b = sell_at_1505(on)
    assert not b.allowed and b.blocked_by.startswith("BOLLINGER_BOUNCE_PLANNER_ZONES: the pierce candle's high 13250.9")
    assert not any(i.allowed for i in on if i.strategy == BOLLINGER_BOUNCE) and not any(zone_level(i) for i in on)
    rest = lambda xs: [i for i in xs if i.strategy != BOLLINGER_BOUNCE]     # noqa: E731
    assert shape(rest(on)) == shape(rest(off))


def test_no_zone_levels_when_out_of_date_ended_or_published_after_the_candle():
    from levels.current import LevelList
    base = LevelList(OPENS, OPENS, None, None, [], [])
    at = lambda st, t=OPENS: pz.zone_levels(S, base, st, t)                 # noqa: E731
    assert [str(x.price) for x in at(state(P)).levels] == ["13245", "13248", "13255"]
    assert at(state(P, current=False)) is None and at(state(P, written=OPENS - timedelta(minutes=11))) is None
    assert at(state(P | {"status": "BROKEN"})) is None and at(state()) is None
    assert at(state(P | {"created_utc": iso(OPENS + timedelta(minutes=5, seconds=3))})) is None
