"""The shared movement parts of the v1.15 rebuild, on their own: H1 channel, cross pairs, dominant direction, the movement's
life, the counter-trend room check and the flat-market guard."""
import random
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace as N

import pytest

from config.settings_loader import load_settings
from market_structure.channel import H1Channel
from market_structure.cross import compare, relation
from market_structure.dominant import FIRST, REVERSAL, UNOWNED, dominant, role
from market_structure.lifecycle import Lifecycle, M5Fact
from pma.room import check, nearest, opposed

UTC = timezone.utc
T0 = datetime(2026, 12, 22, 7, 0, tzinfo=UTC)
FIVE = timedelta(minutes=5)


# ---- the H1 channel against the frozen research algorithm, written out as the research has it ---------------------------------

def reference(h, l, c, cross=None):
    """rejection_cross.py base_state() and overlay(rejection_control=True), without numpy."""
    nan, n = None, len(c)
    hi = [max(h[k - 24:k]) if k >= 24 else nan for k in range(n)]
    lo = [min(l[k - 24:k]) if k >= 24 else nan for k in range(n)]
    th = [None if hi[k] is None else min(max((hi[k] - lo[k]) * 2, D(15)), D(400)) for k in range(n)]
    slow, ext, theta = [], [], []
    d, H, L, e, w, count, pending = 0, nan, nan, nan, nan, 0, 0
    for j, v in enumerate(c):
        if w is None:
            if th[j] is not None:
                w, H, L = th[j], v, v
        elif d == 0:
            H, L = max(H, v), min(L, v)
            q = 1 if v - L >= w else -1 if H - v >= w else 0
            if q:
                count = count + 1 if q == pending else 1
                pending = q
                if count >= 2:
                    d, e, count = q, v, 0
                    w = th[j] if th[j] is not None else w
            else:
                count = pending = 0
        else:
            e = max(e, v) if d == 1 else min(e, v)
            if d * (e - v) >= w:
                count += 1
                if count >= 2:
                    d, e, count = -d, v, 0
                    w = th[j] if th[j] is not None else w
            else:
                count = 0
        slow.append(d); ext.append(e); theta.append(w)
    events, prov, anchor, pend, edge, rej, pedge, failed, probe = [], False, nan, 0, nan, 0, nan, nan, nan
    for k, v in enumerate(c):
        s, prev = slow[k], slow[k - 1] if k else 0
        if s != prev:
            prov, anchor, pend, rej, pedge, failed, probe = False, nan, 0, 0, nan, nan, nan
            if s:
                events.append((k, "slow_confirmed", s))
            continue
        if s == 0:
            continue
        if prov:
            probe = min(probe, v) if s == 1 else max(probe, v)
            rej = rej + 1 if s * (v - pedge) > 0 else 0
            if rej >= 2 or s * (v - anchor) >= 0:
                prov, pend, failed, rej = False, 0, probe, 0
                events.append((k, "early_reversal_invalidated", -s))
            continue
        material = s * (ext[k] - v) >= theta[k] * D("0.5")
        if cross is not None:
            material = material and cross[k] == -s
        if failed is not None:
            material = material and -s * (v - failed) > 0
        if pend:
            if -s * (v - edge) > 0 and material:
                prov, anchor, pend, pedge, probe, rej = True, ext[k], 0, edge, v, 0
                events.append((k, "early_reversal", -s))
            else:
                pend = 0
        elif material:
            b = lo[k] if s == 1 else hi[k]
            if b is not None and -s * (v - b) > 0:
                pend, edge = 1, b
    return slow, events


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("crossed", [False, True])
def test_the_h1_channel_is_the_research_algorithm(seed, crossed):
    r = random.Random(seed)
    p, h, l, c = 12800.0, [], [], []
    for k in range(3000):
        o = p
        p += r.gauss(0.4 if (k // 400) % 2 else -0.4, 9)
        h.append(D(str(round(max(o, p) + abs(r.gauss(0, 4)), 1))))
        l.append(D(str(round(min(o, p) - abs(r.gauss(0, 4)), 1))))
        c.append(min(max(D(str(round(p, 1))), l[-1]), h[-1]))
    cross = [r.choice((-1, -1, 0, 1, 1)) for _ in c] if crossed else None
    slow, events = reference(h, l, c, cross)
    ch, got, all_events = H1Channel(D(1)), [], []
    for k in range(len(c)):
        n = len(ch.events)
        ch.events.clear()
        ch.close(T0 + timedelta(hours=k), h[k], l[k], c[k], None if cross is None else cross[k])
        got.append(ch.slow)
        all_events += [(k, e.kind, 1 if e.direction == "up" else -1) for e in ch.events]
    assert got == slow and all_events == events
    assert {e[1] for e in events} == {"slow_confirmed", "early_reversal", "early_reversal_invalidated"}


def test_an_hourly_candle_out_of_order_is_an_error():
    ch = H1Channel(D(1))
    ch.close(T0, D(2), D(1), D(2))
    with pytest.raises(ValueError):
        ch.close(T0, D(2), D(1), D(2))


# ---- EUR/USD and USD/JPY ---------------------------------------------------------------------------------------------------

def daily(closes, start=datetime(2026, 12, 14, 22, tzinfo=UTC)):
    return [N(end=start + timedelta(days=i), sell_close=D(str(x))) for i, x in enumerate(closes)]


@pytest.mark.parametrize("eur,jpy,want", [((1, 9, 9, 9, 9, 2), (5, 1, 1, 1, 1, 4), "up"), ((2, 1, 1, 1, 1, 1), (4, 1, 1, 1, 1, 5), "down"),
                                          ((1, 1, 1, 1, 1, 2), (4, 1, 1, 1, 1, 5), "unresolved"), ((1, 1, 1, 1, 1, 1), (4, 1, 1, 1, 1, 3), "unresolved")])
def test_the_cross_pairs_compare_the_latest_with_the_fifth_before(eur, jpy, want):
    got = compare(daily(eur), daily(jpy), datetime(2026, 12, 20, tzinfo=UTC))
    assert got["direction"] == want
    if want != "unresolved":
        assert relation(got, want) == "supports" and relation(got, "up" if want == "down" else "down") == "contradicts"


def test_the_cross_pairs_need_six_finished_shared_days_and_never_the_current_one():
    now = datetime(2026, 12, 19, 21, tzinfo=UTC)                 # the sixth day finishes at 22:00
    got = compare(daily((1, 1, 1, 1, 1, 2)), daily((5, 1, 1, 1, 1, 4)), now)
    assert got["direction"] == "unresolved" and got["observations"] == 5
    assert compare([], daily((1,) * 6), now + timedelta(days=1))["observations"] == 0
    old = compare(daily((1, 1, 1, 1, 1, 2)), daily((5, 1, 1, 1, 1, 4)), now + timedelta(days=9), newest_within=timedelta(days=4))
    assert old["direction"] == "unresolved" and "out of date" in old["why"]


# ---- the hierarchy and who owns a plan -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("w,d,want,scale", [("up", "up", "up", "1w"), ("down", "up", "down", "1w"), ("up", "down", "up", "1w"),
                                            (None, "down", "down", "1d"), ("unresolved", "up", "up", "1d"), ("up", None, "up", "1w"),
                                            (None, None, None, None)])
def test_weekly_is_the_parent_and_a_single_direction_stands_at_its_own_scale(w, d, want, scale):
    got = dominant(w, d)
    assert (got["direction"], got["scale"]) == (want, scale)


def test_a_plan_is_owned_by_direction_and_by_nobody_without_one():
    assert role("down", "SELL") == FIRST and role("down", "BUY") == REVERSAL
    assert role("up", "BUY") == FIRST and role("up", "SELL") == REVERSAL
    assert role(None, "BUY") == role("unresolved", "SELL") == UNOWNED


# ---- the movement's life ---------------------------------------------------------------------------------------------------------

def fact(i, close, **k):
    k = {"direction": "up", "phase": "continuation", "established": T0, "origin": D(90), "protected": D(95), "extreme": D(110),
         "progressed": True} | k
    return M5Fact(T0 + i * FIVE, D(str(close)), **k)


def mirror(f):
    m = lambda x: None if x is None else D(200) - x  # noqa: E731
    return replace(f, close=m(f.close), direction={"up": "down", "down": "up"}.get(f.direction), origin=m(f.origin), protected=m(f.protected),
                   extreme=m(f.extreme), weakening=tuple({"up": "down", "down": "up"}[x] for x in f.weakening))


@pytest.mark.parametrize("d,turn", [("up", lambda f: f), ("down", mirror)])
def test_exhaustion_stops_a_direction_until_a_close_beyond_the_failed_price(d, turn):
    life = Lifecycle()
    life.candle(turn(fact(1, 108)))
    life.candle(turn(fact(2, 107, phase="failed_extension_swing", weakening=("up",))))
    assert "exhaustion" in life.refusal(d) and life.refusal("down" if d == "up" else "up") is None
    life.candle(turn(fact(3, 110, phase="failed_extension_swing")))                      # at the price is not beyond it
    assert life.refusal(d)
    life.candle(turn(fact(4, "110.1", phase="failed_extension_swing")))
    assert life.refusal(d) is None


@pytest.mark.parametrize("change", [dict(weakening=()), dict(weakening=("down",)), dict(weakening=("up",), progressed=False),
                                    dict(weakening=("up",), phase="correction")])
def test_slowing_alone_a_correction_or_a_swing_without_progress_is_not_exhaustion(change):
    life = Lifecycle()
    life.candle(fact(1, 108))
    life.candle(fact(2, 107, **({"phase": "failed_extension_swing"} | change)))
    assert life.refusal("up") is None


def test_a_broken_movement_stays_stopped_through_the_daily_close_and_needs_a_new_leg():
    life = Lifecycle()
    life.candle(fact(1, 108))
    life.candle(fact(2, 94, invalidated=True, phase="invalidated"))
    assert "failed movement" in life.refusal("up")
    life.daily_close(T0 + timedelta(hours=13))
    assert life.refusal("up")
    life.candle(fact(200, 104, established=T0 + 199 * FIVE, phase="established"))
    assert life.refusal("up") is None


def test_the_daily_close_ends_exhaustion_and_a_later_loss_of_the_leg_is_kept():
    life = Lifecycle()
    life.candle(fact(1, 108))
    life.candle(fact(2, 107, phase="failed_extension_swing", weakening=("up",)))
    life.daily_close(T0 + timedelta(hours=13))
    assert life.refusal("up") is None


def test_a_range_edge_rejection_stops_one_way_and_renews_the_other_and_is_read_once():
    life = Lifecycle()
    life.candle(fact(1, 108))
    life.passage("down", T0, "R1", D(89))
    life.edge("bottom", T0 + FIVE, D(88))
    assert life.refusal("up") is None
    assert "failed passage" in life.refusal("down") and life.stops["down"].extreme == D(88)      # the graver reason, the further price
    life.edge("top", T0 + 2 * FIVE, D(111))
    assert life.refusal("down") is None and life.refusal("up")
    n = len(life.notes)
    life.edge("top", T0 + 2 * FIVE, D(111))
    assert len(life.notes) == n


def test_a_reclaim_or_an_h1_channel_break_is_fresh_evidence_and_a_repeat_is_not():
    life = Lifecycle()
    life.passage("up", T0, "R1", D(110))
    life.candle(fact(1, 100, phase="reclaimed", established=T0 - FIVE))
    assert life.refusal("up") is None
    life.channel("up", T0 + 2 * FIVE)
    life.passage("up", T0 + 3 * FIVE, "R1", D(110))
    life.channel("up", T0 + 2 * FIVE)                                    # the same break published again
    assert life.refusal("up")
    life.channel("up", T0 + 4 * FIVE)
    assert life.refusal("up") is None


# ---- Fix B -------------------------------------------------------------------------------------------------------------------------

BAND = N(upper=D(12800), lower=D(12700))


@pytest.mark.parametrize("d,h", [(d, h) for d in ("up", "down", None) for h in ("up", "down", None)])
def test_against_either_the_daily_or_the_h4_direction_is_counter_trend(d, h):
    assert bool(opposed("buy", d, h)) == ("down" in (d, h)) and bool(opposed("sell", d, h)) == ("up" in (d, h))


def go(direction, entry, stop, levels=(), band=BAND, d="down", h=None):
    return check(direction, D(str(entry)), D(str(stop)), {"direction": d}, {"direction": h}, nearest(direction, D(str(entry)), band, levels), D(1))


def test_the_room_is_to_the_nearest_boundary_and_exactly_one_and_a_half_is_enough():
    assert go("buy", 12782, 12)["refused"] is None                       # 18.0 pips to the band
    assert "18.0 needed" in go("buy", "12782.1", 12)["refused"]
    near = go("buy", 12770, 12, [("hourly swing high 12780", D(12780)), ("behind", D(12760))])
    assert "hourly swing high 12780" in near["refused"] and near["room_pips"] == "10"
    assert go("sell", 12718, 12, d="up")["refused"] is None and go("sell", "12717.9", 12, d="up")["refused"]
    assert go("buy", 12805, 12)["room_pips"] == "0"                      # past the band: no room


def test_room_not_known_is_refused_as_unknown_and_with_the_trend_nothing_is_asked():
    got = go("buy", 12750, 12, band=None)
    assert got["result"] == got["room_pips"] == "UNKNOWN" and "UNKNOWN" in got["refused"]
    assert go("sell", 12701, 12, band=None)["refused"] is None
    assert go("buy", 12799, 12, d=None)["refused"] is None


# ---- E2.1 --------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def guard(pretend_switches):
    from strategies.flat_guard import FlatGuard
    return FlatGuard(load_settings(switches_from=pretend_switches).for_pair("GBPUSD"))


def feat(i, c, kind, upper=106, lower=94, ema100=100, t0=T0):
    """A finished candle whose native readings are given: "c" consolidation, "r" range, "cr" both, "" neither."""
    start = t0 + i * FIVE
    return N(candle=N(start=start, end=start + FIVE), c=D(str(c)), upper=D(upper), lower=D(lower), ema21=D(100), ema100=D(ema100), width=D(1),
             mid_slope=D(0), upper_slope=D(0), lower_slope=D(0), avg_body=D(1), ema100_move=D(0), kind=kind)


@pytest.fixture
def run(guard, monkeypatch):
    monkeypatch.setattr(guard, "reads", lambda f: ("c" in f.kind, "r" in f.kind))

    def go(*rows):
        for i, r in enumerate(rows):
            guard.candle(feat(i, *r[:2], **(r[2] if len(r) > 2 else {})))
        return guard
    return go


NOW = T0 + timedelta(hours=1)


@pytest.mark.parametrize("d,c", [("up", 107), ("down", 93)])
def test_one_close_breaks_a_consolidation_and_the_first_crossing_back_uses_it(run, d, c):
    g = run((100, "c"), (c, ""), (100, "c"))
    other = "down" if d == "up" else "up"
    assert g.cross(NOW, other).result == "refused"
    assert g.cross(NOW, d).result == "break"
    assert g.cross(NOW, d).result == "flat" and g.cross(NOW, other).result == "flat"       # used: the ordinary rules again


def test_a_range_needs_two_closes_in_a_row_and_stays_flat_until_the_second(run):
    g = run((100, "cr"), (107, ""))
    assert g.broke is None and g.flat()[0] is True and g.cross(NOW, "up").result == "flat"
    g.candle(feat(2, 108, ""))
    assert g.broke.direction == "up" and g.broke.came_from == "range"


def test_an_interrupted_pair_is_dropped_and_a_close_at_the_band_is_not_outside(run):
    assert run((100, "r"), (107, ""), (100, ""), (107, "")).broke is None


def test_a_run_outside_the_band_is_one_break(run):
    g = run((100, "c"), (107, "c"), (108, "c"))
    assert g.cross(NOW, "up").result == "break"
    g.candle(feat(3, 109, "c"))
    assert g.broke.used is not None                                       # not confirmed again by the same run
    g.candle(feat(4, 100, "c"))
    g.candle(feat(5, 107, ""))
    assert g.broke.used is None                                           # a new one


def test_a_close_past_the_100_ema_ends_it_and_one_on_it_does_not(run):
    g = run((100, "c"), (107, ""), (100, ""))
    assert g.broke is not None
    g.candle(feat(3, "99.9", ""))
    assert g.broke is None and g.cross(NOW, "down").result == "ordinary"


def test_an_opposite_break_replaces_it_and_a_gap_or_the_daily_close_clears_it(run, guard):
    g = run((100, "c"), (107, ""), (101, "c", {"ema100": 80}), (93, "", {"ema100": 80}))
    assert g.broke.direction == "down"
    g.gap(NOW)
    assert g.broke is None
    late = datetime(2026, 12, 22, 20, 15, tzinfo=UTC)
    for i, r in enumerate(((100, "c"), (107, ""))):
        g.candle(feat(i, *r, t0=late))
    assert g.broke.direction == "up"
    g.clock(datetime(2026, 12, 22, 20, 30, tzinfo=UTC))                   # before a tick at the same moment
    assert g.broke is None


def test_no_break_is_kept_from_outside_the_entry_hours(run):
    night = datetime(2026, 12, 22, 4, 0, tzinfo=UTC)
    g = run((100, "c", {"t0": night}), (107, "", {"t0": night}))
    assert g.broke is None


def test_a_missing_input_is_not_ready_and_never_not_flat(guard):
    f = feat(0, 100, "")
    f.ema100 = None
    guard.candle(f)
    assert guard.cross(NOW, "up").result == "not ready"


@pytest.mark.parametrize("path,used", [(("101", "99.9", "100.1"), True), (("101", "102", "101"), False), ((), True)])
def test_a_restart_knows_from_the_stored_prices_whether_the_break_was_used(run, guard, path, used):
    rows = [feat(0, 100, "c"), feat(1, 107, "")]
    at = rows[-1].candle.end
    guard.restore(rows, lambda a, b: [(at + timedelta(seconds=i + 1), D(p)) for i, p in enumerate(path)], at + timedelta(minutes=3))
    assert (guard.broke.used is not None) == used


def test_a_rotation_needs_its_own_edges_rejection_and_room():
    from strategies.flat_guard import rotation
    r = {"name": "hourly range", "lower": D(100), "upper": D(130), "rejected": "bottom", "rejection_close": D(105), "reached_since": None}
    assert rotation("up", D(106), D(107), [r])[0] is r
    for change in (dict(rejected="top"), dict(rejected=None), dict(rejection_close=D(107)), dict(reached_since="top")):
        assert rotation("up", D(106), D(107), [r | change])[0] is None
    assert rotation("down", D(106), D(106), [r])[0] is None and rotation("up", D(129), D(130), [r])[0] is None
    small = r | {"name": "5-minute range", "upper": D(112)}
    assert rotation("up", D(106), D(107), [r, small])[0] is small          # the nearer destination
