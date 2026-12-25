"""EMA pullback B with the six-pair reading as its new baseline: one further change at a time, on the 11 weeks and the 3 months."""
from research.profitability.stage2_exits import *
SIX = {"plain": {}, "hold_to_close": dict(target=0, lock=None), "double_target": dict(target=60), "half_target": dict(target=15), "stop_x1.5": dict(stop=18), "stop_x2": dict(stop=24), "us_afternoon": CH["us_afternoon"],
       "london_morning": CH["london_morning"], "swing_too": dict(direction="six+swing"), "atr_too": dict(direction="six+atr"), "h1_too": dict(direction="six+h1")}
if __name__ == "__main__":
    D = Data(); G = gates(D)
    for k, o in (("swing", "swing"), ("atr", "atr"), ("h1", "six_h1")): G["six+" + k] = (lambda t, o=o: G["six"](t) if G["six"](t) == G[o](t) else 0)
    for n, ch in SIX.items():
        for w in ("weeks", "months"): print(w, line(go(D, G, f"EMA_B_SIX_{n}", Cfg(source="EMA_B", **{"direction": "six"} | ch), w)[0]))
