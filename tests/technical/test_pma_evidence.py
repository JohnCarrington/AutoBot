"""Price Movement Analyser (pma/): native contract tests with hand-written M5 structure events (no research imports).
The foundation-fed and frozen-watcher parity tests live in research/movement_recovery (test_pma.py,
test_pma_parity.py)."""
from __future__ import annotations

import ast
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

import pytest

from pma import evidence as P

UTC = timezone.utc
T0 = datetime(2026, 12, 14, 8, tzinfo=UTC)
FIVE = timedelta(minutes=5)


def lv(p, src="strategy level"):
    return P.Level(D(str(p)), T0, src)


def sc(ident="S", d="up", origin=100, dest=None, inv=None, stop=None, **kw):
    return P.Scenario("test", ident, d, T0, lv(origin), None if dest is None else lv(dest),
                      None if inv is None else lv(inv), None if stop is None else lv(stop), **kw)


def feed(pma, bars, events=None, upto=None):
    for i, prices in enumerate(bars):
        if upto is not None and i >= upto:
            break
        start = T0 + i * FIVE
        ps = [D(str(p)) for p in prices]
        for j, p in enumerate(ps):
            pma.on_tick(start + timedelta(seconds=1 + 60 * j), p)
        pma.on_m5_close(start, start + FIVE, max(ps), min(ps), ps[-1], (events or {}).get(i, ()))
    return pma


def new(*scs):
    p = P.PMA(1)
    for s in scs:
        p.add(s)
    return p


WATCH = [[100, 100.5, 99.8, 100.4], [101.8, 102.5, 101.9, 102], [102, 101.5, 101.2, 101.6],
         [101.9, 103, 102.5, 103], [103, 104, 103.5, 104], [104, 102, 101, 100.9]]


def test_native_module_imports_only_stdlib_and_pma():
    for f in (Path(P.__file__).parent).glob("*.py"):
        for n in ast.walk(ast.parse(f.read_text())):
            mods = [a.name for a in n.names] if isinstance(n, ast.Import) else \
                [n.module or ""] if isinstance(n, ast.ImportFrom) else []
            for m in mods:
                assert m.split(".")[0] in ("__future__", "dataclasses", "datetime", "decimal", "pma", "typing"), (f, m)


def test_progress_destination_and_inspect_fields():
    p = feed(new(sc(dest=110, inv=95)), [[100, 101, 103], [103, 108, 111, 110]])
    a = p.assess("S")
    assert a["verdict"] == "supported" and a["movement_status"] == "continuing"   # destination reached
    assert (a["progress_pips"], a["remaining_pips"], a["observed_beyond_invalidation"]) == (D(10), D(0), False)
    assert not [k for k in a if "authoris" in k or "permi" in k or "veto" in k]


def test_invalidation_breach_reclaim_and_held():
    k = [e.kind for e in feed(new(sc(dest=120, inv=95)), [[100, 94, 97], [97, 98]]).evidence("S")]
    assert k[:2] == ["invalidation_breach", "reclaim"]
    p = feed(new(sc(dest=120, inv=95)), [[100, 94, 93], [93, 92]])
    assert [e.kind for e in p.evidence("S")][:2] == ["invalidation_breach", "invalidation_held_at_m5_close"]
    assert p.assess("S")["movement_status"] == "failing"


def test_watcher_deterioration_labels():
    ev = feed(new(sc(dest=120, inv=90)), WATCH).evidence("S")
    det = next(e for e in ev if e.kind == "deterioration")
    assert (det.reference, det.validation) == (D("101.2"), P.V_TICK)
    assert next(e for e in ev if e.kind == "deterioration_held_at_m5_close").validation == P.V_WATCH_C


def test_structure_events_and_status_sequence():
    ev = {2: [{"tf": "5m", "kind": "structure_established", "detail": "historic NMS HH/HL"}],
          3: [{"tf": "5m", "kind": "lower_high", "price": "101"}],
          4: [{"tf": "5m", "kind": "structure_established", "detail": "historic NMS LH/LL"}],
          5: [{"tf": "1h", "kind": "structure_range", "detail": "hourly ranging box"}]}
    p = new(sc("U", "up", 100, dest=200, inv=50), sc("D", "down", 100, dest=50, inv=200),
            sc("R", "up", 100, dest=200, inv=50, premise="rotation"))
    st = []
    for i in range(6):
        feed_one = [[100.2, 100.4]] if i == 0 else [[100.3, 100.35]]
        start = T0 + i * FIVE
        for j, x in enumerate(feed_one[0]):
            p.on_tick(start + timedelta(seconds=1 + j), D(str(x)))
        p.on_m5_close(start, start + FIVE, D("100.4"), D("100.2"), D("100.3"), ev.get(i, ()))
        st.append(p.assess("U")["movement_status"])
    assert st[0] == "materialising" and st[2] == "continuing" and st[3] == "failing" and st[4] == "reversing"
    assert st[5] == "reversing"            # the hourly range reading at 5 is context: the price evidence stands
    assert "emerging_opposite_move" in [e.kind for e in p.evidence("D")]
    cons = next(e for e in p.evidence("R") if e.kind == "consolidation")
    assert (cons.relation, cons.defining) == ("context", False)          # context only, for a rotation premise too


def test_approach_first_and_response_categories():
    s = sc(origin=100, dest=110, inv=97, approach_first=True)
    p = feed(new(s), [[106, 104, 102]])
    assert p.assess("S")["movement_status"] == "awaiting arrival"
    assert all(not e.defining for e in p.evidence("S"))
    feed_more = [[101, 99.8, 101], [101, 104, 103.5]]
    for i, prices in enumerate(feed_more, start=1):
        start = T0 + i * FIVE
        for j, x in enumerate(prices):
            p.on_tick(start + timedelta(seconds=1 + 60 * j), D(str(x)))
        p.on_m5_close(start, start + FIVE, D(str(max(prices))), D(str(min(prices))), D(str(prices[-1])))
    r = P.response(p, "S", T0 + FIVE, p.clock)
    assert "progression" in r["categories"] and r["latest_relation"] == "supporting"
    with pytest.raises(ValueError):
        P.response(p, "S", T0, p.clock + FIVE)          # not yet observed
    assert P.response(p, "S", T0, T0)["latest_relation"] == "unresolved"


def test_point_in_time_deterministic_and_causal():
    bars = WATCH * 3
    full = feed(new(sc(dest=120, inv=90)), bars)
    again = feed(new(sc(dest=120, inv=90)), bars)
    assert [e.as_dict() for e in full.evidence("S")] == [e.as_dict() for e in again.evidence("S")]
    for cut in (4, 9, 14):
        part = feed(new(sc(dest=120, inv=90)), bars, upto=cut)
        assert [e.as_dict() for e in part.evidence("S")] == \
            [e.as_dict() for e in full.evidence("S", until=part.clock)]
    with pytest.raises(ValueError):
        full.on_tick(T0, D(100))
    with pytest.raises(ValueError):
        full.add(P.Scenario("t", "F", "up", full.clock + FIVE, P.Level(D(100), full.clock + FIVE, "x")))


def test_hourly_ranging_never_overrides_the_price_evidence():
    """Owner, 20 December 2026 (independent review item 2): with the hourly reading "ranging" at every close, the
    status follows the M5/tick evidence against the scenario's own levels, progressing or failing, for a directional
    and for a rotation premise."""
    rng = [{"tf": "1h", "kind": "structure_range", "detail": "hourly ranging box"}]
    for premise in ("directional", "rotation"):
        for move, want in (((100.6, 101.2, 101.8, 102.4), "materialising"),
                           ((99.0, 98.0, 96.5, 96.0), "failing")):          # through its invalidation 97
            p = new(sc("S", "up", 100, dest=110, inv=97, premise=premise))
            for i, x in enumerate(move):
                start = T0 + i * FIVE
                p.on_tick(start + timedelta(seconds=10), D(str(x)))
                hi, lo = max(x, 100.0 if i == 0 else move[i - 1]), min(x, 100.0 if i == 0 else move[i - 1])
                p.on_m5_close(start, start + FIVE, D(str(hi)), D(str(lo)), D(str(x)), rng)
            a = p.assess("S")
            assert a["movement_status"] == want, (premise, move, a)
            assert a["defining_evidence"]["kind"] != "consolidation"
            assert all(not e.defining for e in p.evidence("S") if e.kind == "consolidation")
