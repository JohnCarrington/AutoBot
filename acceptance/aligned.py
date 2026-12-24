"""One clock: on every fixed day the stored 5-minute candles must be the recorded ticks' own (bid high, low and close), or nothing
may be tested on that day. Found missing on 24 December 2026: the 2025 candles were hours away from their corrected ticks.
A live day's candle may differ a little: the broker's own candles and the tick log are two recordings.
usage: aligned.py INPUTS   exit code 1 if a day is on two clocks"""
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
sys.dont_write_bytecode = True; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from acceptance import fixtures as F  # noqa: E402


def day(inputs, d) -> tuple[int, float, int]:
    """(candles compared, their average difference in pips, how many differ by more than 1 pip)"""
    from prices.store import CandleStore
    from prices.tick_log import TickLog
    root = F.root(inputs, d) / "data"; at = datetime.fromisoformat(d).replace(tzinfo=timezone.utc); own = {}
    for t in TickLog(root / "ticks", "GBPUSD").read(at, at + timedelta(hours=21)):
        s = t.time.replace(second=0, microsecond=0); s -= timedelta(minutes=s.minute % 5); x = own.get(s)
        if x is None: own[s] = [t.sell, t.sell, t.sell]
        else: x[0] = max(x[0], t.sell); x[1] = min(x[1], t.sell); x[2] = t.sell
    got = [max(abs(c.sell_high - own[c.start][0]), abs(c.sell_low - own[c.start][1]), abs(c.sell_close - own[c.start][2]))
           for c in CandleStore(root / "candles/GBPUSD", 10**6).read_day("5m", date.fromisoformat(d)) if c.start in own]
    return len(got), float(sum(got) / len(got)) if got else 99.0, sum(x > 1 for x in got)


def bad(inputs, days=F.DAYS) -> list:
    out = []
    for d in days:
        n, mean, far = day(Path(inputs), d); ok = n >= 150 and mean <= 0.3 and far <= n * 0.05
        print(f"{d}: {n} candles against the ticks, {mean:.2f} pips apart on average, {far} by more than 1 pip{'' if ok else '  TWO CLOCKS'}", flush=True)
        if not ok: out.append(d)
    return out


if __name__ == "__main__": sys.exit(1 if bad(sys.argv[1]) else 0)
