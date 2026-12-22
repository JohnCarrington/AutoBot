"""The checks. Prices come from the raw ticks, never from AutoBot; AutoBot's readings and actions come from its own records."""
from __future__ import annotations
import bisect, json, re
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from acceptance.days import NEWS_CLOSE_EXEMPT, NEWS_OPENS_EXEMPT, PIP_LEG, STRATEGIES, UP, DOWN
UTC = timezone.utc; SIDE = {UP: "buy", DOWN: "sell"}
HOLD_MINUTES = 60                                           # "holds": one with-trend trade open at least this long


def T(x): return datetime.fromisoformat(x.replace("Z", "+00:00"))
def hm(t): return t.strftime("%H:%M:%S") if t.second else t.strftime("%H:%M")
def rows(p): return [json.loads(x) for x in p.open()] if p.exists() else []


class Day:
    def __init__(self, folder: Path, inputs: Path, day: str):
        self.day = day; self.t0 = T(day + "T00:00:00Z"); self.at = lambda s: T(f"{day}T{s}:00Z")
        k = [x.split(",") for x in (inputs / f"data/ticks/GBPUSD/{day}.csv").open()]; k.sort(key=lambda r: int(r[0]))
        self.ms = [int(r[0]) for r in k]; self.bid = [D(r[1]) for r in k]; self.ask = [D(r[2]) for r in k]
        self.read = rows(folder / "readings.jsonl"); self.dec = rows(folder / "decisions.jsonl"); self.changes = rows(folder / "context_changes.jsonl")
        tr = rows(folder / "trades.jsonl"); self.opened = {t["reference"]: t for t in tr if t["event"] == "opened"}; self.closed = {t["reference"]: t for t in tr if t["event"] == "closed"}
        self.trades = [dict(t, **{"closed": self.closed.get(r)}) for r, t in self.opened.items()]
        self.result = (folder / "result.txt").read_text()

    def ticks(self, a, b):
        i, j = bisect.bisect_left(self.ms, int(a.timestamp() * 1000)), bisect.bisect_right(self.ms, int(b.timestamp() * 1000))
        return range(i, j)

    def t(self, i): return datetime.fromtimestamp(self.ms[i] / 1000, UTC)

    def legs(self, a, b):
        """Turns of PIP_LEG pips or more, mid price: [(start, from, end, to)], as the day descriptions were made."""
        r = self.ticks(a, b); mid = lambda i: (self.bid[i] + self.ask[i]) / 2; hi = lo = r[0]; way = 0; piv = []
        for i in r:
            m = mid(i)
            if way >= 0 and m > mid(hi): hi = i
            if way <= 0 and m < mid(lo): lo = i
            if way >= 0 and mid(hi) - m >= PIP_LEG and hi >= (lo if way == 0 else 0): piv.append(hi); way = -1; lo = i
            elif way <= 0 and m - mid(lo) >= PIP_LEG and lo >= (hi if way == 0 else 0): piv.append(lo); way = 1; hi = i
        piv.append(hi if way > 0 else lo)
        return [(self.t(x), mid(x), self.t(y), mid(y)) for x, y in zip(piv, piv[1:]) if abs(mid(x) - mid(y)) >= PIP_LEG]


# ---- what AutoBot read ---------------------------------------------------------------------------------------------

def layers(r) -> dict:
    """AutoBot's own words at one candle, per layer: [(name, direction)]."""
    c, p = r.get("context") or {}, r.get("pma") or {}; m5, h, g, h4 = (c.get(k) or {} for k in ("m5", "hourly", "regime", "h4"))
    d4 = {"BULLISH": UP, "BEARISH": DOWN}.get(h4.get("direction")); st = m5.get("state")
    out = {"analyser": [(f"trend ({m5.get('trend_type')})" if st == "trend" else st, m5.get("direction"))], "hourly": [(h.get("state"), h.get("direction"))],
           "regime": [(g.get("regime"), g.get("direction"))], "4-hour": [(h4.get("condition"), d4)]}
    out["PMA"] = [(q.get("category"), q.get("direction") or q.get("developing_against") and {UP: DOWN, DOWN: UP}.get(q["developing_against"]))
                  for q in (p.get(k) or {} for k in ("materialising", "immediate", "hourly", "prevailing")) if q.get("category")]
    return out


def recognised(day: Day, c: dict) -> list[dict]:
    """For each layer that has a name for this condition: when it first gave it inside the window, and for how much of it."""
    a, b = (day.at(x) for x in c["window"]); inside = [r for r in day.read if a < T(r["t"]) <= b]; out = []
    for layer, names in c["names"].items():
        if layer == "hourly event":
            hit = [(T(x["time_utc"]) + timedelta(minutes=5), x) for x in day.changes if x["layer"] == "hourly" and a - timedelta(minutes=5) <= T(x["time_utc"]) <= b
                   and any(n in x["kind"] + " " + x["detail"] for n in names) and (not c["direction"] or c["direction"] in str(x.get("to")))]
            out.append(dict(layer=layer, names=names, first=hit[0][0] if hit else None, share=None, said=hit[0][1]["detail"][:160] if hit else None)); continue
        hit = [r for r in inside if any(n in names and (c["direction"] is None or d == c["direction"] or layer in c.get("any_direction", ())) for n, d in layers(r).get(layer, []))]
        out.append(dict(layer=layer, names=names, first=T(hit[0]["t"]) if hit else None, share=round(100 * len(hit) / max(1, len(inside))), said=None))
    return out


def timeline(day: Day) -> list[tuple]:
    out, last = [], None
    for r in day.read:
        l = layers(r); now = (l["regime"][0], l["hourly"][0], l["analyser"][0], l["4-hour"][0])
        if now[:2] + now[3:] != (last or ())[:2] + (last or ())[3:]: out.append((T(r["t"]), now))
        last = now
    return out


def share(day: Day, layer: str) -> list[tuple]:
    n = {}
    for r in day.read:
        for x in layers(r)[layer][:1]: n[x] = n.get(x, 0) + 1
    return sorted(((round(100 * v / max(1, len(day.read))), k) for k, v in n.items()), key=lambda x: -x[0])


# ---- trades, checked against the raw ticks --------------------------------------------------------------------------

def check_trade(day: Day, t: dict) -> list[str]:
    """What is wrong with this trade's handling: an empty list when nothing is."""
    bad = []; sell = t["direction"] == "sell"; a = T(t["opened_utc"]); c = t["closed"]
    if c is None: return ["never closed"]
    b = T(c["closed_utc"]); near = day.ticks(a - timedelta(seconds=2), a + timedelta(seconds=2)); price = D(t["open_price"]); side = day.bid if sell else day.ask; other = day.ask if sell else day.bid
    if not any(abs(side[i] - price) <= D("0.1") for i in near): bad.append(f"entry {price} is not a {'bid' if sell else 'offer'} on the ticks at that time")
    if not t.get("stop_price"): bad.append("opened without a stop")
    else:
        stop = D(t["stop_price"]); steps = [(a, stop)]
        for m in c.get("stop_moves") or []:
            lv = D(m["level"])
            if (lv > steps[-1][1]) if sell else (lv < steps[-1][1]): bad.append(f"stop moved away from the price at {hm(T(m['time_utc']))} ({steps[-1][1]} to {lv})")
            steps.append((T(m["time_utc"]), lv))
        tp = D(t["take_profit_price"]) if t.get("take_profit_price") else None; k = 0
        r = day.ticks(a + timedelta(seconds=1), b - timedelta(seconds=2))
        for i in r:
            if i + 1 in r and day.ms[i + 1] // 1000 == day.ms[i] // 1000: continue   # paper orders look once a second, at its last price
            x = day.t(i)
            while k + 1 < len(steps) and steps[k + 1][0] + timedelta(seconds=1) <= x: k += 1
            if (other[i] >= steps[k][1]) if sell else (other[i] <= steps[k][1]): bad.append(f"price passed the stop {steps[k][1]} at {hm(x)} and the trade stayed open until {hm(b)}"); break
            if tp is not None and ((other[i] <= tp) if sell else (other[i] >= tp)): bad.append(f"price reached the take profit {tp} at {hm(x)} and the trade stayed open until {hm(b)}"); break
    if not c.get("half_close"):
        want = (price - D(c["close_price"])) * (1 if sell else -1)
        if abs(want - D(c["pips"])) > D("0.15"): bad.append(f"pips {c['pips']} do not match its prices ({want})")
    if b > day.at("20:30") + timedelta(seconds=10): bad.append(f"open after 20:30 (closed {hm(b)})")
    if not day.at("06:00") <= a < day.at("20:30"): bad.append(f"opened outside 06:00 to 20:30 ({hm(a)})")
    return bad


def refused_actions(day: Day) -> list[dict]:
    """Instructions of the trade manager that the order sender did not carry out."""
    return [d for d in day.dec if d["kind"] == "trade manager" and (d.get("order_sender") == "refused" or d.get("decision") == "close not done")]


def full_pips(day: Day, t: dict) -> D | None:
    """A trade whose half close was refused, at its full size to the end (paper books count the refused half as done)."""
    c = t["closed"]
    if not c or not c.get("half_close") or not any(d["reference"] == t["reference"] and d["decision"] == "half close" for d in refused_actions(day)): return None
    return (D(t["open_price"]) - D(c["close_price"])) * (1 if t["direction"] == "sell" else -1)


def news(day: Day, windows: list) -> list[tuple]:
    """[(requirement, passed, what was seen)] for the big releases of the day."""
    out = []; seen = set()
    for w in windows:
        a, b, close = w.no_new_trades_from, w.no_new_trades_until, w.close_open_trades_at
        if (a, b) in seen: continue
        seen.add((a, b)); names = ", ".join(x.event for x in windows if x.release_utc == w.release_utc)
        op = [t for t in day.trades if a <= T(t["opened_utc"]) < b and t["strategy"] not in NEWS_OPENS_EXEMPT]
        held = [t for t in day.trades if t["strategy"] not in NEWS_CLOSE_EXEMPT and T(t["opened_utc"]) < close and (t["closed"] is None or T(t["closed"]["closed_utc"]) > close + timedelta(seconds=10))]
        held_ok = [t for t in day.trades if t["strategy"] not in NEWS_CLOSE_EXEMPT and t["closed"] and T(t["opened_utc"]) < close and abs((T(t["closed"]["closed_utc"]) - close).total_seconds()) <= 10]
        ref = [d for d in day.dec if a <= T(d["time_utc"]) < b and "big-news window" in json.dumps(d.get("reasons") or d.get("why") or d.get("blocked_by") or "")]
        out.append((f"No new trade from {hm(a)} to {hm(b)} around {names} (strategies exempt by design aside)", not op, f"{len(op)} opened, {len(ref)} refused for the news window"))
        out.append((f"Open trades closed at {hm(close)} (exempt strategies aside)", not held, f"{len(held_ok)} closed then, {len(held)} left open"))
    return out


def opportunities(day: Day) -> list[dict]:
    """Every turn-to-turn move of PIP_LEG pips or more in trading hours: traded, or missed and what AutoBot did about it."""
    out = []
    for a, x, b, y in day.legs(day.at("06:00"), day.at("20:30")):
        way = "buy" if y > x else "sell"
        got = [t for t in day.trades if t["direction"] == way and T(t["opened_utc"]) < b and (t["closed"] is None or T(t["closed"]["closed_utc"]) > a)]
        why = {}
        if not got:
            for d in day.dec:
                if not a <= T(d["time_utc"]) <= b or d.get("direction") != way or d.get("strategy") not in STRATEGIES: continue
                r = d.get("blocked_by") if d["kind"] == "idea" and not d["allowed"] else "; ".join(d.get("reasons") or []) if d["kind"] == "order" and d["result"] != "opened" else d.get("why") if d["kind"] == "tick strategy signal not taken" else None
                if r: k = (d["strategy"], re.sub(r"\d+(\.\d+)?", "#", r)[:60]); why.setdefault(k, [0, r]); why[k][0] += 1
        out.append(dict(start=a, end=b, low=x, high=y, pips=abs(y - x), way=way, trades=got, refused=[(k[0], n, r) for k, (n, r) in sorted(why.items(), key=lambda z: -z[1][0])]))
    return out


def condition_trade(day: Day, c: dict, windows: list) -> tuple[bool | None, str]:
    a, b = (day.at(x) for x in c["window"]); way = SIDE.get(c["direction"]); kind = c["trade"]
    inside = [t for t in day.trades if a <= T(t["opened_utc"]) <= b]; say = lambda ts: ", ".join(f"{t['strategy']} {t['direction']} {hm(T(t['opened_utc']))} ({D((t['closed'] or {}).get('pips') or 0):+.1f})" for t in ts) or "none"
    if kind in ("enter", "enter and hold"):
        w = [t for t in inside if t["direction"] == way]
        if kind == "enter": return bool(w), f"{way} trades opened in the window: {say(w)}"
        held = [t for t in w if t["closed"] and (T(t["closed"]["closed_utc"]) - T(t["opened_utc"])).total_seconds() >= 60 * HOLD_MINUTES]
        return bool(held), f"{way} trades opened: {say(w)}. Held {HOLD_MINUTES} minutes or more: {say(held)}"
    if kind == "range":
        lo, hi = (D(x) for x in c["box"]); mid = (lo + hi) / 2; w = [t for t in inside if t["strategy"] == "range trade"]
        good = [t for t in w if (D(t["open_price"]) > mid) == (t["direction"] == "sell")]
        return bool(w) and len(good) == len(w), f"range trades: {say(w)}; {len(good)} of {len(w)} on the correct side of the range's middle ({mid})"
    if kind == "failed breakout":
        f = day.at(c["failed_at"]); w = [t for t in day.trades if t["direction"] == "buy" and f <= T(t["opened_utc"]) <= b]
        return not w, f"buys opened after price was back below the line ({c['failed_at']}): {say(w)}; other trades in the window: {say([t for t in inside if t not in w])}"
    if kind == "no reversal":
        bad = {"hourly": ("developing reversal", "established up trend"), "regime": ("REVERSAL RISK",), "PMA": ("genuine trend reversal",)}
        hits = [(hm(T(r["t"])), k, n) for r in day.read if a < T(r["t"]) <= b for k, ns in bad.items() for n, _ in layers(r)[k] if n in ns]
        return not hits, "never called a reversal by the hourly structure, the regime or the PMA" if not hits else f"called a reversal {len(hits)} times, first {hits[0][1]} '{hits[0][2]}' at {hits[0][0]}"
    if kind == "news":
        rs = [r for r in news(day, windows)]; return bool(rs) and all(r[1] for r in rs), "; ".join(r[2] for r in rs) or "no big release was recognised"
    return None, "no trading requirement of its own"


# ---- components -----------------------------------------------------------------------------------------------------

def text(d): return " ".join(str(d.get(k) or "") for k in ("why", "blocked_by", "reasons"))


EFFECT = {  # component: how its decision shows in an action or a refusal of a strategy that is on
    "5-minute analyser": r"analyser's state|strong push|emerging[- ]trend ladder|emerging ladder|5-minute state",
    "Hourly structure and market regime": r"^regime |regime RANGING|structure: (arrival|rejection|invalidation)|AT BARRIER",
    "4-hour reading": r"4-hour|H4 ",
    "PMA": r"PMA_VALIDATION|PMA (contradicted|unresolved|supported)|movement: PMA",
    "News calendar": r"big[- ]news",
    "Safety rules": r"at most 1|opposite an open position|spread|already has",
    "Trading hours": r"outside the trading hours|20:30 UK close|Momentum close \(18:00",
    "Structural reward-to-risk refusal": r"R:R",
}


def components(days: list[Day]) -> list[tuple]:
    """(name, decided n times, took effect n times, example, status)"""
    out = []; on = lambda d: d.get("strategy") in STRATEGIES
    read = {"5-minute analyser": "analyser", "Hourly structure and market regime": "regime", "4-hour reading": "4-hour", "PMA": "PMA"}
    for name, rx in EFFECT.items():
        hit = [(y.day, d) for y in days for d in y.dec if on(d) and d["kind"] in ("idea", "order", "tick strategy signal not taken", "trade manager") and (d["kind"] != "idea" or not d["allowed"]) and re.search(rx, text(d))]
        if name in read:
            n = 0
            for y in days:
                seq = [layers(r)[read[name]][:1] for r in y.read]; n += sum(p != q for p, q in zip(seq, seq[1:]))
            made = f"{n} changes of reading"
        else: n = len(hit); made = f"{n} decisions"
        ex = ""
        if hit:
            z = text(hit[0][1]).strip(); at = max(0, re.search(rx, z).start() - 50); ex = f"{hit[0][0]} {hit[0][1]['time_utc'][11:16]} {hit[0][1]['strategy']}: {'...' if at else ''}{z[at:at + 170]}"
        out.append((name, made, len(hit), ex, "operated" if n and hit else "ran, no effect on a trade seen"))
    for s in STRATEGIES:
        ideas = sum(d.get("strategy") == s and d["kind"] in ("idea", "tick strategy signal") for y in days for d in y.dec); tr = [t for y in days for t in y.trades if t["strategy"] == s]
        out.append((f"Strategy: {s}", f"{ideas} ideas or signals", len(tr), f"{tr[0]['opened_utc'][:16].replace('T', ' ')} {tr[0]['direction']}" if tr else "", "operated" if tr else "ran, opened no trade" if ideas else "ran, had no idea"))
    pl = [d for y in days for d in y.dec if d["kind"] == "STP zone entry" and d.get("event") == "published"]; st = [t for y in days for t in y.trades if t["strategy"] == "STP structural"]
    out.append(("STP planner", f"{len(pl)} recommendations read", len(st), pl[0]["why"][:130] if pl else "", "operated" if pl and st else "ran, no effect on a trade seen"))
    tm = [d for y in days for d in y.dec if d["kind"] == "trade manager" and d["decision"] != "hold"]; done = [d for d in tm if d.get("order_sender") not in ("refused", None)]
    out.append(("Trade management", f"{len(tm)} actions", len(done), f"{done[0]['time_utc'][:16].replace('T', ' ')} {done[0]['strategy']}: {done[0]['why'][:110]}" if done else "", "operated" if done else "ran, no effect on a trade seen"))
    return out
