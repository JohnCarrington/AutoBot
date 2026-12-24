"""The functional acceptance test: every recorded tick of the eleven fixed days (acceptance/fixtures.py), side by side, and one report.
usage: .venv/bin/python -B acceptance/run.py [--out FOLDER] [--limit SECONDS (600 at most)] [--accept]
--accept: keep this run's results as the reference that later runs are compared with (acceptance/reference.json).
Exit code: 0 every requirement passed; 1 one or more failed; 2 over the time limit; 3 not tested (refused, or a day broke)."""
import time
T0 = time.perf_counter()
import json, os, shutil, signal, subprocess, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
sys.dont_write_bytecode = True; CODE = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(CODE))
from acceptance import fixtures as F, kept_answers
from acceptance.days import DAYS
LIMIT = 600                                                 # the owner's, for everything together; never more
PY = sys.executable; off = {}


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


KEPT = {}; WANT = 300                                     # the target; LIMIT is the hard end
BOX = {d: Path(f"/dev/shm/acc-{(os.getpid() * 100 + i) % 10**8:08d}") for i, d in enumerate(DAYS)}      # each day's own folder: d the replay's sandbox, p the planner's, k what it keeps (names of one length: kept_answers.py)
LONGEST = ("2025-12-03", "2025-09-24", "2026-12-17", "2026-12-16", "2026-12-22", "2026-12-15", "2026-12-23", "2026-12-21")    # begun first, by the recorded prices they hold
LENGTH = {d: (LONGEST.index(d) if d in LONGEST else len(LONGEST), d) for d in DAYS}
limit = min(LIMIT, float(arg("--limit", LIMIT)))
INPUTS = Path(os.environ.get("ACCEPTANCE_INPUTS", Path.home() / "research/acceptance_v115")).resolve()
out = Path(arg("--out", Path.home() / "research/acceptance_v115_runs" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))).resolve()
out.mkdir(parents=True, exist_ok=False); work = Path(f"/dev/shm/acc-{os.getpid() % 10**8:08d}"); procs = {}; notes = []
env = dict(os.environ, ACCEPTANCE_INPUTS=str(INPUTS), ACCEPTANCE_WORKERS="4"); env.pop("ACCEPTANCE_CALENDAR", None)
cores = sorted(os.sched_getaffinity(0)); os.sched_setaffinity(0, set(cores[1:]) or set(cores))   # the first core is left to the live bot
os.nice(5)
used = lambda: time.perf_counter() - T0                                                     # noqa: E731


def stop_all():
    for p, *_ in procs.values():
        try: os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError: pass
    for p, *_ in procs.values(): p.wait()


def clean():
    for f in (work, *BOX.values()): shutil.rmtree(f, ignore_errors=True)


def finish(first: str, code: int, body: str = ""):
    stop_all(); clean()
    if code >= 2 and notes: body += "\n" + "\n".join(f"- {n}" for n in notes) + "\n"      # a finished report has them already
    (out / "report.md").write_text(first + "\n\n" + body); print(first); print("report:", out / "report.md"); print(f"{used():.1f}s"); sys.exit(code)


def bottleneck() -> tuple[str, str]:
    rows, worst = [], None
    for d in [x for x in procs if x in DAYS]:
        f = out / d / "progress.json"; g = json.loads(f.read_text()) if f.exists() else {"phase": "building the sandbox", "clock": d + "T00:00", "spent": {}}
        done = (out / d / "result.txt").exists(); at = datetime.fromisoformat(g["clock"]); frac = 1.0 if done else (at.hour * 60 + at.minute) / 1440 if g["phase"] == "ticks" else 0.0
        if f.exists() and not done and g["phase"] != "ticks": g["spent"][g["phase"] + " (not finished)"] = time.time() - f.stat().st_mtime   # the step it is in counts
        big = max(((v, k) for k, v in g["spent"].items() if k != "ticks loop, total"), default=(0, "nothing finished yet"))
        rows.append(f"| {d} | {'finished' if done else g['phase']} | {'24:00' if done else at.strftime('%H:%M')} | {big[1]}, {big[0]:.0f} s |")
        if worst is None or frac < worst[0]: worst = (frac, d, g["phase"], big)
    if worst is None: return "no day had started", ""
    text = f"{worst[1]} had got furthest behind (in '{worst[2]}', {100 * worst[0]:.0f}% of the day); its largest cost was '{worst[3][1]}', {worst[3][0]:.0f} s"
    return text, "| Day | Was doing | Market time reached | Largest cost so far |\n|---|---|---|---|\n" + "\n".join(rows) + "\n"


def start(name, cmd, **more):
    (out / name).mkdir(exist_ok=True); log = (out / name / "log.txt").open("w")
    procs[name] = (subprocess.Popen(["bash", "-c", cmd], cwd=CODE, env=dict(env, **more), stdout=log, stderr=subprocess.STDOUT, start_new_session=True), log)


def day(d, off=()):
    """One day's replay, with the answers that depend only on the recorded market and the calculating code (keep.py makes them)."""
    root = F.root(INPUTS, d); at = BOX[d]; at.mkdir(exist_ok=True); kept = KEPT[d]
    more = dict(ACCEPTANCE_NO_REUSE=",".join(sorted(off)), ACCEPTANCE_UNSAFE=f"{work}/unsafe-{d}", ACCEPTANCE_INPUTS=str(root))
    start(d, f'"{PY}" -B acceptance/box.py "{at}/d" {F.start(d)} "{root}/planner_memory/{d}" && exec "{PY}" -B acceptance/replay.py "{at}/d" {F.start(d)} {F.end(d)} "{out}/{d}" --fast --light --planner "{kept}/planner" --kept "{kept}"', **more)


def kill(name):
    if name not in procs: return
    p, _ = procs.pop(name)
    try: os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError: pass
    p.wait()


def watch():
    """Until every process has ended. One that fails ends the run; the time limit ends the run. If an answer that was used again
    is not what the function gives, that day starts again with nothing used again for that function."""
    waiting = sorted(DAYS, key=LENGTH.get); side = max(1, len(os.sched_getaffinity(0)))
    while True:
        while waiting and sum(p.poll() is None for n, (p, _) in procs.items()) < side: day(waiting.pop(0))
        for d in DAYS:
            f = work / f"unsafe-{d}"
            if f.exists() and (names := set(f.read_text().split())):
                off[d] = off.get(d, set()) | names; kill(d); f.unlink()
                shutil.rmtree(BOX[d], ignore_errors=True)
                shutil.rmtree(out / d); notes.append(f"{d} was started again after {used():.0f} s: an answer used again was not what the function gave ({', '.join(sorted(names))}). Those functions were run every time instead."); day(d, off[d])
        bad = [n for n, (p, _) in procs.items() if p.poll() not in (None, 0)]
        if bad and not any((work / f"unsafe-{d}").exists() for d in DAYS):
            d = bad[0]; log = (out / d / "log.txt").read_text().splitlines()
            finish(f"NOT TESTED: the replay of {d} broke: {log[-1] if log else 'no output'}", 3, "```\n" + "\n".join(log[-30:]) + "\n```\n")
        if used() > limit:
            why, table = bottleneck(); finish(f"FAILED: over the time limit ({limit:.0f} s for the whole run); stopped by itself. Bottleneck: {why}.", 2, table)
        if not waiting and all(p.poll() is not None for p, _ in procs.values()): return
        time.sleep(0.25)


try:
    from acceptance import criteria, freeze
    if criteria.changed(): finish(f"NOT TESTED: the criteria are not as they were frozen: {', '.join(criteria.changed())} (acceptance/criteria.py)", 3)
    if not (INPUTS / "manifest.json").exists(): finish(f"NOT TESTED: no recorded market at {INPUTS} (acceptance/freeze.py makes it)", 3)
    m = json.loads((INPUTS / "manifest.json").read_text()); now = freeze.sums(INPUTS)
    m["files"] = {k: v for k, v in m["files"].items() if not k.startswith("kept/")}; now = {k: v for k, v in now.items() if not k.startswith("kept/")}
    bad = sorted(k for k in m["files"].keys() | now.keys() if m["files"].get(k) != now.get(k))
    if bad: finish(f"NOT TESTED: the recorded market is not as it was frozen: {len(bad)} file(s), first {bad[0]}", 3)
    if m["planner_code"] != freeze.code(): notes.append("The planner's or the levels' code has changed since the planner's starting memory was made. Each day starts with the older memory, as a live restart would. Rebuild it with `acceptance/freeze.py FOLDER --memory`.")
    KEPT.update({d: kept_answers.folder(F.root(INPUTS, d), d, kept_answers.key(F.root(INPUTS, d), d, F.start(d))) for d in DAYS})
    need = [d for d in DAYS if not kept_answers.good(KEPT[d])]
    if need: finish(f"NOT TESTED: the calculating code or the recorded market has changed: work out the start-up of {len(need)} day(s) first (acceptance/keep.py): {', '.join(need)}", 3)
    notes.append("The start-up of every day (5-minute structure warm-up, planner, hourly readings) was worked out beforehand by the same code from the same recorded market (acceptance/keep.py), checked by its checksums and checked again in use. That preparation is not in this run's time.")
    work.mkdir()
    watch(); replayed = used()
    for d in DAYS:                                          # AutoBot's own records of each day, kept with the report
        b = BOX[d] / "d" / "data"
        for f in ("records/GBPUSD/paper/decisions.jsonl", "records/GBPUSD/paper/trades.jsonl", "market_context/GBPUSD/context_changes.jsonl", "orders/GBPUSD/paper_orders.jsonl"):
            (out / d / "trace.txt").unlink(missing_ok=True)
            if (b / f).exists(): shutil.copy2(b / f, out / d / Path(f).name)
    from acceptance import report
    first, body, results, failed = report.make(out, INPUTS, notes, replayed, used)
    ref = CODE / "acceptance/reference.json"
    if "--accept" in sys.argv: ref.write_text(json.dumps(results, indent=1, sort_keys=True) + "\n")
    (out / "results.json").write_text(json.dumps(results, indent=1, sort_keys=True) + "\n")
    if used() > limit: finish(f"FAILED: over the time limit ({limit:.0f} s for the whole run), while writing the report", 2, body)
    if used() > WANT: first += f" OVER THE TARGET of {WANT} s."
    finish(first, 1 if failed else 0, body)
except BaseException as e:
    if isinstance(e, SystemExit): raise
    stop_all(); clean(); (out / "report.md").write_text(f"NOT TESTED: the harness broke: {type(e).__name__} {e}\n"); raise
