"""Review R5: compare the real-engine replays written by r5_engine_replay.py (OUT/<tag>.json)."""
import json
import sys
from collections import Counter
from pathlib import Path

O = Path(sys.argv[1])
L = []


def load(t):
    return json.loads((O / f"{t}.json").read_text())


def strip(rows):
    """Remove the SCA's own decision lines, and its steps line and context inside trade records (where it adds them)."""
    out = []
    for r in rows:
        if str(r.get("kind", "")).startswith("structure "):
            continue
        r = dict(r)
        if "steps" in r:
            r["steps"] = [s for s in r["steps"] if not str(s).startswith("structure:")]
        r.pop("structure", None)
        if isinstance(r.get("recovery"), dict) and "steps" in r["recovery"]:
            r["recovery"] = dict(r["recovery"], steps=[s for s in r["recovery"]["steps"] if not str(s).startswith("structure:")])
        out.append(r)
    return out


for gate in ("gateoff", "gateon"):
    base, off, on = load(f"base_{gate}"), load(f"p3_off_{gate}"), load(f"p3_on_{gate}")
    L.append(f"## STP authorisation {'ON' if gate == 'gateon' else 'OFF'}\n")
    same = {k: base[k] == off[k] for k in ("decisions", "orders", "trades")}
    L.append(f"- 695cfed vs Phase 3 with STRUCTURAL_COHERENCE off: identical decisions / orders / trades = {same} "
             f"({len(base['decisions'])} / {len(base['orders'])} / {len(base['trades'])} lines)")
    d = on["decisions"]
    # layer order for every idea that reached _place: STP gate -> entry filters -> SCA -> order
    bad, n = [], 0
    for i, r in enumerate(d):
        if r["kind"] != "order":
            continue
        n += 1
        j = i - 1
        layers = []
        while j >= 0 and d[j]["kind"] not in ("order", "idea") and d[j].get("strategy") == r.get("strategy"):
            layers.append(d[j]["kind"]); j -= 1
        layers = layers[::-1]
        res = r["result"]
        sca = [k for k in layers if k.startswith("structure ")]
        if res in ("STP refused", "entry filter refused"):
            ok = not sca                                   # the SCA never runs after an earlier refusal
        elif res == "structure: watch and wait":
            ok = sca == ["structure refused"]
        else:                                              # opened / safety refused: the SCA permitted first
            ok = len(sca) == 1 and sca[0] in ("structure assessed", "structure unknown")
        if gate == "gateon" and r.get("strategy") in ("Bollinger bounce", "Bollinger bounce 5m", "level reversal") and res != "STP refused":
            ok = ok and layers[:1] == ["STP authorised"]
        if not ok:
            bad.append((r["time_utc"], r.get("strategy"), res, layers))
    L.append(f"- every one of {n} orders has its layers in order (gate, entry filters, SCA, order sender); exceptions: {bad[:5]}")
    refused = [r for r in d if r["kind"] == "structure refused"]
    L.append(f"- Watch & Wait refusals: {len(refused)}, all S4: {all(r['state'] == 'S4' for r in refused)}; by strategy "
             f"{dict(Counter(r['strategy'] for r in refused))}")
    sends = [r for r in on["orders"] if r.get("event") == "sending"]
    opened = [r for r in d if r["kind"] == "order" and r["result"] == "opened"]
    L.append(f"- order sender: {len(sends)} 'sending' rows, {len(opened)} opened; a refusal never reaches it (sending rows = "
             f"ideas that passed the SCA and the safety rules: {len(sends) == len(opened)})")
    sigs = [r.get("signal") for r in sends if r.get("signal")]
    L.append(f"- rule 11: {len(sigs)} signal keys sent, all distinct: {len(sigs) == len(set(sigs))}")
    so, sf = strip(on["decisions"]), off["decisions"]
    k = next((i for i, (a, b) in enumerate(zip(so, sf)) if a != b), min(len(so), len(sf)))
    first_ref = next((r["time_utc"] for r in refused), None)
    L.append(f"- with the SCA's own lines removed, the ON journal equals the OFF journal up to line {k} of {len(sf)}; first "
             f"difference at {sf[k]['time_utc'] if k < len(sf) else '-'}; first structure refusal at {first_ref}")
    if k < len(sf):
        L.append(f"  - OFF line: {json.dumps(sf[k])[:220]}\n  - ON line:  {json.dumps(so[k])[:220]}")
    L.append("")
(O / "R5_comparison.md").write_text("\n".join(L) + "\n")
print("\n".join(L))
