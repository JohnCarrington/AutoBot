"""Adapter tests (README section 5A): source parity, no look-ahead, restart determinism, bar/tick ordering,
simultaneous boundaries, gaps, week rollover, production untouched. Real stored prices (the research copy)."""
import hashlib
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adapters as A  # noqa: E402
from planner.structure import dominant_structure  # noqa: E402

UTC = timezone.utc
T = lambda *a: datetime(*a, tzinfo=UTC)  # noqa: E731
ENV = Path("/opt/autobot/.env")
FOUNDATION_ZIP = Path("/home/autobot/research/movement_foundation_20261218/extracted/autobot_movement_foundation/movement.py")
WEEKLY_DAILY_PATCH = HERE / "weekly_daily_movement.patch"   # autobot_reports weekly_daily_increment/movement.patch


def env_stat():
    import os
    st = os.stat(ENV)
    return st.st_size, st.st_mtime_ns


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def changes(r, m, until=None):
    return [(t, v) for t, v, _ in r["rec"][m].changes if until is None or t <= until]


class TestAdapters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env_before = env_stat()     # metadata only: the production .env is never opened (20 Dec)
        cls.r1 = A.run(T(2026, 12, 15, 6), T(2026, 12, 15, 18), warm=timedelta(days=2))

    def test_foundation_module_unchanged(self):
        """movement.py = supplied foundation v1 + exactly the published five-timeframe patch (autobot_reports 92ec656)."""
        import shutil, subprocess, tempfile
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(FOUNDATION_ZIP, Path(d) / "movement.py")
            subprocess.run(["patch", "-s", "-p1", "-d", d, "-i", str(HERE / "five_timeframe_foundation.patch")], check=True)
            # integrated 20 Dec: plus the weekly_daily_increment movement.patch (confirmed_at), applied unchanged
            subprocess.run(["patch", "-s", "-p1", "-d", d, "-i", str(WEEKLY_DAILY_PATCH)], check=True)
            self.assertEqual(sha(HERE / "movement.py"), sha(Path(d) / "movement.py"))

    def test_isolated_paths(self):
        """20 Dec: the server's stores, read only (the shared assessment opens them through a store that refuses every
        write); switches stay the worktree's copy; nothing under /opt/autobot is a write target."""
        import htf_context as H
        self.assertEqual(A.STORE, Path("/opt/autobot/data/candles/GBPUSD"))
        self.assertEqual(A.TICKS, Path("/opt/autobot/data/ticks/GBPUSD"))
        self.assertTrue(str(A.SWITCHES).startswith(str(A.ROOT)), A.SWITCHES)
        with self.assertRaises(PermissionError):
            H.open_store().add(None)

    def test_4h_parity_with_planner(self):
        s, h4 = self.r1["settings"], self.r1["h4"]
        for t, ds, b, d in A.h4_facts(s, h4, T(2026, 12, 10), T(2026, 12, 15, 18)):
            f = A.h4_structure(t, ds, key="parity")
            exp = ds.sequence if ds.sequence in ("up", "down") and len(ds.highs) >= 2 and len(ds.lows) >= 2 else None
            if exp:
                self.assertEqual(f.direction, exp)
                self.assertEqual(f.protected.price, (ds.lows if exp == "up" else ds.highs)[-1].price)
                self.assertLessEqual(f.protected.known, t)
            else:
                self.assertIn(f.direction, ("mixed", "unknown"))

    def test_1h_parity_with_hourly_layer(self):
        s, m5, h1 = self.r1["settings"], self.r1["m5"], self.r1["h1"]
        p = A.H1Provider(s, h1)
        for c in m5:
            st, b = p.step(c)
            f = p.structure(c.end, st)
            h = p.view.at(c.end, p.cl.failed)
            if f.direction in ("up", "down"):
                self.assertEqual(f.direction, h.sequence)
                self.assertEqual(f.protected.price, (h.lows if h.sequence == "up" else h.highs)[-1].price)
            for ref in (f.origin, f.protected, f.swing_high, f.swing_low, f.upper, f.lower):
                if ref is not None:
                    self.assertLessEqual(ref.known, c.end)
            self.assertEqual(b, st.direction if st.direction in ("up", "down") else "none")

    def test_no_lookahead_every_method(self):
        r2 = A.run(T(2026, 12, 15, 6), T(2026, 12, 15, 12), warm=timedelta(days=2))
        cut = T(2026, 12, 15, 12)
        for m in r2["rec"]:
            self.assertEqual(changes(r2, m, cut), changes(self.r1, m, cut), m)

    def test_restart_determinism(self):
        r2 = A.run(T(2026, 12, 15, 6), T(2026, 12, 15, 18), warm=timedelta(days=2))
        for m in r2["rec"]:
            self.assertEqual(changes(r2, m), changes(self.r1, m), m)

    def test_ticks_change_observations_not_structure(self):
        rt = A.run(T(2026, 12, 15, 6), T(2026, 12, 15, 18), warm=timedelta(days=2), tick_mode=True)
        self.assertGreater(rt["notes"]["tick_bars"], 0)
        for m in ("C5", "C1", "C4", "A5", "B1", "B4"):
            self.assertEqual(changes(rt, m), changes(self.r1, m), m)
        # every structure event at a bar end comes after that bar's last tick (clock monotonic, no backdating)
        ts = [e.known for e in rt["c_events"]]
        self.assertEqual(ts, sorted(ts))

    def test_simultaneous_boundary_order(self):
        ev = self.r1["c_events"]
        for t in {e.known for e in ev if e.timeframe == "4h"}:
            order = [e.timeframe for e in ev if e.known == t and e.kind.startswith(("structure_", "protection_updated"))]
            tfs = [x for i, x in enumerate(order) if x not in order[:i]]
            self.assertEqual(tfs, [x for x in ("5m", "1h", "4h") if x in tfs])

    def test_gap_detected_and_marked(self):
        r = A.run(T(2026, 12, 14, 8), T(2026, 12, 14, 9), warm=timedelta(hours=2))
        self.assertIn((T(2026, 12, 14, 8, 35), T(2026, 12, 14, 8, 40)), r["notes"]["m5_gaps"])

    def test_week_rollover_terminates(self):
        import time
        t0 = time.time()
        r = A.run(T(2026, 12, 11, 18), T(2026, 12, 14, 6), warm=timedelta(hours=12))
        self.assertLess(time.time() - t0, 120)           # the HT-02 weekend loop cannot recur
        self.assertTrue(r["m5"][-1].end > T(2026, 12, 13, 21))  # the run reached the new week

    @classmethod
    def tearDownClass(cls):
        assert env_stat() == cls.env_before, "production .env changed during the tests"


if __name__ == "__main__":
    unittest.main(verbosity=2)
