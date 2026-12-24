"""The owner's two examples of 22 December 2026 (specification v1.15 section 9.3): R1 near 13:35 and the 5-minute 200 EMA near
17:00. From the recorded ticks and candles, with the code's own levels, average and failed-passage rule (strategies/direct_movement.py
Position): the level, how far price went past it, the candle that turned, and when the rule knows. The rule's 10 pips beyond a level
is a passage that has succeeded; less, and a finished reversing candle back inside, a failed one. usage: examples.py INPUTS"""
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
sys.dont_write_bytecode = True; CODE = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(CODE))
from config.settings_loader import load_settings  # noqa: E402
from analyser.indicators import ema  # noqa: E402
from levels.rules import daily_pivots  # noqa: E402
from prices.store import CandleStore  # noqa: E402
from prices.tick_log import TickLog  # noqa: E402
from strategies.direct_movement import DOWN, UP, Position  # noqa: E402

U = lambda h, m=0: datetime(2026, 12, 22, h, m, tzinfo=timezone.utc)                        # noqa: E731
FIVE = timedelta(minutes=5)


def crossings(ticks, candles, name, level_at, way, start, end):
    """What the rule sees of one level for a movement going `way`: [(candle, level, peak pips, verdict)]"""
    p = Position(way, D(0), D(0), None, D(0)); out, prev, i = [], None, 0
    for c in candles:
        if c.end <= start or c.start >= end: continue
        lv = level_at(c.start)
        while i < len(ticks) and ticks[i].time < c.end:
            t = ticks[i]; i += 1
            if t.time >= c.start:
                p.observe(t.sell, prev, {name: lv}, None, D(1)); prev = t.sell
        tried = dict(p.attempts); high = max((x[1] for x in tried.values()), default=None); past = name in p.cleared
        why, _ = p.finished(c, {name: lv}, None, D(1))
        if tried or past or why: out.append((c, lv, high, why or ("passage succeeded (10 pips or more beyond)" if past else "still beyond the level" if p.attempts else "back inside without a reversing candle")))
    return out


def main(inputs):
    s = load_settings(switches_from=CODE / "deploy/rebuild_v115.env.example").for_pair("GBPUSD"); st = CandleStore(Path(inputs) / "live/data/candles/GBPUSD", 10**6); side = s.chart.price
    day = U(0).date(); five = [c for d in st.days("5m") if d <= day for c in st.read_day("5m", d)][-1500:]
    before = [c for d in st.days("1d") if d < day for c in st.read_day("1d", d)][-1]
    r1 = next(x.price for x in daily_pivots(before, side, s.levels.level_decimals, "the previous day") if x.type == "R1")
    e200 = ema(five, side, 200); ends = {c.end: e200.get(c.start) for c in five}
    ticks = [t for t in TickLog(Path(inputs) / "live/data/ticks", "GBPUSD").read(U(12, 30), U(18)) if t.sell is not None]
    print("| Example | Movement | 5-minute candle (UTC) | Open, high, low, close | Level | Furthest past it, pips | What the rule says, at the candle's end |\n|---|---|---|---|---:|---:|---|")
    for what, name, at, way, a, b in (("R1", "R1", lambda t: r1, UP, U(12, 45), U(14, 10)), ("5-minute 200 EMA", "M5 EMA200", lambda t: ends.get(t), DOWN, U(16, 30), U(17, 45)), ("5-minute 200 EMA", "M5 EMA200", lambda t: ends.get(t), UP, U(16, 30), U(17, 45))):
        got = crossings(ticks, five, name, at, way, a, b)
        for c, lv, high, why in got: print(f"| {what} | {way} | {c.start:%H:%M} | {c.sell_open}, {c.sell_high}, {c.sell_low}, {c.sell_close} | {lv:.1f} | {'' if high is None else f'{high:.1f}'} | {why} |")
        if not got: print(f"| {what} | {way} | {a:%H:%M}–{b:%H:%M} | | {at(a) or 0:.1f} | | never crossed this way in this window |")


if __name__ == "__main__": main(sys.argv[1])
