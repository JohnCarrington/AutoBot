"""Answers that depend only on the recorded market, the calculating code and its settings, kept with the recorded market so that
every run need not work them out again: the hourly layers, the analyser's windows, the warmed 5-minute structure at a day's
start, and what the planner's own process wrote that day. Made by the functions themselves in an ordinary run.

One set belongs to ONE key: the source of every calculating package, the settings, the switches and the recorded market. A change
to any of them (never to trading/, strategies/, safety/, orders/ or trade_manager/, which are run in full every time) gives
another key, and that run works everything out and keeps it. Every file's SHA-256 is checked before use, a kept answer is used
only for exactly the same call, and reuse.py goes on checking used answers against the function itself."""
from __future__ import annotations
import hashlib, json, os, pickle, shutil
from pathlib import Path
CODE = Path(__file__).resolve().parents[1]
CALCULATES = ("analyser", "levels", "planner", "prices", "market_structure", "structure_watch", "news", "config", "rejection")
FILES = ("strategies/common.py", "deploy/rebuild_v115.env.example", "acceptance/reuse.py", "acceptance/prepare.py", "acceptance/planner_ahead.py", "acceptance/box.py", "acceptance/asof.py")
NOT_READ = {f"market_structure/{n}.py" for n in ("lifecycle", "dominant", "channel", "cross", "h4_direction")}   # the authority's: nothing kept calls them
NAMES = ("analyser.context:higher_layers", "analyser.features:compute", "levels.current:build")
TOKEN = 8                                                   # /dev/shm/acc-00000000: every run's folder name has this length


def key(inputs: Path, day: str, start: str, switches: Path | None = None) -> str:
    h = hashlib.sha256(f"{day} {start}".encode())
    for d in CALCULATES:
        for f in sorted((CODE / d).rglob("*")):
            if str(f.relative_to(CODE)) in NOT_READ: continue
            if f.is_file() and f.suffix in (".py", ".toml", ".json", ".csv"): h.update(str(f.relative_to(CODE)).encode() + b"\0" + f.read_bytes())
    for f in FILES: h.update(f.encode() + b"\0" + (CODE / f).read_bytes())
    if switches is not None: h.update(switches.read_bytes())
    for f in sorted((inputs / "data").rglob("*")):           # the recorded market itself
        if f.is_file() and ("ticks" not in f.parts or f.stem <= day): h.update(str(f.relative_to(inputs)).encode() + f.read_bytes())
    mem = inputs / "planner_memory" / day
    for f in sorted(mem.rglob("*")) if mem.exists() else (): h.update(f.name.encode() + f.read_bytes() if f.is_file() else b"")
    return h.hexdigest()[:20]


def folder(inputs: Path, day: str, k: str) -> Path: return inputs.parent / "kept" / day / k


def good(f: Path) -> bool:
    """Whole, and as it was written."""
    s = f / "sums.json"
    if not s.exists(): return False
    want = json.loads(s.read_text())
    return want == {str(p.relative_to(f)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(f.rglob("*")) if p.is_file() and p.name != "sums.json"}


def finish(making: Path, f: Path) -> None:
    (making / "sums.json").write_text(json.dumps({str(p.relative_to(making)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(making.rglob("*")) if p.is_file()}, indent=0) + "\n")
    f.parent.mkdir(parents=True, exist_ok=True); new = f.with_name(f.name + f".{os.getpid()}"); shutil.copytree(making, new)
    shutil.rmtree(f, ignore_errors=True); os.rename(new, f)


# ---- in the day's replay ----------------------------------------------------------------------------------------------
def short(name, a, v):
    """Of a moving window's features, the last candle's: what its caller reads (reuse.py Late; asked for more, the function runs)."""
    from acceptance.reuse import LONG
    return ("last", len(v), v[-1]) if name == "analyser.features:compute" and type(v) is list and 0 < len(v) == len(a[0]) < LONG else ("all", v)


def dump(path: Path, settings, box: Path) -> None:
    """The answers of this run, with the settings, the stores and the sandbox's own path put as names."""
    from acceptance import reuse
    out = [(name, a, short(name, a, v), files) for name in NAMES for a, v, files in reuse.GIVEN.get(name, ())]

    class P(pickle.Pickler):
        def persistent_id(self, x):
            t = type(x)
            if t.__name__ == "PairSettings": return ("settings", reuse.which(x)[2])
            if hasattr(t, "read_day") and "folder" in getattr(x, "__dict__", {}): return ("store", t.__module__, t.__qualname__, str(x.folder).replace(str(box), "BOX", 1))
    with path.open("wb") as h: P(h, 5).dump((str(box), out))


def load(path: Path, settings, box: Path) -> int:
    from trading.authority import operational
    from acceptance import reuse
    both = {False: settings, True: operational(settings)}; made: dict = {}

    class U(pickle.Unpickler):
        def persistent_load(self, n):
            if n[0] == "settings": return both[n[1]]
            if n not in made:                               # a store is known by its folder only (reuse.py part)
                import importlib
                t = getattr(importlib.import_module(n[1]), n[2]); x = object.__new__(t); x.__dict__["folder"] = Path(n[3].replace("BOX", str(box), 1)); made[n] = x
            return made[n]
    with path.open("rb") as h: was, out = U(h).load()
    for name, a, v, files in out: reuse.put(name, a, v[1] if v[0] == "all" else reuse.Late(v[1], v[2], None), tuple((p.replace(was, str(box), 1), n) for p, n in files), behind=True)
    return len(out)
