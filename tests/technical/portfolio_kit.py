"""Made-up markets for the portfolio's rules (tests only: arithmetic and order of events, never a result)."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace as N

from config import profile as pf
from config.settings_loader import load_settings
from market_structure.pair_assessment import CONFIRMED, UP, Bar, Level, Movement, PairAssessment
from prices.calendar import MarketHours
from trading.portfolio import Book, Session, Spec
from trading.portfolio_runtime import Answer, Runtime

UTC = timezone.utc
MON = datetime(2026, 1, 12, tzinfo=UTC)
SPEC = Spec("GBPUSD", "CS.D.GBPUSD.TODAY.IP", D("0.0001"), D(1), D("0.5"), D("0.1"), D(4), D("0.0333"))
SETTINGS = load_settings(switches_from=Path(__file__).parents[2] / "deploy/rebuild_v115.env.example")


def specs(*pairs):
    return {p: replace(SPEC, pair=p, epic=f"CS.D.{p}.TODAY.IP", pip=D("0.01") if p.endswith("JPY") else D("0.0001")) for p in pairs}


def settings(pair="GBPUSD"):
    s = SETTINGS.for_pair("GBPUSD")
    if pair == "GBPUSD":
        return s
    from config.pairs import Pair, PairSettings
    return PairSettings(SETTINGS, Pair(pair, f"CS.D.{pair}.TODAY.IP", D("0.01") if pair.endswith("JPY") else D("0.0001"),
                                       100 if pair.endswith("JPY") else 10000, True))


def h1(end, o, h, l, c):
    f = {f"sell_{k}": D(str(v)) for k, v in zip(("open", "high", "low", "close"), (o, h, l, c))}
    return N(start=end - timedelta(hours=1), end=end, timeframe="1h", **f, **{k.replace("sell", "buy"): v + 1 for k, v in f.items()})


def row(t, w="up", d="up", state="established up trend", moving="up", m5=("up", False, "continuation", 0, "12600", "12610", "12650", True)):
    ref = lambda x: None if x not in ("up", "down") else ["12000", 0]           # noqa: E731
    return {"t": int(t.timestamp()), "1w": [w, ref(w), ref(w), ""], "1d": [d, ref(d), ref(d), ""], "1h": [state, moving, None, None], "5m": list(m5)}


class Pair:
    """An assessment set directly to a wanted reading, so that one rule at a time can be tried."""

    def __init__(self, pair="GBPUSD", d=UP, w=UP, daily=UP, h4=UP, price=D(12700), low=D(12660)):
        self.a = a = PairAssessment(settings(pair), MarketHours(SETTINGS.market_hours))
        self.t, self.d = MON + timedelta(hours=9), d
        s = 1 if d == UP else -1
        a.atr = D(40)
        a.ch.slow = s
        a.row = row(self.t, w, daily)
        a.watermarked = self.t
        other = "down" if d == UP else "up"
        a.h4 = N(reading=lambda: {"direction": self.h4, "ready": self.h4 is not None, "as_of": self.t.isoformat(), "warning": None,
                                  "protected": str(price - s * 200), "established": MON.isoformat()}, feed=lambda c: 0)
        self.h4 = h4
        a.cross = a.cross_before = "unresolved"
        origin = low - s * 20
        a.move = Movement(f"{pair}:m1", None, d, CONFIRMED, "slow", Level(origin, "1h", MON, MON, "o"), price, MON)
        a.swings = [N(kind="low" if d == UP else "high", price=low, candle_utc=MON + timedelta(hours=3), known_utc=MON + timedelta(hours=7))]
        for k in range(1, 10):                              # the last one ends at the pair's clock
            p = price - s * (9 - k)
            a.bars.append(Bar(MON + timedelta(hours=k), p, p + 5, p - 5, p))
        self.other = other

    def close(self, price, high=None, low=None):
        """One more hourly close, without the recognisers running."""
        self.t += timedelta(hours=1)
        p = D(str(price))
        self.a.bars.append(Bar(self.t, p, D(str(high or p)), D(str(low or p)), p))
        self.a.watermarked = self.t
        self.a.events = []
        return self


class Broker:
    """A pretend broker. `say`: the next answers, else it confirms at the asked price."""

    def __init__(self):
        self.calls, self.say, self.quote = [], [], None

    def _next(self, ok):
        return self.say.pop(0) if self.say else ok

    def open(self, p, size, bid, offer, t):
        self.calls.append(("open", p.side, size, p.stop, p.target_pips))
        return self._next(Answer(True, offer if p.side == "buy" else bid, size, f"D{len(self.calls)}"))

    def close(self, p, why, t):
        self.calls.append(("close", p.pair, why))
        return self._next(Answer(True, self.quote[0] if p.direction == UP else self.quote[1]))

    def amend(self, p, stop, t):
        self.calls.append(("amend", stop))
        return self._next(Answer(True, stop))


class Desk:
    """A runtime over made-up pairs."""

    def __init__(self, profile="LONG_SLOW", pairs=None, news=(), equity=10000, file=None, spec=None, strength=lambda p, t: None):
        self.p = pf.load(profile) if isinstance(profile, str) else profile
        self.pairs = pairs or {"GBPUSD": Pair()}
        self.broker = Broker()
        self.book = Book(self.p, spec or specs(*self.pairs), D(equity), lambda c: D(1))
        hours = MarketHours(SETTINGS.market_hours)
        self.news = news
        self.session = Session(self.p, lambda t: hours.session(t)[1], lambda pair, t: self.news)
        self.rt = Runtime(self.p, {k: v.a for k, v in self.pairs.items()}, self.book, self.session, self.broker, journal=file, strength=strength)

    def turn(self, pair="GBPUSD", d=None):
        """The H1 direction is confirmed at this pair's last close."""
        x = self.pairs[pair]
        x.a.events = [{"kind": "slow_confirmed", "direction": d or x.d, "cross": False}]
        return self

    def hour(self, *pairs):
        pairs = pairs or tuple(self.pairs)
        self.rt.on_hour(max(self.pairs[p].t for p in pairs), list(pairs))
        return self

    def quote(self, bid=12700, spread="0.9", pair="GBPUSD", after=1, t=None, age=0.0):
        t = t or self.pairs[pair].t + timedelta(seconds=after)
        b, o = D(str(bid)), D(str(bid)) + D(spread)
        self.broker.quote = (b, o)
        self.rt.on_quote(t, pair, b, o, age)
        return self

    def reasons(self):
        return [w for r in self.rt.rows if r["event"] == "refused" for w in r["reasons"]]

    def codes(self):
        return {w.split(":")[0] for w in self.reasons()}

    @property
    def held(self):
        return self.rt.positions
