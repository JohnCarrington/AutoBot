"""Position-based mechanisms: a dated list of reversals becomes trades. No stop or target of its own; every rule is an argument."""
from research.profitability.batch import *
def follow(D, flips, a, b, day=None, gate=None, unsupported="flat"):
    """flips: [(time, side)]. day=None: always held, first flip inside [a, b) opens. day=(from, until): only a new flip inside the UK day opens and
    everything is closed at `until`. gate(t): a side it does not support is not opened (the old position is still closed).
    -> closed trades, the trade still open at b (marked there, unrealised)."""
    T, bid, ask = D.ticks(a, b + timedelta(3)); lo, hi = (datetime(x.year, x.month, x.day, tzinfo=U).timestamp() for x in (a, b)); out, live = [], None
    ix = lambda t: min(int(np.searchsorted(T, t + 1)), len(T) - 1)
    def close(j, why):
        i, d = live; px = bid if d > 0 else ask; e = ask[i] if d > 0 else bid[i]; w = d * (px[i:j + 1] - e)
        return {"opened": iso(T[i]), "closed": iso(T[j]), "side": "BUY" if d > 0 else "SELL", "entry": round(float(e), 1), "exit": round(float(px[j]), 1), "pips": round(float(d * (px[j] - e)), 1),
                "why": why, "mfe": round(float(w.max()), 1), "mae": round(float(w.min()), 1), "spread": round(float(ask[i] - bid[i]), 1), "nights": nights(T[i], T[j])}
    ev = [(t, d) for t, d in flips if lo <= t < hi]
    if day:
        x = a
        while x <= b: 
            if x.weekday() < 5: ev.append((at_uk(x, day[1]), 0))
            x += timedelta(1)
    for t, d in sorted(ev):
        if live and d != live[1]: out.append(close(ix(t), "REVERSAL" if d else "DAY_END")); live = None
        if d and not live and (not day or uk(t).weekday() < 5 and day[0] <= f"{uk(t):%H:%M}" < day[1]) and (gate is None or gate(t) == d): live = (ix(t), d)
    return out, close(int(np.searchsorted(T, hi)) - 1, "OPEN, unrealised") if live else None
def nights(a, b):
    n, d = 0, uk(a).date()
    while (q := at_uk(d, "22:00")) < b:
        if q >= a and d.weekday() < 5: n += 3 if d.weekday() == 2 else 1
        d += timedelta(1)
    return n
def report(name, which, tr, op):
    r = {"experiment": name, "periods": which} | stats(tr); by = {}
    for x in tr: by[x["period"]] = round(by.get(x["period"], 0) + x["pips"], 1)
    r |= {"by_period": by, "nights": sum(x["nights"] for x in tr), "unrealised": op, "positive_periods": sum(v > 0 for v in by.values()), "of": len(by)}
    with (STUDY / "ledgers" / f"{name}.{which}.csv").open("w", newline="") as f: w = csv.DictWriter(f, tr[0]); w.writeheader(); w.writerows(tr)
    (STUDY / "ledgers" / f"{name}.{which}.json").write_text(json.dumps(r, indent=1)); print(line(r), "nights", r["nights"], "| open:", [(o["side"], o["pips"]) for o in op], by); return r
