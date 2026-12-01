"""Every Phase 3 refusal in a replay's decisions: re-assessed on the same reconstructed STP state with the missing-candle
evidence treated as reconciled (counterfactual only, to separate data restriction from structure)."""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sb = os.path.join(HERE, "sb", "P3_10bfdf9")
os.environ["REGR_SANDBOX"] = sb; sys.path.insert(0, HERE); import guard  # noqa
sys.path.insert(0, os.path.join(sb, "code")); os.chdir(os.path.join(sb, "code"))
os.environ["AUTOBOT_ENV_FILE"] = os.path.join(sb, "switches.env")
from decimal import Decimal; from types import SimpleNamespace
from config.settings_loader import load_settings; from prices.store import CandleStore
from structure import coherence as sca
import stpstate, collections
s = load_settings(os.path.join(sb, "code/config/settings.toml"), switches_from=os.path.join(sb, "switches.env")).for_pair("GBPUSD")
store = CandleStore(s.candles.folder, s.candles.compress_after_days); held = sca.HeldBreaks(s)
rows = [json.loads(l) for l in open(os.path.join(sb, "root/data/records/GBPUSD/paper/decisions.jsonl"))]
C = collections.Counter(); out = []
for r in rows:
    if r["kind"] not in (sca.REFUSED, sca.ASSESSED, sca.UNKNOWN_KIND):
        continue
    now = stpstate.P(r["time_utc"]); st = stpstate.state_at(now)
    idea = SimpleNamespace(strategy=r["strategy"], direction=r["direction"], entry_price=Decimal(r["entry_price"]), time=now, context={}, steps=[])
    a = sca.assess(s, store, idea, st, now, None, None, held=held.at(now), opposite_open=[])
    st2 = json.loads(json.dumps(st))
    for o in st2["opportunities"]: o["data_gaps"] = []
    for l in st2["lineages"].values(): l["tests"]["uncertain"] = []; l["tests"]["review_hours"] = []
    b = sca.assess(s, store, idea, st2, now, None, None, held=held.at(now), opposite_open=[])
    forms = sorted({f.form for f in a.findings if f.state == "S4" and f.form})
    C[(a.verdict, b.verdict)] += 1
    out.append({"time": r["time_utc"], "strategy": r["strategy"], "direction": r["direction"], "entry": r["entry_price"],
                "as_built": f"{a.state} {a.verdict}", "forms": forms, "reconciled": f"{b.state} {b.verdict}"})
json.dump(out, open(os.path.join(HERE, "sca_refusals_" + sys.argv[1] + ".json"), "w"), indent=1)
for x in out:
    if x["as_built"] != x["reconciled"]:
        print(x["time"][5:16], x["strategy"][:16], x["direction"], x["entry"], "|", x["as_built"], x["forms"], "-> reconciled:", x["reconciled"])
print(dict(C))
