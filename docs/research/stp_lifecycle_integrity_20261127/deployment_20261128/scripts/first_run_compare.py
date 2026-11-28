"""Offline: one tracker run (make_keeper(...).run(now)) on COPIES of the pre-start state, with the code in cwd."""
import sys, shutil, json, tempfile
from pathlib import Path
from datetime import datetime, timezone
sys.path.insert(0, ".")
state, levels, candles, out, now = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]), sys.argv[5]
from tests.stp.harness import live_settings, Over
from prices.store import CandleStore
from planner.opportunities import make_keeper
if out.exists(): shutil.rmtree(out)
out.mkdir(parents=True)
s = Over(live_settings(out / "s", stp_opportunities=True, stp_bidirectional=True, stp_authorises_entries=False), out)
shutil.copytree(state / "planner", out / "planner"); shutil.copytree(levels, out / "levels")
for d in ("orders", "records", "trade_manager", "trading"): shutil.copytree(state / d, out / d)
if len(sys.argv) > 6: shutil.copy(sys.argv[6], out / "planner" / "GBPUSD" / "lineage_map.json")
shutil.copytree(candles, out / "candles" / "GBPUSD")
store = CandleStore(str(out / "candles" / "GBPUSD"), 10**6, warn=lambda m: None)
pre = (out / "planner" / "GBPUSD" / "recommendations.jsonl").stat().st_size
make_keeper(s, store).run(datetime.fromisoformat(now.replace("Z", "+00:00")).astimezone(timezone.utc))
with open(out / "planner" / "GBPUSD" / "recommendations.jsonl") as f:
    f.seek(pre); new = [json.loads(l) for l in f]
for r in new:
    print(r.get("time_utc"), "|", r.get("event"), "|", r.get("id"), "|", str(r.get("why") or r.get("status") or "")[:200])
c = json.load(open(out / "planner" / "GBPUSD" / "current.json"))
print("LIVE:", [(o["id"], o.get("status"), o.get("lineage")) for o in c.get("opportunities") or []])
