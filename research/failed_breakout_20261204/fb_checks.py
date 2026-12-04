"""Research 7 robustness check on the previous-day high/low (PDHL) reclaim result: bootstrap against the SHAM control
(identical trades at structural levels shifted 15-35 pips), matched on direction; 10,000 draws of as many trades as
PDHL had. Also: how many of the 84 variant rows (7 families x 12) are positive by chance."""
import json, os, random
R = os.path.dirname(os.path.abspath(__file__))
rows = json.load(open(os.path.join(R, "trades.json")))["rows"]
OUT = []; say = lambda *a: OUT.append(" ".join(str(x) for x in a))
say("PDHL reclaim trades against matched SHAM draws (10,000 draws, matched on BUY/SELL)")
pos = 0; tot = 0
for en in ("E1", "E2"):
    for sk in ("SS", "LR"):
        for ek in ("TP20", "TRAIL", "EOD"):
            sel = lambda fam: [r for r in rows if r["fam"] == fam and r["entry"] == en and r["stop_kind"] == sk and r["exit_kind"] == ek]
            p, s = sel("PDHL"), sel("SHAM")
            pool = {d: [r["p"] for r in s if r["side"] == d] for d in ("BUY", "SELL")}
            net = sum(r["p"] for r in p); rnd = random.Random(3); hits = 0; nets = []
            for _ in range(10000):
                t = sum(rnd.choice(pool[r["side"]]) for r in p); nets.append(t); hits += t >= net
            nets.sort()
            say(f"  {en} {sk:<2} {ek:<5} PDHL n={len(p):>3} net {net:+7.1f} | sham draws median {nets[5000]:+7.1f}, 95th {nets[9500]:+7.1f}; share >= PDHL {100 * hits / 10000:.1f}%")
for fam in ("TURN", "PDHL", "ASIA", "LON", "R2S2", "RN00", "SHAM"):
    for en in ("E1", "E2"):
        for sk in ("SS", "LR"):
            for ek in ("TP20", "TRAIL", "EOD"):
                tot += 1; pos += sum(r["p"] for r in rows if r["fam"] == fam and r["entry"] == en and r["stop_kind"] == sk and r["exit_kind"] == ek) > 0
say(f"positive rows: {pos} of {tot} (family x entry x stop x exit)")
open(os.path.join(R, "fb_checks_output.txt"), "w").write("\n".join(OUT) + "\n")
print("\n".join(OUT))
