"""Parity: pma.watcher.LatestSwingWatch (native AutoBot port) against the FROZEN research watcher earlier_watch.py
(sha256 8b7f9292...), run unchanged on the same price streams. Research only."""
from __future__ import annotations

import hashlib
import random
import sys
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import earlier_watch as EW  # noqa: E402  (FROZEN)
from pma import watcher as W  # noqa: E402

T0 = datetime(2026, 12, 14, 8, tzinfo=timezone.utc)


def frozen(direction, since, bars, k):
    leg = SimpleNamespace(direction=direction, invalidated=False, protected=None, extreme=None,
                          origin=SimpleNamespace(pivot=None, known=since, price=None))
    frames = {"5m": SimpleNamespace(leg=leg), "1h": SimpleNamespace(leg=None), "4h": SimpleNamespace(leg=None)}
    return EW.Tracker(SimpleNamespace(ctx=SimpleNamespace(frames=frames)), SimpleNamespace(b={"5m": bars, "1h": [],
                                                                                            "4h": []}),
                      "pivot", k, "m5close", None)


def stream(seed, n=700):
    rnd = random.Random(seed)
    p, out = D("1.27000"), []
    for i in range(n):
        ticks = []
        for j in range(rnd.randint(0, 6)):
            p += D(rnd.randint(-8, 8)) / 10000
            ticks.append((T0 + timedelta(minutes=5 * i, seconds=1 + 40 * j), p))
        out.append(ticks)
    return out


class Parity(unittest.TestCase):
    def test_frozen_file_unchanged(self):
        self.assertEqual(hashlib.sha256((HERE / "earlier_watch.py").read_bytes()).hexdigest(),
                         W.FROZEN_WATCHER_SHA256)
        self.assertEqual(W.K, EW.K)

    def test_same_episodes(self):
        for seed in range(6):
            for direction in ("up", "down"):
                for k in W.K:
                    since = T0 + timedelta(minutes=5 * (seed * 7))
                    fb, nb = [], []
                    f, n = frozen(direction, since, fb, k), W.LatestSwingWatch(direction, since, nb, k)
                    last = D("1.27")
                    for i, ticks in enumerate(stream(seed)):
                        start, end = T0 + timedelta(minutes=5 * i), T0 + timedelta(minutes=5 * (i + 1))
                        for t, p in ticks:
                            f.observe(t, p)
                            n.observe(t, p)
                        ps = [p for _, p in ticks] or [last]
                        last = ps[-1]
                        bar = (start, end, max(ps), min(ps))
                        fb.append(bar)
                        nb.append(bar)
                        if not ticks:
                            f.observe(end, last)
                            n.observe(end, last)
                        f.m5_close(end, last)
                        n.m5_close(end, last)
                    key = lambda e: (e["opened"], e["open_price"], e["ref"], e.get("held_at"), e["resolved"],  # noqa
                                     e["how"])
                    self.assertEqual([key(e) for e in f.closed], [key(e) for e in n.closed], (seed, direction, k))
                    self.assertTrue(len(n.closed) > 0)
                    fo = f.open.get("5m")
                    self.assertEqual(None if fo is None else (fo["opened"], fo["held_at"]),
                                     None if n.open is None else (n.open["opened"], n.open["held_at"]))


if __name__ == "__main__":
    unittest.main()
