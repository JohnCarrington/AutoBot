"""F02 (multi-currency specification sections 4.2 and 12): the currency graph. Made-up numbers test the arithmetic only."""
import math
import random
from datetime import datetime, timedelta, timezone

import pytest

from config.pairs import CURRENCIES, MAJOR_PAIRS
from trading import strength as st

T0 = datetime(2026, 1, 5, 1, tzinfo=timezone.utc)
rng = random.Random(7)
NOISE = {p: tuple(rng.gauss(0, 0.004) for _ in range(60)) for p in MAJOR_PAIRS}
TRUE = dict(zip(CURRENCIES, (0.004, 0.011, -0.002, -0.006, -0.009, 0.001, 0.003, -0.002)))


def coherent(s=TRUE, was=None, pairs=MAJOR_PAIRS):
    was = was or {c: v / 2 for c, v in s.items()}
    return [st.Edge(p, s[p[:3]] - s[p[3:]], NOISE[p], was[p[:3]] - was[p[3:]], NOISE[p]) for p in pairs]


def views(edges, pair):
    return {h: st.look(h, edges, pair) for h in ("D5", "H4_6")}, {"D5": edges, "H4_6": edges}


def test_nothing_moved_gives_nothing_and_no_candidate():
    e = [st.Edge(p, 0.0, NOISE[p], 0.0, NOISE[p]) for p in MAJOR_PAIRS]
    got = st.solve(e)
    assert got.ok and all(v == 0 for v in got.s.values())
    v, ed = views(e, "GBPUSD")
    assert st.opposed_or_unknown(v, ed, "GBPUSD", "up") and st.opposed_or_unknown(v, ed, "GBPUSD", "down")


def test_known_strengths_come_back_exactly_even_without_the_pairs_own_edge():
    m = sum(TRUE.values()) / 8
    for edges in (coherent(), [e for e in coherent() if e.pair != "GBPUSD"]):
        got = st.solve(edges)
        assert all(abs(got.s[c] - (TRUE[c] - m)) < 1e-9 for c in CURRENCIES) and got.rms < 1e-12
        assert abs(math.fsum(got.s.values())) < 1e-12


def test_a_backed_buy_and_its_mirror():
    v, ed = views(coherent(), "GBPUSD")
    assert st.opposed_or_unknown(v, ed, "GBPUSD", "up") is None
    assert "do not back down" in st.opposed_or_unknown(v, ed, "GBPUSD", "down")
    neg = {c: -x for c, x in TRUE.items()}
    v, ed = views(coherent(neg), "GBPUSD")
    assert st.opposed_or_unknown(v, ed, "GBPUSD", "down") is None


def test_the_candidates_own_price_is_never_its_evidence():
    e = coherent()
    k = next(i for i, x in enumerate(e) if x.pair == "GBPUSD")
    wild = e[:k] + [st.Edge("GBPUSD", -0.5, NOISE["GBPUSD"], 0.4, NOISE["GBPUSD"])] + e[k + 1:]
    a, b = st.look("D5", e, "GBPUSD"), st.look("D5", wild, "GBPUSD")
    assert a == b


def test_pairs_that_do_not_agree_leave_a_residual():
    e = coherent()
    e[0] = st.Edge(e[0].pair, e[0].r + 0.01, e[0].before, e[0].previous, e[0].previous_before)
    assert st.solve(e).rms > 1e-4


def test_a_graph_in_two_parts_or_too_thin_is_unknown():
    a, b = CURRENCIES[:4], CURRENCIES[4:]
    parts = [p for p in MAJOR_PAIRS if (p[:3] in a) == (p[3:] in a)]
    assert "connect" in st.solve(coherent(pairs=parts)).why
    thin = [p for p in MAJOR_PAIRS if "JPY" not in p] + ["USDJPY"]
    assert "JPY" in st.solve(coherent(pairs=thin)).why
    two = [p for p in MAJOR_PAIRS if "JPY" not in p] + ["USDJPY", "GBPJPY"]
    assert st.solve(coherent(pairs=two)).ok and not st.look("D5", coherent(pairs=two), "GBPJPY").known   # its own edge was one of two


def test_equal_ranks_are_no_extreme():
    s = dict(TRUE, EUR=TRUE["GBP"])
    v, ed = views(coherent(s), "GBPUSD")
    assert v["D5"].base_rank is None and "tied" in st.opposed_or_unknown(v, ed, "GBPUSD", "up")


def test_a_change_of_the_usable_pairs_makes_the_change_unknown():
    e = [st.Edge(x.pair, x.r, x.before) if x.pair == "EURJPY" else x for x in coherent()]
    v, ed = views(e, "GBPUSD")
    assert v["D5"].known and v["D5"].change is None and "change" in st.opposed_or_unknown(v, ed, "GBPUSD", "up")


def test_a_shrinking_difference_does_not_open():
    v, ed = views(coherent(was={c: 2 * x for c, x in TRUE.items()}), "GBPUSD")
    assert "shrinking" in st.opposed_or_unknown(v, ed, "GBPUSD", "up")


def test_the_majority_is_of_actual_pairs_not_of_fitted_ones():
    e = [st.Edge(x.pair, -abs(x.r) if x.pair[:3] == "GBP" and x.pair[3:] in ("CAD", "CHF", "JPY") else x.r, x.before, x.previous,
                 x.previous_before) for x in coherent()]
    flat = [st.Edge(x.pair, 0.0, x.before, x.previous, x.previous_before) if x.pair == "EURGBP" else x for x in e]
    assert not st.majority([x for x in flat if x.pair != "GBPUSD"], "GBP", True)


def closes(n=70, scale=1.0):
    r = random.Random(3)
    out, v = [], 150.0 * scale
    for k in range(n):
        v *= math.exp(r.gauss(0, 0.002))
        out.append((T0 + timedelta(hours=k), v))
    return out


def test_the_yens_price_scale_changes_nothing():
    a, b = closes(), closes(scale=100.0)
    ends = [t for t, _ in a]
    x, y = st.edge("USDJPY", a, 6, ends), st.edge("USDJPY", b, 6, ends)
    assert math.isclose(x.r, y.r, abs_tol=1e-12) and all(math.isclose(p, q, abs_tol=1e-12) for p, q in zip(x.before, y.before))


def test_a_missing_or_late_candle_is_not_filled_in():
    c = closes()
    ends = [t for t, _ in c]
    assert st.edge("GBPUSD", c, 6, ends) is not None
    assert st.edge("GBPUSD", c[:-1], 6, ends) is None                   # the current one is not there yet
    assert st.edge("GBPUSD", c[:40] + c[41:], 6, ends) is None          # one of the sixty is not usable
    assert st.edge("GBPUSD", c[:50], 6, ends[:50]) is None              # too short


def test_later_candles_change_no_earlier_answer():
    c = closes(90)
    ends = [t for t, _ in c]
    assert st.edge("GBPUSD", c, 6, ends[:75]) == st.edge("GBPUSD", c[:75], 6, ends[:75])


def test_weights_leave_the_current_return_out_and_are_held():
    quiet, wild = tuple([1e-6, -1e-6] * 30), tuple([0.05, -0.05] * 30)
    e = coherent()
    e[0], e[1] = st.Edge(e[0].pair, 9.9, quiet), st.Edge(e[1].pair, 0.0, wild)
    w = st.weights(e)
    assert w[e[0].pair] == 4.0 and w[e[1].pair] == 0.25


def test_the_order_is_fixed_by_the_named_rules():
    v = lambda d: st.View("x", True, differential=d)                    # noqa: E731
    c = lambda p, d, a, b, s=0.1: {"pair": p, "direction": d, "D5": v(a), "H4_6": v(b), "D5_sd": 0.01, "H4_6_sd": 0.01, "spread_atr": s}  # noqa: E731
    rows = [c("USDJPY", "up", .02, .01), c("EURGBP", "down", -.03, -.01), c("AUDUSD", "up", .02, .02), c("AUDNZD", "up", .02, .01, .05),
            c("AUDCAD", "up", .02, .01)]
    assert [x["pair"] for x in st.order(rows)] == ["EURGBP", "AUDUSD", "AUDNZD", "AUDCAD", "USDJPY"]
    assert st.order(rows[::-1]) == st.order(rows)


@pytest.mark.parametrize("d", ["up", "down"])
def test_the_hourly_horizon_gives_a_sign_or_unknown(d):
    e = coherent()
    assert st.backs(st.look("H1_6", e, "GBPUSD"), "GBPUSD", d) is (d == "up")
    assert st.backs(None, "GBPUSD", d) is None
