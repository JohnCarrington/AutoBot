"""Review R5 evidence driver. Step 1, on the Phase 3 tree: `prepare OUT` writes the recovered fixture and STP's
snapshots (Phase 2's replay on the recovered candles). Step 2, on any tree from 695cfed (tests/structure/engine_replay.py
copied there if absent): `run OUT TAG STRUCTURE(on|off|absent) GATE(on|off)` replays 22 Nov 22:00 to 27 Nov 18:25
through the real engine and writes OUT/TAG.json. Offline, paper, IG never contacted."""
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, ".")
OUT = Path(sys.argv[2])
if sys.argv[1] == "prepare":
    from tests.structure import recovered_replay as RR
    OUT.mkdir(parents=True, exist_ok=True)
    r = RR.run(Path(tempfile.mkdtemp(prefix="r5-stp-")))
    fix = RR.fixture_dir()
    shutil.copytree(fix, OUT / "fixture", dirs_exist_ok=True)
    (OUT / "snapshots.json").write_text(json.dumps(r["snapshots"]))
    print("snapshots", len(r["snapshots"]))
else:
    from tests.structure import engine_replay as E
    tag, st, gate = sys.argv[3], sys.argv[4], sys.argv[5] == "on"
    structure = None if st == "absent" else st == "on"
    snaps = json.loads((OUT / "snapshots.json").read_text())
    r = E.run(OUT / "fixture", snaps, Path(tempfile.mkdtemp(prefix=f"r5-{tag}-")), structure, gate)
    (OUT / f"{tag}.json").write_text(json.dumps(r["records"], default=str))
    d = r["records"]["decisions"]
    from collections import Counter
    print(tag, "decisions", len(d), Counter(x["kind"] for x in d if x["kind"] in ("idea", "order", "STP refused", "STP authorised", "entry filter refused") or x["kind"].startswith("structure")),
          Counter(x.get("result") for x in d if x["kind"] == "order"))
