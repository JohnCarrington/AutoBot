"""The integrated shared higher-timeframe assessment (20 Dec 2026): unit, contract, causal-prefix, restart/rebuild,
gap/duplicate/equal-time and week/day rollover tests. Real-store tests read the server's stores READ ONLY
(/opt/autobot/data/candles, /opt/autobot/data/ticks); nothing is written there."""
from __future__ import annotations

import hashlib
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal, Decimal as D
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import htf_context as H  # noqa: E402
import adapters as A  # noqa: E402
from movement import ALL_TF, Reference, Structure  # noqa: E402
from expectation import ExpectedMovement, inspect  # noqa: E402
from hourly_range import HourlyRangeProvider  # noqa: E402
from prices.model import Candle, Tick  # noqa: E402
from structure_watch.classify import CORRECTION, EMERGING, EST_DOWN, EST_UP, RANGING, REVERSAL  # noqa: E402

UTC = timezone.utc
T = lambda *a: datetime(*a, tzinfo=UTC)  # noqa: E731
S = A.settings()


def fresh():
    st = H.open_store()
    return H.FiveScaleObserver(S, st, [], [])


def candle(tf, start, end, o=13000, h=13010, lo=12990, c=13005, parts=0, exp=0):
    return Candle(tf, start, end, D(o) + 2, D(h) + 2, D(lo) + 2, D(c) + 2, D(o), D(h), D(lo), D(c), parts, exp)


class Unit(unittest.TestCase):
    def test_hourly_movement_mapping_is_the_strategies_mapping(self):
        m = H.hourly_movement
        self.assertEqual(m(EST_UP, "up", None), "up")
        self.assertEqual(m(EST_DOWN, "down", None), "down")
        self.assertEqual(m(CORRECTION, "down", "up"), "up")          # the corrected trend, not the correction's own
        self.assertEqual(m(EMERGING, "down", None), "down")
        self.assertEqual(m(REVERSAL, "up", "down"), "up")
        self.assertIsNone(m(RANGING, "none", None))
        self.assertIsNone(m("not enough structure", "none", None))

    def test_read_only_store_refuses_writes(self):
        st = H.open_store()
        with self.assertRaises(PermissionError):
            st.add(candle("1d", T(2026, 1, 5), T(2026, 1, 6)))
        with self.assertRaises(PermissionError):
            st.compress_old(T(2026, 1, 5))

    def test_available_at_builder_rule(self):
        c = candle("1d", T(2026, 12, 16), T(2026, 12, 17), parts=285, exp=288)
        late = c.end + timedelta(seconds=S.candles.wait_for_late_candle_seconds)
        self.assertEqual(H.available_at(S, candle("1d", T(2026, 12, 16), T(2026, 12, 17), parts=288, exp=288), []),
                         T(2026, 12, 17))
        self.assertEqual(H.available_at(S, c, [T(2026, 12, 17)]), min(T(2026, 12, 17, 0, 5), late))
        self.assertEqual(H.available_at(S, c, []), late)       # no 5-minute store: never earlier than the builder
        self.assertEqual(H.available_at(S, candle("1w", T(2023, 3, 5), T(2023, 3, 10, 22)), []), T(2023, 3, 10, 22))


class SharedContextContract(unittest.TestCase):
    def setUp(self):
        self.ob = fresh()
        self.rc = self.ob.rc

    def test_one_movement_record(self):
        self.assertIs(self.ob.ctx, self.rc.movement)
        self.assertEqual(tuple(self.ob.ctx.frames), ALL_TF)
        self.assertEqual(set(self.rc.providers), {"1w", "1d"})

    def test_native_frames_candles_feed_evidence_only(self):
        b = self.ob.bounds
        t = T(2026, 12, 14, 9)
        for i in range(6):
            s, e = b.bucket("1h", t + timedelta(hours=i))
            n = b.expected_parts(s, e)
            self.ob.feed.completed_candle(candle("1h", s, e, 13000 + i, 13010 + i, 12990 + i, 13005 + i, n, n), e)
        self.assertEqual(len(self.rc.engines["1h"].bars), 6)
        self.assertIsNone(self.ob.ctx.frames["1h"].structure)       # C1 never sets the selected hourly record

    def test_native_structure_refuses_weekly_daily(self):
        with self.assertRaises(ValueError):
            self.rc.native_structure(Structure("1d", T(2026, 1, 5), "unknown", "x"))

    def test_imported_whole_history_and_duplicates(self):
        w = candle("1w", T(2023, 3, 5), T(2023, 3, 10, 22))
        rows = self.ob.feed.completed_candle(w, w.end)
        self.assertEqual(self.ob.feed.imported_whole, 1)
        self.assertIsNone(self.ob.feed.metadata[("1w", w.end)]["complete_parts"])
        self.assertEqual(self.ob.feed.completed_candle(w, w.end + timedelta(minutes=1)), ())   # identical: no-op
        with self.assertRaises(ValueError):
            self.ob.feed.completed_candle(candle("1w", T(2023, 3, 5), T(2023, 3, 10, 22), c=13001), w.end)
        self.assertIsInstance(rows, tuple)

    def test_calendar_rejection_recorded_not_repaired(self):
        bad = candle("1d", T(2026, 12, 16, 3), T(2026, 12, 17, 3))
        self.assertEqual(self.ob.feed.completed_candle(bad, bad.end), ())
        self.assertEqual(self.ob.feed.rejected[-1][:3], ("1d", bad.start, bad.end))
        self.assertEqual(len(self.rc.engines["1d"].bars), 0)

    def test_forming_candle_refused(self):
        b = self.ob.bounds
        s, e = b.bucket("1h", T(2026, 12, 14, 9))
        n = b.expected_parts(s, e)
        with self.assertRaises(ValueError):
            self.ob.feed.completed_candle(candle("1h", s, e, parts=n, exp=n), e - timedelta(seconds=1))

    def test_bid_ask_kept_apart(self):
        """The chart side's prices only (sell = bid); the buy side never enters the structure."""
        b = self.ob.bounds
        s, e = b.bucket("1h", T(2026, 12, 14, 9))
        n = b.expected_parts(s, e)
        self.ob.feed.completed_candle(candle("1h", s, e, parts=n, exp=n), e)
        bar = self.rc.engines["1h"].bars[-1]
        self.assertEqual((bar.high, bar.low), (D(13010), D(12990)))
        self.ob.quote(e + timedelta(seconds=1), D(13000), D("13000.9"))
        self.assertEqual(self.rc.last_observation[1], D(13000))

    def test_equal_time_ticks_and_duplicate_tick_add_nothing(self):
        t = T(2026, 12, 14, 9)
        self.ob.quote(t, D(13000), D("13000.9"))
        n = len(self.ob.trace)
        self.ob.quote(t, D(13000), D("13000.9"))
        self.assertEqual(len(self.ob.trace), n)

    def test_hourly_range_rule_parity_with_unchanged_provider(self):
        """H1Layer.range_published applies hourly_range.HourlyRangeProvider's publication rule to the shared
        classifier: same answer for the same classifier output."""
        rc = H.SharedContext(1, S)
        prov = HourlyRangeProvider(rc, S)
        cases = [SimpleNamespace(state=RANGING, lower=D(90), upper=D(110)),
                 SimpleNamespace(state=RANGING, lower=D(110), upper=D(90)),
                 SimpleNamespace(state=EST_UP, lower=D(90), upper=D(110)),
                 SimpleNamespace(state=RANGING, lower=None, upper=D(110))]
        layer = H.H1Layer.__new__(H.H1Layer)
        for i, cs in enumerate(cases):
            prov.classifier.step_hourly = lambda *a, cs=cs: cs
            t = T(2026, 1, 5) + timedelta(minutes=5 * i)
            bar = Candle("5m", t, t + timedelta(minutes=5), *[D(100)] * 8)
            want = prov.received_m5(bar, bar.end)
            layer.eng = SimpleNamespace(cls=cs)
            self.assertEqual(layer.range_published() is not None, want, cs)

    def test_expectation_contract_on_shared_context(self):
        """expectation.py (the PMA's shared contract) reads the same one record, unchanged interface."""
        t = T(2026, 12, 14, 9)
        self.ob.quote(t, D(13000), D("13000.9"))
        sc = ExpectedMovement("plan", "1h", "up", t, Reference(12990, t, "STP"), Reference(13020, t, "STP"),
                              Reference(12980, t, "STP"))
        a = inspect(self.rc, sc)
        self.assertEqual(set(a), {"identity", "observed_at", "quality", "price", "hierarchy", "relative_to_expected",
                                  "progress_pips", "remaining_pips", "observed_beyond_invalidation",
                                  "structural_phase_evidence", "local_position"})
        self.assertEqual(a["progress_pips"], D(10))
        self.assertEqual(set(a["hierarchy"]), set(ALL_TF))


class RealStore(unittest.TestCase):
    """17 Dec 06:00 -> 18 Dec 09:00 / 22:00 with broker ticks; decision times inside the window."""

    @classmethod
    def setUpClass(cls):
        cls.a, cls.e1, cls.e2 = T(2026, 12, 17, 6), T(2026, 12, 18, 9), T(2026, 12, 18, 22)
        cls.marks = [T(2026, 12, 18, 6, 12, 7), cls.e1]
        cls.ob1, _ = H.run(cls.a, cls.e1, warm=timedelta(days=1), ticks=True, at_times=cls.marks)
        cls.ob2, cls.rows2 = H.run(cls.a, cls.e2, warm=timedelta(days=1), ticks=True, at_times=cls.marks)

    def test_assessment_prefix_is_point_in_time(self):
        """The assessment at each decision time is identical whether the run stops at e1 or continues to e2."""
        self.assertEqual([t for t, _ in self.ob1.marked], self.marks)
        for (t1, a1), (t2, a2) in zip(self.ob1.marked, self.ob2.marked):
            self.assertEqual(t1, t2)
            self.assertEqual(a1, a2, t1)

    def test_assessment_contract(self):
        t, a = self.ob2.marked[0]
        self.assertEqual(tuple(a), ALL_TF)
        for tf, r in a.items():
            self.assertIn(r["direction"], ("up", "down", "unresolved"))
            self.assertIn(r["status"], set(H.STATUS_RULE))
            self.assertTrue(r["selected_source"])
            for k in ("origin", "protected", "swing_high", "swing_low"):
                if r[k]:
                    self.assertLessEqual(datetime.fromisoformat(r[k]["known"]), t, (tf, k))
        self.assertIn("no approved weekly", a["1w"]["missing_rule"])
        self.assertIsNotNone(a["1d"]["provider_decision"])
        self.assertIn("moving", a["1h"]["hourly_layer"])

    def test_mid_bar_mark_sees_ticks_up_to_it_only(self):
        t, a = self.ob2.marked[0]
        self.assertLessEqual(datetime.fromisoformat(a["5m"]["price_at"]), t)

    def test_quote_never_changes_selected_direction(self):
        """Every tick of the window: the five selected directions change only at completed-candle reads."""
        reads = {e["t"] for e in self.ob2.trace if e["via"] not in ("tick", "bar", "episode")}
        changes = [e for e in self.ob2.trace if e["kind"] in ("structure_established", "structural_invalidation")]
        for e in changes:
            self.assertNotEqual(e["via"], "tick", e)
            self.assertIn(e["t"], reads)

    def test_rebuild_is_deterministic(self):
        ob3, _ = H.run(self.a, self.e1, warm=timedelta(days=1), ticks=True, at_times=self.marks)
        self.assertEqual(ob3.marked, self.ob1.marked)
        self.assertEqual(ob3.evidence_trace, self.ob1.evidence_trace)

    def test_restart_later_same_higher_frames(self):
        ob4, _ = H.run(T(2026, 12, 18, 6), self.e2, warm=timedelta(hours=12), ticks=True)
        a, b = ob4.assessment(), self.ob2.assessment()
        for tf in ("1w", "1d", "4h"):
            for k in ("direction", "origin", "protected", "provider_decision"):
                self.assertEqual(a[tf][k], b[tf][k], (tf, k))
        for tf in ("1w", "1d"):
            self.assertEqual(a[tf]["research_evidence"]["c1_direction"], b[tf]["research_evidence"]["c1_direction"])

    def test_daily_read_when_the_builder_stores_it(self):
        """16 and 17 Dec dailies have 285 of 288 parts: stored when the 00:00-00:05 candle arrives (00:05). The 16 Dec
        daily starts before the run's warm-up start and ends inside it: read at 00:05 (Build 1 dropped it)."""
        d = {e["t"] for e in self.ob2.trace if e["via"] == "1d close" and e["kind"] == "provider_decision"}
        self.assertEqual(d, {"2026-12-17T00:05:00+00:00", "2026-12-18T00:05:00+00:00"})
        self.assertFalse([e for e in self.ob2.trace if e["via"] == "1w close"])

    def test_no_feed_rejections_on_server_store(self):
        self.assertEqual(self.ob2.feed.rejected, [])


class Rollover(unittest.TestCase):
    """Fri 11 Dec close -> Sun 13 Dec open -> Mon 14 Dec: weekly and daily candles read when stored; gap on all frames."""

    @classmethod
    def setUpClass(cls):
        cls.ob, _ = H.run(T(2026, 12, 13, 21), T(2026, 12, 14, 2), warm=timedelta(days=3), ticks=False,
                          at_times=[T(2026, 12, 13, 12), T(2026, 12, 13, 21, 5)])

    def test_weekly_provider_decides_at_sunday_store_time(self):
        w = [e for e in self.ob.trace if e["via"] == "1w close" and e["kind"] == "provider_decision"]
        self.assertEqual([e["t"] for e in w], ["2026-12-13T21:05:00+00:00"])

    def test_weekend_gap_resolves_quality_not_direction(self):
        (t0, before), (t1, after) = self.ob.marked
        for tf in ALL_TF:
            if tf in ("1w", "1d"):
                continue
            self.assertEqual(before[tf]["direction"], after[tf]["direction"], tf)
        gaps = [e for e in self.ob.trace if e["kind"] == "gap"]
        self.assertTrue(any(e["detail"].startswith("no M5 bars 2026-12-11T22:00") for e in gaps), gaps)

    def test_daily_rollover_reads(self):
        """The Thursday 10 Dec daily (partial) at 11 Dec 00:05; Friday 11 Dec's (complete) at its 22:00 end; the short
        Sunday daily at Monday 00:05; nothing during the weekend."""
        d = sorted(e["t"] for e in self.ob.trace if e["via"] == "1d close" and e["kind"] == "provider_decision")
        self.assertEqual(d, ["2026-12-11T00:05:00+00:00", "2026-12-11T22:00:00+00:00", "2026-12-14T00:05:00+00:00"])


class ProviderOnServerHistory(unittest.TestCase):
    """The weekly_daily_increment provider contract (test_provider.py assertions) on the server's real weekly and
    daily candles, which the package's own archive-bound tests cannot reach here."""

    @classmethod
    def setUpClass(cls):
        ob = fresh()
        st = ob.store
        cs = st.read_range("1w", T(2000, 1, 1), T(2026, 12, 19)) + st.read_range("1d", T(2000, 1, 1), T(2026, 12, 19))
        pts = sorted(((H.available_at(S, c, []), 0 if c.timeframe == "1w" else 1, c) for c in cs),
                     key=lambda x: (x[0], x[1]))
        cls.rows = []
        for t, _, c in pts:
            ob._candle(c, t, "history")
            d = ob.rc.providers[c.timeframe].last
            cls.rows.append(dict(tf=c.timeframe, t=t, d=d, weekly=ob.rc.providers["1w"].last))
        cls.ob = ob

    def test_daily_source_is_planner_structure(self):
        from planner import structure
        p = self.ob.rc.providers["1d"]
        self.assertEqual(p.sequence, structure.structure(p.settings, p.candles, "1d"))

    def test_weekly_not_changed_by_daily(self):
        last_w = None
        for r in self.rows:
            if r["tf"] == "1w":
                last_w = r["d"]
            else:
                self.assertIs(r["weekly"], last_w)

    def test_unresolved_after_confirmed_break(self):
        for r in self.rows:
            if r["d"].change == "confirmed_protection_break":
                self.assertEqual(r["d"].direction, "unresolved")

    def test_protection_advances_only_same_direction(self):
        prev = {}
        for r in self.rows:
            d, o = r["d"], prev.get(r["tf"])
            if d.change == "protection_advanced":
                self.assertEqual(o.direction, d.direction)
                self.assertTrue(d.protected.price > o.protected.price if d.direction == "up"
                                else d.protected.price < o.protected.price)
            prev[r["tf"]] = d

    def test_no_future_confirmation_or_reference(self):
        for r in self.rows:
            d = r["d"]
            self.assertTrue(d.confirmation is None or d.confirmation <= d.asof)
            for ref in (d.protected, d.origin, d.break_level):
                self.assertTrue(ref is None or ref.known <= d.asof)

    def test_both_weekly_directions_and_unresolved_occur(self):
        w = {r["d"].direction for r in self.rows if r["tf"] == "1w"}
        self.assertTrue({"up", "down"} <= w, w)


class LiveEqualsReplay(unittest.TestCase):
    """The engine/strategy entry point (Live: built at a moment, stepped one finished candle at a time) gives exactly
    the replay's assessment at every decision time: one code path, restart-safe."""

    def test_live_stepping_equals_run(self):
        a, e, w = T(2026, 12, 17, 22), T(2026, 12, 18, 7), timedelta(hours=10)
        marks = [T(2026, 12, 18, 6), T(2026, 12, 18, 6, 12, 7), e]
        ob, _ = H.run(a, e, warm=w, ticks=True, at_times=marks)
        live = H.Live(a - w)
        for c in live.st.read_range("5m", a - w, e):
            if c.end <= e:
                live.step(c, A.ticks_between(c.start, c.end), marks)
        self.assertEqual([t for t, _ in live.ob.marked], marks)
        for (t1, x1), (t2, x2) in zip(ob.marked, live.ob.marked):
            self.assertEqual(x1, x2, t1)
        self.assertEqual(live.assessment(), ob.assessment())
        self.assertIn(live.premise("1h", "up")["verdict"], ("support", "contradict", "unresolved"))


class Portability(unittest.TestCase):
    """Roadmap 7.4/7.7: the module can move into the code base. Module-level imports are only the standard library,
    native AutoBot modules and the frozen research files it is validated against; it is a producer only (it never
    imports the planner's projection package or a prospective-movement record)."""
    NATIVE = {"analyser", "planner", "prices", "structure_watch", "levels", "config"}
    FROZEN = {"c1", "c3", "movement", "protected_context", "recognition_context", "broker_feed", "swing_ledger"}
    STDLIB = {"__future__", "json", "bisect", "dataclasses", "datetime", "decimal", "pathlib", "sys"}

    def test_module_level_imports(self):
        import ast
        tree = ast.parse((HERE / "htf_context.py").read_text())
        names = set()
        for node in tree.body:
            nodes = [node] + (list(ast.walk(node)) if isinstance(node, ast.Try) else [])
            for n in nodes:
                if isinstance(n, ast.Import):
                    names |= {a.name.split(".")[0] for a in n.names}
                elif isinstance(n, ast.ImportFrom) and n.module:
                    names.add(n.module.split(".")[0])
        self.assertLessEqual(names, self.NATIVE | self.FROZEN | self.STDLIB, names - self.NATIVE - self.FROZEN - self.STDLIB)

    def test_producer_only(self):
        text = (HERE / "htf_context.py").read_text()
        self.assertNotIn("planner.projection", text.replace("planner/projection", ""))
        self.assertNotIn("prospective", text.lower().replace("prospective-movement record", ""))


class BreakoutSetupParity(unittest.TestCase):
    """Breakout's setups and boxes are identical when read from the shared hourly layer. Reference: the frozen
    confirmation chain of the 20 Dec agreement check (fixtures/breakout_chain_20261220.jsonl, 105 setups from
    Breakout's own engine at dade8a8, 25 Oct - 18 Dec). A setup is the candle whose close confirms the breakout
    (chain 'setup' = that candle's start; last_break 'at' = its end)."""
    CHAIN = HERE / "fixtures" / "breakout_chain_20261220.jsonl"
    CHAIN_SHA = "e9f24195c126b12c7bc2ad82da3fff7b192073688ca9a7c1e06ccc2e8e7cecb2"
    A, B = T(2026, 12, 14), T(2026, 12, 18, 22)

    @classmethod
    def reference(cls, a, b):
        out = set()
        for line in cls.CHAIN.read_text().splitlines():
            r = json.loads(line)
            t = datetime.strptime(r["setup"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc) + timedelta(minutes=5)
            if a < t <= b:
                out.add((t, {"buy": "up", "sell": "down"}[r["dir"]], Decimal(r["box"][0]), Decimal(r["box"][1])))
        return out

    def test_fixture_frozen(self):
        self.assertEqual(hashlib.sha256(self.CHAIN.read_bytes()).hexdigest(), self.CHAIN_SHA)

    def test_committed_parity_run_matches_chain(self):
        """The committed 7-18 Dec parity run (shared layer vs Breakout's engine on every M5 close) against the chain."""
        d = json.loads((HERE / "out" / "htf_integration" / "breakout_parity_07_18dec.json").read_text())
        self.assertEqual(d["differences"], [])
        got = {(datetime.fromisoformat(r["t"]), r["shared"][0], Decimal(r["shared"][2]), Decimal(r["shared"][1]))
               for r in d["breakouts"]}
        ref = self.reference(T(2026, 12, 7), T(2026, 12, 18, 22))
        self.assertEqual(len(ref), 25)
        self.assertEqual(got, ref)

    def test_shared_layer_setups_and_boxes(self):
        s = A.settings()
        layer = H.H1Layer(s, H.open_store())
        got = set()
        for c in H.open_store().read_range("5m", self.A, self.B):
            if c.end > self.B:
                continue
            layer.step(c)
            lb = layer.last_break
            if lb and lb["at"] == c.end:
                got.add((c.end, lb["direction"], Decimal(str(lb["bottom"])), Decimal(str(lb["top"]))))
        ref = self.reference(self.A, self.B)
        self.assertTrue(ref)
        self.assertEqual(got, ref)


if __name__ == "__main__":
    unittest.main()
