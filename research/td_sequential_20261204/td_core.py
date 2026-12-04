"""Research 6 extension: TD Sequential (Tom DeMark), the standard published rules, nothing tuned. Read-only.

Bars: 15-minute, hourly and 4-hour candles built from the 5-minute chart (sell) prices, UTC buckets (the bot's own
4-hour candles start at 00/04/08/12/16/20 UTC). A bar is known only when it has ended (bucket start + its length);
the decision is the first 5-minute candle starting at or after that moment.

SETUP (nine count). Buy setup: nine consecutive closes each below the close four bars earlier, started by a price
flip (the bar before bar 1 closed above the close four bars before it). Sell setup: the mirror. Completed at bar 9.
Perfected buy setup: the low of bar 8 or 9 at or below the lows of bars 6 and 7 (sell: highs, at or above).
TDST: the buy setup's true high (highest of high or prior close over bars 1-9); sell setup: true low.
COUNTDOWN (thirteen count). Starts with the completed setup (bar 9 can be countdown bar 1). Buy countdown bar:
close at or below the low two bars earlier (sell: close at or above the high two bars earlier); not consecutive.
Bar 13 must also have its low at or below the close of countdown bar 8 (sell: high at or above), otherwise it is
deferred to the next bar that satisfies both. Cancelled when an opposite setup completes, or a close goes beyond
the setup's TDST (buy: close above the true high). Recycled (restarted from the new setup) when a new same-side
setup completes whose true range is at least that of the setup that began the countdown and not more than 1.618
times it (DeMark's recycle rule); otherwise the countdown carries on.
TD risk level: buy, the lowest low of the setup (countdown: of the setup start to bar 13) minus that bar's true
range; sell, the mirror.
Direction: a BUY count (setup or countdown) marks the exhaustion of a DOWN move (bearish exhaustion, the bullish
signal); a SELL count marks the exhaustion of an UP move (bullish exhaustion)."""
import sys, bisect
from datetime import timedelta, datetime, timezone
sys.path.insert(0, "/home/autobot/research/trend_exhaustion_20261204")
from common import load, states, ukh, last_hour_before, stats, fmt, SCALE, ZONE  # noqa

TFS = {"15m": 15, "1h": 60, "4h": 240}


def bars(c5, minutes):
    out = {}
    for c in c5:
        ep = int(c["t"].timestamp()) // (minutes * 60) * (minutes * 60)
        b = out.get(ep)
        if b is None:
            out[ep] = dict(t=datetime.fromtimestamp(ep, tz=timezone.utc), o=c["so"], h=c["sh"], l=c["sl"], c=c["sc"])
        else:
            b["h"] = max(b["h"], c["sh"]); b["l"] = min(b["l"], c["sl"]); b["c"] = c["sc"]
    B = [out[k] for k in sorted(out)]
    for b in B:
        b["known"] = b["t"] + timedelta(minutes=minutes)
    return B


def td(B):
    """Every completed setup (bar 9) and countdown (bar 13), both sides, with what is known at the bar's close."""
    n = len(B)
    C = [b["c"] for b in B]; H = [b["h"] for b in B]; L = [b["l"] for b in B]
    th = lambda j: max(H[j], C[j - 1]) if j > 0 else H[j]
    tl = lambda j: min(L[j], C[j - 1]) if j > 0 else L[j]
    ev = []
    cnt = {"buy": 0, "sell": 0}; start = {"buy": None, "sell": None}
    cd = {"buy": None, "sell": None}
    for i in range(5, n):
        for side in ("buy", "sell"):
            sg = -1 if side == "buy" else 1          # buy setup: closes BELOW the close 4 earlier
            if (C[i] - C[i - 4]) * sg > 0:
                if cnt[side] > 0: cnt[side] += 1
                elif (C[i - 1] - C[i - 5]) * sg < 0: cnt[side] = 1; start[side] = i
            else:
                cnt[side] = 0
        for side in ("buy", "sell"):
            if cnt[side] != 9: continue
            a = i - 8
            hi = max(th(j) for j in range(a, i + 1)); lo = min(tl(j) for j in range(a, i + 1))
            if side == "buy":
                perf = min(L[i], L[i - 1]) <= min(L[i - 2], L[i - 3])
                X = min(L[a:i + 1]); jx = min(range(a, i + 1), key=lambda j: L[j]); risk = X - (th(jx) - tl(jx))
                tdst = hi
            else:
                perf = max(H[i], H[i - 1]) >= max(H[i - 2], H[i - 3])
                X = max(H[a:i + 1]); jx = max(range(a, i + 1), key=lambda j: H[j]); risk = X + (th(jx) - tl(jx))
                tdst = lo
            ev.append(dict(kind="setup9", side=side, i=i, start_i=a, X=X, perfected=perf, risk=risk, tdst=tdst))
            opp = "sell" if side == "buy" else "buy"
            cd[opp] = None                                            # an opposite setup cancels a countdown
            size = hi - lo
            cur = cd[side]
            if cur is None or (cur["size"] <= size <= 1.618 * cur["size"]):
                cd[side] = dict(count=0, c8=None, tdst=tdst, size=size, start_i=a)
        for side in ("buy", "sell"):
            cur = cd[side]
            if cur is None: continue
            if (side == "buy" and C[i] > cur["tdst"]) or (side == "sell" and C[i] < cur["tdst"]):
                cd[side] = None; continue
            ok = C[i] <= L[i - 2] if side == "buy" else C[i] >= H[i - 2]
            if not ok: continue
            if cur["count"] < 12:
                cur["count"] += 1
                if cur["count"] == 8: cur["c8"] = C[i]
            else:
                qual = L[i] <= cur["c8"] if side == "buy" else H[i] >= cur["c8"]
                if qual:
                    a = cur["start_i"]
                    if side == "buy":
                        X = min(L[a:i + 1]); jx = min(range(a, i + 1), key=lambda j: L[j]); risk = X - (th(jx) - tl(jx))
                    else:
                        X = max(H[a:i + 1]); jx = max(range(a, i + 1), key=lambda j: H[j]); risk = X + (th(jx) - tl(jx))
                    ev.append(dict(kind="cd13", side=side, i=i, start_i=a, X=X, perfected=None, risk=risk, tdst=cur["tdst"]))
                    cd[side] = None
    for e in ev:
        e["D"] = "down" if e["side"] == "buy" else "up"
        e["known"] = B[e["i"]]["known"]; e["start"] = B[e["start_i"]]["t"]
    return ev


def outcome(c5, T, i0, D, X, hours=24):
    """Research 6's rule: from candle i0, beyond X by more than ZONE first (CONTINUATION) or SCALE back from X first
    (REVERSAL), else NEITHER within 24 h."""
    if i0 >= len(c5): return "NEITHER", None
    tend = T[i0] + timedelta(hours=hours); sg = 1 if D == "up" else -1
    for i in range(i0, len(c5)):
        c = c5[i]
        if c["t"] >= tend: break
        fav = (c["sh"] - X) if D == "up" else (X - c["sl"])
        back = (X - c["sl"]) if D == "up" else (c["sh"] - X)
        if back >= SCALE and fav > ZONE:
            return ("CONTINUATION" if abs(c["so"] - X) < abs(c["so"] - (X - sg * SCALE)) else "REVERSAL"), c["t"]
        if fav > ZONE: return "CONTINUATION", c["t"]
        if back >= SCALE: return "REVERSAL", c["t"]
    return "NEITHER", None


def decision_index(T, known):
    """First 5-minute candle starting at or after the bar's close; None if the market was shut (no candle within
    5 minutes, e.g. the weekend) - no decision then."""
    i = bisect.bisect_left(T, known)
    if i >= len(T) or T[i] - known > timedelta(minutes=5): return None
    return i
