"""Stage 1 and 2: the approved-rules baselines, the entry-direction test and the six-pair readings."""
from research.profitability.batch import *
def main():
    D = Data(); G = gates(D)
    for s in ("EMA_B", "SG"):
        for w in ("week1", "weeks"):
            r, _ = go(D, G, f"{s}_BASE", Cfg(source=s), w); print(w, line(r))
        print("   ", r["by_period"], r["refused"])
        for g in ("six", "original_pair", "veto:six", "veto:original_pair", "swing", "atr"):
            if g.split(":")[-1] in G: print(line(go(D, G, f"{s}_DIR_{g.replace(':', '_')}", Cfg(source=s, direction=g), "weeks")[0]))
        # does the entry know the direction? mid-price move after every allowed signal, no stop, no target, no position limit
        for tag, g in (("all signals", "none"), ("six agree", "six"), ("six against", None)):
            m = {h: [] for h in (15, 60, 240)}
            for a, b in periods("weeks").values():
                T, bid, ask = D.ticks(a, b + timedelta(3)); mid = (bid + ask) / 2; c = Cfg(source=s, one_at_a_time=False, direction=g or "none")
                for x in run(D, c, a, b, G)[0]:
                    d = 1 if x["side"] == "BUY" else -1; t = datetime.fromisoformat(x["signal"]).timestamp()
                    if g is None and G["six"](t) != -d: continue
                    i = np.searchsorted(T, datetime.fromisoformat(x["opened"]).timestamp())
                    for h in m: j = min(np.searchsorted(T, T[i] + h * 60), len(T) - 1); m[h].append(d * (mid[j] - mid[i]))
            print("    drift", tag, {h: f"{np.mean(v):+.2f} ± {np.std(v) / len(v) ** .5:.2f} (n {len(v)})" for h, v in m.items() if v})
if __name__ == "__main__": main()
