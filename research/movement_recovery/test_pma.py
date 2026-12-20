"""PMA scenario evidence contract (pma.py): synthetic, point-in-time fixtures over the EXISTING foundation (movement.py
MovementContext + HistoricM5Structure) and the FROZEN watcher (earlier_watch.py). Research only."""
from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import htf_context as H  # noqa: E402  (adds the worktree root to the path)
from pma import evidence as P  # noqa: E402
from movement import Bar, HistoricM5Structure, MovementContext, Reference  # noqa: E402

UTC = timezone.utc
T0 = datetime(2026, 12, 14, 8, 0, tzinfo=UTC)
FIVE = timedelta(minutes=5)


def ref(p, t=T0, src="strategy level"):
    return Reference(D(str(p)), t, src)


def sc(identity="S1", direction="up", origin=100, dest=None, inv=None, stop=None, at=T0, **kw):
    return P.Scenario("test strategy", identity, direction, at, ref(origin, at),
                      None if dest is None else ref(dest, at), None if inv is None else ref(inv, at),
                      None if stop is None else ref(stop, at), **kw)


class Feed:
    """The existing foundation (5m frame) + a PMA, fed the same ticks and M5 bars; structure events in the shared
    observer's trace form (htf_context._ev)."""

    def __init__(self, ticks=True):
        self.ctx = MovementContext(1, "sell", timeframes=("5m",))
        self.m5 = HistoricM5Structure()
        self.pma = P.PMA(1)
        self.ticks = ticks
        self.inputs = []

    def bar(self, i, prices, extra_events=()):
        start = T0 + i * FIVE
        end = start + FIVE
        ps = [D(str(p)) for p in prices]
        if self.ticks:
            for j, p in enumerate(ps):
                t = start + timedelta(seconds=1 + j * (295 // len(ps)))
                self.ctx.quote(t, buy=p + 1, sell=p)
                self.pma.on_tick(t, p)
        hi, lo, cl = max(ps), min(ps), ps[-1]
        evs = [H._ev(e) for e in self.ctx.structure(self.m5.advance(Bar(start, end, hi, lo, cl)))]
        evs += list(extra_events)
        self.pma.on_m5_close(start, end, hi, lo, cl, evs, has_ticks=self.ticks)
        return evs


def wave(n, drift=D("0.6"), amp=6, period=8, base=100):
    """Zigzag bars (4 ticks each) with a drift: strict 3/3 swings form at the turns."""
    out = []
    for i in range(n):
        ph = i % period
        tri = ph if ph <= period // 2 else period - ph
        c = D(base) + drift * i + D(amp) * (D(tri) / (period // 2) - D("0.5"))
        out.append([c - D("0.3"), c + D("0.8"), c - D("0.8"), c])
    return out


def run(stream, scen_at, ticks=True, upto=None, extra=None):
    f = Feed(ticks)
    for i, prices in enumerate(stream):
        if upto is not None and i >= upto:
            break
        for s in scen_at.get(i, []):
            if f.pma.clock is None or f.pma.clock < s.known_at:
                pass
            f.pma.add(s)
        f.bar(i, prices, (extra or {}).get(i, ()))
    return f


def dump(f, ident):
    return [e.as_dict() for e in f.pma.evidence(ident)]


class Contract(unittest.TestCase):
    def test_k_preregistered(self):
        self.assertIn(P.WATCHER_K, P.K)
        with self.assertRaises(ValueError):
            P.PMA(1, k=4)

    def test_scenario_validation(self):
        with self.assertRaises(ValueError):
            sc(dest=95)                                     # destination behind the origin for an up scenario
        with self.assertRaises(ValueError):
            sc(inv=105)                                     # invalidation ahead of the origin
        with self.assertRaises(ValueError):
            P.Scenario("x", "id", "up", T0, Reference(D(100), T0 + FIVE, "future"))
        with self.assertRaises(ValueError):
            sc(direction="BUY")
        self.assertEqual(P.direction_of("SELL"), "down")

    def test_expected_movement_fields_compatible(self):
        f = sc(dest=110, inv=95).expected_movement_fields()
        self.assertEqual(set(f), {"identity", "timeframe", "direction", "known_at", "origin", "destination",
                                  "invalidation"})

    def test_no_authorisation_in_output(self):
        f = run(wave(40), {0: [sc(dest=200, inv=90)]})
        a = f.pma.assess("S1")
        words = ("authori", "permi", "veto", "allow", "gate", "approve")
        for k in list(a) + [k for e in dump(f, "S1") for k in e]:
            self.assertFalse(any(w in k.lower() for w in words), k)
        self.assertIn(a["verdict"], ("supported", "contradicted", "unresolved"))

    def test_future_scenario_and_out_of_order_rejected(self):
        f = run(wave(3), {0: [sc()]})
        with self.assertRaises(ValueError):
            f.pma.add(sc("S2", at=T0 + 100 * FIVE))
        with self.assertRaises(ValueError):
            f.pma.on_tick(T0, 100)


class Events(unittest.TestCase):
    def test_progress_and_destination(self):
        f = run([[100, 101, 102, 103], [103, 104, 105, 104], [104, 108, 111, 110]], {0: [sc(dest=110, inv=95)]})
        kinds = [(e.kind, e.relation) for e in f.pma.evidence("S1")]
        self.assertIn(("progress", "supporting"), kinds)
        self.assertIn(("destination_reached", "supporting"), kinds)
        a = f.pma.assess("S1")
        self.assertEqual(a["verdict"], "supported")
        self.assertEqual(a["progress_pips"], D(10))
        self.assertEqual(a["remaining_pips"], D(0))
        self.assertFalse(a["observed_beyond_invalidation"])
        dest = next(e for e in f.pma.evidence("S1") if e.kind == "destination_reached")
        self.assertEqual(dest.basis, "tick")
        self.assertEqual(dest.validation, P.V_TICK)

    def test_invalidation_breach_then_reclaim_or_held(self):
        f = run([[100, 99, 94, 97], [97, 98, 99, 98]], {0: [sc(inv=95, dest=120)]})
        k = [e.kind for e in f.pma.evidence("S1")]
        self.assertEqual(k[:2], ["invalidation_breach", "reclaim"])
        f = run([[100, 99, 94, 93], [93, 94, 93, 92]], {0: [sc(inv=95, dest=120)]})
        k = [e.kind for e in f.pma.evidence("S1")]
        self.assertEqual(k[:2], ["invalidation_breach", "invalidation_held_at_m5_close"])
        self.assertEqual(f.pma.assess("S1")["verdict"], "contradicted")
        self.assertTrue(f.pma.assess("S1")["observed_beyond_invalidation"])

    def test_down_scenario_mirrors(self):
        f = run([[100, 99, 97, 96], [96, 95, 91, 90]], {0: [sc(direction="down", dest=90, inv=105)]})
        kinds = [e.kind for e in f.pma.evidence("S1")]
        self.assertIn("destination_reached", kinds)
        self.assertEqual(f.pma.assess("S1")["progress_pips"], D(10))

    def test_frozen_watcher_deterioration_held_and_reclaim(self):
        # rise, a 1-bar dip (K=1 pivot low at bar 2, low 101.2), rise; then ticks below the pivot
        base = [[100, 100.5, 99.8, 100.4], [101.8, 102.5, 101.9, 102], [102, 101.5, 101.2, 101.6],
                [101.9, 103, 102.5, 103], [103, 104, 103.5, 104]]
        held = run(base + [[104, 102, 101, 100.9], [100.9, 100.5, 100.2, 100.3]], {0: [sc(dest=120, inv=90)]})
        ev = held.pma.evidence("S1")
        det = next(e for e in ev if e.kind == "deterioration")
        self.assertEqual((det.relation, det.basis, det.validation), ("contradicting", "tick", P.V_TICK))
        self.assertEqual(det.reference, D("101.2"))
        hd = next(e for e in ev if e.kind == "deterioration_held_at_m5_close")
        self.assertEqual(hd.validation, P.V_WATCH_C)
        self.assertEqual(held.pma.assess("S1")["verdict"], "contradicted")
        rec = run(base + [[104, 102, 101, 101.5]], {0: [sc(dest=120, inv=90)]})
        kinds = [e.kind for e in rec.pma.evidence("S1")]
        self.assertLess(kinds.index("deterioration"), kinds.index("reclaim"))
        self.assertNotIn("deterioration_held_at_m5_close", kinds)

    def test_frozen_watcher_reference_follows_new_bars_on_long_streams(self):
        """Regression (20 Dec): the frozen Tracker caches its reference by the bar count; a trimmed bar list froze it
        after 1000 bars and no watcher evidence was produced on the real 14-18 Dec run."""
        flat = [[50, 50.5, 49.5, 50]] * 1100
        base = [[100, 100.5, 99.8, 100.4], [101.8, 102.5, 101.9, 102], [102, 101.5, 101.2, 101.6],
                [101.9, 103, 102.5, 103], [103, 104, 103.5, 104], [104, 102, 101, 100.9]]
        f = run(flat + base, {1100: [sc(dest=120, inv=90, at=T0 + 1100 * FIVE)]})
        kinds = [e.kind for e in f.pma.evidence("S1")]
        self.assertIn("deterioration", kinds)
        self.assertIn("deterioration_held_at_m5_close", kinds)

    def test_movement_status_sequence(self):
        """Owner's categories (roadmap 7.1 step 5): materialising -> continuing -> failing / reversing, from the
        evidence sequence only."""
        s = sc(origin=100, dest=110, inv=97, approach_first=True)
        f = run([[106, 105, 104, 103]], {0: [s]})
        self.assertEqual(f.pma.assess("S1")["movement_status"], "awaiting arrival")
        f.bar(1, [101, 100.2, 99.8, 101])
        f.bar(2, [101, 103, 104, 103.5])
        self.assertEqual(f.pma.assess("S1")["movement_status"], "materialising")
        f.pma.on_m5_close(T0 + 3 * FIVE, T0 + 4 * FIVE, 104, 103, 103.8,
                          [{"tf": "5m", "kind": "structure_established", "detail": "historic NMS HH/HL"}],
                          has_ticks=False)
        self.assertEqual(f.pma.assess("S1")["movement_status"], "continuing")
        f.pma.on_m5_close(T0 + 4 * FIVE, T0 + 5 * FIVE, 104, 103, 103.2,
                          [{"tf": "5m", "kind": "lower_high", "price": "103.9"}], has_ticks=False)
        self.assertEqual(f.pma.assess("S1")["movement_status"], "failing")
        f.pma.on_m5_close(T0 + 5 * FIVE, T0 + 6 * FIVE, 103.2, 102, 102.1,
                          [{"tf": "5m", "kind": "structure_established", "detail": "historic NMS LH/LL"}],
                          has_ticks=False)
        self.assertEqual(f.pma.assess("S1")["movement_status"], "reversing")
        f.pma.end("S1", f.pma.clock, "done")
        self.assertEqual(f.pma.assess("S1")["movement_status"], "ended")
        self.assertTrue(set(P.MOVEMENT_STATUS) >= {"materialising", "continuing", "failing", "reversing"})

    def test_resumption_after_contradiction(self):
        f = run([[100, 101, 102, 101], [101, 94, 93, 93.5], [93.5, 96, 97, 96], [96, 101, 103, 102.5]],
                {0: [sc(inv=95, dest=120)]})
        kinds = [e.kind for e in f.pma.evidence("S1")]
        self.assertIn("resumption", kinds)
        self.assertGreater(kinds.index("resumption"), kinds.index("invalidation_held_at_m5_close"))

    def test_approach_first_is_not_evidence_until_arrival(self):
        # BUY at support 100 from above: the fall into the zone is the premise's approach
        s = sc(origin=100, dest=110, inv=97, approach_first=True)
        f = run([[106, 105, 104, 103], [103, 102.5, 102, 101.8]], {0: [s]})
        self.assertTrue(all(not e.defining for e in f.pma.evidence("S1")))
        self.assertEqual(f.pma.assess("S1")["state"], "awaiting arrival at origin")
        self.assertEqual(f.pma.assess("S1")["verdict"], "unresolved")
        f.bar(2, [101, 100.2, 99.8, 101])
        f.bar(3, [101, 103, 104, 103.5])
        kinds = [e.kind for e in f.pma.evidence("S1")]
        self.assertIn("arrival_at_origin", kinds)
        self.assertEqual(f.pma.assess("S1")["verdict"], "supported")

    def test_m5_structure_events_from_foundation(self):
        stream = wave(60)
        f = Feed()
        f.pma.add(sc("UP", "up", 90, dest=500, inv=10))
        f.pma.add(sc("DN", "down", 200, dest=10, inv=500))
        pub = []
        for i, p in enumerate(stream):
            pub += f.bar(i, p)
        est = [e for e in pub if e["kind"] == "structure_established"]
        self.assertTrue(est, "fixture must make the foundation establish a leg")
        up_k = [e.kind for e in f.pma.evidence("UP")]
        dn_k = [e.kind for e in f.pma.evidence("DN")]
        if "HH/HL" in est[0]["detail"]:
            self.assertIn("m5_structure_aligned", up_k)
            self.assertIn("emerging_opposite_move", dn_k)
        swings = [e["kind"] for e in pub if e["kind"] in P._SWING_UP]
        if "lower_high" in swings:
            self.assertIn("failed_extension", up_k)
        # the PMA publishes nothing the foundation did not: every structure evidence has a source event
        n_struct = sum(1 for e in f.pma.evidence("UP") if e.basis == "m5_structure")
        self.assertEqual(n_struct, sum(1 for e in pub if e["kind"] in P._SWING_UP or e["kind"] in (
            "structure_established", "structure_mixed")))

    def test_consolidation_only_from_hourly_range_reading(self):
        rng = {"tf": "1h", "kind": "structure_range", "detail": "hourly ranging box", "t": None}
        f = run([[100, 101, 100.5, 100.8]] * 2, {0: [sc("D", dest=120, inv=90),
                                                    sc("R", dest=120, inv=90, premise="rotation")]},
                extra={1: [rng]})
        d = next(e for e in f.pma.evidence("D") if e.kind == "consolidation")
        r = next(e for e in f.pma.evidence("R") if e.kind == "consolidation")
        # owner, 20 December 2026 (independent review item 2): the hourly range reading is context only
        self.assertEqual((d.relation, r.relation), ("context", "context"))
        self.assertFalse(d.defining or r.defining)
        self.assertEqual(d.validation, P.V_CONTEXT)

    def test_bar_only_labelled(self):
        f = run([[100, 101, 102, 103], [103, 104, 111, 110]], {0: [sc(dest=110, inv=95)]}, ticks=False)
        dest = next(e for e in f.pma.evidence("S1") if e.kind == "destination_reached")
        self.assertEqual((dest.basis, dest.validation), ("bar", P.V_BAR))

    def test_ended_scenario_gets_no_further_evidence(self):
        f = run([[100, 101, 102, 103]], {0: [sc(dest=120, inv=95)]})
        f.pma.end("S1", f.pma.clock, "strategy's own completion rule")
        n = len(f.pma.evidence("S1"))
        f.bar(1, [103, 110, 121, 120])
        self.assertEqual(len(f.pma.evidence("S1")), n)
        self.assertEqual(f.pma.assess("S1")["state"], "ended")


class PointInTime(unittest.TestCase):
    STREAM = wave(80) + [[140, 130, 120, 118]] + wave(30, base=118)

    def scen(self):
        return {0: [sc("A", dest=400, inv=50)], 20: [sc("B", "down", 112, dest=60, inv=160, at=T0 + 20 * FIVE)],
                35: [sc("C", "up", 115, dest=200, inv=80, at=T0 + 35 * FIVE, approach_first=True)]}

    def test_deterministic(self):
        a, b = run(self.STREAM, self.scen()), run(self.STREAM, self.scen())
        for i in "ABC":
            self.assertEqual(dump(a, i), dump(b, i))
            self.assertEqual(a.pma.assess(i), b.pma.assess(i))

    def test_causal_prefix(self):
        full = run(self.STREAM, self.scen())
        for cut in (30, 60, 81, 95):
            part = run(self.STREAM, self.scen(), upto=cut)
            t = part.pma.clock
            for i in "ABC":
                if i not in part.pma.states:
                    continue
                self.assertEqual(dump(part, i), [e.as_dict() for e in full.pma.evidence(i, until=t)])
                self.assertTrue(all(e.t <= t for e in part.pma.evidence(i)))

    def test_no_evidence_before_added(self):
        f = run(self.STREAM, self.scen())
        for i, at in (("B", T0 + 20 * FIVE), ("C", T0 + 35 * FIVE)):
            self.assertTrue(all(e.t >= at for e in f.pma.evidence(i)))

    def test_restart_from_stored_inputs(self):
        """A restart rebuilds the PMA from the stored ticks/candles (the system's restart model): a new instance fed
        the same stored inputs reproduces the evidence exactly, and continues identically after the restart point."""
        first = run(self.STREAM, self.scen(), upto=70)
        restarted = run(self.STREAM, self.scen())           # new process: replays the store from the start
        t = first.pma.clock
        for i in "ABC":
            self.assertEqual(dump(first, i), [e.as_dict() for e in restarted.pma.evidence(i, until=t)])

    def test_evidence_depends_only_on_own_scenario(self):
        alone = run(self.STREAM, {0: [sc("A", dest=400, inv=50)]})
        mixed = run(self.STREAM, self.scen())
        self.assertEqual(dump(alone, "A"), dump(mixed, "A"))


if __name__ == "__main__":
    unittest.main()
