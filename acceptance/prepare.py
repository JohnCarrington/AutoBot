"""Calls the start-up is going to make, made beforehand by the functions themselves in helper processes (forked from the replay,
so on the same code, settings and files). A guess at what will be asked: a wrong guess costs time only, because an answer is
used only for exactly the same call (reuse.py). Pure calculations only: no state, idea or decision."""
from __future__ import annotations
import multiprocessing as mp
import json, time
from pathlib import Path
ASKED = Path(__file__).with_name("asked")                    # the hours a day's start-up asked for, last time


def _reader() -> None:
    """A helper process works things out and writes nothing: the run itself makes every write."""
    import logging
    from news import table
    table.UnmatchedLog.note = lambda self, *a: False
    logging.disable(logging.CRITICAL)


def parallel(f, jobs, workers) -> list:
    """f over the jobs by forked helpers, results in job order. No helper threads and no process pool: the standard pool can
    start a replacement helper from a thread while it is closing, and then wait for it for ever (seen 22 December 2026).
    Each helper is forked here, from the only thread, and sends its results down its own pipe; one that dies is an error."""
    ctx = mp.get_context("fork"); nxt = ctx.Value("i", 0); left = []

    def work(out):
        _reader(); got = []
        while True:
            with nxt.get_lock(): i = nxt.value; nxt.value += 1
            if i >= len(jobs): break
            got.append((i, f(jobs[i])))
        out.send(got); out.close()
    for _ in range(min(workers, max(1, len(jobs)))):
        r, w = ctx.Pipe(False); p = ctx.Process(target=work, args=(w,), daemon=True); p.start(); w.close(); left.append((r, p))
    out = {}
    for r, p in left:
        out.update(r.recv()); p.join()                       # a helper that died without an answer: EOFError, not a wait
        assert p.exitcode == 0, p.exitcode
    return [out[i] for i in range(len(jobs))]


def answers(name, calls, workers) -> list:
    """[(value, files)] of the function called `name` for each tuple of arguments, neighbours kept together."""
    from acceptance import reuse
    module, attr = name.split(":"); f = getattr(__import__(module, fromlist=["_"]), attr); f = getattr(f, "__wrapped__", f)
    n = max(1, -(-len(calls) // (workers * 4))); parts = [calls[i:i + n] for i in range(0, len(calls), n)]
    return [x for part in parallel(lambda cs: [reuse.run(f, c, {}) for c in cs], parts, workers) for x in part]


def windows(settings, five, since, workers) -> dict:
    """The analyser's features at the end of each 300-candle window (the last value only: reuse.Late)."""
    from analyser import context as cx, features
    from acceptance import reuse
    f = getattr(features.compute, "__wrapped__", features.compute); W = cx.FEATURE_WINDOW
    idx = [i for i, c in enumerate(five) if c.start >= since]; n = max(1, -(-len(idx) // (workers * 6)))

    def some(ix):
        out = []
        for i in ix:
            v, files = reuse.run(f, (five[max(0, i - W):i + 1], settings), {}); assert files == () and len(v) == min(i, W) + 1; out.append((i, v[-1]))
        return out
    return {five[i].start: (min(i, W) + 1, v) for part in parallel(some, [idx[k:k + n] for k in range(0, len(idx), n)], workers) for i, v in part}


def prepare(settings, store, start, workers) -> dict:
    """For one day: put the answers where reuse.py finds them."""
    from acceptance import reuse
    from prices.model import parse_iso
    count, five, name = {}, reuse.ALL["list"], "analyser.context:higher_layers"
    f = ASKED / f"{start:%Y%m%dT%H%M}.json"; marks = [parse_iso(x) for x in json.loads(f.read_text())] if f.exists() else []

    def hours():
        """At the first of these calls: the start-up has written the files it is going to write by then."""
        try:                                                # the warm-up production starts on a thread later in the start-up
            from market_structure.htf import Live, StatMemoStore
            reuse.begin("market_structure.htf:Live.warmed", Live, start, settings=__import__("trading.authority", fromlist=["_"]).operational(settings), store=StatMemoStore(store), evidence=False)
        except (ImportError, TypeError): pass
        t = time.perf_counter(); calls = [(settings, store, m, None) for m in marks]
        for c, (v, files) in zip(calls, answers(name, calls, workers)):
            if files is not None:
                reuse.put(name, c, v, files)
                if name in reuse.GIVEN: reuse.GIVEN[name].append((c, v, files))      # kept for later runs too (kept_answers.py)
        print(f"{len(calls)} hourly readings prepared in {time.perf_counter() - t:.1f}s", flush=True)
    if marks: reuse.FIRST[name] = hours
    return count



def remember(start, marks) -> None:
    """Which hours this day's start-up asked for: only the guess for the next run."""
    f = ASKED / f"{start:%Y%m%dT%H%M}.json"; f.parent.mkdir(exist_ok=True); f.write_text(json.dumps(marks) + "\n")
