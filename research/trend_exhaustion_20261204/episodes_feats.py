"""hourly_feats from episodes.py (shared)."""
from common import load, last_hour_before
c5, T, e100, rsi, H, HT = load()


def hourly_feats(t, D, since):
    i = last_hour_before(HT, t)
    out = dict(tiring=None, hist=None, struct_break=None)
    if i < 1 or H[i]["hist"] is None or H[i - 1]["hist"] is None: return out
    h, hp = H[i]["hist"], H[i - 1]["hist"]
    sg = 1 if D == "up" else -1
    # rule 3 as built (COUNTER_TREND_HOURLY_CONFIRMED): past zero only after being on the trend's side since the state began
    was_on_side = any(H[j]["hist"] is not None and H[j]["hist"] * sg > 0 for j in range(max(0, last_hour_before(HT, since)), i))
    crossed = h * sg < 0 and was_on_side
    shrinking = h * sg > 0 and abs(h) < abs(hp)
    out["tiring"] = bool(crossed or shrinking)
    out["hist"] = round(h * sg * 1.0, 2)
    # structure: the last hourly swing the other way (low for an up trend) confirmed by t (2 hours after), close past it
    j = i - 2
    while j >= 2 and not (H[j]["swing_low"] if D == "up" else H[j]["swing_high"]): j -= 1
    if j >= 2:
        lvl = H[j]["l"] if D == "up" else H[j]["h"]
        out["struct_break"] = (H[i]["c"] < lvl) if D == "up" else (H[i]["c"] > lvl)
    return out


