"""Run the real Phase 3 assess() (10bfdf9 sandbox) at a precise time on the reconstructed STP state."""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sb = os.path.join(HERE, "sb", "P3_10bfdf9")
os.environ["REGR_SANDBOX"] = sb; sys.path.insert(0, HERE); import guard  # noqa
sys.path.insert(0, os.path.join(sb, "code")); os.chdir(os.path.join(sb, "code"))
os.environ["AUTOBOT_ENV_FILE"] = os.path.join(sb, "switches.env")
from decimal import Decimal; from types import SimpleNamespace
from config.settings_loader import load_settings; from prices.store import CandleStore
from structure import coherence as sca
import stpstate
s = load_settings(os.path.join(sb, "code/config/settings.toml"), switches_from=os.path.join(sb, "switches.env")).for_pair("GBPUSD")
assert sca.switched_on(s)
store = CandleStore(s.candles.folder, s.candles.compress_after_days)
held = sca.HeldBreaks(s)
CASES = [("09:03:08 slow grind BUY", "2026-12-01T09:03:08Z", "slow grind", "buy", ["13076.1", "13077.7"], []),
         ("09:16:18 EMA pullback BUY", "2026-12-01T09:16:18Z", "EMA pullback", "buy", ["13075.4", "13077.5"], []),
         ("14:00:30 slow grind SELL", "2026-12-01T14:00:30Z", "slow grind", "sell", ["13034.7", "13034.6"], [])]
for name, t, strat, d, prices, _ in CASES:
    now = stpstate.P(t); st = stpstate.state_at(now)
    for label, px in zip(("idea entry (what Phase 3 uses)", "IG fill (executable)"), prices):
        idea = SimpleNamespace(strategy=strat, direction=d, entry_price=Decimal(px), time=now, context={}, steps=[])
        a = sca.assess(s, store, idea, st, now, None, None, held=held.at(now), opposite_open=[])
        print(f"\n### {name} @ {px} [{label}] -> {a.state} {sca.NAMES.get(a.state)} | {a.verdict.upper()}")
        print("   why:", a.why[:600])
        for f in a.findings:
            print(f"   - {f.opportunity[-13:]} {f.trade} {f.status} zone {f.zone[0]}-{f.zone[1]} pos {f.position} -> {f.state or '-'}{('('+f.form+')') if f.form else ''} {('UNVERIFIABLE: '+'; '.join(f.unverifiable)[:300]) if f.unverifiable else ''}")
    # counterfactual: the same with the missing-candle evidence treated as reconciled
    st2 = json.loads(json.dumps(st))
    for o in st2["opportunities"]: o["data_gaps"] = []
    for l in st2["lineages"].values(): l["tests"]["uncertain"] = []
    for label, px in zip(("idea entry", "IG fill"), prices):
        idea = SimpleNamespace(strategy=strat, direction=d, entry_price=Decimal(px), time=now, context={}, steps=[])
        a = sca.assess(s, store, idea, st2, now, None, None, held=held.at(now), opposite_open=[])
        print(f"   COUNTERFACTUAL reconciled, {label} {px}: {a.state} {a.verdict} | {a.why[:260]}")
