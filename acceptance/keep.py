"""What run.py uses again for each day, worked out by the same code: the 5-minute structure's warm-up, the planner's files, the
hourly readings and the candle features. They depend on the recorded market and the calculating code only (kept_answers.py key).
Needed after a change to that code; not after a change to a strategy, the shared decision, orders or management. Each day is a whole
replay without them (about eight minutes); a day begins only while enough memory is free for the live bot beside it.
usage: keep.py [DAY ...]   (all days that need it if none is named)"""
import os, shutil, subprocess, sys, time
from pathlib import Path
sys.dont_write_bytecode = True; CODE = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(CODE))
from acceptance import fixtures as F, kept_answers as K  # noqa: E402
FREE_GB, SIDE, APART = 6.5, 4, 75.0                         # free before a start; at once; seconds between starts
INPUTS = Path(os.environ.get("ACCEPTANCE_INPUTS", Path.home() / "research/acceptance_v115")).resolve(); PY = sys.executable


def free() -> float: return int(next(x for x in open("/proc/meminfo") if x.startswith("MemAvailable")).split()[1]) / 1048576


def begin(d: str, n: int):
    root = F.root(INPUTS, d); at = Path(f"/dev/shm/acc-{(os.getpid() * 100 + n) % 10**8:08d}"); kept, out = at / "k", at / "out"; (kept / "planner").mkdir(parents=True); out.mkdir()
    box = f'"{PY}" -B acceptance/box.py "{at}/{{}}" {F.start(d)} "{root}/planner_memory/{d}"'; span = f"{F.start(d)} {F.end(d)}"
    cmd = (f'{{ {box.format("p")} && "{PY}" -B acceptance/planner_ahead.py "{at}/p" {span} "{kept}/planner"; }} & {box.format("d")} && '
           f'"{PY}" -B acceptance/replay.py "{at}/d" {span} "{out}" --fast --light --planner "{kept}/planner" --kept "{kept}"; R=$?; wait; exit $R')
    return d, at, kept, subprocess.Popen(["bash", "-c", cmd], cwd=CODE, env=dict(os.environ, ACCEPTANCE_INPUTS=str(root), ACCEPTANCE_WORKERS="2"), stdout=(at / "log.txt").open("w"), stderr=subprocess.STDOUT)


def folder(d): root = F.root(INPUTS, d); return K.folder(root, d, K.key(root, d, F.start(d)))   # noqa: E702


if __name__ == "__main__":
    todo = [d for d in sys.argv[1:] or F.FIXTURES if not K.good(folder(d))]; held, last, n, bad = [], -APART, 0, []
    cores = sorted(os.sched_getaffinity(0)); os.sched_setaffinity(0, set(cores[1:]) or set(cores)); os.nice(8); print(f"{len(todo)} day(s) to work out", flush=True)
    while todo or held:
        if todo and len(held) < SIDE and time.monotonic() - last >= APART and free() > FREE_GB: held.append(begin(todo.pop(0), n)); n += 1; last = time.monotonic()
        for x in [x for x in held if x[3].poll() is not None]:
            d, at, kept, p = x; held.remove(x); ok = p.returncode == 0 and (kept / "answers.pkl").exists() and (kept / "warmed.bin").exists()
            if ok: K.finish(kept, folder(d))
            else: bad.append(d); print((at / "log.txt").read_text()[-1500:])
            shutil.rmtree(at, ignore_errors=True); print(d, "kept" if ok else "BROKE", flush=True)
        time.sleep(1)
    sys.exit(1 if bad else 0)
