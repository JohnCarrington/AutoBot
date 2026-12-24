"""Speed for the replay without a line of production's rules in it. Every value comes from calling the function that is in the
code NOW; what is added is only that a call with exactly the same inputs as an earlier one gets that call's answer.
Four ways a call can have been answered already:
 1. the same call, made before, here or in a helper process (prepare.py);
 2. a list of candles that only grows (RUNS_ON): the function is run once on the list with the rest of the recorded day behind
    it, and its answer up to candle n is the answer for the first n candles. That holds only if the function never looks
    ahead, so it is tried against the direct call for the first two lengths and then every 24th;
 3. a list that ends in the candle now forming: the function is run once with a stand-in for that candle whose prices are "not
    known yet" and note the arithmetic the function does with them (Later); the same arithmetic, in the same order, is then
    done with each new price. If the function does anything else with a price, nothing is kept;
 4. a time that the function only compares with others (BETWEEN): a stand-in notes what it is compared with; the answer is kept
    for every time between the same two of those. Anything else done with the time: not kept.
"Same inputs" means: equal arguments (lists of candles compared candle by candle), every file the call looked at unchanged
since (seen as it runs, not listed here), and a call that asked for the time is never kept. Hits are checked against the
function itself: the 1st, 2nd, 4th, 8th ... and every 500th; a difference stops the day (Unsafe) and run.py plays that day
again with nothing kept for that function. A name below that no longer exists is simply not kept: slower, never refused.
No idea, refusal, verdict, size, stop or order is in the list: those are worked out every time."""
from __future__ import annotations
import functools, importlib, inspect, itertools, marshal, operator, os, pickle, re, sys, threading, time, types
from datetime import date, datetime, time as dtime, timedelta, timezone
from decimal import Decimal

# calculations on candles, levels and calendar text; reading of files. (module, name)
KEPT = [
    ("prices.store", "CandleStore.read_range"), ("analyser.indicators", "last_candles"), ("prices.store", "CandleStore.read_day"), ("prices.store", "CandleStore.days"),
    ("prices.indicators", "ema"), ("prices.indicators", "macd"), ("prices.indicators", "rsi"), ("prices.indicators", "bollinger"),
    ("analyser.features", "compute"), ("analyser.context", "higher_layers"), ("levels.current", "build"),
    ("planner.measure", "snapshot"), ("planner.measure", "four_hour_from_hourly"), ("planner.structure", "swings"), ("planner.zones", "count_tests"),
    ("records.book", "Book.closed_trades"), ("news.finnhub", "read_store"), ("news.calendar", "big_news_windows"), ("news.table", "load_headline"), ("news.table", "UnmatchedLog.seen"),
]
# one value in, one value out: no files, no clock (made sure of for the first calls of each)
SMALL = [("prices.model", "parse_iso"), ("prices.model", "price"), ("prices.calendar", "MarketHours.session"), ("prices.calendar", "MarketHours.open_slots"),
         ("prices.calendar", "Boundaries.regular"), ("prices.calendar", "Boundaries.bucket"), ("prices.calendar", "Boundaries.expected_parts"),
         ("prices.calendar", "floor_5m"), ("news.calendar", "currency_of"), ("news.calendar", "classify"), ("news.calendar", "expected_direction")]
# asked of the settings alone, millions of times; the settings cannot be changed while the bot runs (config/pairs.py)
OF_SETTINGS = [("planner.measure", "ppp"), ("planner.measure", "side_of"), ("analyser.states", "switch_on")]
RUNS_ON = {"prices.indicators:ema", "prices.indicators:macd", "prices.indicators:rsi", "prices.indicators:bollinger", "analyser.features:compute"}
LONG = 1000                                                 # candles: shorter lists are windows that move, not lists that grow
ALL: dict = {}                                              # recorded finished 5-minute candles by start, and in order (replay.py)
OFF = set(filter(None, os.environ.get("ACCEPTANCE_NO_REUSE", "").split(",")))
STATS: dict = {}; MISSING: list = []; TABLES: dict = {}


class Unsafe(BaseException):                                # not an Exception: production's own handlers must not swallow it
    def __init__(self, name):
        super().__init__(name); f = os.environ.get("ACCEPTANCE_UNSAFE")
        if f:                                               # written down too: raised on a thread it would only end that thread
            with open(f, "a") as h: h.write(name + "\n")


# ---- what a call looks at ---------------------------------------------------------------------------------------------
class _Watch(threading.local):                              # each thread watches its own calls (the warm-up runs beside the start)
    def __init__(self): self.stack = []


class SEEN:
    ver: dict = {}; known: set = set(); n = 0; clock = 0


Watch = _Watch()


def touched(p) -> None:
    """A file or folder was written, renamed or removed."""
    if isinstance(p, int): return
    p = os.path.abspath(os.fsdecode(p)); d = os.path.dirname(p)
    for x in (p, d):
        SEEN.ver[x] = SEEN.ver.get(x, 0) + 1
        if x in SEEN.known: SEEN.n += 1


def looked(p) -> None:
    if Watch.stack and isinstance(p, (str, bytes, os.PathLike)): Watch.stack[-1].add(os.path.abspath(os.fsdecode(p)))


def _audit(event, args):
    if event == "open":
        p, _m, flags = args
        if isinstance(p, int): return
        if (flags or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND): touched(p)
        else: looked(p)
    elif event in ("os.listdir", "os.scandir"): looked(args[0] or ".")
    elif event == "os.rename": touched(args[0]); touched(args[1])
    elif event in ("os.remove", "os.rmdir", "os.mkdir", "os.truncate", "os.link", "os.utime"): touched(args[1] if event == "os.link" else args[0])


def clock_read() -> None:
    SEEN.clock += 1


def run(f, a, k):
    """The function itself, and what it looked at: (value, files with their versions or None if it asked for the time)."""
    seen: set = set(); Watch.stack.append(seen); c = SEEN.clock
    try: v = f(*a, **k)
    finally:
        Watch.stack.pop()
        if Watch.stack: Watch.stack[-1] |= seen
    if SEEN.clock != c: return v, None
    SEEN.known |= seen
    return v, tuple((p, SEEN.ver.get(p, 0)) for p in seen)


# ---- equal arguments --------------------------------------------------------------------------------------------------
class Odd(Exception): pass


SCALAR = {str, int, float, bool, type(None), datetime, date, dtime, timedelta, Decimal}
HOLD: dict = {}


def part(x, lists):
    t = type(x)
    if t in SCALAR: return x if t is str or x is None else (x, str(x.tzinfo)) if t is datetime else (t, str(x))
    if t is list or t is tuple:
        if len(x) > 6 or (x and type(x[0]) not in SCALAR):
            lists.append(x); a, b = x[0], x[-1]
            return ("list", t is list, len(x), getattr(a, "start", None) if type(a) not in SCALAR else a, getattr(b, "start", None) if type(b) not in SCALAR else b)
        return (t, tuple(part(y, lists) for y in x))
    if t.__name__ == "PairSettings": return which(x)
    folder = getattr(x, "folder", None)
    if folder is not None and hasattr(x, "read_day"): return ("store", t, str(folder))   # what it holds is on disk, and files are watched
    if t is dict: raise Odd
    p = getattr(t, "__dataclass_params__", None)
    if p is not None and p.frozen: return (t, tuple([part(getattr(x, n), lists) for n in t.__dataclass_fields__]))
    if p is not None and t.__module__ == "planner.zones": return (t, tuple([deep(getattr(x, n)) for n in t.__dataclass_fields__]))   # made anew each time
    HOLD[id(x)] = x; return ("object", id(x))               # the settings, a pair's market hours: the same object


def which(x) -> tuple:
    """The pair's settings, or the engine's copy of them with the shared assessment on (trading/authority.py operational): made
    anew, the same values. They cannot be changed while the bot runs."""
    return ("settings", x.market.pair, bool(getattr(x.switches, "pma_directional_assessment", False)))


def deep(x):
    """A whole small object by its values."""
    t = type(x)
    if t in (list, tuple): return (t, tuple(map(deep, x)))
    if t is dict: return (t, tuple((deep(a), deep(b)) for a, b in x.items()))
    if t in SCALAR: return x if t is str or x is None else (t, str(x))
    p = getattr(t, "__dataclass_params__", None)
    if p is None or not p.frozen: raise Odd
    hash(x); return x


def text(v) -> str: return re.sub(r" at 0x[0-9a-f]+", "", repr(v))


def copied(v):
    t = type(v); return list(v) if t is list else dict(v) if t is dict else v


def same_list(a, b) -> bool:
    return a is b or len(a) == len(b) and a == b


def fresh(got) -> bool:
    return got[3] == SEEN.n or all(SEEN.ver.get(p, 0) == n for p, n in got[2])


def first(v, cs):
    """The part of an answer for a longer list that belongs to its first candles."""
    if type(v) is list: return v[:len(cs)]
    late = next((i for i, c in enumerate(cs) if c.start in v), len(cs)); got = dict(itertools.islice(v.items(), len(cs) - late))
    return got if got and next(reversed(got)) == cs[-1].start else {c.start: v[c.start] for c in cs if c.start in v}


class Late:
    """The answer for one window of which a helper sent the last value only. Asked for anything before it, the function runs."""
    def __init__(self, n, last, real): self.n, self.last, self.real, self.all = n, last, real, None
    def whole(self):
        if self.all is None: self.all = self.real()
        return self.all
    def __len__(self): return self.n
    def __iter__(self): return iter(self.whole())
    def __repr__(self): return repr(self.whole())
    def __getitem__(self, i):
        if type(i) is slice and i.step is None and i.stop is None and i.start is not None and i.start >= self.n - 1: return [self.last][i.start - self.n + 1:]
        return self.last if i == -1 else self.whole()[i]


def growing(name, f):
    """Ways 2 and 3 for a function of (candles, ...)."""
    whole, forming, part_, tried, st = {}, {}, {}, set(), STATS[name]
    st.update(run_on=0, form=0)

    def g(cs, a, k):
        """(True, answer) or (False, None)."""
        if not ALL or type(cs) is not list or len(cs) < LONG: return False, None
        n, last = len(cs), cs[-1]
        key = a[1:] if not k and all([type(x) is str or type(x) is int for x in a[1:]]) else (deep(list(a[1:])) if name != "analyser.features:compute" else id(a[1]), deep(sorted(k.items())))
        real = ALL["by"].get(last.start)
        if real is not None and (last is real or last == real):
            for base, v in whole.get(key, ()):
                if len(base) >= n and base[0] == cs[0] and base[:n] == cs:
                    st["run_on"] += 1; h = st["run_on"]
                    if n not in tried and (tried.add(n) or len(tried) <= 2 or len(tried) % 24 == 0):
                        st["checks"] += 1; mine, _ = run(f, a, k)
                        if text(mine) != text(first(v, cs)): raise Unsafe(name)
                        return True, mine
                    if part_.get(key, (0, 0, 0))[:2] != (id(v), n): part_[key] = (id(v), n, first(v, cs))
                    return True, copied(part_[key][2])
            i = ALL["at"][last.start]; longer = cs + ALL["list"][i + 1:]
            t = time.perf_counter(); v, files = run(f, (longer, *a[1:]), k); st["real_s"] += time.perf_counter() - t
            if files != () or type(v) not in (list, dict): return False, None
            whole.setdefault(key, []).insert(0, (longer, v)); del whole[key][4:]
            return True, first(v, cs)
        if name != "prices.indicators:ema": return False, None
        slot = forming.get(key)
        if slot is None or slot[0] is not last.start and slot[0] != last.start or len(slot[1]) != n - 1 or slot[1] != cs[:-1]:
            slot = forming[key] = (last.start, cs[:-1], {}, [False])
        if slot[3][0]: return False, None                       # this function does more than arithmetic with the price
        for names, got in slot[2].items():
            pattern = got.get(tuple([getattr(last, x) for x in names]))
            if pattern is not None:
                v = dict(pattern[0]); vals: dict = {}
                for at, x in pattern[1]: v[at] = worked(x, last, vals)
                st["form"] += 1; h = st["form"]
                if h <= 2 or h % 500 == 0:
                    st["checks"] += 1; mine, _ = run(f, a, k)
                    if text(mine) != text(v): raise Unsafe(name)
                return True, v
        spy, seen = spied(last); t = time.perf_counter()
        try: v, files = run(f, (cs[:-1] + [spy], *a[1:]), k)
        except Exception: files = None
        st["real_s"] += time.perf_counter() - t
        if files != () or seen["odd"] or type(v) is not dict or not all(type(x) in SCALAR or type(x) is Later for x in v.values()): slot[3][0] = True; return False, None
        names = tuple(sorted(x for x in seen["read"] if x in type(last).__dataclass_fields__))
        slot[2].setdefault(names, {})[tuple([getattr(last, x) for x in names])] = (v, [(at, x) for at, x in v.items() if type(x) is Later])
        return g(cs, a, k)
    return g


class Later:
    """A price not known yet. It notes the arithmetic done with it, by the function itself, so that the same arithmetic can be
    done with any price; whatever else is done with it (compared, rounded, printed ...) is noted as odd, and nothing is kept."""
    __slots__ = ("do", "a", "b", "seen")
    def __init__(self, do, a, b, seen):
        self.do, self.a, self.b, self.seen = do, a, b, seen
    @property
    def __class__(self): self.seen["odd"] = True; return Later      # isinstance() asks for it


def _sum(op, back):
    def g(self, o):
        if type(o) not in (Decimal, int, Later): self.seen["odd"] = True; return NotImplemented
        return Later(op, o, self, self.seen) if back else Later(op, self, o, self.seen)
    return g


def _odd(n):
    def g(self, *a): object.__getattribute__(self, "seen")["odd"] = True; raise TypeError(f"{n} of a price not known yet")
    return g


for _n in ("add", "sub", "mul", "truediv"):
    setattr(Later, f"__{_n}__", _sum(getattr(operator, _n), False)); setattr(Later, f"__r{_n}__", _sum(getattr(operator, _n), True))
for _n in ("bool", "eq", "ne", "lt", "le", "gt", "ge", "hash", "repr", "str", "format", "float", "int", "round", "abs", "neg", "pos", "pow", "rpow", "floordiv", "rfloordiv", "mod", "rmod", "iter", "len", "index", "reduce_ex", "getattr", "deepcopy", "copy"):
    setattr(Later, f"__{_n}__", _odd(_n))


def worked(x, last, vals):
    """The noted arithmetic, in its own order, with this candle's prices."""
    if type(x) is not Later: return x
    if x.do is None: return getattr(last, x.a)
    v = vals.get(id(x))
    if v is None: v = vals[id(x)] = x.do(worked(x.a, last, vals), worked(x.b, last, vals))
    return v


def spied(c):
    """The forming candle with its prices not known yet, and what is read of it apart from them."""
    T, seen = type(c), {"read": set(), "odd": False}

    class Spy(T):
        def __getattribute__(self, n):
            v = object.__getattribute__(c, n)
            if type(v) is Decimal: return Later(None, n, None, seen)
            seen["read"].add(n); return v
    return object.__new__(Spy), seen


class Asked(datetime):
    """A time that notes what it is compared with, and whether anything else was done with it."""
    def _n(self, o): d = object.__getattribute__(self, "__dict__"); d.setdefault("with_", []).append(o)
    def __lt__(self, o): Asked._n(self, o); return datetime.__lt__(self, o)
    def __le__(self, o): Asked._n(self, o); return datetime.__le__(self, o)
    def __gt__(self, o): Asked._n(self, o); return datetime.__gt__(self, o)
    def __ge__(self, o): Asked._n(self, o); return datetime.__ge__(self, o)
    def __eq__(self, o): Asked._n(self, o); return datetime.__eq__(self, o)
    def __ne__(self, o): Asked._n(self, o); return datetime.__ne__(self, o)


def _otherwise(n):
    f = getattr(datetime, n)

    def g(self, *a): object.__getattribute__(self, "__dict__")["other"] = True; return f(self, *a)
    return g


for _n in ("__getattribute__", "__hash__", "__sub__", "__rsub__", "__add__", "__radd__", "__repr__", "__str__", "__format__", "__reduce_ex__", "__reduce__"): setattr(Asked, _n, _otherwise(_n))


def _date(self, n):
    """The day alone is often asked for: the answer then holds for that day."""
    if n == "date":
        d = datetime.date(self); zone = datetime.tzinfo.__get__(self); at = datetime(d.year, d.month, d.day, tzinfo=zone)
        if zone is timezone.utc: Asked._n(self, at); Asked._n(self, at + timedelta(days=1)); return lambda: d
    object.__getattribute__(self, "__dict__")["other"] = True; return datetime.__getattribute__(self, n)


Asked.__getattribute__ = _date


def unwatched(a, files) -> bool:
    """It was given a store of candles and no file was seen to be read: nothing would tell when the answer is out of date."""
    return not files and any([hasattr(x, "read_day") for x in a])


def remembering() -> None:
    """Production's stores that keep a day file in memory for one candle (MemoStore) or while it is unchanged (StatMemoStore)
    answer without opening it: the file is noted all the same, so that an answer made from it ends when the file changes."""
    for module, name in (("analyser.market_state", "MemoStore"), ("market_structure.htf", "StatMemoStore")):
        o = getattr(importlib.import_module(module), name, None)
        if o is None: MISSING.append(f"{module}:{name}"); continue
        day, days = o.__dict__["read_day"], o.__dict__["days"]

        def read_day(self, tf, d, _f=day):
            if Watch.stack:
                for p in (self._plain(tf, d), self._gz(tf, d), self.folder / tf): looked(p)
            return _f(self, tf, d)

        def days_(self, tf, _f=days):
            if Watch.stack: looked(self.folder / tf)
            return _f(self, tf)
        o.read_day, o.days = read_day, days_


def between(name, f):
    """Way 4: a function that only compares the times it is given (are they before or after a release?). Its answer holds for
    every time that lies between the same two of the things it was compared with."""
    table, st, before = {}, STATS[name], {}; near = {}; st["between"] = 0; n = [0]

    def g(a, k):
        if k or not (whens := [i for i, x in enumerate(a) if type(x) is datetime]): return False, None
        lists: list = []; key = tuple([part(x, lists) if i not in whens else None for i, x in enumerate(a)])
        for got in table.get(key, ()):
            if all(map(same_list, got[0], lists)) and all(a[i] == only if only is not None else (lo is None or lo < a[i]) and (hi is None or a[i] < hi) for i, only, lo, hi in got[1]) and fresh(got[2]):
                got[2][3] = SEEN.n; st["between"] += 1; n[0] += 1
                if Watch.stack: Watch.stack[-1].update(p for p, _ in got[2][2])
                if n[0] % 5000 == 0 or n[0] & (n[0] - 1) == 0:
                    st["checks"] += 1; v, _ = run(f, a, k)
                    if text(v) != text(got[2][1]): raise Unsafe(name)
                return True, copied(got[2][1])
        last = a[whens[-1]]; was = before.get(key); before[key] = last
        near[key] = near.get(key, 0) + 1 if was is not None and abs(last - was) < timedelta(seconds=250) else 0
        if near[key] < 3: return False, None                # stepping through history: hardly ever the same again
        b = list(a)
        for i in whens: x = a[i]; b[i] = Asked(x.year, x.month, x.day, x.hour, x.minute, x.second, x.microsecond, x.tzinfo, fold=x.fold)
        t = time.perf_counter(); v, files = run(f, b, k); st["real_s"] += time.perf_counter() - t
        try: pickle.dumps(v)                                # is one of them in the answer?
        except Exception: return False, None
        limits = []
        for i in whens:
            d = object.__getattribute__(b[i], "__dict__"); seen = d.get("with_", [])
            if "other" in d or any(type(o) is not datetime or o.tzinfo is None for o in seen): return False, None
            limits.append((i, a[i] if any(o == a[i] for o in seen) else None, max((o for o in seen if o < a[i]), default=None), min((o for o in seen if o > a[i]), default=None)))
        if files is None or unwatched(a, files): return True, v
        table.setdefault(key, []).insert(0, [[x if type(x) is tuple else x[:] for x in lists], limits, [None, copied(v), files, SEEN.n]]); del table[key][16:]
        return True, v
    return g


BETWEEN = {"news.calendar:big_news_windows", "analyser.indicators:last_candles", "prices.store:CandleStore.read_range"}
FIRST: dict = {}                                            # name -> what to do just before the first call that has no answer yet


def kept(name, f, keep=20000):
    table = TABLES[name] = {}; st = STATS[name] = {"calls": 0, "hits": 0, "checks": 0, "real_s": 0.0}

    more = growing(name, f) if name in RUNS_ON else None
    times = between(name, f) if name in BETWEEN else None

    def find(a, k):
        lists: list = []; key = tuple([part(x, lists) for x in a] + [(n, part(x, lists)) for n, x in sorted(k.items())])
        for got in table.get(key, ()):
            if len(got[0]) == len(lists) and all(map(same_list, got[0], lists)):
                if fresh(got): got[3] = SEEN.n; return key, lists, got
                if got[3] == -1: continue                   # kept from an earlier run, for another time of the day
                table[key].remove(got); break
        return key, lists, None

    @functools.wraps(f)
    def g(*a, **k):
        st["calls"] += 1
        if name == "analyser.context:higher_layers": st.setdefault("asked", []).append(a)
        if more is not None and a:
            done, v = more(a[0], a, k)
            if done: return v
        if times is not None:
            try: done, v = times(a, k)
            except (Odd, TypeError): done = False
            if done: return v
            if name.startswith(("prices.store", "analyser.indicators")): return f(*a, **k)   # reading candles: cheap by itself
        try: key, lists, got = find(a, k)
        except (Odd, TypeError): return f(*a, **k)
        if got is None and name in FIRST:
            ahead = FIRST.pop(name)
            try: ahead()
            except Exception as e: print(f"{name}: nothing taken from beforehand, {type(e).__name__} {e}", flush=True)   # a guess that failed never changes a result
            return g(*a, **k)
        if got is None:
            t = time.perf_counter(); v, files = run(f, a, k); st["real_s"] += time.perf_counter() - t
            if files is not None and not unwatched(a, files):
                if len(table) > keep: table.clear()
                if name in GIVEN: GIVEN[name].append((a, v, files))
                table.setdefault(key, []).insert(0, [[x if type(x) is tuple else x[:] for x in lists], copied(v), files, SEEN.n]); del table[key][3:]
            return v
        if Watch.stack: Watch.stack[-1].update(p for p, _ in got[2])
        if type(got[1]) is Late: got[1].real = lambda: run(f, a, k)[0]
        st["hits"] += 1; h = st["hits"]
        if h % 500 == 0 or h & (h - 1) == 0:
            st["checks"] += 1; v, _ = run(f, a, k)
            if (text(v[-1]) != text(got[1].last)) if type(got[1]) is Late else text(v) != text(got[1]): raise Unsafe(name)
            return v
        return copied(got[1])
    g.__wrapped__ = f
    return g


def alike(x, y) -> bool:                                    # equal is not enough: 1 and True, one instant in two time zones
    return type(x) is y or type(x) is datetime and x.tzinfo is y


WHO: dict = {}


def hold(v) -> bool:
    HOLD[id(v)] = v; return False


def small(name, f, limit=400_000):
    table = TABLES[name] = {}; st = STATS[name] = {"calls": 0, "hits": 0, "checks": 0, "real_s": 0.0}; n, miss, bad = [0], [0], [False]; method = "." in name.split(":")[1]

    if inspect.isgeneratorfunction(f): real = f; f = functools.wraps(real)(lambda *a: tuple(real(*a))); out = iter      # kept whole, given out one by one
    else: out = lambda v: v                                 # noqa: E731

    def who(o):
        """An object by what it holds (the market's hours are made anew for every use): worked out once for each object."""
        d = o.__dict__; w = d.get("_reuse")
        if w is None:
            w = tuple((x, who(v) if type(v).__name__ == "MarketHours" else deep(v) if type(v) in SCALAR else ("object", id(v))) for x, v in d.items() if not x.startswith("_") and not hold(v))
            d["_reuse"] = w = WHO.setdefault(w, len(WHO))
        return w

    @functools.wraps(f)
    def g(*a, **k):
        if k: return g.__wrapped__(*a, **k)
        try: got = table.get(key := (who(a[0]), *a[1:]) if method else a)
        except TypeError: return out(f(*a))                       # an argument that can change
        if got is None or type(got[1]) is not tuple or not all(map(alike, a, got[1])):
            miss[0] += 1
            if miss[0] < 300 or miss[0] % 64 == 0:          # does it look at anything but its arguments?
                v, files = run(f, a, k)
                if files != (): bad[0] = True
            else: v = f(*a)
            if bad[0]: return out(v)
            if len(table) > limit: table.clear()
            table[key] = (v, tuple([x.tzinfo or datetime if type(x) is datetime else type(x) for x in a])); return out(v)
        n[0] += 1
        if n[0] % 5000 == 0 or n[0] & (n[0] - 1) == 0:
            st["checks"] += 1; st["hits"] = n[0]
            if f(*a) != got[0]: raise Unsafe(name)
        return out(got[0])
    g.__wrapped__ = f
    return g


def swap(old, new) -> None:
    """Every module that imported `old` by name gets `new`."""
    for m in list(sys.modules.values()):
        d = getattr(m, "__dict__", None)
        if d and m.__name__ != __name__:
            for k, v in list(d.items()):
                if v is old: d[k] = new


# Long calls that production makes on a thread of its own while it starts: here in a process of their own, so that the two do
# not wait for each other. The same function with the same arguments; what it made comes back as it is.
APART = [("market_structure.htf", "Live.warmed")]


def _cell(): return types.CellType()


def _fill(cell, v): cell.cell_contents = v[0]


def _members(c, d):
    for n, v in d.items(): setattr(c, n, v)


def _local(code, module, name, defaults, closure):
    """A function made inside another one, as it was: its code and what it holds."""
    return types.FunctionType(marshal.loads(code), sys.modules[module].__dict__, name, defaults, closure)


BEGUN: dict = {}
WARMED: dict = {}                                           # label -> file: what an earlier run made of the same call (kept_answers.py), or where to keep it


def _plain(a, k): return [x if type(x) in SCALAR else type(x).__name__ for x in (*a, *(x for _, x in sorted(k.items())))]


def _call(a, k):
    return tuple([part(x, []) for x in a] + [(n, part(x, [])) for n, x in sorted(k.items())])


def begin(label, *a, **k):
    """A long call that is going to be made, begun already. A guess: used only for the same call, on files unchanged since."""
    f = TABLES.get(label)
    if f is not None: BEGUN[label] = (_call(a, k), f(a, k))


def apart(label, f, settings):
    import copyreg, io, multiprocessing as mp
    st = STATS[label] = {"calls": 0, "hits": 0, "checks": 0, "real_s": 0.0}
    same = [settings, *vars(settings).values(), *vars(object.__getattribute__(settings, "_base")).values()]
    objects = lambda a, k: same + [x for x in (*a, *(x for _, x in sorted(k.items()))) if hasattr(x, "__dict__")]   # noqa: E731

    def start(a, k):
        f_ = WARMED.get(label)
        if f_ is not None and f_.exists():
            r_, w_ = mp.get_context("fork").Pipe(False); was, call, files, got = pickle.loads(f_.read_bytes()); box = os.environ["REGR_SANDBOX"].encode()
            if len(was) == len(box) and call == text(_plain(a, k)):
                class Done:
                    def join(self): pass
                    def kill(self): pass
                class Ready:
                    parts = [pickle.dumps(tuple((p.replace(was.decode(), box.decode(), 1), n) for p, n in files), 5), got.replace(was, box)]
                    def recv_bytes(self): return self.parts.pop(0)
                return Ready(), Done()
        ids = {id(x): i for i, x in enumerate(objects(a, k))}

        class Out(pickle.Pickler):
            def persistent_id(self, x): return ids.get(id(x)) if type(x) not in SCALAR else None
            def reducer_override(self, x):
                d = getattr(x, "__dict__", None)
                if type(x) is types.ModuleType: return importlib.import_module, (x.__name__,)
                if isinstance(x, type) and "<locals>" in x.__qualname__: return type(x), (x.__name__, x.__bases__, {}), {n: v for n, v in vars(x).items() if n not in ("__dict__", "__weakref__")} | {"__qualname__": x.__qualname__}, None, None, _members
                if type(x) is types.CellType: return _cell, (), (x.cell_contents,), None, None, _fill
                if type(x) is types.FunctionType and "<locals>" in x.__qualname__: return _local, (marshal.dumps(x.__code__), x.__module__, x.__name__, x.__defaults__, x.__closure__)
                if type(d) is dict and "_reuse" in d: return copyreg.__newobj__, (type(x),), {n: v for n, v in d.items() if n != "_reuse"}   # a number of this process only (small, who)
                return NotImplemented
        ctx = mp.get_context("fork"); r, w = ctx.Pipe(False)

        def work():
            try:
                v, files = run(f, a, k); b = io.BytesIO(); Out(b, 5).dump(v); w.send_bytes(pickle.dumps(files, 5)); w.send_bytes(b.getvalue())
            except Exception as e: w.send_bytes(b"!" + f"{type(e).__name__} {e}".encode())
        q = ctx.Process(target=work, daemon=True); q.start(); w.close(); return r, q
    TABLES[label] = start

    @functools.wraps(f)
    def g(*a, **k):
        t = time.perf_counter(); st["calls"] += 1; early = BEGUN.pop(label, None); why = "the process ended"
        if early is not None and early[0] != _call(a, k): print(f"{label}: begun for {early[0]}, asked for {_call(a, k)}"[:600], flush=True); early[1][1].kill(); early = None
        r, q = early[1] if early is not None else start(a, k)
        for _ in (1,):
            try:
                files = r.recv_bytes(); got = None if files[:1] == b"!" else r.recv_bytes(); q.join()
                if got is None: why = files[1:300].decode(errors="replace"); break
                files = pickle.loads(files); known = objects(a, k); f_ = WARMED.get(label)
                if f_ is not None and not f_.exists() and files is not None: f_.write_bytes(pickle.dumps((os.environ["REGR_SANDBOX"].encode(), text(_plain(a, k)), files, got), 5))
                if early is not None and (files is None or any(SEEN.ver.get(p, 0) != n for p, n in files)): why = "a file has changed since it was begun"; break

                class In(pickle.Unpickler):
                    def persistent_load(self, i): return known[i]
                v = In(io.BytesIO(got)).load(); st["real_s"] += time.perf_counter() - t; return v
            except EOFError: break
        print(f"{label} was worked out here after all: {why}", flush=True); return f(*a, **k)
    return g


def nothing_reached(runner, planner_folder, engine) -> None:
    """The live check on the forming candle (StrategyRunner.peek), asked every second: it changes nothing in the strategies and
    is given the forming candle's prices only. When it found NOTHING for one set of prices, the same set in the same candle, with
    the same finished candles, levels and planner file, is not asked again. The same when every idea it found is one the engine has
    already acted on in this candle: it passes over those at once (Trading._live_entries, `fired`). Any other idea is worked out anew.
    Checked against the check itself like every kept answer."""
    name = "strategies.replay:StrategyRunner.peek"
    if name in OFF: return
    f, st, seen, at = runner.peek, STATS.setdefault(name, {"calls": 0, "hits": 0, "checks": 0, "real_s": 0.0}), set(), [None]
    folder = os.path.abspath(planner_folder); n_ = operator.attrgetter("sell_open", "sell_high", "sell_low", "sell_close", "buy_open", "buy_high", "buy_low", "buy_close")

    def new(v): return [x for x in v if (x.strategy, x.direction, at[0][0]) not in engine.fired]

    def peek(partial, levels=None):
        st["calls"] += 1; now = (partial.start, id(levels), len(runner.week), id(runner.week[-1]) if runner.week else None, SEEN.ver.get(folder, 0), id(runner.context))
        if now != at[0]: seen.clear(); at[0] = now; HOLD["peek levels"] = levels
        k = n_(partial)
        if levels is not None and k in seen:
            st["hits"] += 1; h = st["hits"]
            if h % 500 == 0 or h & (h - 1) == 0:
                st["checks"] += 1
                if new(f(partial, levels)): raise Unsafe(name)
            return []
        t = time.perf_counter(); v = f(partial, levels); st["real_s"] += time.perf_counter() - t
        if not new(v): seen.add(k)
        return v
    runner.peek = peek


GIVEN: dict = {}                                            # name -> [(arguments, answer, files)] worked out in this run (kept_answers.py)


def put(name, args, value, files, behind=False) -> None:
    """An answer worked out by the function itself in another process, from the same files as they are here."""
    table = TABLES.get(name)
    if table is None: return
    lists: list = []; key = tuple(part(x, lists) for x in args)
    SEEN.known.update(p for p, _ in files)
    got = table.setdefault(key, []); got.insert(len(got) if behind else 0, [lists, value, files, -1])


def install(settings=None) -> None:
    from acceptance import asof
    asof.READ[0] = clock_read; sys.addaudithook(_audit); stat = os.stat

    def stat_(p, *a, **k):
        if Watch.stack: looked(p)
        return stat(p, *a, **k)
    os.stat = stat_
    remembering()
    for names, make in ((KEPT, kept), (SMALL, small)):
        for module, name in names:
            label = f"{module}:{name}"
            if label in OFF: continue
            try:
                m = importlib.import_module(module); *owner, last = name.split("."); o = getattr(m, owner[0]) if owner else m
                f = o.__dict__[last] if owner else getattr(m, last)
            except (ImportError, AttributeError, KeyError): MISSING.append(label); continue
            if not callable(f): MISSING.append(label); continue
            g = make(label, f)
            if owner: setattr(o, last, g)
            else: swap(f, g)
    for module, name in OF_SETTINGS:
        label = f"{module}:{name}"; f = getattr(sys.modules.get(module), name, None)
        if f is None: MISSING.append(label)
        elif label not in OFF: swap(f, functools.lru_cache(4096)(f))
    for module, name in APART if settings is not None else ():
        label = f"{module}:{name}"
        if label in OFF: continue
        try: o, last = getattr(importlib.import_module(module), name.split(".")[0]), name.split(".")[1]; f = getattr(o, last)
        except (ImportError, AttributeError): MISSING.append(label); continue
        g = apart(label, getattr(f, "__func__", f), settings); setattr(o, last, classmethod(g) if inspect.ismethod(f) else g)
    if settings is not None:                                # the pair's settings ask their base for every section by name: held directly
        base = object.__getattribute__(settings, "_base")
        for k, v in vars(base).items():
            if not k.startswith("_") and k not in vars(settings): object.__setattr__(settings, k, v)
    _library()


# ---- Python's own library, not AutoBot: the same results, sooner ------------------------------------------------------
def _library() -> None:
    import gc
    os.fsync = lambda fd: None                              # a sandbox does not need to survive a power cut
    _folders(); _copies(); _json(); gc.collect(); gc.freeze(); gc.set_threshold(200_000, 50, 50)


def _folders() -> None:
    """A folder already made in this sandbox is not asked for again (nothing here removes folders)."""
    from pathlib import Path
    real, made = Path.mkdir, set()

    def mkdir(self, mode=0o777, parents=False, exist_ok=False):
        if exist_ok and self in made: return
        real(self, mode, parents, exist_ok); made.add(self)
    Path.mkdir = mkdir


def _copies() -> None:
    """copy.deepcopy for plain records, lists and dictionaries, without the general machinery: things that never change are
    shared, everything unusual goes to the real one with the same memo."""
    import copy
    import copyreg
    from datetime import date, datetime, timedelta
    from decimal import Decimal
    from collections import deque
    real, none, plain = copy.deepcopy, object(), {}
    fixed = {str, int, float, bool, type(None), datetime, date, timedelta, Decimal}

    from operator import is_
    long, shares = {}, {}

    def still(xs):
        ts = set(map(type, xs)) - fixed
        return not ts or ts == {tuple} and all(fixed.issuperset(map(type, x)) for x in xs if type(x) is tuple)

    def is_plain(t):
        return (t.__new__ is object.__new__ and t.__reduce_ex__ is object.__reduce_ex__ and t.__reduce__ is object.__reduce__
                and not any(hasattr(t, n) for n in ("__deepcopy__", "__setstate__", "__slots__"))
                and t.__getstate__ is object.__getstate__ and t not in copyreg.dispatch_table and "__dict__" in dir(t)
                and not issubclass(t, (type, BaseException, dict, list, tuple, set)))

    def deepcopy(x, memo=None, _nil=none):
        t = type(x)
        if t in fixed: return x
        if t is tuple and fixed.issuperset(map(type, x)): return x
        if memo is None: memo = {}
        k = id(x); y = memo.get(k, none)
        if y is not none: return y
        if t is dict:
            y = memo[k] = {}
            for a, b in x.items(): y[deepcopy(a, memo)] = b if type(b) in fixed else deepcopy(b, memo)
            return y
        if t is list:
            if len(x) > 40:                                 # a long list of things that never change: its members are shared
                was = long.get(k); n = len(was[1]) if was is not None and was[0] is x else 0
                if n and n <= len(x) and all(map(is_, x, was[1])) and still(x[n:]) or not n and still(x):
                    long[k] = (x, tuple(x)); y = memo[k] = x[:]; return y
            y = memo[k] = []
            for b in x: y.append(b if type(b) in fixed else deepcopy(b, memo))
            return y
        if hasattr(t, "__deepcopy__") and t not in shares: shares[t] = x.__deepcopy__(memo) is x
        if shares.get(t):
            fixed.add(t); return x                          # a class whose own copy is itself (a candle)
        if t is deque or t is set or t is frozenset:
            if t is not deque: return t(x) if fixed.issuperset(map(type, x)) else real(x, memo)
            y = memo[k] = deque((), x.maxlen); y.extend(x if still(x) else [deepcopy(b, memo) for b in x]); return y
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
