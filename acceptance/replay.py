"""Every recorded tick of [START, END) through the REAL price service assembly (prices.service._feed, _start_trading,
_tick_hook): live shape, paper orders, injected clock.
usage: replay.py BOX START END OUT [--fast] [--prof]"""
import os, sys, time
T00 = time.perf_counter()
import csv, hashlib, json, logging, re
from pathlib import Path
box = Path(sys.argv[1]).resolve(); CODE = str(Path(__file__).resolve().parents[1])
os.environ["REGR_SANDBOX"] = str(box); os.environ["AUTOBOT_ENV_FILE"] = str(box / "switches.env"); os.environ.pop("AUTOBOT_SETTINGS", None)
sys.dont_write_bytecode = True; sys.path.insert(0, CODE); os.chdir(CODE)
FAST, PROF = "--fast" in sys.argv, "--prof" in sys.argv
OUT = Path(sys.argv[4]).resolve(); OUT.mkdir(parents=True, exist_ok=True); os.environ["REGR_ALLOW"] = str(OUT)
import acceptance.guard  # noqa: E402,F401  no network, no write outside the sandbox
from datetime import datetime, timedelta, timezone  # noqa: E402
from acceptance import asof  # noqa: E402
from config.settings_loader import load_settings  # noqa: E402
from prices.model import parse_iso  # noqa: E402
from prices.store import CandleStore  # noqa: E402
import prices.service as svc, trading.engine, trading.prospective_recording as pr  # noqa: E402,E401
import planner.keeper as pk, structure_watch.keeper as sk, planner.technical as technical  # noqa: E402,E401
from planner.opportunities import make_keeper  # noqa: E402
import housekeeping.files as hf, market_structure.htf, strategies.replay  # noqa: E402,E401,F401
asof.inject_clock()
UTC = timezone.utc; CLOCK = asof.CLOCK; now = asof.now
start, end = parse_iso(sys.argv[2]), parse_iso(sys.argv[3]); CLOCK["t"] = start
s = load_settings(box / "settings.toml", switches_from=box / "switches.env").for_pair("GBPUSD")
assert not s.switches.trading
for sec, key in (("candles", "folder"), ("planner", "folder"), ("news", "folder"), ("tick_strategies", "log_folder"), ("dashboard", "status_folder")):
    assert Path(getattr(getattr(s, sec), key)).is_relative_to(box), f"[{sec}] {key} is outside this sandbox"
assert not (box / "data/orders").exists() and not (box / "run.log").exists(), "this sandbox has been used: build a new one"
logging.basicConfig(level=logging.INFO, filename=str(box / "run.log"), format="%(name)s %(levelname)s %(message)s")
if FAST:
    from acceptance import fast, pins
    pins.check(OUT / "result.txt")                          # a production function it stands in for has changed: stop here
    try: fast.install(s)
    except (AssertionError, AttributeError, ImportError, KeyError) as e: pins.refuse(f"it no longer fits production: {type(e).__name__} {e}", OUT / "result.txt")

import itertools, types  # noqa: E402,E401
from orders import sender as _sender  # noqa: E402
_n = itertools.count(1)                                     # the random end of an order reference, a label only: numbered, so
_sender.secrets = types.SimpleNamespace(token_hex=lambda k: f"{next(_n):0{2 * k}x}")   # that two runs can be compared

# ---- the trace: every decision and every file written, for the comparison -------------------------------------------
trace = (OUT / "trace.txt").open("w"); roll = hashlib.sha256(); count = {}
ADDR, BOX = re.compile(r" at 0x[0-9a-f]+"), str(box); BOXB = BOX.encode()


LIGHT = "--light" in sys.argv                               # orders, decisions and states only: the full trace is for a comparison


def note(kind, x, show=False):
    global roll
    if LIGHT and not show: return
    show = show or "--start" in sys.argv and CLOCK["t"] <= start + timedelta(seconds=3)   # the start-up in full
    if isinstance(x, bytes): b = x
    else:
        t = repr(x); b = (ADDR.sub("", t) if " at 0x" in t else t).encode()
    b = b.replace(BOXB, b"BOX")
    roll.update(kind.encode() + b"\0" + b + b"\0"); count[kind] = count.get(kind, 0) + 1
    if show:
        trace.write(f"{CLOCK['t'].isoformat()} {kind} {hashlib.sha256(b).hexdigest()[:16]} {b.decode(errors='replace')[:1500]}\n")


real_write = hf.safe_write


def safe_write(path, data):
    p = str(path)
    if ".gz" not in p:
        note("write " + p.replace(BOX, ""), data)
    real_write(path, data)


for m in list(sys.modules.values()):
    for k, v in list(getattr(m, "__dict__", {}).items()):
        if v is real_write and m.__name__ != "__main__":
            setattr(m, k, safe_write)


_text = Path.write_text


def write_text(self, data, *a, **k):
    note("file " + str(self).replace(BOX, ""), data.encode()); return _text(self, data, *a, **k)


Path.write_text = write_text


def traced(obj, name, kind, show=lambda r: bool(r)):
    f = getattr(obj, name)

    def g(*a, **k):
        r = f(*a, **k)
        note(kind, r, show(r))
        return r
    setattr(obj, name, g)


class Broker:                                               # paper orders: nothing may ever reach a broker
    base_url = None; account_active = True
    def account_balance(self): return {"available": 20000.0}
    def __getattr__(self, n): raise AssertionError("broker call: " + n)


class Alerts:
    def __getattr__(self, n):
        return lambda *a, **k: note("alert " + n, a, True)


due = []                                                    # the planner's own process, run here 3 s after the candle


class PlannerUpdater:
    def __init__(self, s): pass
    def __call__(self, t): due.append(t)


class StructureUpdater(PlannerUpdater):                     # recording only, its own process: not run
    def __call__(self, t): pass


pk.PlannerUpdater, sk.StructureUpdater = PlannerUpdater, StructureUpdater
news = asof.NewsWriter(asof.News(asof.CALENDAR, asof.INPUTS / "logs"), s); news.tick()
spent = {}


def progress(phase):                                        # where this day is, for the run that watches the time
    (OUT / "progress.tmp").open("w").write(json.dumps({"phase": phase, "clock": CLOCK["t"].isoformat(), "spent": spent}))
    os.replace(OUT / "progress.tmp", OUT / "progress.json")


def clocked(name, f, *a):
    if PROF: sample.PHASE[0] = name
    if name.startswith("start-up"): progress(name)
    t = time.perf_counter(); r = f(*a); spent[name] = spent.get(name, 0) + time.perf_counter() - t
    if name.startswith("start-up"): print(f"{name} {spent[name]:.1f}s", flush=True)
    return r


if PROF:
    from acceptance import sample; sample.start(OUT)
trading_ = {"engine": None}; al = Alerts()
spent["load"] = time.perf_counter() - T00
feed = svc._feed(s, now, lambda m: al.problem("store", m), (lambda t: trading_["engine"].on_candle(t) if trading_["engine"] else None,))
if FAST:
    from acceptance.prepare import prepare
    WORKERS = int(os.environ.get("ACCEPTANCE_WORKERS", "6"))
    print("prepared", clocked("start-up: past readings, in parallel", prepare, s, feed.store, start, WORKERS), flush=True)
clocked("start-up: candles, levels, states, context", feed.start_up)
trading_["engine"] = e = clocked("start-up: engine", svc._start_trading, s, feed, Broker(), al, now, False)
assert e is not None, (OUT / "trace.txt").read_text()[-2000:]


def warm():                                                 # live, a background thread minutes after start-up; here it is
    for o in vars(e.prospective).values():                  # finished before the first tick, so that the machine's speed
        th = getattr(o, "_warm_thread", None)               # can never change a result
        if th is not None: th.join()
    th = getattr(e.prospective, "_warm_thread", None)
    if th is not None: th.join()


clocked("start-up: 5-minute structure warm-up", warm)
svc._tick_hook(trading_, feed, al)


def planner(t):
    make_keeper(s, feed.store).run(t)     # (the technical forecast, observe only: nothing in trading reads it; not run)


due.clear(); CLOCK["t"] = start + timedelta(seconds=3); clocked("start-up: planner", planner, CLOCK["t"]); CLOCK["t"] = start
traced(e.runner, "peek", "live check"); traced(e.runner, "step", "candle ideas"); traced(e.runner, "pullback_tick", "pullback tick")
traced(e, "_place", "order", lambda r: True); traced(e.book, "decision", "decision row", lambda r: False)
bd = e.book.decision
e.book.decision = lambda *a, **k: (note("decision", (a, sorted(k.items(), key=str)), True), bd(*a, **k))[1]

src = CandleStore(asof.INPUTS / "data/candles/GBPUSD", 10**6)
candles = {c.end: c for c in src.read_range("5m", start, end)}
lo, hi = int(start.timestamp() * 1000), int(end.timestamp() * 1000); rows = []; d = start.date()
while d <= end.date():
    f = asof.INPUTS / f"data/ticks/GBPUSD/{d}.csv"
    if f.exists(): rows += [r for r in csv.reader(f.open()) if lo <= int(r[0]) < hi]
    d += timedelta(days=1)
rows.sort(key=lambda r: int(r[0]))
nextc = start + timedelta(minutes=5); per = {}; mark = time.perf_counter(); FIVE = timedelta(minutes=5)


def fields(c):
    out = {"CONS_END": "1", "UTM": str(int(c.start.timestamp() * 1000))}
    for k in ("open", "high", "low", "close"):
        out[f"OFR_{k.upper()}"], out[f"BID_{k.upper()}"] = str(getattr(c, f"buy_{k}")), str(getattr(c, f"sell_{k}"))
    return out


def candle(at):
    global roll, mark
    CLOCK["t"] = at; news.tick(); c = candles.get(at)
    if c is not None:
        clocked("candles", feed.on_candle, fields(c))
        note("levels", e.runner.levels_at(c.end)); note("state", e.tracker.machine.now, True)
    CLOCK["t"] = at + timedelta(seconds=3)
    if due:
        due.clear(); clocked("planner", planner, CLOCK["t"])
    trace.write(f"{at.isoformat()} ALL {roll.hexdigest()}\n"); trace.flush(); roll = hashlib.sha256()
    if LIGHT: reading(at)
    n = time.perf_counter(); per[at.strftime("%d %H:%M")] = round(n - mark, 2); mark = n


READ = (OUT / "readings.jsonl").open("w") if LIGHT else None


def reading(at):
    """What AutoBot itself has published at this candle, copied from its own files: looked at only, nothing is worked out."""
    row = {"t": at.isoformat()}
    for k, f in (("context", "market_context"), ("pma", "market_assessment")):
        p = box / "data" / f / "GBPUSD" / ("current.json" if k == "context" else "pma.json")
        d = json.loads(p.read_text()) if p.exists() else {}
        row[k] = {x: d.get(x) for x in ("as_of_utc", "price", "daily", "h4", "hourly", "m5", "journey", "regime")} if k == "context" else d.get("direction")
    p = box / "data/market_assessment/GBPUSD/current.json"
    if p.exists(): row["frames"] = {tf: {x: v.get(x) for x in ("direction", "status", "phase")} for tf, v in json.loads(p.read_text())["structure"].items()}
    READ.write(json.dumps(row) + "\n"); READ.flush(); progress("ticks")


def second():
    CLOCK["t"] = max(CLOCK["t"], feed.last_tick.time); clocked("every second", e.on_price, feed.last_tick)


last = None; W = time.perf_counter()
for ms_, bid, offer in rows:
    ms = int(ms_); t = datetime.fromtimestamp(ms / 1000, UTC)
    if last is not None and ms // 1000 != last: second()
    while t >= nextc: candle(nextc); nextc += FIVE
    CLOCK["t"] = t; clocked("every tick", feed.on_tick, {"BID": bid, "OFR": offer, "UTM": ms_}); last = ms // 1000
if last is not None: second()
while nextc <= end: candle(nextc); nextc += FIVE
spent["ticks loop, total"] = time.perf_counter() - W
note("trades at the end", sorted((repr(m) for m in e.manager.trades.values())), True)
trace.write(f"END ALL {roll.hexdigest()} {json.dumps(count, sort_keys=True)}\n"); trace.close()
assert trading_["engine"] is not None and feed.on_each_tick is not None, "trading stopped during the replay"
assert feed.ticks == len(rows), (feed.ticks, len(rows))
for h in logging.getLogger().handlers: h.flush()
total = time.perf_counter() - T00
res = [f"{'fast' if FAST else 'unaccelerated'} {start:%F %H:%M} to {end:%F %H:%M} UTC: ticks given {feed.ticks} of {len(rows)}, "
       f"5-minute candles {len(candles)}, wall {total:.1f}s, cpu {time.process_time():.1f}s"]
res += [f"  {v:9.1f}s  {k}" for k, v in spent.items()]
res += [f"  opened {i.strategy} {i.direction} {m.opened_at:%d %H:%M:%S} at {m.fill} ref {m.reference}" for i, m in e.opened]
slow = sorted(per.items(), key=lambda x: -x[1])[:5]; res.append(f"  slowest candles {slow}")
(OUT / "result.txt").write_text("\n".join(res) + "\n"); print("\n".join(res))
