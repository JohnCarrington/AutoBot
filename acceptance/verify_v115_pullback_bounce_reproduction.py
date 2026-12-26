"""Read-only test/build compatibility gate for the frozen v1.15 replay candidate.

No IG connection, no service changes, no credentials printed. This is a
configuration and input verification, not authorization to deploy.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--manifest", type=Path, required=True)
p.add_argument("--code", type=Path, required=True)
p.add_argument("--settings", type=Path, required=True)
p.add_argument("--env", type=Path, required=True)
p.add_argument("--period-a-inputs", type=Path)
p.add_argument("--period-b-inputs", type=Path)
a = p.parse_args()
m = json.loads(a.manifest.read_text())
bad = []
def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()
def compare(root, expected, label):
    for name, sha in expected.items():
        file = root / name
        if not file.is_file() or digest(file) != sha:
            bad.append(f"{label}: {name}: missing or different")
    print(f"{label}: checked {len(expected)} files")

code = a.code.resolve()
compare(code, m["source_sha256"], "source")
# Do not import code if it failed the integrity check.
if bad:
    print("\n".join(bad))
    raise SystemExit(1)
sys.path.insert(0, str(code))
from config.settings_loader import load_settings
try:
    settings = load_settings(a.settings, switches_from=a.env).as_dict()
except Exception:
    # A validation exception could contain an input value. Keep it private.
    print("Configuration invalid or unreadable; review locally.")
    raise SystemExit(1)
settings[".env switches"].pop("trading", None)  # only deliberate live/paper difference
keys = {f"{s}.{k}": hashlib.sha256(json.dumps(v, sort_keys=True, default=str).encode()).hexdigest()
        for s, items in settings.items() for k, v in items.items()}
expected = m["effective_configuration_sha256"]
for k in sorted(keys.keys() | expected.keys()):
    if keys.get(k) != expected.get(k):
        bad.append("effective configuration differs: " + k)
print(f"effective configuration: checked {len(expected)} values (TRADING mode excluded)")
for name, root in (("period_a", a.period_a_inputs), ("period_b", a.period_b_inputs)):
    if root is not None:
        compare(root.resolve(), m["archives"][name]["files"], name)
    else:
        print(f"{name}: archive not checked (input root not supplied)")
if bad:
    print("\n".join(bad))
    raise SystemExit(1)
print("MATCH: supplied code/configuration and any supplied archives match the replay manifest.")
print("Not a live execution or current running service verification.")
