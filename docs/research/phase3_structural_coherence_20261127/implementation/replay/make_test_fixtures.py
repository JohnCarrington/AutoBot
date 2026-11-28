"""Phase 3 WP-0: the test fixtures for the functional replays (tests/functional/test_structural_coherence_days_*.py).
Read only on copies; writes only into tests/structure/fixtures/. Run from the implementation worktree:
    .venv/bin/python docs/research/phase3_structural_coherence_20261127/implementation/replay/make_test_fixtures.py \
        <post-fill candle store copy .../GBPUSD> <production recommendations.jsonl copy>

  recovered_20261127_1830/candles/GBPUSD/<tf>/<day>.csv
      the candle files of tests/stp/fixtures/lifecycle_20261127_1830 that the Saturday 28 Nov recovery changed, as the
      post-fill store has them up to the fixture file's own last row (Phase 2's make_recovered_fixture.py method: only
      IG's recovered candles and the bigger candles rebuilt from them change; nothing later than 18:29 is added)
  recovered_20261127_1830/plans_recovered.json.gz
      STP's own plans (planner.assess.plan_at, unchanged) computed on the post-fill store at every re-plan the Phase 2
      replay makes on the recovered candles to 27 Nov 18:30 (the Saturday maintenance method, computed_planner.py)
  stp_single_tracker_20261117_25.jsonl
      production's STP journal (recommendations.jsonl) up to 25 Nov 09:15, the single tracker's lifecycle, from which
      the tests rebuild STP's state before the opportunity tracker started
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
UTC = timezone.utc
POST, REC = Path(sys.argv[1]), Path(sys.argv[2])
FIX = ROOT / "tests" / "stp" / "fixtures" / "lifecycle_20261127_1830"
OUT = ROOT / "tests" / "structure" / "fixtures"
RECOV = OUT / "recovered_20261127_1830"


def overlay() -> list[str]:
    changed = []
    for f in sorted((FIX / "candles" / "GBPUSD").rglob("*.csv")):
        rel = f.relative_to(FIX / "candles" / "GBPUSD")
        if rel.name == "gaps.csv":
            continue
        a = list(csv.DictReader(open(f)))
        hdr = open(f).readline().strip().split(",")
        last = max(r["start_utc"] for r in a)
        b = [r for r in csv.DictReader(open(POST / rel)) if r["start_utc"] <= last]
        pre = {r["start_utc"]: r for r in a}
        assert all(k in {r["start_utc"] for r in b} for k in pre), rel
        if [r for r in b if r["start_utc"] not in pre or r != pre[r["start_utc"]]]:
            buf = io.StringIO()
            w = csv.DictWriter(buf, fieldnames=hdr, lineterminator="\n")
            w.writeheader()
            for r in b:
                w.writerow(r)
            dst = RECOV / "candles" / "GBPUSD" / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(buf.getvalue())
            changed.append(str(rel))
    return changed


def computed_plans() -> dict:
    from planner.assess import plan_at
    from prices.store import CandleStore
    from tests.stp import lifecycle_replay as R
    from tests.technical.test_planner import FakePlan
    KEEP = ("trade", "dominant_direction", "condition", "opportunity", "expected_movement", "entry_zone",
            "reference_entry", "reachability", "selection_reason", "destinations", "invalidation", "observations",
            "direction_evidence", "condition_evidence", "alternative", "market_data_utc", "no_recommendation",
            "destination_reached", "relation_to_h4", "condition_unclassified", "fresh", "as_of_utc", "threshold_misses",
            "warming_up", "h4_last_swing")
    post = CandleStore(POST, 10**6, warn=lambda m: None)
    got: dict = {}
    fix = Path(tempfile.mkdtemp(prefix="p3-recov-fix-"))
    shutil.copytree(FIX, fix, dirs_exist_ok=True)
    shutil.copytree(RECOV / "candles", fix / "candles", dirs_exist_ok=True)
    old = R.use_fixtures(fix)
    ps = R.settings(Path(tempfile.mkdtemp(prefix="p3-plan-")))

    class Computed:
        def __init__(self):
            self.p = R.plans()

        def __call__(self, settings, st, now, *a, trade=None):
            p = plan_at(ps, post, now, None, trade=trade).as_dict()
            keep = {k: p.get(k) for k in KEEP}
            keep["structure"] = {"levels": [{"name": m.get("name"), "price": m.get("price")}
                                            for m in ((p.get("structure") or {}).get("levels") or [])]}
            keep = json.loads(json.dumps(keep, default=str))
            got.setdefault(now.strftime("%Y-%m-%dT%H:%M:%SZ"), {})[trade] = keep
            return FakePlan(keep)
    saved = R.RecordedPlanner
    R.RecordedPlanner = Computed
    try:
        s = R.settings(Path(tempfile.mkdtemp(prefix="p3-run-")))
        R.replay(s, datetime(2026, 11, 27, 18, 30, tzinfo=UTC), store=R.fixture_store(), ideas=R.trades(),
                 down=(datetime(2026, 11, 27, 12, 1, 58, tzinfo=UTC), datetime(2026, 11, 27, 12, 20, tzinfo=UTC)))
    finally:
        R.RecordedPlanner = saved
        R.use_fixtures(old)
    return got


def main() -> None:
    RECOV.mkdir(parents=True, exist_ok=True)
    print("candle files changed by the recovery:", overlay())
    plans = computed_plans()
    (RECOV / "plans_recovered.json.gz").write_bytes(gzip.compress(json.dumps({"plans": plans}, sort_keys=True).encode(),
                                                                  mtime=0))
    print("plans computed at", len(plans), "re-plan times")
    lines = [x for x in REC.read_text().splitlines() if json.loads(x)["time_utc"] < "2026-11-25T09:15:03Z"]
    (OUT / "stp_single_tracker_20261117_25.jsonl").write_text("\n".join(lines) + "\n")
    print("single-tracker journal lines:", len(lines))


if __name__ == "__main__":
    main()
