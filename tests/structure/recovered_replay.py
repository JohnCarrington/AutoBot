"""Phase 3 WP-0: Phase 2's offline lifecycle replay (tests/stp/lifecycle_replay.py) on the FINAL RECOVERED candles of
the Saturday 28 Nov recovery: the 18:29 fixture (tests/stp/fixtures/lifecycle_20261127_1830) with the six candle files
the recovery changed (tests/structure/fixtures/recovered_20261127_1830/candles, byte-identical to Phase 2's
saturday_20261128/recovered_fixture_candles at 347b2b6), and STP's plans computed on the post-fill store at every
re-plan the replay makes (plans_recovered.json.gz). The price service was down 27 Nov 12:01:58-12:20, as it was.
Reproduces the Saturday maintenance's "recovered" run: events sha256 bec0ca46fe6c73ae... (replay_saturday.txt)."""

from __future__ import annotations

import gzip
import json
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

UTC = timezone.utc
HERE = Path(__file__).resolve().parent / "fixtures" / "recovered_20261127_1830"
BASE = Path(__file__).resolve().parents[1] / "stp" / "fixtures" / "lifecycle_20261127_1830"
END = datetime(2026, 11, 27, 18, 30, tzinfo=UTC)
DOWN = (datetime(2026, 11, 27, 12, 1, 58, tzinfo=UTC), datetime(2026, 11, 27, 12, 20, tzinfo=UTC))
SATURDAY_RECOVERED_EVENTS_SHA256_PREFIX = "bec0ca46fe6c73ae"


def fixture_dir() -> Path:
    d = Path(tempfile.mkdtemp(prefix="p3-recovered-"))
    shutil.copytree(BASE, d, dirs_exist_ok=True)
    shutil.copytree(HERE / "candles", d / "candles", dirs_exist_ok=True)
    return d


def run(folder: Path, end: datetime = END) -> dict:
    """The replay; returns snapshots, events, the fixture store and the settings it ran with."""
    from tests.stp import lifecycle_replay as R
    from tests.technical.test_planner import FakePlan
    plans = json.loads(gzip.decompress((HERE / "plans_recovered.json.gz").read_bytes()))["plans"]

    class Computed:
        def __init__(self):
            self.p = R.plans()               # production's recorded analysis times (the tracker runs at them)

        def __call__(self, settings: Any, st: Any, now: datetime, *a: Any, trade: str | None = None) -> Any:
            k = now.strftime("%Y-%m-%dT%H:%M:%SZ")
            if k not in plans or trade not in plans[k]:
                raise AssertionError(f"no computed plan for {trade} at {k}")
            return FakePlan(json.loads(json.dumps(plans[k][trade])))
    fix = fixture_dir()
    old, saved = R.use_fixtures(fix), R.RecordedPlanner
    R.RecordedPlanner = Computed
    try:
        s = R.settings(folder)
        store = R.fixture_store()
        r = R.replay(s, end, store=store, down=DOWN)
    finally:
        R.RecordedPlanner = saved
        R.use_fixtures(old)
    return r | {"settings": s, "store": store}
