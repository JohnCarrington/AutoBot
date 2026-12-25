"""Stage 3: the representative month of each year. Carried: the baselines, everything above zero before the extra pip in stage 2, and the currency readings."""
from research.profitability.stage2_exits import *
CARRY = {"EMA_B": ["opposite_side_control", "us_afternoon"], "SG": ["stop_x1.5", "us_afternoon", "dir_six_h1", "opposite_side_control"]}
if __name__ == "__main__":
    D = Data(); G = gates(D); s, which = sys.argv[1], sys.argv[2]
    print(line(go(D, G, f"{s}_BASE", Cfg(source=s), which)[0]))
    for n in CARRY[s]: r = go(D, G, f"{s}_{n}", cfg(s, CH[n]), which)[0]; print(line(r), r["by_period"] if len(r["by_period"]) < 5 else "")
    for g in ("six", "original_pair", "veto:six", "veto:original_pair"): print(line(go(D, G, f"{s}_DIR_{g.replace(':', '_')}", Cfg(source=s, direction=g), which)[0]))
