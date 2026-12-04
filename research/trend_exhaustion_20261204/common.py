"""Research 6 shared helpers (read-only). Candles via the Research 5 reader (validation store to 17 Nov 2026, the
production copy 18 Nov - 3 Dec); analyser state changes from states_hist.py; the bot's own definitions:
  * trend scale: [possible_reversal] min_trend_move_pips = 30 (the move a trend needs before the analyser will
    consider a reversal); used here to label outcomes, never as a trading threshold;
  * zone allowance: [rejection] near_level_within_pips = 3;
  * hourly swing: rule 1's definition, an hourly high with 2 lower highs each side (a low with 2 higher lows), known
    2 hours later; hourly MACD 35/45/30 (rule 3), 5-minute RSI 3 and 100 EMA as in [indicators]; sell (chart) price."""
import json, os, sys, bisect
from datetime import timedelta
from zoneinfo import ZoneInfo
sys.path.insert(0, "/home/autobot/research/pivot_continuation_20261204")
import data  # noqa
UK = ZoneInfo("Europe/London")
SCALE, ZONE = 30.0, 3.0
R = os.path.dirname(os.path.abspath(__file__))


def ukh(t):
    x = t.astimezone(UK); return x.hour + x.minute / 60


def ema_list(v, n):
    out = [None] * len(v)
    if len(v) < n: return out
    k = 2 / (n + 1); e = sum(v[:n]) / n; out[n - 1] = e
    for i in range(n, len(v)):
        e = e + (v[i] - e) * k; out[i] = e
    return out


def load():
    c5 = data.read("5m")
    T = [c["t"] for c in c5]
    sc = [c["sc"] for c in c5]
    e100 = ema_list(sc, 100)
    # RSI 3, Wilder
    rsi = [None] * len(sc); n = 3
    ch = [sc[i] - sc[i - 1] for i in range(1, len(sc))]
    g = sum(max(d, 0) for d in ch[:n]) / n; l = sum(max(-d, 0) for d in ch[:n]) / n
    for i in range(n, len(ch)):
        g = (g * (n - 1) + max(ch[i], 0)) / n; l = (l * (n - 1) + max(-ch[i], 0)) / n
        rsi[i + 1] = 100.0 if l == 0 else 100 - 100 / (1 + g / l)
    # hourly candles from the 5-minute ones (hour starts at minute 0), finished hours only
    hrs = {}
    for c in c5:
        k = c["t"].replace(minute=0, second=0, microsecond=0)
        h = hrs.get(k)
        if h is None: hrs[k] = dict(t=k, h=c["sh"], l=c["sl"], c=c["sc"], n=1)
        else: h["h"] = max(h["h"], c["sh"]); h["l"] = min(h["l"], c["sl"]); h["c"] = c["sc"]; h["n"] += 1
    H = [hrs[k] for k in sorted(hrs)]
    hc = [h["c"] for h in H]
    f, s = ema_list(hc, 35), ema_list(hc, 45)
    line = [(f[i] - s[i]) if s[i] is not None else None for i in range(len(hc))]
    first = 44; sig = ema_list(line[first:], 30)
    for i, h in enumerate(H):
        j = i - first
        h["hist"] = (line[i] - sig[j]) if j >= 0 and sig[j] is not None else None
    # hourly swings (2 each side), known at the end of the 2nd hour after
    for i, h in enumerate(H):
        h["swing_high"] = 2 <= i < len(H) - 2 and all(H[i]["h"] > H[j]["h"] for j in (i - 2, i - 1, i + 1, i + 2))
        h["swing_low"] = 2 <= i < len(H) - 2 and all(H[i]["l"] < H[j]["l"] for j in (i - 2, i - 1, i + 1, i + 2))
    HT = [h["t"] for h in H]
    return c5, T, e100, rsi, H, HT


def states():
    """State changes: the validation-store run for weeks before 15 Nov 2026, the production-copy run from then."""
    from datetime import datetime
    rows = []
    for p, keep in (("states.jsonl", lambda w: w < "2026-11-15"), ("states_snap.jsonl", lambda w: w >= "2026-11-15")):
        p = os.path.join(R, p)
        if os.path.exists(p):
            rows += [r for r in (json.loads(l) for l in open(p)) if keep(r["week"])]
    for r in rows:
        r["t"] = datetime.fromisoformat(r["time"])
    rows.sort(key=lambda r: r["t"])
    return rows


def last_hour_before(HT, t):
    """Index of the last FINISHED hourly candle at time t (its hour ended at or before t)."""
    i = bisect.bisect_right(HT, t - timedelta(hours=1)) - 1
    return i


def stats(p_sorted):
    p = list(p_sorted); w = [x for x in p if x > 0]; l = [x for x in p if x < 0]
    eq = pk = dd = 0.0
    for x in p:
        eq += x; pk = max(pk, eq); dd = max(dd, pk - eq)
    pf = (sum(w) / -sum(l)) if l else float("inf")
    return dict(n=len(p), w=len(w), l=len(l), wr=round(100 * len(w) / len(p), 1) if p else 0.0, net=round(sum(p), 1),
                pf=round(pf, 2) if l else "inf", dd=round(dd, 1))


def fmt(s):
    return f"n={s['n']:>4} W/L {s['w']:>3}/{s['l']:<3} WR {s['wr']:>5}% net {s['net']:>+8.1f} PF {s['pf']!s:>5} DD {s['dd']:>6.1f}"
