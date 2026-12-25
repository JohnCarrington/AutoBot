"""What the seven-pair replay reads: the recorded ticks, a candle store built from them by the bot's own builder, the news and the
dollar evidence. Everything is of the one source (docs/MOVEMENT_MULTICURRENCY_V13.md); nothing is filled in or carried forward.

    python -m financial.seven.market store PAIR ...           the pair's candle store, 5-minute to weekly, from its ticks' candles"""
from __future__ import annotations

import json
import sys
from bisect import bisect_right
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

UTC = timezone.utc
ROOT = Path.home() / "research/multipair_history_20261225"
STORE = ROOT / "store"
SEVEN = ("GBPUSD", "EURUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF")
NEWS = Path("/opt/autobot/data/research/news/finnhub_calendar.json")
ENV = Path(__file__).parents[2] / "deploy/rebuild_v115.env.example"


class _Hours:
    """The source's own trading week, as measured: Sunday 17:00 to Friday 17:00 New York."""

    def __init__(self, s: Any):
        self.__dict__.update({k: v for k, v in vars(s).items() if not k.startswith("_")})
        self.opens_at, self.opens_time_zone = time(17), ZoneInfo("America/New_York")


class Settings:
    """The v1.15 settings for one pair of this source. Nothing of the live configuration is read."""

    def __init__(self, base: Any, hours: Any, over: dict):
        self.__dict__.update(_base=base, market_hours=hours, **over)

    def __getattr__(self, n: str) -> Any:
        return getattr(self.__dict__["_base"], n)

    def __setattr__(self, n: str, v: Any) -> None:
        raise AttributeError("settings cannot be changed")


class Switches:
    def __init__(self, base: Any, over: dict):
        self.__dict__.update(_base=base, **over)

    def __getattr__(self, n: str) -> Any:
        return getattr(self.__dict__["_base"], n)


_loaded: dict = {}
WORK = Path.home() / "research/movement_v13_20261225"


def isolate() -> Path:
    """Nothing here can write to the live bot's folders: its settings name a private folder of this process instead of /opt/autobot, and
    acceptance/guard.py refuses the network and every write there or to the home folder but the research one. -> that settings file."""
    import atexit
    import os
    import shutil
    import tempfile
    if "settings" not in _loaded:
        box = Path(tempfile.mkdtemp(prefix="seven-", dir=os.environ.get("SEVEN_BOX") or None))
        text = (Path(__file__).parents[2] / "config/settings.toml").read_text().replace("/opt/autobot/", f"{box}/")
        if "/opt/autobot" in text:
            raise ValueError("a setting still names the live folder")
        (box / "settings.toml").write_text(text)
        os.environ.setdefault("REGR_SANDBOX", str(box))
        os.environ["REGR_ALLOW"] = ":".join(x for x in (os.environ.get("REGR_ALLOW"), str(box), str(WORK), str(ROOT)) if x)
        import acceptance.guard  # noqa: F401
        atexit.register(shutil.rmtree, box, ignore_errors=True)
        _loaded["settings"] = box / "settings.toml"
    return _loaded["settings"]


def settings(pair: str, **switches: Any) -> Any:
    from config.pairs import Pair, PairSettings, normal_pip
    from config.settings_loader import load_settings
    if "base" not in _loaded:
        _loaded["base"] = load_settings(isolate(), switches_from=ENV)
    b = _loaded["base"]
    pip = normal_pip(pair)
    s = PairSettings(b, Pair(pair, "REPLAY", pip, int(1 / pip)))
    over = {"switches": Switches(b.switches, switches)} if switches else {}
    return Settings(s, _Hours(b.market_hours), over)


def hours(s: Any) -> Any:
    from prices.calendar import MarketHours
    return MarketHours(s.market_hours)


class Ticks:
    """UTC nanoseconds, bid and offer in tenths of a pip, one trading week in memory. The same shape as financial/market.py's."""

    def __init__(self, pair: str, spread: float = 1.0, root: Path = ROOT):
        import numpy as np
        self.np, self.pair, self.spread, self.folder, self.key = np, pair, spread, root / "ticks" / pair, None
        self.t = self.bid = self.offer = np.zeros(0, np.int64)

    def week(self, start: datetime, end: datetime) -> None:
        np = self.np
        if self.key == (start, end):
            return
        a, b = int(start.timestamp()) * 1000, int(end.timestamp()) * 1000
        parts = []
        for ym in sorted({f"{x:%Y%m}" for x in (start, end - timedelta(seconds=1))}):
            f = self.folder / f"{ym}.npy"
            if f.exists():
                x = np.load(f, mmap_mode="r")
                i, j = np.searchsorted(x[:, 0], [a, b])
                parts.append(np.array(x[i:j]))
        x = np.concatenate(parts) if parts else np.zeros((0, 3), np.int64)
        p, q = x[:, 1], x[:, 2]
        if self.spread != 1.0:                              # wider about the same middle
            m, h = (p + q) / 2, (q - p) / 2 * self.spread
            p, q = np.floor(m - h).astype(np.int64), np.ceil(m + h).astype(np.int64)
        ok = x[:, 2] >= x[:, 1]
        self.t, self.bid, self.offer = x[ok, 0] * 1_000_000, p[ok], q[ok]
        self.key = (start, end)


def build_store(pair: str) -> None:
    """Every candle through the same model and store as the live service's: a five minutes without ticks has no candle, and a bigger
    candle says how many of its parts there were."""
    import numpy as np
    from prices.builder import BUILT, _buckets
    from prices.calendar import Boundaries
    from prices.model import Candle, build_from
    from prices.store import CandleStore
    s = settings(pair)
    h = hours(s)
    b = Boundaries(s.candles, h)
    st = CandleStore(STORE / pair, 10**6)
    if (STORE / pair / "5m").exists():
        raise SystemExit(f"{pair}: the store is there already")
    ten = Decimal(10)
    fives = []
    for r in np.load(ROOT / "m5" / f"{pair}.npy").tolist():
        t = datetime.fromtimestamp(r[0] / 1000, UTC)
        if h.is_open(t):
            v = [Decimal(x) / ten for x in r[1:9]]
            fives.append(Candle("5m", t, t + timedelta(minutes=5), *v[4:], *v[:4]))
    _write(st, "5m", fives)
    for tf in BUILT:
        got = [build_from(tf, a, e, parts, b.expected_parts(a, e)) for (a, e), parts in sorted(_buckets(tf, fives, b).items())]
        if got and got[-1].end > fives[-1].end:             # not finished by the end of the data
            got.pop()
        _write(st, tf, got)
        print(pair, tf, len(got), "whole", sum(c.parts >= c.expected_parts for c in got), flush=True)


def _write(st: Any, tf: str, cs: list) -> None:
    days: dict = {}
    for c in cs:
        days.setdefault(c.start.date(), []).append(c)
    for d, x in days.items():
        st._write_day(tf, d, x)


class Dollar:
    """The dollar's movement by the other pairs' finished candles (specification sections 4.1 and 4.3).

    breadth(pair, t): for D5, H4_6 and H1_6, the mean of the six other pairs' log returns, each turned so that up is a stronger
    dollar, at the last moment the market's own candles of that size ended by t. All six must have the finished candle at both ends
    there; else it is UNKNOWN. agreement(t): EUR/USD against USD/JPY over five finished daily candles."""

    HORIZONS = {"D5": ("1d", 5), "H4_6": ("4h", 6), "H1_6": ("1h", 6)}

    def __init__(self, closes: dict):
        """closes: pair -> timeframe -> [(end, mid close)] of whole candles, in time order."""
        self.at = {p: {tf: dict(v) for tf, v in x.items()} for p, x in closes.items()}
        self.ends = {tf: sorted({e for x in closes.values() for e, _ in x[tf]}) for tf in ("1d", "4h", "1h")}
        self.memo: dict = {}

    @staticmethod
    def sign(pair: str) -> int:
        return 1 if pair.startswith("USD") else -1

    def _ends(self, tf: str, n: int, t: datetime) -> tuple | None:
        k = bisect_right(self.ends[tf], t) - 1
        return None if k < n else (self.ends[tf][k], self.ends[tf][k - n])

    def ret(self, pair: str, tf: str, ends: tuple) -> float | None:
        from math import log
        a, b = (self.at.get(pair, {}).get(tf, {}).get(x) for x in ends)          # a pair that is switched off is not there: unknown
        return None if a is None or b is None else log(a / b)

    def breadth(self, pair: str, t: datetime) -> dict:
        out = {}
        for h, (tf, n) in self.HORIZONS.items():
            e = self._ends(tf, n, t)
            key = (h, pair, e)
            if key not in self.memo:
                got = None
                if e is not None:
                    rs = [(p, self.ret(p, tf, e)) for p in SEVEN if p != pair]
                    if all(r is not None for _, r in rs):
                        got = sum(self.sign(p) * r for p, r in rs) / 6
                self.memo[key] = got
            out[h] = self.memo[key]
        return out

    def says(self, pair: str, direction: str, t: datetime) -> dict:
        """horizon -> SUPPORT, CONTRADICT, NEUTRAL or UNKNOWN for a trade of the pair that way."""
        want = self.sign(pair) * (1 if direction == "up" else -1)
        return {h: "UNKNOWN" if x is None else "NEUTRAL" if x == 0 else "SUPPORT" if x * want > 0 else "CONTRADICT"
                for h, x in self.breadth(pair, t).items()}

    def agreement(self, t: datetime) -> str:
        e = self._ends("1d", 5, t)
        a, b = (None, None) if e is None else (self.ret(p, "1d", e) for p in ("EURUSD", "USDJPY"))
        return "unresolved" if a is None or b is None else "up" if a > 0 > b else "down" if a < 0 < b else "unresolved"


def news(pairs: tuple, start: datetime, end: datetime) -> tuple[dict, dict]:
    """(pair -> [(release, name)] of the big releases by the bot's own table, currency -> why its big releases are not known)."""
    from news.calendar import big_news_windows
    cal = json.loads(NEWS.read_text())
    ev = cal["events"]
    s = settings("GBPUSD")
    names = dict(s.news.country_currencies)
    seen: dict = {}
    for x in ev:
        c = names.get(x["country"])
        if c and x["impact"] in s.news.table_impacts:
            seen[c] = seen.get(c, 0) + 1
    out = {}
    for p in pairs:
        got: dict = {}
        for w in big_news_windows(s, p, start, end, ev):
            got.setdefault((w.release_utc, w.event), None)
        out[p] = sorted(got)
    missing = {c: "the calendar marks none of its releases with an impact the news table reads"
               for c in {x for p in pairs for x in (p[:3], p[3:])} if not seen.get(c)}
    return out, missing


if __name__ == "__main__":
    if sys.argv[1] == "store":
        for x in sys.argv[2:]:
            build_store(x)
