"""The 5-minute candles of the recorded ticks, and what is missing: python candles.py ROOT PAIR

Bid and ask candles are worked out apart from the ticks inside each UTC five minutes; five minutes without a tick have no candle.
The market week is the source's own: Sunday 17:00 to Friday 17:00 New York."""
import json
import pathlib
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np

NY, UTC, M5 = ZoneInfo("America/New_York"), timezone.utc, 300_000


def main(argv: list[str]) -> int:
    root, pair = pathlib.Path(argv[0]), argv[1]
    rows, rest, n, last = [], None, 0, None
    for f in sorted((root / "ticks" / pair).glob("20????.npy")):
        a = np.load(f)
        if last is not None and a[0, 0] < last:
            raise ValueError(f"{f}: starts before the month before it ends")
        last, n = int(a[-1, 0]), n + len(a)
        if rest is not None:                            # five minutes that two months share
            a = np.concatenate([rest, a])
        b = a[:, 0] // M5 * M5
        k = int(np.searchsorted(b, b[-1]))
        rest, a, b = a[k:], a[:k], b[:k]
        rows.append(bars(a, b))
    rows.append(bars(rest, rest[:, 0] // M5 * M5))
    m5 = np.concatenate(rows)
    if (np.diff(m5[:, 0]) <= 0).any():
        raise ValueError("candles out of order")
    (root / "m5").mkdir(exist_ok=True)
    np.save(root / "m5" / f"{pair}.npy", m5)
    ms = lambda x: int(x.timestamp() * 1000)                            # noqa: E731
    have, months, gaps, inside = set(m5[:, 0].tolist()), {}, [], 0
    d, end = date(2023, 1, 1), datetime.fromtimestamp(int(m5[-1, 0]) / 1000, UTC)
    weeks = []
    while datetime(d.year, d.month, d.day, tzinfo=UTC) < end:
        f = d + timedelta(days=5)
        o, c = ms(datetime(d.year, d.month, d.day, 17, tzinfo=NY)), ms(datetime(f.year, f.month, f.day, 17, tzinfo=NY))
        i, j = np.searchsorted(m5[:, 0], [o, c])
        inside += j - i
        x = m5[i:j, 0]
        weeks.append([str(d), int(j - i), None if j == i else int((x[0] - o) // 60000), None if j == i else int((c - x[-1] - M5) // 60000)])
        for q in range(o, min(c, ms(end) + M5), M5):
            m = months.setdefault(str(np.datetime64(q, "ms"))[:7], [0, 0])
            m[0] += 1
            if q in have:
                m[1] += 1
            elif gaps and gaps[-1][1] == q:
                gaps[-1][1] = q + M5
            else:
                gaps.append([q, q + M5])
        d += timedelta(days=7)
    iso = lambda q: str(np.datetime64(q, "ms"))[:16]                    # noqa: E731
    out = {"pair": pair, "ticks": n, "candles": len(m5), "candles_outside_the_market_week": int(len(m5) - inside), "first": iso(int(m5[0, 0])),
           "last": iso(int(m5[-1, 0])), "months_open_and_present": months, "weeks_candles_late_open_early_close_minutes": weeks,
           "gaps_of_15_minutes_or_more": [[iso(a), iso(b), (b - a) // 60000] for a, b in gaps if b - a >= 3 * M5]}
    (root / "validation" / f"{pair}.json").write_text(json.dumps(out))
    miss = {y: [sum(v[k] for m, v in months.items() if m[:4] == y) for k in (0, 1)] for y in sorted({m[:4] for m in months})}
    print(pair, "ticks", n, "candles", len(m5), "outside the week", out["candles_outside_the_market_week"], "gaps>=15m", len(out["gaps_of_15_minutes_or_more"]),
          {y: f"{100 * b / a:.2f}%" for y, (a, b) in miss.items()})
    return 0


def bars(a, b):
    if not len(a):
        return np.zeros((0, 10), np.int64)
    s = np.flatnonzero(np.concatenate([[True], b[1:] != b[:-1]]))
    e = np.concatenate([s[1:], [len(b)]])
    col = lambda x: [x[s], np.maximum.reduceat(x, s), np.minimum.reduceat(x, s), x[e - 1]]      # noqa: E731
    return np.column_stack([b[s], *col(a[:, 1]), *col(a[:, 2]), e - s])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
