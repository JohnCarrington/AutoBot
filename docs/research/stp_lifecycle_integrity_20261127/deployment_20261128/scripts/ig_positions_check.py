"""One-off read-only IG check (owner-authorised 28 Nov, price service stopped). GETs only; logs out in finally."""
import json, sys, types
from pathlib import Path
sys.path.insert(0, "/opt/autobot")
from config.settings_loader import load_or_exit
from ig.client import IGClient
from ig.secrets import ENV_PATH, load_credentials
from orders.ig_records import IGRecordsCheck
out = Path(sys.argv[1])
s = load_or_exit().for_pair("GBPUSD")
s2 = types.SimpleNamespace(orders=types.SimpleNamespace(folder=str(out)), market=s.market)
alerts = types.SimpleNamespace(info=lambda m: print("ALERT(not sent):", m), problem=lambda *a: print("PROBLEM(not sent):", a))
c = IGClient(s.ig, load_credentials(ENV_PATH))
try:
    c.connect()
    IGRecordsCheck(s2, c, alerts, threaded=False)._run({"from_utc": "2026-11-27T16:00:00Z", "to_utc": "2026-11-28T13:30:00Z", "deal_ids": []},
                                                         "2026-11-27T16:00:00", "2026-11-28T13:30:00")
finally:
    print("logout confirmed:", c.logout())
r = json.loads((out / "ig_check_result.json").read_text())
print("open_positions:", r["open_positions"]); print("funds:", r["funds"])
print("activities:", len(r["activity"]) if isinstance(r["activity"], list) else r["activity"],
      "transactions:", len(r["transactions"]) if isinstance(r["transactions"], list) else r["transactions"])
