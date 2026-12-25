"""One month of recorded ticks, as downloaded, to compact UTC arrays: python -I ticks.py ROOT PAIR:YYYYMM ...

A row of the source is `YYYYMMDD HHMMSSmmm,bid,ask,0`. The source's clock is London's less five hours, and it changes with London's
at 00:00 UTC on the Monday after the change of the clocks. That was measured in the files themselves: on the last Sunday of March
18:59:59 is followed by 20:00:00, on that of October 19:59:59 by 19:00:00, in every pair and year. Nothing is filled, invented or left
out; where the source runs backwards by a second or so the rows are put in time order and counted.
Row of the result: UTC milliseconds, bid and ask in tenths of a pip (every source price is a whole number of them, or it is refused)."""
import hashlib
import json
import pathlib
import sys
import zipfile
from datetime import date, datetime, timedelta, timezone

import numpy as np

H, LOST = 3600_000, 99
# The October files in which the source did not repeat the hour. Measured by the one-minute changes against another pair of known
# time: in EUR/USD's of 2024 the stamps 19:00 to 20:00 hold both hours in one (they fit at 4 and at 5 hours alike), before and after
# them the rule holds; in 2026 the whole Sunday evening is already on the winter clock.
ODD = {("EURUSD", "202410"): "both hours mixed", ("*", "202610"): "changed before the open"}


def digits(buf, s, cols):
    v = np.zeros(len(s), np.int64)
    for c in cols:
        d = buf[s + c].astype(np.int64) - 48
        if d.min() < 0 or d.max() > 9:
            raise ValueError("not a digit")
        v = v * 10 + d
    return v


def price(buf, a, b, places):
    """The text between a and b as a whole number of 10**-places."""
    out = np.zeros(len(a), np.int64)
    for w in np.unique(b - a):
        i = np.flatnonzero(b - a == w)
        s = a[i]
        dot = np.flatnonzero(buf[s[0]:s[0] + w] == 46)
        if len(dot) != 1 or not (buf[s + dot[0]] == 46).all():
            raise ValueError("price format")
        dec = int(w - 1 - dot[0])
        v = digits(buf, s, [c for c in range(w) if c != dot[0]])
        if dec > places:
            if (v % 10 ** (dec - places)).any():
                raise ValueError("a price finer than a tenth of a pip")
            v //= 10 ** (dec - places)
        out[i] = v * 10 ** max(0, places - dec)
    return out


def last_sunday(y: int, m: int) -> date:
    d = date(y, m, 31)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def offsets(t: np.ndarray, y: int, m: int, pair: str = "") -> np.ndarray:
    """Hours to add to the source's stamps (in the order received) for UTC."""
    ms = lambda d, h: int(datetime(d.year, d.month, d.day, h, tzinfo=timezone.utc).timestamp() * 1000)   # noqa: E731
    if m not in (3, 10):
        return np.full(len(t), 4 if 3 < m < 10 else 5, np.int64)
    s = last_sunday(y, m)
    if m == 3:
        return np.where(t < ms(s, 19), 5, 4)
    back = np.flatnonzero(np.diff(t) < -H // 2)
    if len(back) > 1 or (len(back) and not ms(s, 19) <= t[back[0] + 1] < ms(s, 20)):
        raise ValueError(f"the clock goes back at {back[:3]}")
    if not len(back):                                   # the hour is not told twice: only what was measured for that file
        how = ODD.get((pair, f"{y}{m:02d}")) or ODD.get(("*", f"{y}{m:02d}"))
        if how == "changed before the open":
            return np.where(t < ms(s, 0), 4, 5)
        if how == "both hours mixed":
            return np.where(t < ms(s, 19), 4, np.where(t < ms(s, 20), LOST, 5))
        raise ValueError("the hour told twice is there once")
    return np.where(np.arange(len(t)) <= back[0], 4, 5)


def month(root: pathlib.Path, pair: str, ym: str) -> dict:
    raw = (root / "raw" / pair / f"{ym}.zip").read_bytes()
    with zipfile.ZipFile(root / "raw" / pair / f"{ym}.zip") as z:
        n = [x for x in z.namelist() if x.lower().endswith(".csv")]
        if len(n) != 1:
            raise ValueError(f"members {z.namelist()}")
        body = z.read(n[0])
    buf = np.frombuffer(body.replace(b"\r", b"").rstrip(b"\n") + b"\n", np.uint8)
    e = np.flatnonzero(buf == 10)
    s = np.concatenate([[0], e[:-1] + 1])
    c = np.flatnonzero(buf == 44)
    if len(c) != 3 * len(e):
        raise ValueError("commas")
    c = c.reshape(-1, 3)
    if not (c[:, 0] - s == 18).all():
        raise ValueError("stamp width")
    days, back = np.unique(digits(buf, s, range(8)), return_inverse=True)
    if set(days // 100) != {int(ym)}:
        raise ValueError(f"other months inside: {set(days // 100)}")
    ep = np.array([int(datetime(d // 10000, d // 100 % 100, d % 100, tzinfo=timezone.utc).timestamp()) * 1000 for d in days.tolist()])
    t = ep[back] + ((digits(buf, s, (9, 10)) * 60 + digits(buf, s, (11, 12))) * 60 + digits(buf, s, (13, 14))) * 1000 + digits(buf, s, (15, 16, 17))
    places = 3 if pair.endswith("JPY") else 5
    bid, ask = price(buf, c[:, 0] + 1, c[:, 1], places), price(buf, c[:, 1] + 1, c[:, 2], places)
    o = offsets(t, int(ym[:4]), int(ym[4:]), pair)
    lost = int((o == LOST).sum())
    if lost:                                            # two hours in one, not to be told apart: missing, never guessed
        keep = o != LOST
        t, bid, ask, o = t[keep], bid[keep], ask[keep], o[keep]
    t = t + o * H
    g = np.diff(t)
    late = g[g < 0]
    r = np.column_stack([t, bid, ask])
    if len(late):
        if late.min() < -60_000:
            raise ValueError(f"{-late.min()} ms backwards")
        r = r[np.argsort(t, kind="stable")]
    out = root / "ticks" / pair / f"{ym}.npy"
    out.parent.mkdir(parents=True, exist_ok=True)
    np.save(out.with_suffix(".tmp.npy"), r)
    out.with_suffix(".tmp.npy").rename(out)
    sp = (ask - bid) / 10
    iso = lambda x: str(np.datetime64(int(x), "ms"))                    # noqa: E731
    return {"pair": pair, "month": ym, "ticks": len(r), "backward": len(late), "largest_backward_ms": int(-late.min()) if len(late) else 0,
            "left_out_two_hours_in_one": lost,
            "same_row_twice": int((np.diff(r, axis=0) == 0).all(axis=1).sum()), "crossed": int((ask < bid).sum()), "equal": int((ask == bid).sum()),
            "whole_seconds_only": bool((t % 1000 == 0).all()),
            "spread_pips": {k: round(float(np.percentile(sp, q)), 2) for k, q in (("median", 50), ("p90", 90), ("p99", 99), ("max", 100))},
            "low": int(bid.min()), "high": int(ask.max()), "first_utc": iso(r[0, 0]), "last_utc": iso(r[-1, 0]),
            "zip_sha256": hashlib.sha256(raw).hexdigest(), "npy_sha256": hashlib.sha256(out.read_bytes()).hexdigest()}


def main(argv: list[str]) -> int:
    root, bad = pathlib.Path(argv[0]), 0
    for x in argv[1:]:
        p, m = x.split(":")
        try:
            d = month(root, p, m)
        except Exception as ex:                         # noqa: BLE001 - said, and the month is then missing
            d, bad = {"pair": p, "month": m, "error": f"{type(ex).__name__}: {ex}"}, 1
            print(d, flush=True)
        o = root / "validation" / "months" / f"{p}_{m}.json"
        o.parent.mkdir(parents=True, exist_ok=True)
        o.write_text(json.dumps(d))
    return bad


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
