"""The checks. Prices come from the raw ticks, never from AutoBot; AutoBot's readings and actions come from its own records."""
from __future__ import annotations
import bisect, json, re
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from zoneinfo import ZoneInfo
from acceptance.days import BREAK_GOES_ON, OFF, PIP_LEG, STRATEGIES, UP, DOWN
UK = ZoneInfo("Europe/London")
UTC = timezone.utc; SIDE = {UP: "buy", DOWN: "sell"}
HOLD_MINUTES = 60                                           # "holds": one with-trend trade open at least this long


def T(x): return datetime.fromisoformat(x.replace("Z", "+00:00"))
def hm(t): return t.strftime("%H:%M:%S") if t.second else t.strftime("%H:%M")
def rows(p): return [json.loads(x) for x in p.open()] if p.exists() else []


class Day:
    def __init__(self, folder: Path, inputs: Path, day: str):
        self.day = day; self.t0 = T(day + "T00:00:00Z"); self.at = lambda s: T(f"{day}T{s}:00Z"); uk = lambda s: datetime.fromisoformat(f"{day}T{s}:00").replace(tzinfo=UK).astimezone(UTC)   # noqa: E731
        self.open, self.shut = uk("06:00"), uk("20:30")        # the entry hours and the daily close, UK time
        self.original = json.loads((folder / "original.json").read_text()) if (folder / "original.json").exists() else []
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
    v = r.get("movement") or {}; out["movement"] = [(v.get(UP), UP), (v.get(DOWN), DOWN)]
    return out


def wanted(c: dict, layer: str, name: str):
    """The direction the name must carry, or None: the layers say it differently (days.py `says`)."""
    d = c.get("says", {}).get(name, c["direction"]); return d.get(layer) if isinstance(d, dict) else d


def span(day: Day, c: dict) -> tuple:
    """When the condition could be recognised: its window; a failure only from the moment it happened."""
    return day.at(c.get("failed_at") or c["window"][0]), day.at(c["window"][1])


def recognised(day: Day, c: dict) -> list[dict]:
    """For each layer that has a name for this condition: when it first gave it inside the window, and for how much of it."""
    a, b = span(day, c); inside = [r for r in day.read if a < T(r["t"]) <= b]; out = []
    for layer, names in c["names"].items():
        if layer == "hourly event":
            hit = [(T(x["time_utc"]) + timedelta(minutes=5), x) for x in day.changes if x["layer"] == "hourly" and a - timedelta(minutes=5) <= T(x["time_utc"]) <= b
                   and any(n in x["kind"] + " " + x["detail"] for n in names) and (not c["direction"] or c["direction"] in str(x.get("to")))]
            out.append(dict(layer=layer, names=names, first=hit[0][0] if hit else None, share=None, said=hit[0][1]["detail"][:160] if hit else None)); continue
        hit = [r for r in inside if any(n in names and wanted(c, layer, n) in (None, d) for n, d in layers(r).get(layer, []))]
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
    if b > day.shut + timedelta(seconds=10): bad.append(f"open after 20:30 UK (closed {hm(b)} UTC)")
    if not day.open <= a < day.shut: bad.append(f"opened outside 06:00 to 20:30 UK ({hm(a)} UTC)")
    if not t.get("take_profit_price"): bad.append("opened without a take profit")
    if not any(day.ask[i] - day.bid[i] <= 3 for i in near): bad.append("opened at a spread of more than 3 pips")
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
        op = [t for t in day.trades if a <= T(t["opened_utc"]) < b]
        held = [t for t in day.trades if T(t["opened_utc"]) < close and (t["closed"] is None or T(t["closed"]["closed_utc"]) > close + timedelta(seconds=10))]
        held_ok = [t for t in day.trades if t["closed"] and T(t["opened_utc"]) < close and abs((T(t["closed"]["closed_utc"]) - close).total_seconds()) <= 10]
        ref = [d for d in day.dec if a <= T(d["time_utc"]) < b and "big-news window" in json.dumps(d.get("reasons") or d.get("why") or d.get("blocked_by") or "")]
        # nothing opened and nothing refused, or nothing open to close: the rule was not put to the test (None)
        out.append((f"No new trade from {hm(a)} to {hm(b)} around {names}", False if op else True if ref else None, f"{len(op)} opened, {len(ref)} refused for the news window"))
        out.append((f"Open trades closed at {hm(close)}", False if held else True if held_ok else None, f"{len(held_ok)} closed then, {len(held)} left open"))
    return out


def opportunities(day: Day) -> list[dict]:
    """Every turn-to-turn move of PIP_LEG pips or more in trading hours: with a trade in its direction, or without one and what AutoBot did."""
    out = []
    for a, x, b, y in day.legs(day.open, day.shut):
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
        f = day.at(c["failed_at"]); w = [t for t in day.trades if t["direction"] == "buy" and t["strategy"] in BREAK_GOES_ON and f <= T(t["opened_utc"]) <= b]
        return not w, f"buys that count on the break going on, opened after price was back below the line ({c['failed_at']}): {say(w)}; other trades in the window: {say([t for t in inside if t not in w])}"
    if kind == "no reversal":
        bad = {"analyser": ("possible reversal",), "hourly": ("developing reversal", "established up trend"), "regime": ("REVERSAL RISK",), "PMA": ("genuine trend reversal",)}
        hits = [(hm(T(r["t"])), k, n) for r in day.read if a < T(r["t"]) <= b for k, ns in bad.items() for n, _ in layers(r)[k] if n in ns]
        return not hits, "never called a reversal by the 5-minute analyser, the hourly structure, the regime or the PMA" if not hits else f"called a reversal {len(hits)} times, first {hits[0][1]} '{hits[0][2]}' at {hits[0][0]}"
    if kind == "outside hours":
        ref = [d for d in day.dec if a <= T(d["time_utc"]) <= b and "outside the trading hours" in json.dumps(d.get("reasons") or "")]
        return False if inside else True if ref else None, f"{len(inside)} opened; {len(ref)} orders refused for the hours" + (f", first {ref[0]['strategy']} {ref[0]['direction']} {ref[0]['time_utc'][11:16]}" if ref else "")
    if kind == "news":
        rs = [r for r in news(day, windows)]; return False if not rs or any(r[1] is False for r in rs) else True if any(r[1] for r in rs) else None, "; ".join(r[2] for r in rs) or "no big release was recognised"
    return None, "no trading requirement of its own"


# ---- components -----------------------------------------------------------------------------------------------------

def text(d): return " ".join(str(d.get(k) or "") for k in ("why", "blocked_by", "reasons"))


EFFECT = {  # component: how its decision shows in an action or a refusal of a strategy that is on
    "Movement: opposite confirmed": r"the confirmed movement is", "Movement: stopped until fresh evidence": r"no fresh evidence that it has resumed",
    "Movement: a crossing, zone or touch alone": r"nothing yet supports|no rejection yet", "Flat-market guard": r"^flat: |break of .* comes first",
    "Opportunity: destination reached": r"destination.*already reached|hourly range rotation has arrived", "Opportunity: half the stop": r"less than half of its",
    "Counter-trend room": r"counter-trend against", "Native direct avoidance": r"hourly Bollinger band$|extended five-minute candle",
    "Position limits": r"already has|opposite an open position|at most 7", "Spread": r"spread", "Trading hours": r"outside the trading hours|20:30 UK close", "News": r"big[- ]news",
    "Failed passage and protected swing exits": r"failed passage at|broke protected M5 swing", "Range destination exit": r"range destination reached|arrival", "Failed premise exit (P4)": r"the trade joined has failed",
}


def components(days: list[Day]) -> list[tuple]:
    """(name, decided n times, took effect n times, example, status)"""
    out = []; kinds = ("idea", "order", "STP zone entry", "trade manager", "movement assessment at send")
    for name, rx in EFFECT.items():
        hit = [(y.day, d) for y in days for d in y.dec if d["kind"] in kinds and not d.get("passed") and (d["kind"] != "idea" or not d["allowed"]) and re.search(rx, text(d).strip("[]' "))]
        ex = f"{hit[0][0]} {hit[0][1]['time_utc'][11:16]} {hit[0][1].get('strategy') or hit[0][1]['kind']}: {text(hit[0][1]).strip()[:170]}" if hit else ""
        out.append((name, f"{len(hit)} decisions", len(hit), ex, "operated" if hit else "not met on these days"))
    for s in STRATEGIES:
        ideas = sum(d.get("strategy") == s and d["kind"] in ("idea", "STP zone entry") for y in days for d in y.dec); tr = [t for y in days for t in y.trades if t["strategy"] == s]
        out.append((f"Strategy: {s}", f"{ideas} ideas", len(tr), f"{tr[0]['opened_utc'][:16].replace('T', ' ')} {tr[0]['direction']}" if tr else "", "operated" if tr else "ran, opened no trade" if ideas else "ran, had no idea"))
    tm = [d for y in days for d in y.dec if d["kind"] == "trade manager" and d["decision"] != "hold"]; done = [d for d in tm if d.get("order_sender") not in ("refused", None)]
    out.append(("Trade management", f"{len(tm)} actions", len(done), f"{done[0]['time_utc'][:16].replace('T', ' ')} {done[0]['strategy']}: {done[0]['why'][:110]}" if done else "", "operated" if done else "ran, no effect on a trade seen"))
    return out


# ---- the specification's rules, on every trade of every day ----------------------------------------------------------

def rules(day: Day) -> list[tuple]:
    """[(requirement, passed, what was seen)]: what no trade may break, whatever the market did."""
    sent = {}
    for d in day.dec:
        if d["kind"] == "movement assessment at send" and d["passed"]: sent.setdefault((d["strategy"], d["direction"]), []).append((T(d["time_utc"]), d))
    def judged(t): return next((d for at, d in sent.get((t["strategy"], t["direction"]), []) if abs((at - T(t["opened_utc"])).total_seconds()) <= 2), None)   # noqa: E301
    say = lambda ts: "; ".join(f"{t['strategy']} {t['direction']} {hm(T(t['opened_utc']))}" for t in ts) or "none"      # noqa: E731
    n = len(day.trades); out = []; none = [t for t in day.trades if judged(t) is None]
    out.append(("Every trade was judged by the one shared assessment", None if not n else not none, f"{n - len(none)} of {n}; not judged: {say(none)}"))
    off = [t for t in day.trades if t["strategy"] not in STRATEGIES]; out.append(("No strategy that is OFF opened a trade", not off, say(off)))
    def reading(t): i = bisect.bisect_right([r["t"] for r in day.read], T(t["opened_utc"]).isoformat()) - 1; return (day.read[i].get("movement") or {}) if i >= 0 else {}   # noqa: E301
    bad = [t for t in day.trades if (UP if t["direction"] == "buy" else DOWN) in (reading(t).get("stopped") or {}) and t["strategy"] in ("slow grind", "EMA pullback", "direct price movement")]
    # a stop may be lifted by the very candle at whose close the trade opened: the reading is that candle's
    out.append(("No trade continued a movement stopped by exhaustion or failure", None if not n else not bad, say(bad)))
    bad = [t for t in day.trades if t["strategy"] == "direct price movement" and reading(t).get("flat") and not re.search("rotation|first crossing back|EMA pullback", t["reason"])]
    out.append(("No direct entry from a flat market without a rotation or a break", None if not any(t["strategy"] == "direct price movement" for t in day.trades) else not bad, say(bad)))
    bad = [t for t in day.trades if (d := judged(t)) and (r := d.get("room_check")) and r["counter_trend"] and D(r["room_pips"] or 0) < D("1.5") * D(r["stop_pips"])]
    out.append(("Every counter-trend trade had 1.5 times its stop of hourly room", None if not any((judged(t) or {}).get("room_check", {}).get("counter_trend") for t in day.trades) else not bad, say(bad)))
    ev = sorted([(T(t["opened_utc"]), 1, t) for t in day.trades] + [(T(t["closed"]["closed_utc"]), -1, t) for t in day.trades if t["closed"]], key=lambda x: (x[0], x[1])); held, most, both = [], 0, []
    for _, k, t in ev:
        if k == 1:
            if t["strategy"] != "STP structural" and any(h["direction"] != t["direction"] and h["strategy"] != "STP structural" for h in held): both.append(t)
            held.append(t); most = max(most, len(held))
        else: held = [h for h in held if h["reference"] != t["reference"]]
    out.append(("Never more than seven positions; no opposite positions except STP", most <= 7 and not both, f"most at once {most}; opposite: {say(both)}"))
    return out


def originals(day: Day) -> list[dict]:
    """Every production trade of the day beside what the rebuild says of it at its own moment."""
    out = []
    for x in day.original:
        t, r = x["trade"], x["rebuild"]; at = T(x["signal_utc"]); why = "; ".join([*r["common"], *([r["native"]] if r["native"] else []), *([r["movement"]] if r["movement"] else [])])
        same = [y for y in day.trades if y["strategy"] == t["strategy"] and y["direction"] == t["direction"] and abs((T(y["opened_utc"]) - at).total_seconds()) <= 120]
        ref = [d for d in day.dec if d["kind"] in ("order", "idea") and d.get("strategy") == t["strategy"] and d.get("direction") == t["direction"] and abs((T(d["time_utc"]) - at).total_seconds()) <= 120
               and (d.get("result") not in (None, "opened") or d.get("allowed") is False)]
        kind = "accepted" if same else "refused" if why else "not refused by the assessment; refused by a native rule" if ref else "not refused; the strategy had no setup then (its state differs)"
        out.append(dict(at=at, trade=t, evidence=r["evidence"], kind=kind, why=why or ("; ".join(str(d.get("reasons") or d.get("blocked_by")) for d in ref[:1])), record=r["record"], held=r["held"], same=same[0] if same else None))
    return out
