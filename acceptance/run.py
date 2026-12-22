"""The functional acceptance test: every recorded tick of the four days, whole days from midnight, side by side, and one report.
usage: .venv/bin/python -B acceptance/run.py [--out FOLDER] [--limit SECONDS (900 at most)] [--accept]
--accept: keep this run's results as the reference that later runs are compared with (acceptance/reference.json).
Exit code: 0 every requirement passed; 1 one or more failed; 2 over the time limit; 3 not tested (refused, or a day broke)."""
import time
T0 = time.perf_counter()
import json, os, shutil, signal, subprocess, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
sys.dont_write_bytecode = True; CODE = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(CODE))
from acceptance.days import DAYS
LIMIT = 900


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


limit = min(LIMIT, float(arg("--limit", LIMIT)))
INPUTS = Path(os.environ.get("ACCEPTANCE_INPUTS", Path.home() / "research/functional_acceptance_inputs")).resolve()
out = Path(arg("--out", Path.home() / "research/functional_acceptance_runs" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))).resolve()
out.mkdir(parents=True, exist_ok=False); work = Path(f"/dev/shm/acceptance-{os.getpid()}"); procs = {}; notes = []
env = dict(os.environ, ACCEPTANCE_INPUTS=str(INPUTS), ACCEPTANCE_WORKERS="2"); env.pop("ACCEPTANCE_CALENDAR", None)
cores = sorted(os.sched_getaffinity(0)); os.sched_setaffinity(0, set(cores[1:]) or set(cores))   # the first core is left to the live bot
os.nice(5)
used = lambda: time.perf_counter() - T0                                                     # noqa: E731


def stop_all():
    for p, *_ in procs.values():
        try: os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError: pass
    for p, *_ in procs.values(): p.wait()


def finish(first: str, code: int, body: str = ""):
    stop_all(); shutil.rmtree(work, ignore_errors=True)
    (out / "report.md").write_text(first + "\n\n" + body); print(first); print("report:", out / "report.md"); print(f"{used():.1f}s"); sys.exit(code)


def bottleneck() -> tuple[str, str]:
    rows, worst = [], None
    for d in procs:
        f = out / d / "progress.json"; g = json.loads(f.read_text()) if f.exists() else {"phase": "building the sandbox", "clock": (d if d in DAYS else DAYS[0]) + "T00:00", "spent": {}}
        done = (out / d / "result.txt").exists(); at = datetime.fromisoformat(g["clock"]); frac = 1.0 if done else (at.hour * 60 + at.minute) / 1440 if g["phase"] == "ticks" else 0.0
        if f.exists() and not done and g["phase"] != "ticks": g["spent"][g["phase"] + " (not finished)"] = time.time() - f.stat().st_mtime   # the step it is in counts
        big = max(((v, k) for k, v in g["spent"].items() if k != "ticks loop, total"), default=(0, "nothing finished yet"))
        rows.append(f"| {d} | {'finished' if done else g['phase']} | {'24:00' if done else at.strftime('%H:%M')} | {big[1]}, {big[0]:.0f} s |")
        if worst is None or frac < worst[0]: worst = (frac, d, g["phase"], big)
    text = f"{worst[1]} had got furthest behind (in '{worst[2]}', {100 * worst[0]:.0f}% of the day); its largest cost was '{worst[3][1]}', {worst[3][0]:.0f} s"
    return text, "| Day | Was doing | Market time reached | Largest cost so far |\n|---|---|---|---|\n" + "\n".join(rows) + "\n"


def watch(ps):
    """Until every process has ended. One that fails ends the run; the time limit ends the run."""
    while True:
        left = [p for p in ps if p.poll() is None]
        bad = [n for n, (p, _) in procs.items() if p.poll() not in (None, 0)]
        if bad:
            d = bad[0]; log = (out / d / "log.txt").read_text().splitlines(); r = out / d / "result.txt"
            why = next((x for x in log if x.startswith("NOT TESTED")), None) or f"NOT TESTED: the replay of {d} broke: {log[-1] if log else 'no output'}"
            finish(why, 3, "```\n" + "\n".join(log[-30:]) + "\n```\n")
        if used() > limit:
            why, table = bottleneck(); finish(f"FAILED: over the time limit ({limit:.0f} s for the whole run); stopped by itself. Bottleneck: {why}.", 2, table)
        if not left: return
        time.sleep(0.25)


try:
    from acceptance import freeze, pins
    try: pins.check(out / "result.txt")
    except SystemExit: finish((out / "result.txt").read_text().strip(), 3)
    if not (INPUTS / "manifest.json").exists(): finish(f"NOT TESTED: no recorded market at {INPUTS} (acceptance/freeze.py makes it)", 3)
    m = json.loads((INPUTS / "manifest.json").read_text()); now = freeze.sums(INPUTS)
    bad = sorted(k for k in m["files"].keys() | now.keys() if m["files"].get(k) != now.get(k))
    if bad: finish(f"NOT TESTED: the recorded market is not as it was frozen: {len(bad)} file(s), first {bad[0]}", 3)
    if m["planner_code"] != freeze.code(): notes.append("The planner's or the levels' code has changed since the planner's starting memory was made. Each day starts with the older memory, as a live restart would. Rebuild it with `acceptance/freeze.py FOLDER --memory`.")
    work.mkdir(); last = DAYS[-1]; (out / "shared").mkdir(); slog = (out / "shared" / "log.txt").open("w")
    cmd = f'"{sys.executable}" -B acceptance/box.py "{work}/shared" {last}T00:00:00Z && exec "{sys.executable}" -B acceptance/shared.py "{work}/shared" "{work}/shared.pkl" {" ".join(DAYS)}'
    procs["shared"] = (subprocess.Popen(["bash", "-c", cmd], cwd=CODE, env=dict(env, ACCEPTANCE_WORKERS=str(len(os.sched_getaffinity(0)))), stdout=slog, stderr=subprocess.STDOUT, start_new_session=True), slog)
    watch([procs["shared"][0]]); del procs["shared"]; env["ACCEPTANCE_SHARED"] = f"{work}/shared.pkl"; shared_s = used()
    for d in DAYS:
        (out / d).mkdir(); log = (out / d / "log.txt").open("w")
        cmd = f'"{sys.executable}" -B acceptance/box.py "{work}/{d}" {d}T00:00:00Z "{INPUTS}/planner_memory/{d}" && exec "{sys.executable}" -B acceptance/replay.py "{work}/{d}" {d}T00:00:00Z {(date.fromisoformat(d) + timedelta(days=1))}T00:00:00Z "{out}/{d}" --fast --light'
        procs[d] = (subprocess.Popen(["bash", "-c", cmd], cwd=CODE, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True), log)
    watch([p for p, _ in procs.values()]); replayed = used()
    for d in DAYS:                                          # AutoBot's own records of each day, kept with the report
        b = work / d / "data"
        for f in ("records/GBPUSD/paper/decisions.jsonl", "records/GBPUSD/paper/trades.jsonl", "market_context/GBPUSD/context_changes.jsonl", "orders/GBPUSD/paper_orders.jsonl"):
            (out / d / "trace.txt").unlink(missing_ok=True)
            if (b / f).exists(): shutil.copy2(b / f, out / d / Path(f).name)
    from acceptance import report
    first, body, results, failed = report.make(out, INPUTS, notes, replayed, used, shared_s)
    ref = CODE / "acceptance/reference.json"
    if "--accept" in sys.argv: ref.write_text(json.dumps(results, indent=1, sort_keys=True) + "\n")
    (out / "results.json").write_text(json.dumps(results, indent=1, sort_keys=True) + "\n")
    if used() > limit: finish(f"FAILED: over the time limit ({limit:.0f} s for the whole run), while writing the report", 2, body)
    finish(first, 1 if failed else 0, body)
except BaseException as e:
    if isinstance(e, SystemExit): raise
    stop_all(); shutil.rmtree(work, ignore_errors=True); (out / "report.md").write_text(f"NOT TESTED: the harness broke: {type(e).__name__} {e}\n"); raise
