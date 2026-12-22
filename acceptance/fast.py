"""Accelerator for the replay only: repeated reads and repeated arithmetic. No trading rule, idea, refusal, verdict or
order is ever remembered: every one is worked out by the deployed code on every price, tick and candle.

What is remembered, and why it cannot be stale:
  candle files     a day's candles as parsed, dropped when this process (the only writer) writes that day
  parse_iso, price text -> value, pure
  ema              the same recurrence, continued from the finished candles instead of restarted (same Decimal steps)
  build (levels)   price levels from stored candles at a time: a pure function of (stored candles, time); dropped when
                   any candle is written
Off: nothing in this file is imported."""
from __future__ import annotations

import functools
import os
import sys

VERSION = {"n": 0}
ADDED: list = []                                            # for each write, the earliest end of a candle it added or changed


CALENDAR = {"n": 0}
READY: dict = {}                                            # table name -> how a prepared result is put in (prepare.py)


def still(n: int, at) -> bool:
    """Nothing finished by `at` has been written since version n."""
    return all(e > at for e in ADDED[n:])


def swap(old, new) -> int:
    """Every module that imported `old` by name gets `new`."""
    n = 0
    for m in list(sys.modules.values()):
        d = getattr(m, "__dict__", None)
        if not d or m.__name__ == __name__:
            continue
        for k, v in list(d.items()):
            if v is old:
                d[k] = new; n += 1
    assert n, old
    return n


def install(settings) -> None:
    from prices import indicators, model, store as st
    os.fsync = lambda fd: None                              # a sandbox does not need to survive a power cut
    swap(model.parse_iso, functools.lru_cache(None)(model.parse_iso))
    real_price = model.price
    text_price = functools.lru_cache(None)(real_price)
    swap(real_price, lambda x: text_price(x) if type(x) is str else real_price(x))
    _store(st)
    _ema(indicators)
    _features()
    _calendar()
    _settings(settings)
    _levels()
    _higher()
    _due()
    _snapshot()
    _fork()
    _news()
    _folders()
    _copies()
    _json()
    _bars()
    from planner import zones
    _tests(zones)
    import gc; gc.collect(); gc.freeze(); gc.set_threshold(200_000, 50, 50)


def _store(st) -> None:
    C = st.CandleStore
    read, days, write = C.read_day, C.days, C._write_day
    rows, listing = {}, {}

    def read_day(self, tf, day):
        k = (self.folder, tf, day)
        got = rows.get(k)
        if got is None:
            got = rows[k] = tuple(read(self, tf, day))
        return list(got)

    def days_(self, tf):
        k = (self.folder, tf)
        got = listing.get(k)
        if got is None:
            got = listing[k] = tuple(days(self, tf))
        return list(got)

    def _write_day(self, tf, day, candles):
        before = {(c.start, c.end): c for c in read_day(self, tf, day)}
        write(self, tf, day, candles)
        rows.pop((self.folder, tf, day), None); listing.pop((self.folder, tf), None)
        now = {(c.start, c.end): c for c in candles}
        ends = [k[1] for k in before.keys() | now.keys() if before.get(k) != now.get(k)]
        if ends: ADDED.append(min(ends)); VERSION["n"] += 1
    C.read_day, C.days, C._write_day = read_day, days_, _write_day
    from market_structure.htf import StatMemoStore          # its own check of the files' times is the same guarantee
    StatMemoStore.read_day, StatMemoStore.days = read_day, days_


class Series:
    """An indicator that runs forward candle by candle: the values already worked out for a list are kept and only the
    candles added since are worked out, with the deployed function's own arithmetic. A list that does not begin with a
    kept one goes to the deployed function's steps from its start."""
    def __init__(self, begin, step, keep=8):
        self.begin, self.step, self.keep, self.slots = begin, step, keep, {}

    def __call__(self, candles, *key):
        cs = candles if type(candles) is list else list(candles)
        n = len(cs)
        slots = self.slots.setdefault(key, [])
        hit = None
        for i, (base, out, state) in enumerate(slots):
            m = len(base)
            if m > n or hit is not None and m <= hit[0] or base[0] != cs[0] or base[-1] != cs[m - 1]: continue
            if base == (cs if m == n else cs[:m]):
                hit = (m, out, state, i)
        if hit is None:
            m, out, state = 0, {}, self.begin(*key)
        else:
            m, out, state, i = hit
            if m == n:
                return dict(out)
            out = dict(out)
        for c in cs[m:n - 1]:
            state = self.step(state, c, out)
        if n > 1 and m < n - 1:                             # keep the list without its last candle (it may be forming)
            slots.insert(0, (cs[:n - 1], dict(out), state)); del slots[self.keep:]
        self.step(state, cs[n - 1], out)
        return out


def _ema(ind) -> None:
    D = ind.Decimal

    def run(p):                                             # _ema_values, one value at a time: state (seen, sum or ema)
        k = D(2) / D(p + 1)

        def step(st, x):
            seen, e = st
            if seen < p:
                e = e + x; seen += 1
                return ((seen, e / D(p)), True) if seen == p else ((seen, e), False)
            return (seen, e + (x - e) * k), True
        return step
    runs = functools.lru_cache(None)(run)
    ema_s = Series(lambda side, p: (0, 0), None)

    def ema_step(side, p):
        r, name = runs(p), f"{side}_close"

        def step(st, c, out):
            st, ok = r(st, getattr(c, name))
            if ok: out[c.start] = st[1]
            return st
        return step
    ema_steps = functools.lru_cache(None)(ema_step)
    series: dict = {}

    def ema(candles, side, periods):
        s = series.get(("e", side, periods))
        if s is None:
            s = series[("e", side, periods)] = Series(lambda: (0, 0), ema_steps(side, periods))
        return s(candles) if len(candles) else {}
    del ema_s

    def macd(candles, side, fast, slow, signal):
        key = ("m", side, fast, slow, signal)
        s = series.get(key)
        if s is None:
            rf, rs, rg, name, M = runs(fast), runs(slow), runs(signal), f"{side}_close", ind.Macd

            def step(st, c, out):
                f, w, g = st; x = getattr(c, name)
                f, a = rf(f, x); w, b = rs(w, x)
                if b:
                    line = f[1] - w[1]
                    g, ok = rg(g, line)
                    if ok: out[c.start] = M(c.start, line, g[1], line - g[1])
                return f, w, g
            assert fast <= slow
            s = series[key] = Series(lambda: ((0, 0), (0, 0), (0, 0)), step)
        return s(candles) if len(candles) else {}

    def rsi(candles, side, periods):
        key = ("r", side, periods)
        s = series.get(key)
        if s is None:
            n, name, Z = D(periods), f"{side}_close", D(0)

            def step(st, c, out):
                seen, last, gain, loss = st; x = getattr(c, name)
                if last is None: return 1, x, 0, 0
                d = x - last; up, dn = max(d, Z), max(-d, Z)
                if seen <= periods:
                    gain, loss = gain + up, loss + dn
                    if seen == periods: gain, loss = gain / n, loss / n
                else:
                    gain, loss = (gain * (n - 1) + up) / n, (loss * (n - 1) + dn) / n
                if seen >= periods:
                    out[c.start] = (D(50) if gain == 0 else D(100)) if loss == 0 else D(100) - D(100) / (1 + gain / loss)
                return seen + 1, x, gain, loss
            s = series[key] = Series(lambda: (0, None, 0, 0), step)
        return s(candles) if len(candles) else {}

    real_b, bands = ind.bollinger, {}

    def bollinger(candles, side, periods, std_devs):
        """Each band needs only its own `periods` candles: bands already worked out for the same run of candles stay."""
        cs = candles if type(candles) is list else list(candles)
        key = (side, periods, std_devs); slots = bands.setdefault(key, []); n = len(cs)
        if n < periods: return {}
        for i, (base, got, at) in enumerate(slots):
            k = at.get(id(cs[0]))
            if k is None or base[k] is not cs[0]: continue
            m = min(len(base) - k, n)
            if m < periods or base[k:k + m] != cs[:m]: continue
            out = {c.start: got[c.start] for c in cs[periods - 1:m]}
            if m < n: out.update(real_b(cs[m - periods + 1:], side, periods, std_devs))
            break
        else:
            m, out = 0, real_b(cs, side, periods, std_devs)
        if n - m > 1:
            head = cs[:-1]
            slots.insert(0, (head, dict(out), {id(c): j for j, c in enumerate(head)})); del slots[8:]
        return out
    for name, new in (("ema", ema), ("macd", macd), ("rsi", rsi), ("bollinger", bollinger)):
        swap(getattr(ind, name), new)


def _features() -> None:
    """analyser.features.compute: the deployed function's own source, resumed at the first candle not yet worked out
    instead of at the first candle. Every line of its rules is the deployed line; if its shape changes this refuses."""
    import inspect
    from analyser import features as fe
    real = fe.compute; src = inspect.getsource(real)
    for a, b in (("def compute(candles: Sequence[Candle], settings: Any) -> list[Features]:", "def compute(candles, settings, _from, _out, _stacks, _run):"),
                 ("    out: list[Features] = []\n", "    out = _out\n"), ("    stacks: list[str | None] = []\n", "    stacks = _stacks\n"),
                 ("    run = 0\n", "    run = _run\n"), ("    for i, c in enumerate(candles):\n", "    for i, c in enumerate(candles[_from:], _from):\n"),
                 ("    return out\n", "    return out, stacks, run\n")):
        assert src.count(a) == 1, ("the analyser's features have changed shape: review the accelerator", a)
        src = src.replace(a, b)
    ns = fe.__dict__; keep = real; exec(compile(src, fe.__file__, "exec"), ns); resumed = ns["compute"]; ns["compute"] = keep
    kept: list = []                                         # (settings, candles, out, stacks, run), newest first
    windows: dict = {}

    def compute(candles, settings):
        cs = candles if type(candles) is list else list(candles); n = len(cs)
        if n and n <= 400:                                  # a short window ending at one candle: several ask for the same
            k = (cs[0].start, n, cs[-1].start); got = windows.get(k)
            if got is not None and (got[0] is None or got[0] == cs):
                assert len(got[1]) == n, "a prepared window is not as long as its candles"
                return list(got[1])
            out = resumed(cs, settings, 0, [], [], 0)[0]
            if len(windows) > 6000: windows.clear()
            windows[k] = (cs, out); return list(out)
        for i, (st, base, out, stacks, run) in enumerate(kept):
            m = len(base)
            if st is settings and m <= n and base == (cs if m == n else cs[:m]):
                if m == n: return list(out)
                break
        else:
            m, out, stacks, run, i = 0, [], [], 0, None
        out, stacks, run = resumed(cs, settings, m, list(out), list(stacks), run)
        if i is not None: del kept[i]
        kept.insert(0, (settings, cs, out, stacks, run)); del kept[4:]
        return list(out)
    READY["window"] = lambda k, _folder, v: windows.__setitem__(k, (None, v))
    swap(real, compute)


def _calendar() -> None:
    """Market hours and candle boundaries: pure functions of (settings, instant)."""
    from datetime import timedelta, timezone
    from prices import calendar as cal
    H, B = cal.MarketHours, cal.Boundaries
    session, regular, bucket, slots = H.session, B.regular, B.bucket, H.open_slots
    hold: dict = {}

    def hk(h):
        return (h.opens_day, h.opens_at, h.opens_zone, h.closes_day, h.closes_at, h.closes_zone)
    s_, r_, b_, o_ = {}, {}, {}, {}

    def session2(self, t):
        d = self.__dict__.get("_memo")
        if d is None: d = self.__dict__["_memo"] = s_.setdefault(hk(self), {})
        got = d.get(t)
        if got is None: got = d[t] = session(self, t)
        return got

    five = timedelta(minutes=5)

    def inside(h, start, end):
        """How many 5-minute starts, when the whole span lies in one trading week and starts on a 5-minute mark."""
        if start.minute % 5 or start.second or start.microsecond or end <= start: return None
        o, c = h.session(start)
        return -(-(end - start) // five) if o <= start and end <= c else None

    def by_boundary(real, table):
        def f(self, tf, t):
            name = "_m" + str(id(table)); d = self.__dict__.get(name)
            if d is None:
                hold[id(self.c)] = self.c
                d = self.__dict__[name] = table.setdefault((id(self.c), hk(self.hours)), {})
            got = d.get((tf, t))
            if got is None: got = d[(tf, t)] = real(self, tf, t)
            return got
        return f

    def open_slots(self, start, end):
        d = self.__dict__.get("_slots")
        if d is None: d = self.__dict__["_slots"] = o_.setdefault(hk(self), {})
        got = d.get((start, end))
        if got is None:
            n = inside(self, start, end); u = start.astimezone(timezone.utc)
            got = d[(start, end)] = tuple(slots(self, start, end)) if n is None else tuple(u + five * i for i in range(n))
        return iter(got)
    parts, p_ = B.expected_parts, {}

    def expected_parts(self, start, end):
        d = self.__dict__.get("_parts")
        if d is None: d = self.__dict__["_parts"] = p_.setdefault(hk(self.hours), {})
        got = d.get((start, end))
        if got is None:
            n = inside(self.hours, start, end); got = d[(start, end)] = parts(self, start, end) if n is None else n
        return got
    B.expected_parts = expected_parts
    H.session, H.open_slots, B.regular, B.bucket = session2, open_slots, by_boundary(regular, r_), by_boundary(bucket, b_)


def _settings(s) -> None:
    """The pair's settings object asks its base for every section by name: the same sections, held directly."""
    base = object.__getattribute__(s, "_base")
    for k, v in vars(base).items():
        if not k.startswith("_") and k not in vars(s):
            object.__setattr__(s, k, v)


def _higher() -> None:
    """The daily and 4-hour readings at an hour, worked out once for the consumers that each ask for the same hour."""
    from analyser import context as cx
    from news import finnhub
    real, kept, write = cx.higher_layers, {}, finnhub._write

    def higher_layers(settings, store, at, calendar=None):
        if calendar is not None: return real(settings, store, at, calendar)
        k = (str(store.folder), at); got = kept.get(k)
        if got is None or got[2] != CALENDAR["n"] or not still(got[0], at):
            got = kept[k] = (VERSION["n"], real(settings, store, at), CALENDAR["n"])
        elif CALENDAR["n"] not in told:                     # a reading prepared by a helper: the log of releases in no row
            from news import calendar as nc                 # of the news table is written here, where the reading would
            nc.big_news_windows(settings, settings.market.pair, at, at)
        told.add(CALENDAR["n"])
        return got[1]
    told: set = set()
    READY["higher"] = lambda at, folder, v: kept.__setitem__((str(folder), at), (VERSION["n"], v, CALENDAR["n"]))

    def _write(settings, data):
        write(settings, data); CALENDAR["n"] += 1            # the calendar changed: nothing worked out before stands
    swap(real, higher_layers); swap(write, _write)


def _tests(zones) -> None:
    """Zone tests over the hourly history: the deployed count_tests, given only the candles added since the last count.
    A count stopped "not armed" is carried on by first giving the deployed function a candle that covers the zone."""
    import bisect
    from decimal import Decimal
    real, kept = zones.count_tests, {}
    interacts, clear, Candle, start_of = zones.interacts, zones.wholly_clear, zones.Candle, lambda c: c.start

    def armed_after(settings, z, cs, armed):
        for c in reversed(cs):
            if clear(settings, c, z.low, z.high): return True
            if interacts(settings, c, z.low, z.high, True) or interacts(settings, c, z.low, z.high, False): return False
        return armed

    def count_tests(settings, z, hourly, since):
        cs = hourly if type(hourly) is list else list(hourly)
        if since is not None: cs = cs[bisect.bisect_left(cs, since, key=start_of):]
        if not cs: return 0
        k = (id(settings), z.low, z.high, since); got = kept.get(k); fits = False
        if got is not None:
            base, n, armed = got; off = bisect.bisect_left(base, cs[0].start, key=start_of); m = len(base) - off
            # candles that have left the front of the window never touched the zone: the count starts the same without them
            fits = 0 < m <= len(cs) and cs[:m] == base[off:] and not any(
                interacts(settings, c, z.low, z.high, u) for c in base[:off] for u in (True, False))
        if fits:
            new = cs[m:]
            if not new:
                kept[k] = (cs, n, armed); return n
            if armed:
                n += real(settings, z, new, None)
            else:
                a, b = z.low, z.high; c = new[0]
                cover = Candle(c.timeframe, c.start, c.end, a, b, a, b, a, b, a, b)
                n += real(settings, z, [cover, *new], None) - 1
            armed = armed_after(settings, z, new, armed)
        else:
            n, armed = real(settings, z, cs, None), armed_after(settings, z, cs, True)
        if len(kept) > 20000: kept.clear()
        kept[k] = (cs, n, armed)
        return n
    swap(real, count_tests)


def _snapshot() -> None:
    """The planner's market snapshot at a time (read only), made once for its two directions; and confirmed swings of the
    same list of candles, found once."""
    from planner import measure, structure
    real, kept, sreal, found = measure.snapshot, [], structure.swings, {}

    def snapshot(settings, store, as_of):
        for f, at, n, v in kept:
            if at == as_of and f == store.folder and still(n, as_of): return v
        v = real(settings, store, as_of); kept.insert(0, (store.folder, as_of, VERSION["n"], v)); del kept[3:]
        return v

    def swings(settings, candles, timeframe, min_move=None):
        cs = list(candles); slots = found.setdefault((timeframe, min_move), [])
        for base, got in slots:
            if len(base) == len(cs) and base == cs: return list(got)
        got = sreal(settings, cs, timeframe, min_move); slots.insert(0, (cs, got)); del slots[4:]
        return list(got)
    swap(real, snapshot); swap(sreal, swings)


def _fork() -> None:
    """strategies.replay.fork copies each strategy every second. Its lists of finished candles and of notes (tuples of
    times, words and numbers) hold only things that never change: the list is copied, its members shared. Everything
    else goes through the deployed copy, unchanged."""
    import copy
    from collections import deque
    from datetime import datetime
    from decimal import Decimal
    from prices.model import Candle
    from strategies import replay
    real = replay.fork
    plain = {str, int, float, bool, type(None), datetime, Decimal, Candle}; seen: dict = {}

    def fork(strategy):
        if hasattr(strategy, "fork"): return strategy.fork()
        memo = {}
        for v in vars(strategy).values():
            if not isinstance(v, (list, dict, deque, set)): memo[id(v)] = v
            elif type(v) in (list, deque) and v:
                got = seen.get(id(v)); mark = (len(v), id(v[0]), id(v[-1]))
                if got is not None and got[0] is v and got[1] == mark:      # looked at already, nothing added since
                    memo[id(v)] = copy.copy(v); continue
                kinds = set(map(type, v))
                if kinds <= plain or (kinds == {tuple} and all(plain.issuperset(map(type, x)) for x in v)):
                    memo[id(v)] = copy.copy(v); seen[id(v)] = (v, mark)
        return copy.deepcopy(strategy, memo)
    swap(real, fork)


def _news() -> None:
    """The news calendar file, parsed again only when it has been written (this process is its only writer), and its BIG
    releases, listed once by the deployed function for each calendar as written; which of them touch the time asked about
    is worked out at every call. Whether news stops a trade is always decided by the deployed code."""
    from datetime import datetime, timezone
    from news import calendar as nc, finnhub
    real, kept = finnhub.read_store, {}
    windows, listed = nc.big_news_windows, {}
    FIRST, LAST = datetime(1990, 1, 1, tzinfo=timezone.utc), datetime(2200, 1, 1, tzinfo=timezone.utc)

    def read_store(settings):
        k = str(settings.news.folder); got = kept.get(k)
        if got is None or got[0] != CALENDAR["n"]: got = kept[k] = (CALENDAR["n"], real(settings))
        return {**got[1], "events": list(got[1]["events"])}

    def big_news_windows(settings, pair, start, end, calendar=None):
        if calendar is not None: return windows(settings, pair, start, end, calendar)
        k = (id(settings), pair); got = listed.get(k)
        if got is None or got[0] != CALENDAR["n"]: got = listed[k] = (CALENDAR["n"], windows(settings, pair, FIRST, LAST), settings)
        return [w for w in got[1] if not (w.no_new_trades_from >= end or w.no_new_trades_until <= start)]
    swap(real, read_store); swap(windows, big_news_windows)


def _copies() -> None:
    """copy.deepcopy for plain records, lists and dictionaries, without the general machinery: things that never change are
    shared, everything unusual goes to the real one with the same memo."""
    import copy
    import copyreg
    from datetime import date, datetime, timedelta
    from decimal import Decimal
    real, none, plain = copy.deepcopy, object(), {}
    fixed = {str, int, float, bool, type(None), datetime, date, timedelta, Decimal}

    def is_plain(t):
        return (t.__new__ is object.__new__ and t.__reduce_ex__ is object.__reduce_ex__ and t.__reduce__ is object.__reduce__
                and not any(hasattr(t, n) for n in ("__deepcopy__", "__setstate__", "__slots__"))
                and t.__getstate__ is object.__getstate__ and t not in copyreg.dispatch_table and "__dict__" in dir(t)
                and not issubclass(t, (type, BaseException, dict, list, tuple, set)))

    def deepcopy(x, memo=None, _nil=none):
        t = type(x)
        if t in fixed: return x
        if memo is None: memo = {}
        k = id(x); y = memo.get(k, none)
        if y is not none: return y
        if t is dict:
            y = memo[k] = {}
            for a, b in x.items(): y[deepcopy(a, memo)] = b if type(b) in fixed else deepcopy(b, memo)
            return y
        if t is list:
            y = memo[k] = []
            for b in x: y.append(b if type(b) in fixed else deepcopy(b, memo))
            return y
        ok = plain.get(t)
        if ok is None: ok = plain[t] = is_plain(t)
        if not ok: return real(x, memo)
        y = memo[k] = object.__new__(t); into = y.__dict__
        for a, b in x.__dict__.items(): into[a] = b if type(b) in fixed else deepcopy(b, memo)
        return y
    copy.deepcopy = deepcopy


def _json() -> None:
    """json.dumps(indent=...) without the generators: the same text; anything unusual goes to the real one."""
    import json
    real, q, text = json.dumps, json.encoder.encode_basestring_ascii, int.__repr__

    class Odd(Exception): pass

    def enc(v, nl, ind, default, sort):
        t = type(v)
        if t is str: return q(v)
        if v is None: return "null"
        if t is bool: return "true" if v else "false"
        if t is int: return text(v)
        if t is float:
            if v != v or v in (float("inf"), float("-inf")): raise Odd
            return float.__repr__(v)
        inner = nl + ind
        if t is dict:
            if not v: return "{}"
            out = []
            for k, x in (sorted(v.items()) if sort else v.items()):
                if type(k) is not str: raise Odd
                out.append(q(k) + ": " + (q(x) if type(x) is str else enc(x, inner, ind, default, sort)))
            return "{" + inner + ("," + inner).join(out) + nl + "}"
        if t is list or t is tuple:
            if not v: return "[]"
            return "[" + inner + ("," + inner).join([q(x) if type(x) is str else enc(x, inner, ind, default, sort) for x in v]) + nl + "]"
        if default is None or isinstance(v, (str, int, float, list, tuple, dict)): raise Odd
        return enc(default(v), nl, ind, default, sort)

    def dumps(obj, *a, **k):
        if a or not isinstance(k.get("indent"), int) or not k.keys() <= {"indent", "default", "sort_keys"}: return real(obj, *a, **k)
        try: return enc(obj, "\n", " " * k["indent"], k.get("default"), k.get("sort_keys", False))
        except (Odd, RecursionError): return real(obj, **k)
    json.dumps = dumps


def _bars() -> None:
    """The planner's bigger bars from 5-minute candles: the bars before the last one kept are the same when the candles
    before it are; the deployed function builds from the last kept bar on."""
    from planner.projection import bars
    real, kept = bars.build, {}

    def build(c5, tf):
        if not c5 or tf in ("1d", "1w", "1dfx", "1wfx", "1duk"): return real(c5, tf)
        slots = kept.setdefault(tf, []); out = None
        for i, (base, got) in enumerate(slots):
            m = len(base)
            if m <= len(c5) and base[0] == c5[0] and base[-1] == c5[m - 1] and base == c5[:m]:
                k = got[-1]["i0"]; out = [dict(b) for b in got[:-1]]
                for b in real(c5[k:], tf):
                    b["i0"] += k; b["i1"] += k; out.append(b)
                del slots[i]; break
        if out is None: out = real(c5, tf)
        slots.insert(0, (c5[:], [dict(b) for b in out])); del slots[5:]
        return out
    bars.build = build


def _folders() -> None:
    """A folder already made in this sandbox is not asked for again (nothing here removes folders)."""
    from pathlib import Path
    real, made = Path.mkdir, set()

    def mkdir(self, mode=0o777, parents=False, exist_ok=False):
        if exist_ok and self in made: return
        real(self, mode, parents, exist_ok); made.add(self)
    Path.mkdir = mkdir


def _due() -> None:
    """The shared structure asks at every candle which daily and weekly candles are new, first listing every 5-minute
    start since the beginning. The deployed method is asked only when there is one it has not been given."""
    from datetime import timedelta
    from market_structure.htf import Live
    real = Live._higher_due

    def _higher_due(self, t):
        if all((tf, c.end) in self.fed or c.end > t for tf in ("1d", "1w") for c in self.st.read_range(tf, t - timedelta(days=21), t)):
            return []
        return real(self, t)
    Live._higher_due = _higher_due


def _levels() -> None:
    from levels import current
    real, kept = current.build, {}

    def build(settings, store, as_of):
        k = (store.folder, as_of)
        got = kept.get(k)
        if got is None or not still(got[0], as_of):
            got = kept[k] = (VERSION["n"], real(settings, store, as_of))
        return got[1]
    READY["levels"] = lambda at, folder, v: kept.__setitem__((folder, at), (VERSION["n"], v))
    swap(real, build)
