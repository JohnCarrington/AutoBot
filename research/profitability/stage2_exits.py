"""Stage 2 experiments: one change each from the approved-rules baseline, on the 11 representative weeks."""
from research.profitability.batch import *
from research.profitability.gates import *
CH = {"hold_to_close": dict(target=0, lock=None), "no_lock": dict(lock=None), "stop_x1.5": "s1.5", "stop_x2": "s2", "stop_x3": "s3", "half_target": "t.5", "double_target": "t2",
      "news_ignored": dict(news=False), "overnight": dict(day_close=None), "all_hours": dict(open_from="00:00", open_until="24:00", friday_last="20:00", day_close=None),
      "london_morning": dict(open_from="07:00", open_until="12:00"), "us_afternoon": dict(open_from="12:00", open_until="17:00"), "opposite_side_control": dict(invert=True),
      "dir_six_d5": dict(direction="six_d5"), "dir_six_h4": dict(direction="six_h4"), "dir_six_h1": dict(direction="six_h1"), "dir_atr": dict(direction="atr")}
BASE = {"EMA_B": (12, 30), "SG": (15, 20)}
def cfg(s, ch):
    if isinstance(ch, str): k = float(ch[1:]); ch = {"stop": BASE[s][0] * k} if ch[0] == "s" else {"target": BASE[s][1] * k}
    return Cfg(source=s, **ch)
if __name__ == "__main__":
    D = Data(); G = gates(D); s = sys.argv[1]
    r, tr = go(D, G, f"{s}_BASE", Cfg(source=s), "weeks"); print(line(r))
    q = lambda k: [round(float(np.quantile([x[k] for x in tr], v)), 1) for v in (.25, .5, .75)]
    print("   mfe quartiles", q("mfe"), "mae", q("mae"), "exits", {w: (sum(x["why"] == w for x in tr), round(sum(x["pips"] for x in tr if x["why"] == w), 1)) for w in {x["why"] for x in tr}}, "mean spread", round(np.mean([x["spread"] for x in tr]), 2))
    for n, ch in CH.items(): print(line(go(D, G, f"{s}_{n}", cfg(s, ch), "weeks")[0]))
