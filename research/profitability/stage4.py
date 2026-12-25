"""Stage 4: January 2024 to September 2026 for the one rule that passed stages 2 and 3, beside its own steps. `fresh` leaves out every period used to pick it."""
from research.profitability.stage2_exits import *
if __name__ == "__main__":
    D = Data(); G = gates(D); G["six+h1"] = lambda t: G["six"](t) if G["six"](t) == G["six_h1"](t) else 0
    used = list(periods("weeks").values()) + list(periods("months").values())
    for n, g in (("EMA_B_BASE", "none"), ("EMA_B_DIR_six", "six"), ("EMA_B_SIX_h1_too", "six+h1"), ("EMA_B_opposite", None)):
        r, tr = go(D, G, n, Cfg(source="EMA_B", direction=g) if g else Cfg(source="EMA_B", invert=True), "years"); print(line(r))
        fresh = [x for x in tr if not any(a.isoformat() <= x["opened"][:10] < b.isoformat() for a, b in used)]
        for tag, z in [("fresh periods only", fresh)] + [(y, [x for x in tr if x["opened"][:4] == y]) for y in ("2024", "2025", "2026")]: s = stats(z); print("     ", tag, {k: s.get(k) for k in ("trades", "won", "net", "net_1pip", "per_trade", "pf", "max_dd", "t")})
