"""Research simulator for native triggers on recorded GBP/USD ticks. Every rule that can affect a trade is a named field of Cfg; there is no
other rule. £1 a pip. Prices in pips. Fills: first real quote at least one second after a decision; a stop at the first quote at or past it (that
quote's price); a target at its own price; buys open at the offer and close at the bid, sells the reverse."""
import json
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
U, UK = timezone.utc, ZoneInfo("Europe/London")
HOME = Path.home(); STUDY = HOME / "research/profitability_20261225"; TICKS = HOME / "research/multipair_history_20261225/ticks/GBPUSD"
SRC = {"SG": 0, "EMA_A": 1, "EMA_B": 2}

@dataclass(frozen=True)
class Cfg:
    source: str = "SG"
    stop: float | None = None          # pips; None: the strategy's own
    target: float | None = None        # pips; None: own (including its big-news-day 100); 0: no target
    lock: tuple | None | str = "own"   # (arm at, close at), None: no lock, "own"
    open_from: str = "06:00"           # UK, new trades
    open_until: str = "20:30"
    friday_last: str = "20:00"         # UK, no new trade from here on a Friday
    day_close: str | None = "20:30"    # UK close of the day of opening; None: held until exit or Friday's day_close/20:30
    news: bool = True                  # no entry 15 min before to 30 after a big release; close 15 min before
    past_trigger: float | None = 2.0   # most pips past the trigger at the fill
    spread_max: float | None = 3.0
    one_at_a_time: bool = True
    direction: str = "none"            # name of a direction rule in `gates`; an unsupported trade is refused
    invert: bool = False               # control only: the opposite side

class Data:
    def __init__(self):
        z = np.load(STUDY / "data/inputs.npz"); self.z = {k: z[k] for k in z.files}
        self.trig, self.hour, self.five = self.z["trig"], self.z["hour"], self.z["five"]
        self.news = [(a, n) for a, n in json.loads((STUDY / "data/news.json").read_text())]; self.nt = np.array([a for a, _ in self.news])
        self.key = None
    def ticks(self, a, b):
        """Ticks from date a up to, not including, date b (UTC), as seconds and pips."""
        if self.key != (a, b):
            ms = [int(datetime(x.year, x.month, x.day, tzinfo=U).timestamp() * 1000) for x in (a, b)]; parts = []; m = date(a.year, a.month, 1)
            while m < b:
                f = TICKS / f"{m:%Y%m}.npy"
                if f.exists():
                    x = np.load(f, mmap_mode="r"); i, j = np.searchsorted(x[:, 0], ms); parts.append(np.array(x[i:j]))
                m = date(m.year + m.month // 12, m.month % 12 + 1, 1)
            x = np.concatenate(parts); x = x[x[:, 2] >= x[:, 1]]
            self.t, self.bid, self.ask, self.key = x[:, 0] / 1000, x[:, 1] / 10, x[:, 2] / 10, (a, b)
        return self.t, self.bid, self.ask

def uk(t): return datetime.fromtimestamp(t, UK)
def at_uk(d, hm): return datetime.combine(d, time(*map(int, hm.split(":"))), UK).timestamp()

def deadline(D, c, t):
    """(seconds, why) at which the clock closes a trade opened at t."""
    d = uk(t).date(); fri = d + timedelta((4 - d.weekday()) % 7)
    end = (at_uk(d, c.day_close), "END_OF_DAY") if c.day_close else (at_uk(fri, "20:30"), "WEEKEND")
    if c.news:
        k = np.searchsorted(D.nt, t, "right")
        if k < len(D.nt) and D.nt[k] - 900 < end[0]: end = (D.nt[k] - 900, "NEWS")
    return end

def exit_(T, px, d, i, entry, stop, target, lock, end):
    """(exit tick, price before slippage, why). px: the side the trade closes on."""
    j = int(np.searchsorted(T, end[0] + 1)); j = min(j, len(T) - 1); w = d * (px[i + 1:j + 1] - entry); best = (j, px[j], end[1])
    def first(m): k = int(np.argmax(m)); return k if len(m) and m[k] else None
    k = first(w <= -stop + 1e-9)
    if k is not None and i + 1 + k <= best[0]: best = (i + 1 + k, px[i + 1 + k], "STOP")
    if target:
        k = first(w >= target - 1e-9)
        if k is not None and i + 1 + k < best[0]: best = (i + 1 + k, entry + d * target, "TARGET")
    if lock:
        a = first(w >= lock[0] - 1e-9)
        if a is not None:
            k = first(w[a + 1:] <= lock[1] + 1e-9)
            if k is not None:
                q = int(np.searchsorted(T, T[i + 1 + a + 1 + k] + 1))
                if q < best[0]: best = (q, px[q], "PROFIT_LOCK")
    return best

def run(D, c, a, b, gates=None):
    """Closed trades and refusals for triggers from date a to b (not included). `gates[c.direction](t)` -> +1, -1 or 0 (unknown or mixed)."""
    T, bid, ask = D.ticks(a, b + timedelta(3)); lo, hi = (datetime(x.year, x.month, x.day, tzinfo=U).timestamp() for x in (a, b))
    out, no, busy = [], {}, -1.0
    def refuse(w): no[w] = no.get(w, 0) + 1
    for t, src, d, trg, stop, tgt, la, lb in D.trig[(D.trig[:, 0] >= lo) & (D.trig[:, 0] < hi) & (D.trig[:, 1] == SRC[c.source])]:
        i = int(np.searchsorted(T, t + 1)); d = int(d)
        if i >= len(T) or T[i] - t > 3600: refuse("NO QUOTE"); continue
        now = T[i]; z = uk(now); hm = f"{z:%H:%M}"
        if z.weekday() > 4 or not c.open_from <= hm < c.open_until or z.weekday() == 4 and hm >= c.friday_last: refuse("HOURS"); continue
        if c.news:
            k = np.searchsorted(D.nt, now - 1800, "right")
            if k < len(D.nt) and D.nt[k] - 900 <= now: refuse("NEWS"); continue
        if c.past_trigger is not None and d * (bid[i] - trg) > c.past_trigger + 1e-9: refuse("PAST TRIGGER"); continue
        if c.spread_max is not None and ask[i] - bid[i] > c.spread_max: refuse("SPREAD"); continue
        if c.direction != "none" and not allowed(gates, c.direction, t, d): refuse("DIRECTION"); continue
        if c.one_at_a_time and now <= busy: refuse("POSITION OPEN"); continue
        if c.invert: d = -d
        entry = (ask[i] if d > 0 else bid[i]) ; px = bid if d > 0 else ask
        lk = (None if np.isnan(la) else (la, lb)) if c.lock == "own" else c.lock
        j, x, why = exit_(T, px, d, i, entry, c.stop or stop, tgt if c.target is None else c.target, lk, deadline(D, c, now))
        w = d * (px[i + 1:j + 1] - entry); busy = T[j]
        out.append({"opened": iso(now), "closed": iso(T[j]), "side": "BUY" if d > 0 else "SELL", "entry": round(float(entry), 1), "exit": round(float(x), 1),
                    "pips": round(float(d * (x - entry)), 1), "why": why, "mfe": round(float(w.max(initial=0)), 1), "mae": round(float(w.min(initial=0)), 1),
                    "spread": round(float(ask[i] - bid[i]), 1), "trigger": float(trg), "signal": iso(t)})
    return out, no

def allowed(gates, name, t, d):
    """"x": the reading must support the trade. "veto:x": only a reading against it refuses."""
    return gates[name[5:]](t) != -d if name.startswith("veto:") else gates[name](t) == d
def iso(t): return datetime.fromtimestamp(t, U).isoformat(timespec="milliseconds")
def stats(tr):
    p = np.array([x["pips"] for x in tr]); 
    if not len(p): return {"trades": 0, "net": 0.0}
    w, l = p[p > 0].sum(), -p[p <= 0].sum(); eq = np.r_[0, p.cumsum()]
    r = {"trades": len(p), "won": int((p > 0).sum()), "win_pips": round(w, 1), "loss_pips": round(-l, 1), "net": round(p.sum(), 1), "net_1pip": round(p.sum() - len(p), 1), "per_trade": round(p.mean(), 2),
            "pf": round(w / l, 2) if l else None, "max_dd": round((np.maximum.accumulate(eq) - eq).max(), 1), "t": round(p.mean() / (p.std(ddof=1) / len(p) ** .5), 2) if len(p) > 2 else None}
    return {k: v.item() if hasattr(v, "item") else v for k, v in r.items()}
