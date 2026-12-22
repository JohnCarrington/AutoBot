"""The recorded market of the four days, copied once and never written again, so that the test gives the same answer next
year: candles, ticks, the calendar with its fetch times, and the planner's memory at each midnight.
usage: freeze.py FOLDER [--memory]   (--memory: only the planner's memory again, after the planner's code has changed)"""
import hashlib, json, os, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.dont_write_bytecode = True; CODE = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(CODE))
from acceptance.days import DAYS
PROD = Path("/opt/autobot")
MEMORY_FROM = {"2026-12-15": "2026-12-09T22:00:00Z", "2026-12-16": "2026-12-09T22:00:00Z", "2026-12-17": "2026-12-09T22:00:00Z", "2026-12-22": "2026-12-09T22:00:00Z"}


def code() -> str:
    """The code that makes the planner's memory."""
    h = hashlib.sha256()
    for d in ("planner", "levels"):
        for f in sorted((CODE / d).rglob("*.py")): h.update(str(f.relative_to(CODE)).encode() + f.read_bytes())
    return h.hexdigest()


def sums(root: Path) -> dict:
    fs = [f for f in sorted(root.rglob("*")) if f.is_file() and f.name != "manifest.json"]
    return {str(f.relative_to(root)): hashlib.sha256(f.read_bytes()).hexdigest() for f in fs}


def copy(root: Path) -> None:
    from acceptance.asof import LINE
    shutil.copytree(PROD / "data/candles/GBPUSD", root / "data/candles/GBPUSD")
    (root / "data/ticks/GBPUSD").mkdir(parents=True); (root / "data/news").mkdir(); (root / "logs").mkdir()
    for f in sorted((PROD / "data/ticks/GBPUSD").glob("*.csv")):
        if f.stem <= DAYS[-1]: shutil.copy2(f, root / "data/ticks/GBPUSD" / f.name)
    shutil.copy2(PROD / "data/news/calendar.json", root / "data/news/calendar.json")
    got = sorted({line for f in (PROD / "logs").glob("prices.log*") for line in f.open(errors="replace") if LINE.match(line)})
    (root / "logs/prices.log").write_text("".join(got))


def memory(root: Path, work: Path) -> None:
    out = root / "planner_memory"; shutil.rmtree(out, ignore_errors=True); out.mkdir(); env = dict(os.environ, ACCEPTANCE_INPUTS=str(root))
    by = {}
    for d, a in MEMORY_FROM.items(): by.setdefault(a, []).append(d)

    def one(x):
        a, ds = x; w = work / ("pw" + ds[0]); subprocess.run(["nice", "-n", "7", sys.executable, "-B", str(CODE / "acceptance/planner_warm.py"), str(w), a, str(w) + "out", *[d + "T00:00:00Z" for d in ds]], check=True, env=env)
        for d in ds: shutil.copytree(Path(str(w) + "out") / (d.replace("-", "") + "T0000"), out / d)
        shutil.rmtree(w); shutil.rmtree(str(w) + "out")
    with ThreadPoolExecutor(len(by)) as ex: list(ex.map(one, by.items()))


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve(); work = Path("/dev/shm/acceptance-freeze"); shutil.rmtree(work, ignore_errors=True); work.mkdir()
    if "--memory" not in sys.argv: assert not root.exists(), "these inputs exist already"; copy(root)
    memory(root, work); shutil.rmtree(work)
    m = {"planner_code": code(), "files": sums(root)}; (root / "manifest.json").write_text(json.dumps(m, indent=1, sort_keys=True) + "\n")
    print(len(m["files"]), "files; manifest sha256", hashlib.sha256((root / "manifest.json").read_bytes()).hexdigest())
