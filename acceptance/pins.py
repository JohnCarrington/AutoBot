"""Which production functions the accelerator stands in for, and what each looked like when the same-behaviour proof was
made. One that has changed, moved or gone since: the accelerator refuses, names it, and nothing is replayed. There is no
fallback. usage: pins.py (check) | pins.py --write (ONLY after compare.py has said IDENTICAL on the new code)"""
import ast, hashlib, importlib, inspect, json, sys, textwrap
from pathlib import Path
FILE = Path(__file__).with_name("pins.json")
STANDS_IN_FOR = {
    "prices.model": ("parse_iso", "price"),
    "prices.store": ("CandleStore.read_day", "CandleStore.days", "CandleStore._write_day"),
    "prices.indicators": ("_ema_values", "ema", "macd", "rsi", "bollinger"),
    "prices.calendar": ("MarketHours.session", "MarketHours.open_slots", "Boundaries.regular", "Boundaries.bucket",
                        "Boundaries.expected_parts"),
    "analyser.features": ("compute",),
    "analyser.context": ("higher_layers", "hour_mark", "ContextEngine.anchor_for", "ContextEngine._h4_mark"),
    "levels.current": ("build",),
    "market_structure.htf": ("StatMemoStore", "Live._higher_due"),
    "news.finnhub": ("_write", "read_store"),
    "news.calendar": ("big_news_windows",),
    "planner.zones": ("count_tests", "interacts", "wholly_clear"),
    "planner.measure": ("snapshot",),
    "planner.structure": ("swings",),
    "planner.projection.bars": ("build",),
    "strategies.replay": ("fork",),
}


class Refused(SystemExit):
    """The first line of the result, and a failing exit code."""


def now() -> dict:
    out = {}
    for module, names in STANDS_IN_FOR.items():
        for name in names:
            try:
                f = importlib.import_module(module)
                for part in name.split("."): f = inspect.getattr_static(f, part)
                src = textwrap.dedent(inspect.getsource(inspect.unwrap(getattr(f, "__func__", f))))
                out[f"{module}.{name}"] = hashlib.sha256(ast.unparse(ast.parse(src)).encode()).hexdigest()   # comments and layout do not count
            except (ImportError, AttributeError, OSError, TypeError) as e:
                out[f"{module}.{name}"] = f"not found ({type(e).__name__})"
    return out


def changed() -> list[str]:
    want, got = json.loads(FILE.read_text()), now()
    return [f"{k} ({'not found' if got.get(k, 'not').startswith('not') else 'no record of it' if k not in want else 'changed'})"
            for k in sorted(want.keys() | got.keys()) if want.get(k) != got.get(k)]


def check(result: Path | None = None) -> None:
    bad = changed()
    if bad: refuse("production function changed since the same-behaviour proof: " + ", ".join(bad), result)


def refuse(why: str, result: Path | None = None) -> None:
    line = f"NOT TESTED: the accelerator refused to run. {why}. Nothing was replayed; this is not a pass."
    if result is not None: result.parent.mkdir(parents=True, exist_ok=True); result.write_text(line + "\n")
    print(line, flush=True); raise Refused(3)


if __name__ == "__main__":
    sys.dont_write_bytecode = True; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    if "--write" in sys.argv:
        got = now(); assert not [k for k, v in got.items() if v.startswith("not")], got
        FILE.write_text(json.dumps(got, indent=1, sort_keys=True) + "\n"); print(len(got), "production functions recorded")
    else: check(); print(len(now()), "production functions, none changed")
