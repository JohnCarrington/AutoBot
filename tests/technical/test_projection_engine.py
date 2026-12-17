"""Technical tests for the STP projection engine (planner/projection; design autobot_reports 082760d, F1-F4).

Pure Python, small fixtures (tests/technical/fixtures/projection_engine, built by
research/stp_projection/make_fixtures.py from the research references): 36 days of production 5-minute candles
(1-11 Dec 2026 ... split into a "store" and a "history" folder at 18 Nov), the reference results at 11 Dec 20:00
UTC with 40-day windows, and 40+ rows per reversal model with scikit-learn's raw predictions.
The full equivalence runs (21,239 stage 1 events, the 6-16 Dec recorder records, every model row) are in
research/stp_projection/ (EQUIVALENCE.md).
"""

import ast
import gzip
import json
import math
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from planner.projection import bars, engine, extent, swings, td
from planner.projection import compute
from prices.store import CandleStore

UTC = timezone.utc
FIX = Path(__file__).parent / "fixtures" / "projection_engine"
PKG = Path(__file__).resolve().parents[2] / "planner" / "projection"
AT = datetime(2026, 12, 11, 20, 0, tzinfo=UTC)
W = dict(swing_1h_days=40, swing_4h_days=40, td_5m_days=5, td_15m_days=40, td_30m_days=10)


def D(x):
    return Decimal(str(round(float(x), 1)))


@pytest.fixture(scope="module")
def expected():
    with gzip.open(FIX / "expected.json.gz", "rt") as fh:
        return json.load(fh)


@pytest.fixture(scope="module")
def stores():
    return (CandleStore(FIX / "store" / "GBPUSD", 10 ** 6), CandleStore(FIX / "history" / "GBPUSD", 10 ** 6))


@pytest.fixture(scope="module")
def state(stores):
    st, hist = stores
    return compute(None, st, AT, history=hist, s1_original=True, **W)    # the recorder's zigzag, for equivalence


@pytest.fixture(scope="module")
def corrected(stores):
    st, hist = stores
    return compute(None, st, AT, history=hist, **W)                     # the engine's S1 (16 Dec correction)


def _c5(stores, until):
    st, hist = stores
    sell, _ = engine.load_candles(st, [hist], datetime(2026, 11, 1).date(), until)
    return sell


# ---- 1. the TD port against the reference ------------------------------------------------------------------------
@pytest.mark.parametrize("tf", ["5m", "15m", "30m", "1h"])
def test_td_events_equal_reference(stores, expected, tf):
    ref = expected["td"][tf]
    B = [b for b in bars.build(_c5(stores, AT), tf) if b["known"] <= AT]
    assert len(B) == ref["n_bars"] and B[0]["t"].isoformat() == ref["first"]
    _, E = td.sequential(B, dict(light=True))
    assert json.loads(json.dumps(E, default=str)) == ref["events"]
    assert len(E) > 0


def test_hourly_bars_equal_reference(stores, expected):
    B = [b for b in bars.build(_c5(stores, AT), "1h") if b["known"] <= AT]
    got = [[b["t"].isoformat(), b["known"].isoformat(), b["o"], b["h"], b["l"], b["c"]] for b in B]
    assert got == expected["td"]["1h"]["bars"]


def test_td_hand_case_setup9_and_tdst():
    """Nine closes each below the close four bars earlier after a price flip: a buy setup 9 with TDST = the
    highest true high of the setup, risk = lowest true low minus its true range."""
    closes = [100, 101, 102, 103, 104, 105, 103, 102, 101, 100, 99, 98, 97, 96, 95, 94]
    B = [dict(h=c + 1.0, l=c - 1.0, c=float(c)) for c in closes]
    S, E = td.sequential(B)
    s9 = [e for e in E if e["kind"] == "setup9"]
    assert len(s9) == 1 and s9[0]["side"] == "buy" and s9[0]["i"] == 15 and s9[0]["start"] == 7
    assert s9[0]["tdst"] == max(td.true_high(B, j) for j in range(7, 16)) == 103.0
    assert s9[0]["risk"] == min(td.true_low(B, j) for j in range(7, 16)) - td.true_range(B, 15) == 91.0


# ---- 2. bars -----------------------------------------------------------------------------------------------------
def test_fx_day_bar_known_at_friday_close():
    """A 1dfx bar ending at the weekly close is known at its last candle's close (reference rule)."""
    fri = datetime(2026, 12, 4, 21, 50, tzinfo=UTC)          # Friday 16:50 New York (winter): last 5m candles
    c5 = [dict(t=fri, o=1.0, h=1.0, l=1.0, c=1.0), dict(t=fri + timedelta(minutes=5), o=1.0, h=1.0, l=1.0, c=1.0),
          dict(t=datetime(2026, 12, 6, 22, 0, tzinfo=UTC), o=1.0, h=1.0, l=1.0, c=1.0)]
    B = bars.build(c5, "1dfx")
    assert B[0]["known"] == datetime(2026, 12, 4, 22, 0, tzinfo=UTC)
    assert B[1]["t"] == datetime(2026, 12, 6, 22, 0, tzinfo=UTC)


# ---- 3. S1 move, Fibonacci levels, reversal extent vs the recorder's own code ------------------------------------
@pytest.mark.parametrize("tf", ["1h", "4h"])
def test_move_equals_recorder(state, expected, tf):
    ref = expected["swing"][tf]
    mv = state.move_1h if tf == "1h" else state.move_4h
    assert mv["dir"] == ref["dir"]
    assert mv["origin"]["price"] == D(ref["origin_p"]) and mv["origin"]["utc"].isoformat() == ref["origin_t"]
    assert mv["extreme"] == D(ref["extreme"]) and mv["extreme_utc"].isoformat() == ref["extreme_t"]
    assert mv["atr"] == D(ref["atr"])


def test_fibonacci_levels_equal_recorder(state, expected):
    ref = expected["swing"]["1h"]["cands"]
    fib = {k: v for k, v in ref.items() if k.startswith("F")}
    assert len(fib) == 6 and state.fib == {k: D(v) for k, v in fib.items()}
    sg = 1 if state.move_1h["dir"] == "up" else -1
    E = state.move_1h["extreme"]
    assert [k for k, _ in state.fib_ahead] == [k for k, v in sorted(fib.items(), key=lambda kv: sg * kv[1])
                                               if sg * (D(v) - E) > 0]


@pytest.mark.parametrize("tf", ["1h", "4h"])
def test_reversal_extent_equals_recorder(state, expected, tf):
    ref = expected["swing"][tf]["reversal"]
    ex = state.extent[tf]
    assert ref is not None and ex is not None
    assert ex["from_utc"].isoformat() == ref["t"] and ex["dir"] == ref["dir"]
    assert ex["terminated_extreme"] == D(ref["E0"])
    for k, v in ref["feats"].items():
        got = ex["features"].get(k)
        assert (got is None and v is None) or got == v, k          # bit-identical features
    assert ex["y"] == ref["y"]
    assert {k: ex[k] for k in extent.Q_KEYS} == {k: D(v) for k, v in ref["quantiles"].items()}


def test_move_began_with_reversal_reports_terminated_extreme(state):
    mv = state.move_1h
    assert mv["reversal_utc"] is not None and mv["terminated_extreme"] == mv["origin"]["price"]


# ---- 4. trees vs scikit-learn ------------------------------------------------------------------------------------
@pytest.mark.parametrize("tf", ["1h", "4h"])
def test_trees_equal_sklearn(tf):
    with gzip.open(FIX / "trees.json.gz", "rt") as fh:
        doc = json.load(fh)[tf]
    m = extent.load(tf)
    assert m.feats == doc["feats"]
    assert any(v is None for x in doc["X"] for v in x)               # missing-value routing is exercised
    for x, raw in zip(doc["X"], doc["raw"]):
        got = m.predict_one([math.nan if v is None else v for v in x])
        assert max(abs(a - b) for a, b in zip(got, raw)) <= 1e-9


def test_quantiles_sorted_and_clipped():
    m = extent.load("1h")
    q = m.quantiles([math.nan] * len(m.feats))
    assert q == sorted(q) and min(q) >= 0.0


# ---- 5. causality ----------------------------------------------------------------------------------------------
def _truncated_copy(tmp_path, src, until):
    """A copy of a fixture store holding only the 5-minute candles that had finished by `until`."""
    dst = tmp_path / src.parent.name / "GBPUSD"
    (dst / "5m").mkdir(parents=True)
    for f in sorted((src / "5m").iterdir()):
        lines = gzip.open(f, "rt").read().splitlines()
        keep = [lines[0]] + [ln for ln in lines[1:] if datetime.fromisoformat(ln.split(",")[1]) <= until]
        if len(keep) > 1:
            with gzip.open(dst / "5m" / f.name, "wt") as fh:
                fh.write("\n".join(keep) + "\n")
    return CandleStore(dst, 10 ** 6)


@pytest.mark.parametrize("at", [datetime(2026, 12, 10, 14, 0, tzinfo=UTC), datetime(2026, 12, 10, 14, 35, tzinfo=UTC)])
def test_no_future_candle_changes_the_result(tmp_path, at):
    """The full store (with candles after as_of) and a store cut at as_of give identical states."""
    full = compute(None, CandleStore(FIX / "store" / "GBPUSD", 10 ** 6), at,
                   history=CandleStore(FIX / "history" / "GBPUSD", 10 ** 6), **W).as_dict()
    cut = compute(None, _truncated_copy(tmp_path, FIX / "store" / "GBPUSD", at), at,
                  history=_truncated_copy(tmp_path, FIX / "history" / "GBPUSD", at), **W).as_dict()
    assert full["td"]["5m"]["mid_agrees"] is not None
    assert full == cut


def test_one_candle_look_ahead_trap(stores):
    """The 14:00 hourly bar is known at 15:00, not at 14:00: at 14:55 every hourly result equals the 14:00 one
    (the in-progress bar is not used), and the 14:00 bar enters only at 15:00."""
    st, hist = stores
    t14, t1455, t15 = (datetime(2026, 12, 10, 14, 0, tzinfo=UTC), datetime(2026, 12, 10, 14, 55, tzinfo=UTC),
                       datetime(2026, 12, 10, 15, 0, tzinfo=UTC))
    a, b, c = (compute(None, st, t, history=hist, mid=False, **W) for t in (t14, t1455, t15))
    for x in (a, b):
        assert x.td["1h"] == a.td["1h"]
        assert (x.move_1h, x.fib, x.extent["1h"]) == (a.move_1h, a.fib, a.extent["1h"])
    f1 = engine.Frame(_c5(stores, t1455), "1h", t1455)
    assert f1.B[-1]["t"] == datetime(2026, 12, 10, 13, 0, tzinfo=UTC) and f1.B[-1]["known"] == t14
    f2 = engine.Frame(_c5(stores, t15), "1h", t15)
    assert f2.B[-1]["t"] == t14 and f2.B[-1]["known"] == t15
    # the 5-minute candle 14:50-14:55 is in at 14:55, the 14:55 one is not
    assert _c5(stores, t1455)[-1]["t"] == datetime(2026, 12, 10, 14, 50, tzinfo=UTC)
    assert c.as_of == t15


# ---- 6. the API ---------------------------------------------------------------------------------------------------
def test_state_shape_and_types(state):
    d = state.as_dict()
    json.dumps(d)                                                   # JSON-serialisable
    assert set(state.td) == {"5m", "15m", "30m", "1h"}
    for tf, blk in state.td.items():
        assert set(blk) == {"buy", "sell", "tdst_active", "cd13", "mid_agrees"}
        assert set(blk["tdst_active"]) == {"buy", "sell"} and len(blk["cd13"]) <= 3
        for side in ("buy", "sell"):
            s = blk[side]
            if s is None:
                continue
            assert set(s) == {"completed_utc", "completed_bar_end_utc", "perfected", "perfected_at_completion",
                              "perfected_utc", "tdst", "risk", "risk_intact", "size", "prior_move"}
            assert s["perfected"] in (True, False, None) and isinstance(s["perfected_at_completion"], bool)
            assert s["prior_move"] in ("up", "down", None) and isinstance(s["risk_intact"], bool)
            for k in ("tdst", "risk", "size"):
                assert isinstance(s[k], Decimal) and s[k] == s[k].quantize(Decimal("0.1"))
            assert s["completed_bar_end_utc"] > s["completed_utc"]
            if s["perfected_at_completion"]:
                assert s["perfected"] is True and s["perfected_utc"] == s["completed_bar_end_utc"]
            if blk["tdst_active"][side] is not None:
                assert blk["tdst_active"][side] == s["tdst"]
        for e in blk["cd13"]:
            assert set(e) == {"side", "utc", "risk"} and e["utc"] <= AT
    for k, v in state.fib.items():
        assert isinstance(v, Decimal)
    assert all(isinstance(v, Decimal) for v in (state.extent["1h"][k] for k in extent.Q_KEYS))


def test_td_block_values_follow_the_events(stores, state):
    """tdst_active / risk_intact / prior_move recomputed by hand from the 15m bars and events."""
    B = [b for b in bars.build(_c5(stores, AT), "15m") if b["known"] <= AT]
    _, E = td.sequential(B, dict(light=True))
    atr = swings.atr14(B)
    for side in ("buy", "sell"):
        e = [x for x in E if x["kind"] == "setup9" and x["side"] == side][-1]
        i = e["i"]
        s = state.td["15m"][side]
        assert s["completed_utc"] == B[i]["t"] and s["completed_bar_end_utc"] == B[i]["known"]
        after = [b["c"] for b in B[i + 1:]]
        beyond = (lambda c: c < e["risk"]) if side == "buy" else (lambda c: c > e["risk"])
        through = (lambda c: c > e["tdst"]) if side == "buy" else (lambda c: c < e["tdst"])
        assert s["risk_intact"] == (not any(map(beyond, after)))
        assert (state.td["15m"]["tdst_active"][side] is None) == any(map(through, after))
        lo = min(b["l"] for b in B[max(0, i - 19):i + 1]); hi = max(b["h"] for b in B[max(0, i - 19):i + 1])
        c = B[i]["c"]
        assert s["prior_move"] == ("down" if (hi - c) / atr[i] >= (c - lo) / atr[i] else "up")


def test_mid_is_optional(stores):
    st, hist = stores
    s = compute(None, st, AT, history=hist, mid=False, **W)
    assert all(blk["mid_agrees"] is None for blk in s.td.values())


def test_store_reading_paths_agree(stores):
    """The direct file reader (store folder) and the store's own reader give the same candles; history fills only
    the days the store lacks."""
    st, hist = stores

    class NoFolder:                       # forces CandleStore.read_day
        def __init__(self, s): self.s = s
        def days(self, tf): return self.s.days(tf)
        def read_day(self, tf, day): return self.s.read_day(tf, day)

    a = engine.load_candles(st, [hist], datetime(2026, 11, 1).date(), AT)
    b = engine.load_candles(NoFolder(st), [NoFolder(hist)], datetime(2026, 11, 1).date(), AT)
    assert a == b
    only_store = engine.load_candles(st, None, datetime(2026, 11, 1).date(), AT)[0]
    assert only_store[0]["t"] >= datetime(2026, 11, 18, tzinfo=UTC) and only_store[-1] == a[0][-1]


def test_cached_and_fresh_results_agree(stores):
    st, hist = stores
    engine._DAY_CACHE.clear()
    fresh = compute(None, st, AT, history=hist, mid=False, **W).as_dict()
    cached = compute(None, st, AT, history=hist, mid=False, **W).as_dict()
    assert fresh == cached and engine._DAY_CACHE


def test_package_is_pure_python():
    """No numpy, sklearn or research imports anywhere in planner/projection (F1)."""
    for f in PKG.glob("*.py"):
        tree = ast.parse(f.read_text())
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            for n in names:
                root = n.split(".")[0]
                assert root not in ("numpy", "sklearn", "scipy", "pandas", "research"), (f.name, n)


def test_last_state_only_changes_nothing_but_the_states(stores):
    B = [b for b in bars.build(_c5(stores, AT), "15m") if b["known"] <= AT]
    S1, E1 = td.sequential(B, dict(light=True))
    S2, E2 = td.sequential(B, dict(light=True, last_state_only=True))
    assert E1 == E2 and S2 == [S1[-1]]


# ---- 7. S1 swing-flip correction (owner, 16 Dec 2026; research/stp_projection/S1_CORRECTION.md) -----------------
def _bars(hl):
    return [dict(h=float(h), l=float(l), c=(h + l) / 2.0) for h, l in hl]


RISE_THEN_OUTSIDE = [(100, 95), (102, 97), (104, 99), (106, 101), (110, 80)] + [(100, 90)] * 6   # R = 15


def test_outside_bar_then_inside_bars_flips_in_original_not_corrected():
    B = _bars(RISE_THEN_OUTSIDE)
    atr = [10.0] * len(B)
    _, so = swings.zigzag(B, atr, original=True)
    _, sc = swings.zigzag(B, atr)
    # original: the outside bar's two ends alternate as swings on every inside bar
    assert [s[2] for s in so[1:]] == [4] * 7 and [s[3] for s in so[1:]] == list(range(4, 11))
    # corrected: one swing (the high), confirmed on the first later bar; no flip afterwards
    assert sc[1:] == [("H", 110.0, 4, 5)]


def test_wide_bar_reversal_confirmation_moves_one_bar():
    """The bar that makes the extreme also reaches the reversal threshold: the extreme (price, bar) is unchanged and
    the confirmation moves to the next bar that meets the test (a confirmation delay, not a missed reversal)."""
    B = _bars(RISE_THEN_OUTSIDE[:6])
    atr = [10.0] * len(B)
    _, so = swings.zigzag(B, atr, original=True)
    _, sc = swings.zigzag(B, atr)
    assert so[1][:3] == sc[1][:3] == ("H", 110.0, 4)
    assert (so[1][3], sc[1][3]) == (4, 5)


def test_normal_reversal_unchanged():
    """Every bar narrower than R: the corrected and original zigzags agree swing for swing and bar for bar."""
    hl = [(100 + k, 96 + k) for k in range(8)] + [(105 - 3 * k, 101 - 3 * k) for k in range(8)] + \
         [(85 + 3 * k, 81 + 3 * k) for k in range(8)]
    B = _bars(hl)
    atr = [5.0] * len(B)                               # R = 7.5 > every bar's range (4)
    assert swings.zigzag(B, atr, original=True) == swings.zigzag(B, atr)
    assert len(swings.zigzag(B, atr)[1]) >= 3


def test_9_december_19h_outside_bar(stores):
    """The 9 Dec 19:00 hourly bar (sell 13057.3 / 12971.3, range 86.0 against R ~ 29): the original zigzag flips
    on it bar after bar until 10 Dec 16:00; the corrected one takes its low once, confirmed by the 20:00 bar
    (known 21:00), and then follows the later bars: 4 swings confirmed from 9 Dec 20:00 to 10 Dec 16:00."""
    at = datetime(2026, 12, 10, 16, 0, tzinfo=UTC)
    c5 = _c5(stores, at)
    bar = datetime(2026, 12, 9, 19, 0, tzinfo=UTC)
    fo = engine.Frame(c5, "1h", at, original=True)
    fc = engine.Frame(c5, "1h", at)
    on = lambda f: [s for s in f.swings if f.B[s[2]]["t"] == bar]
    assert len(on(fo)) >= 8 and {s[1] for s in on(fo)} == {13057.3, 12971.3}
    assert [(s[0], s[1], fc.B[s[3]]["known"]) for s in on(fc)] == [("L", 12971.3, datetime(2026, 12, 9, 21, 0, tzinfo=UTC))]
    assert all(a[2] != b[2] for a, b in zip(fc.swings, fc.swings[1:]))          # no flip anywhere
    spell = [(s[0], s[1], fc.B[s[2]]["t"].hour) for s in fc.swings
             if datetime(2026, 12, 9, 20, tzinfo=UTC) <= fc.B[s[3]]["known"] <= at]
    assert spell == [("L", 12971.3, 19), ("H", 13055.7, 21), ("L", 13005.7, 8), ("H", 13044.6, 10)]
