"""The recorded market of the fixed days, copied once and never written again, so that the test gives the same answer next
year: candles, ticks, the calendar with its fetch times, and the planner's memory at each midnight.
usage: freeze.py FOLDER [--memory] [--archive]   (--memory: only the planner's memory again, after the planner's code has changed;
--archive: only the 2025 days again, made new)"""
import hashlib, json, os, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.dont_write_bytecode = True; CODE = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(CODE))
from acceptance import archive
from acceptance.fixtures import DAYS, FIXTURES, LIVE, MEMORY_FROM, root as root_of, stamp, start
PROD = Path("/opt/autobot")
LAST = max(d for d, (r, _) in FIXTURES.items() if r == LIVE)



def code() -> str:
    """The code that makes the planner's memory."""
    h = hashlib.sha256()
    for d in ("planner", "levels"):
        for f in sorted((CODE / d).rglob("*.py")): h.update(str(f.relative_to(CODE)).encode() + f.read_bytes())
    return h.hexdigest()


def sums(root: Path) -> dict:
    fs = [f for f in sorted(root.rglob("*")) if f.is_file() and f.name != "manifest.json" and "kept" not in f.relative_to(root).parts]
    return {str(f.relative_to(root)): hashlib.sha256(f.read_bytes()).hexdigest() for f in fs}


def copy(root: Path) -> None:                              # the live days: production's own files, read only
    from acceptance.asof import LINE
    shutil.copytree(PROD / "data/candles/GBPUSD", root / "data/candles/GBPUSD")
    (root / "data/ticks/GBPUSD").mkdir(parents=True); (root / "data/news").mkdir(); (root / "logs").mkdir()
    for f in sorted((PROD / "data/ticks/GBPUSD").glob("*.csv")):
        if f.stem <= LAST: shutil.copy2(f, root / "data/ticks/GBPUSD" / f.name)
    shutil.copy2(PROD / "data/news/calendar.json", root / "data/news/calendar.json")
    got = sorted({line for f in (PROD / "logs").glob("prices.log*") for line in f.open(errors="replace") if LINE.match(line)})
    (root / "logs/prices.log").write_text("".join(got))


def memory(root: Path, work: Path, days=DAYS) -> None:
    by = {}
    for d in days: by.setdefault(MEMORY_FROM[d], []).append(d)

    def one(x):
        a, ds = x; w = work / ("pw" + ds[0]); own = root_of(root, ds[0]); env = dict(os.environ, ACCEPTANCE_INPUTS=str(own))
        subprocess.run(["nice", "-n", "7", sys.executable, "-B", str(CODE / "acceptance/planner_warm.py"), str(w), a, str(w) + "out", *[start(d) for d in ds]], check=True, env=env)
        for d in ds: shutil.rmtree(own / "planner_memory" / d, ignore_errors=True); shutil.copytree(Path(str(w) + "out") / stamp(d), own / "planner_memory" / d)
        shutil.rmtree(w); shutil.rmtree(str(w) + "out")
    with ThreadPoolExecutor(2) as ex: list(ex.map(one, sorted(by.items(), key=lambda x: -len(x[1]))))      # beside the live bot


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve(); work = Path("/dev/shm/acceptance-freeze"); shutil.rmtree(work, ignore_errors=True); work.mkdir()
    if "--archive" in sys.argv: shutil.rmtree(root / "archive"); print(archive.make(root / "archive"), flush=True)
    elif "--memory" not in sys.argv:
        assert not root.exists(), "these inputs exist already"; copy(root / "live"); print(archive.make(root / "archive"), flush=True)
    from acceptance import aligned
    assert not aligned.bad(root), "candles and ticks are not on one clock"
    memory(root, work, archive.DAYS if "--archive" in sys.argv else DAYS); shutil.rmtree(work)
    m = {"planner_code": code(), "files": sums(root)}; (root / "manifest.json").write_text(json.dumps(m, indent=1, sort_keys=True) + "\n")
    print(len(m["files"]), "files; manifest sha256", hashlib.sha256((root / "manifest.json").read_bytes()).hexdigest())
