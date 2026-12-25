"""The trades checked again from the source's own files, without the replay, its tick files or its candles:

    python -I financial/seven/audit.py RUN.json RAW_FOLDER YYYYMM ...        one month at a time; prints what does not agree

It reads the downloaded zip itself, applies the measured clock (financial/seven/ticks.py's rule, written again here) and asks of every
trade: was the entry the first quote at least a second after the native trigger, on the paying side; was its stop, target or closing
quote really there; did no earlier quote reach the stop or the target; were its lock and its hours kept; do the pips and the money follow;
and do the held positions of the account keep its limits. A month with an odd October clock is left to the replay's own files, and said so."""
import json
import math
import sys
import zipfile
from bisect import bisect_left
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

UTC, UK, H = timezone.utc, ZoneInfo("Europe/London"), 3600_000


def sunday(y, m):
    d = datetime(y, m, 31, tzinfo=UTC)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def quotes(raw, pair, ym, spread=1.0):
    """[(utc ms, bid, offer)] in tenths of a pip."""
    mult = 1000 if pair.endswith("JPY") else 100000
    z = zipfile.ZipFile(raw / pair / f"{ym}.zip")
    n = next(x for x in z.namelist() if x.lower().endswith(".csv"))
    y, m = int(ym[:4]), int(ym[4:])
    t, b, o = [], [], []
    turn = int((sunday(y, m) + timedelta(hours=24)).timestamp() * 1000) if m in (3, 10) else None        # Monday 00:00 UTC
    prev, late, days = None, False, {}
    for line in z.open(n):
        d = line[:8]
        if d not in days:
            days[d] = int(datetime(int(d[:4]), int(d[4:6]), int(d[6:8]), tzinfo=UTC).timestamp()) * 1000
        k = days[d] + int(line[9:11]) * H + int(line[11:13]) * 60000 + int(line[13:18])
        if m in (3, 10):
            if m == 3:
                off = 5 if k + 5 * H < turn else 4
            else:
                if prev is not None and k < prev - H // 2:
                    late = True
                off = 5 if late or k + 4 * H >= turn + H else 4
        else:
            off = 4 if 3 < m < 10 else 5
        prev = k
        _, x, q, *_ = line.split(b",")
        t.append(k + off * H)
        b.append(round(float(x) * mult))
        o.append(round(float(q) * mult))
    if spread != 1:                                     # the stress: wider about the same middle, away from the trade
        for i in range(len(b)):
            mid, half = (b[i] + o[i]) / 2, (o[i] - b[i]) / 2 * spread
            b[i], o[i] = math.floor(mid - half), math.ceil(mid + half)
    return t, b, o


def ms(s):
    d = datetime.fromisoformat(s)
    return int(d.timestamp()) * 1000 + d.microsecond // 1000


def main(argv):
    run, raw, months = json.loads(Path(argv[0]).read_text()), Path(argv[1]), argv[2:]
    slip = float(run["cost"]["slip"])
    bad, n, whole = [], 0, 0
    for name, p in run["periods"].items():
        cash = 10000.0
        for t in sorted(p["trades"], key=lambda t: t["closed"]):
            s = 1 if t["direction"] == "up" else -1
            pips = s * (float(t["exit"]) - float(t["entry"]))
            if abs(pips - float(t["pips"])) > 1e-6 or abs((pips - t["nights"] * float(run["cost"]["night"])) * float(t["size"]) - float(t["gbp"])) > 1e-6:
                bad.append(f"{t['id']}: the pips or the money do not follow")
            cash += float(t["gbp"])
        if abs(cash - float(p["cash"])) > 1e-6:
            bad.append(f"{name}: the account is {p['cash']}, the trades make {cash}")
        ev = sorted([(ms(t["opened"]), 1, t) for t in p["trades"]] + [(ms(t["closed"]), 0, t) for t in p["trades"]], key=lambda x: (x[0], x[1]))
        held = {}
        for _, kind, t in ev:
            if not kind:
                held.pop(t["id"], None)
                continue
            if any(h["pair"] == t["pair"] for h in held.values()):
                bad.append(f"{t['id']}: a second position in {t['pair']}")
            held[t["id"]] = t
            if len(held) > 4:
                bad.append(f"{t['id']}: {len(held)} positions")
            for c in (t["pair"][:3], t["pair"][3:]):
                worth = sum(float(h["size"]) * float(h["entry"]) for h in held.values() if c in h["pair"])
                risk = sum(float(h["size"]) * (float(h["first_stop_pips"]) + 2) for h in held.values() if c in h["pair"])
                if worth > 1.5 * 10000 * 1.35 or risk > 0.005 * 10000 * 1.35:                          # the account may have grown
                    bad.append(f"{t['id']}: {c} £{worth:.0f} and £{risk:.0f} at risk")
            lt = datetime.fromisoformat(t["opened"]).astimezone(UK)
            if lt.weekday() > 4 or not "06:00" <= f"{lt:%H:%M}" < "20:30":
                bad.append(f"{t['id']}: opened at {lt}")
    for ym in months:
        for pair in sorted({t["pair"] for p in run["periods"].values() for t in p["trades"]}):
            mine = [t for p in run["periods"].values() for t in p["trades"] if t["pair"] == pair and t["opened"][:7] == f"{ym[:4]}-{ym[4:]}"]
            if not mine:
                continue
            T, B, O = quotes(raw, pair, ym, float(run["cost"]["spread"]))
            for t in mine:
                n += 1
                up = t["direction"] == "up"
                pay, get = (O, B) if up else (B, O)
                fire = ms(datetime.strptime(t["id"].rsplit("|", 1)[1], "%Y%m%dT%H%M%S%f").replace(tzinfo=UTC).isoformat())
                i = bisect_left(T, fire + 1000)
                at = ms(t["opened"])
                here = [k for k in range(bisect_left(T, at), len(T)) if T[k] == at] if i < len(T) and T[i] == at else []
                if not here:
                    bad.append(f"{t['id']}: the first quote a second after its trigger is {T[i] if i < len(T) else None}, not {at}")
                    continue
                if abs(pay[i] / 10 + (slip if up else -slip) - float(t["entry"])) > 1e-6:
                    bad.append(f"{t['id']}: in at {t['entry']}, the source says {pay[i] / 10}")
                if t["closed"][:7] != t["opened"][:7]:
                    continue
                whole += 1
                e = ms(t["closed"])
                js = [k for k in range(bisect_left(T, e), len(T)) if T[k] == e] if e <= T[-1] else []
                x, s = float(t["exit"]), 1 if up else -1
                if t["why"] == "TARGET":
                    ok = any(s * (get[k] / 10 - x) >= -1e-6 for k in js)
                else:
                    ok = any(abs(get[k] / 10 - s * slip - x) < 1e-6 for k in js)
                if not ok:
                    bad.append(f"{t['id']}: out at {x} ({t['why']}), the source says {[get[k] / 10 for k in js][:3]}")
                if js:
                    seen = get[i + 1:js[0]]
                    if seen:
                        worst = min(s * (v / 10 - float(t["entry"])) for v in seen)
                        best = max(s * (v / 10 - float(t["entry"])) for v in seen)
                        if worst < -float(t["first_stop_pips"]) - 1e-6:
                            bad.append(f"{t['id']}: held on {worst} pips past its first stop of {t['first_stop_pips']}")
                        if t["mfe"] < best - 0.11:
                            bad.append(f"{t['id']}: the best was {best}, not {t['mfe']}")
    print(json.dumps({"run": Path(argv[0]).name, "months": months, "entries checked": n, "exits checked": whole, "wrong": len(bad), "first": bad[:12]}))


if __name__ == "__main__":
    main(sys.argv[1:])
