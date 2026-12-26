"""Every recorded tick of [START, END) through the REAL price service assembly (prices.service._feed, _start_trading,
_tick_hook): live shape, paper orders, injected clock.
usage: replay_strategy_management.py BOX START END OUT [--fast] [--prof]"""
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
    from acceptance import reuse
    reuse.install(s)
    every = CandleStore(asof.INPUTS / "data/candles/GBPUSD", 10**6); every = [c for d in every.days("5m") if d <= end.date() for c in every.read_day("5m", d) if c.end <= end]
    reuse.ALL.update(list=every, by={c.start: c for c in every}, at={c.start: i for i, c in enumerate(every)})

KEPT = Path(sys.argv[sys.argv.index("--kept") + 1]) if "--kept" in sys.argv else None      # answers of an earlier run with the same calculating code, or where to keep them
if FAST and KEPT is not None:
    USED = (KEPT / "answers.pkl").exists(); reuse.WARMED["market_structure.htf:Live.warmed"] = KEPT / "warmed.bin"
    if not USED: reuse.GIVEN.update({n: [] for n in __import__("acceptance.kept_answers", fromlist=["_"]).NAMES})
    os.environ["REGR_ALLOW"] += f":{KEPT}"; acceptance.guard.ALLOW.append(os.path.realpath(KEPT))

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
if FAST and KEPT is not None and USED:
    from acceptance import kept_answers
    print(kept_answers.load(KEPT / "answers.pkl", s, box), "answers of an earlier run ready", flush=True)
    from market_structure.htf import Live, StatMemoStore
    reuse.begin("market_structure.htf:Live.warmed", Live, start, settings=__import__("trading.authority", fromlist=["_"]).operational(s), store=StatMemoStore(feed.store), evidence=False)
elif FAST:
    from acceptance.prepare import prepare
    WORKERS = int(os.environ.get("ACCEPTANCE_WORKERS", "6"))
    print("prepared", prepare(s, feed.store, start, WORKERS), flush=True)      # the windows now, the hourly readings when first asked for
clocked("start-up: candles, levels, states, context", feed.start_up)
if FAST: open(OUT / "asked.json", "w").write(json.dumps(sorted({t.strftime("%Y-%m-%dT%H:%M:%SZ") for k in reuse.STATS.get("analyser.context:higher_layers", {}).get("asked", ()) for t in k if isinstance(t, datetime)})) + "\n")          # a guess for the next run (prepare.py)
trading_["engine"] = e = clocked("start-up: engine", svc._start_trading, s, feed, Broker(), al, now, False)
assert e is not None, (OUT / "trace.txt").read_text()[-2000:]
peak = [0]
original_opened = e._opened
def observed_opened(*a, **k):
    r = original_opened(*a, **k)
    n = len(e.sender.open_trades())
    peak[0] = max(peak[0], n)
    assert n <= s.limits.max_open_trades, n
    return r
e._opened = observed_opened


def warm():                                                 # live, a background thread minutes after start-up; here it is
    for o in vars(e.prospective).values():                  # finished before the first tick, so that the machine's speed
        th = getattr(o, "_warm_thread", None)               # can never change a result
        if th is not None: th.join()
    th = getattr(e.prospective, "_warm_thread", None)
    if th is not None: th.join()


clocked("start-up: 5-minute structure warm-up", warm)
svc._tick_hook(trading_, feed, al)


AHEAD = Path(sys.argv[sys.argv.index("--planner") + 1]).resolve() if "--planner" in sys.argv else None


def planner(t):
    """Live, the planner is a process of its own. Here too (planner_ahead.py): it works through the day's candles beside this
    replay, and what it wrote after a candle appears here at that candle's own time, 3 s after its end, never sooner."""
    if AHEAD is not None: return released(t)
    make_keeper(s, feed.store).run(t)     # (the technical forecast, observe only: nothing in trading reads it; not run)


def released(t):
    from acceptance import planner_ahead as pa
    got = pa.take(AHEAD, t)
    mine = pa.basis(CandleStore(s.candles.folder, 10**6), t)
    if got["basis"] != mine: raise SystemExit(f"the planner's process did not have the same candles at {t}: {got['basis']} / {mine}")
    for rel, data in got["files"].items():
        p = box / rel; p.parent.mkdir(parents=True, exist_ok=True)
        if data is None: p.unlink(missing_ok=True); continue
        tmp = p.with_name(p.name + ".ahead"); tmp.write_bytes(data.replace(b"BOX/", BOXB + b"/")); os.replace(tmp, p)
    for kind, data in got["notes"]: note(kind, data)
    for h in logging.getLogger().handlers: h.stream.write(got["log"].replace("BOX/", BOX + "/"))


due.clear(); CLOCK["t"] = start + timedelta(seconds=3); clocked("start-up: planner", planner, CLOCK["t"]); CLOCK["t"] = start
if FAST: reuse.nothing_reached(e.runner, s.planner.folder, e)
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
    a = e.authority
    ready = not a.missing(); g = a.guard
    row["movement"] = {"ready": ready, "waiting_for": a.missing(), "up": a.state("up") if ready else None, "down": a.state("down") if ready else None, "dominant": a.dominant["direction"],
                       "daily": (a.rows.get("1d") or {}).get("direction"), "h4": a.h4.reading()["direction"], "hourly": (a.rows.get("1h") or {}).get("direction"), "h1_channel": a.h1.candidate(),
                       "stopped": {d: [s.kind, s.at.isoformat(), str(s.extreme)] for d, s in a.life.stops.items()}, "flat": g.flat()[0] if g.last is not None else None}
    READ.write(json.dumps(row) + "\n"); READ.flush(); progress("ticks")


def second():
    CLOCK["t"] = max(CLOCK["t"], feed.last_tick.time); clocked("every second", e.on_price, feed.last_tick)


from acceptance.original import Ask  # noqa: E402
from prices.model import price  # noqa: E402
ask = Ask(asof.INPUTS, OUT, start, end); ask.watch(e)
last = None; W = time.perf_counter()
for ms_, bid, offer in rows:
    ms = int(ms_); t = datetime.fromtimestamp(ms / 1000, UTC)
    if last is not None and ms // 1000 != last: second()
    while t >= nextc: candle(nextc); nextc += FIVE
    CLOCK["t"] = t; ask.before(t, price(bid), price(offer)); clocked("every tick", feed.on_tick, {"BID": bid, "OFR": offer, "UTM": ms_}); last = ms // 1000
if last is not None: second()
while nextc <= end: candle(nextc); nextc += FIVE
spent["ticks loop, total"] = time.perf_counter() - W
note("trades at the end", sorted((repr(m) for m in e.manager.trades.values())), True)
trace.write(f"END ALL {roll.hexdigest()} {json.dumps(count, sort_keys=True)}\n"); trace.close()
assert trading_["engine"] is not None and feed.on_each_tick is not None, "trading stopped during the replay"
assert feed.ticks == len(rows), (feed.ticks, len(rows))
for h in logging.getLogger().handlers: h.flush()
ask.write()
(OUT / "matched_entries.json").write_text(json.dumps([dict(strategy=i.strategy,direction=i.direction,opened_at=m.opened_at,fill=m.fill,close_at=m.close_at,stop_pips=m.stop_pips,take_profit_pips=m.take_profit_pips,half_at_pips=m.half_at_pips,partials=m.partials,targets_on_chart=m.targets_on_chart,stp=(getattr(i,"context",None) or {}).get("stp_plan"),baseline=m.total_pips(),baseline_state=m.state,reference=m.reference,exit_at=m.decisions[-1].at if m.decisions else None,exit_reason=m.decisions[-1].why if m.decisions else None,exit_price=m.decisions[-1].price if m.decisions else None,stop_moves=len(m.stop_moves),best=m.best) for i,m in e.opened],default=str))
if FAST and KEPT is not None and not USED:
    from acceptance import kept_answers
    kept_answers.dump(KEPT / "answers.tmp", s, box); os.replace(KEPT / "answers.tmp", KEPT / "answers.pkl")
(OUT / "peak.json").write_text(json.dumps({"peak": peak[0], "ticks": feed.ticks, "closed": sum(not m.open for i,m in e.opened), "opened": len(e.opened)}))
total = time.perf_counter() - T00
res = [f"{'fast' if FAST else 'unaccelerated'} {start:%F %H:%M} to {end:%F %H:%M} UTC: ticks given {feed.ticks} of {len(rows)}, "
       f"5-minute candles {len(candles)}, wall {total:.1f}s, cpu {time.process_time():.1f}s"]
res += [f"  {v:9.1f}s  {k}" for k, v in spent.items()]
res += [f"  opened {i.strategy} {i.direction} {m.opened_at:%d %H:%M:%S} at {m.fill} ref {m.reference}" for i, m in e.opened]
slow = sorted(per.items(), key=lambda x: -x[1])[:5]; res.append(f"  slowest candles {slow}")
if FAST: (OUT / "reuse.txt").write_text("".join(f"{k:45} calls {v['calls']:8} hits {v['hits']:8} run on {v.get('run_on', 0):7} forming {v.get('form', 0):7} between {v.get('between', 0):6} checked {v['checks']:5} real {v['real_s']:7.1f}s\n" for k, v in reuse.STATS.items()) + f"not found: {reuse.MISSING}\n")
(OUT / "result.txt").write_text("\n".join(res) + "\n"); print("\n".join(res))
