"""Research 6, part A: the analyser's trend-end and reversal calls over 2024-2026, scored against what price did next.

Episodes: a run of analyser states in one direction D (emerging trend / trend / possible reversal watching D) from
its first change to the change that ends it. Its extreme X: the furthest chart price in D since the episode began,
up to the end call (known when the call is made).
Each END CALL (the change that ends an episode) is classified by what came next, from the end of the call's candle:
  * CONTINUATION: price goes beyond X by more than ZONE (3 pips, the bot's touch allowance) before it moves SCALE
    (30 pips, possible_reversal.min_trend_move_pips) back from X: the end call was a temporary pullback;
  * REVERSAL: price moves 30 pips back from X first: the trend really ended (a genuine reversal by the bot's own
    trend scale);
  * NEITHER: neither within 24 hours.
Base rate: the same classification from every finished hourly candle inside trend episodes (state trend, X so far),
to show whether an end call knows more than a random moment.
Features known at the call: what ended it (the analyser's reason), the episode's move (start price to X), the
pullback from X, minutes since X, trend type, hourly MACD 35/45/30 histogram tiring (rule 3's test), 5m RSI 3, close
past the 5m 100 EMA, an hourly close past the last confirmed hourly swing the other way (structure break).
Lag: for every genuine REVERSAL, minutes and pips from X to the call. Writes episodes.json."""
import json, os, bisect
from datetime import timedelta
from common import load, states, ukh, last_hour_before, SCALE, ZONE, R

c5, T, e100, rsi, H, HT = load()
S = states()
print(len(c5), "candles;", len(S), "state changes")
TRENDY = ("emerging trend", "trend")


def idx(t):
    return bisect.bisect_left(T, t)


def outcome(i0, D, X, hours=24):
    """From candle index i0 (first candle after the decision), which comes first: beyond X by ZONE, or SCALE back."""
    sg = 1 if D == "up" else -1
    tend = T[i0] + timedelta(hours=hours) if i0 < len(T) else None
    worst = 0.0
    for i in range(i0, len(c5)):
        c = c5[i]
        if c["t"] >= tend: break
        fav = (c["sh"] - X) if D == "up" else (X - c["sl"])            # beyond the old extreme
        back = (X - c["sl"]) if D == "up" else (c["sh"] - X)            # back from the old extreme
        if back >= SCALE and fav > ZONE:
            # both in one candle: open decides which was nearer (rare)
            return ("CONTINUATION" if abs(c["so"] - X) < abs(c["so"] - (X - sg * SCALE)) else "REVERSAL"), c["t"]
        if fav > ZONE: return "CONTINUATION", c["t"]
        if back >= SCALE: return "REVERSAL", c["t"]
    return "NEITHER", None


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


eps = []
cur = None
for k, ch in enumerate(S):
    st, d = ch["state"], ch["direction"]
    t = ch["t"]
    is_dir = st in TRENDY and d in ("up", "down")
    watching = st == "possible reversal"
    if cur and (is_dir and d == cur["D"] or watching):
        if st == "trend": cur["reached_trend"] = True; cur["trend_type"] = ch.get("trend_type") or cur.get("trend_type")
        if watching: cur["watched"] = True
        continue
    if cur and ch["week"] != cur["week"]:
        cur = None                                   # the analyser restarts at each weekly open: no end call across it
    if cur:
        # the episode ends at this change
        i_end = idx(t)                                 # the call's candle
        i0, i1 = cur["i"], min(i_end + 1, len(c5))
        seg = c5[i0:i1]
        D = cur["D"]
        if seg:
            X = max(c["sh"] for c in seg) if D == "up" else min(c["sl"] for c in seg)
            ix = max(range(len(seg)), key=lambda j: seg[j]["sh"] if D == "up" else -seg[j]["sl"]) + i0
            start_px = c5[i0]["so"]
            call_px = c5[i_end]["sc"] if i_end < len(c5) else None
            if call_px is not None and i_end + 1 < len(c5):
                res, t_res = outcome(i_end + 1, D, X)
                sg = 1 if D == "up" else -1
                hf = hourly_feats(c5[i_end]["e"], D, cur["t"])
                e = dict(start=cur["t"].isoformat(), call=t.isoformat(), D=D, reached_trend=cur.get("reached_trend", False),
                         trend_type=cur.get("trend_type"), watched=cur.get("watched", False),
                         ended_by=st, new_dir=d, reason=ch["reason"][:160], move=round((X - start_px) * sg, 1),
                         pullback=round((X - call_px) * sg, 1), min_since_x=round((t - c5[ix]["t"]).total_seconds() / 60),
                         uk=round(ukh(t), 2), year=t.year, rsi=round(rsi[i_end], 1) if rsi[i_end] is not None else None,
                         past_e100=(e100[i_end] is not None and (call_px - e100[i_end]) * sg < 0),
                         result=res, t_result=t_res.isoformat() if t_res else None, X=X, call_px=call_px, **hf)
                eps.append(e)
        cur = None
    if is_dir:
        cur = dict(D=d, t=t, i=idx(t), reached_trend=(st == "trend"), trend_type=ch.get("trend_type"), week=ch["week"])

# base rate: every finished hourly candle inside a "trend" state, X so far
base = []
spans = []
for k, ch in enumerate(S[:-1]):
    if ch["state"] == "trend" and ch["direction"] in ("up", "down"):
        nxt = S[k + 1]["t"] if S[k + 1]["week"] == ch["week"] else ch["t"] + timedelta(days=7)
        spans.append((ch["t"], nxt, ch["direction"], ch["week"]))
for a, b, D, wk in spans:
    ia = idx(a)
    h = a.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    while h < b:
        ib = idx(h)
        if ib >= len(c5) - 1: break
        if c5[ib]["t"] != h or c5[ib - 1]["t"] != h - timedelta(minutes=5):   # market closed (weekend): no decision
            if c5[ib]["t"] - h > timedelta(hours=12): break                     # the week ended: the state ends with it
            h += timedelta(hours=1); continue
        seg = c5[ia:ib]
        if seg:
            X = max(c["sh"] for c in seg) if D == "up" else min(c["sl"] for c in seg)
            res, _ = outcome(ib, D, X)
            sg = 1 if D == "up" else -1
            hf = hourly_feats(h, D, a)
            base.append(dict(t=h.isoformat(), D=D, result=res, pullback=round((X - c5[ib - 1]["sc"]) * sg, 1), year=h.year, **hf))
        h += timedelta(hours=1)
json.dump(dict(episodes=eps, base=base), open(os.path.join(R, "episodes.json"), "w"), indent=0, default=str)
print(len(eps), "episodes;", len(base), "hourly base points")
