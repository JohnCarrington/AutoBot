"""ATR x8 and the original swing on real ticks, January 2024 to September 2026 (all of it seen by earlier studies), one continuous run each.
A trade belongs to the year it closed in."""
from research.profitability.trend import *
from research.profitability.gates import swing_steps
import sys
A, B = date(2024, 1, 1), date(2026, 10, 1)
def variants(D, G, x="8"):
    z = np.load(STUDY / f"data/atr_x{x}.npz"); atr = list(zip(z["t"].tolist(), z["d"].tolist())); sw = lambda s: list(zip(G[s].at, G[s].v)); day = ("00:00", "20:30")
    yield "ATR8_DAY_BASE", atr, day, None
    yield "ATR8_DAY_six", atr, day, G["six"]
    yield "ATR8_DAY_original_pair", atr, day, G["original_pair"]
    yield "ATR8_HELD_BASE", atr, None, None
    yield "ATR8_HELD_six", atr, None, G["six"]
    yield "ATR8_HELD_original_pair", atr, None, G["original_pair"]
    yield "SWING_BASE", sw("swing"), None, None
    yield "SWING_original_pair", sw("swing_original_pair"), None, None
    s6 = swing_steps(D.hour, G["six"]); yield "SWING_six", list(zip(s6.at, s6.v)), None, None
def main(a=A, b=B, tag="2024-2026"):
    D = Data(); G = gates(D)
    for n, f, day, g in variants(D, G):
        tr, op = follow(D, f, a, b, day, g); report(n, tag, [{"period": x["closed"][:4]} | x for x in tr], [op] if op else [])
if __name__ == "__main__": main()
