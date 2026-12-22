"""Readings of the past that the start-up works out candle by candle, worked out beforehand by the deployed functions in
parallel, each from a store that holds nothing finished after its own time. Pure calculations only (levels, the
higher-timeframe reading, the 300-candle feature window): no state, idea or decision."""
from __future__ import annotations
import multiprocessing as mp
import os
from datetime import timedelta

G: dict = {}


def _view(at):
    from prices.store import CandleStore

    class AsOf(CandleStore):
        def read_day(self, tf, day): return [c for c in super().read_day(tf, day) if c.end <= at] if day <= at.date() else []
        def days(self, tf): return [d for d in super().days(tf) if d <= at.date()]
    return AsOf(G["folder"], 10**6)


def _one(job):
    kind, at = job; s = G["s"]
    if kind == "levels": return kind, at, G["build"](s, _view(at), at)
    if kind == "higher": return kind, at, G["higher"](s, _view(at), at)
    cs = G["five"]; i = at
    w = cs[max(0, i - G["window"]):i + 1]                   # last_candles(FEATURE_WINDOW) + the candle
    return "window", (w[0].start, len(w), w[-1].start), [None] * (len(w) - 1) + G["compute"](w, s)[-1:]   # full length: readers count from the front


def _reader() -> None:
    """A helper process works things out and writes nothing: the run itself makes every write."""
    import logging
    from news import table
    table.UnmatchedLog.note = lambda self, *a: False
    logging.disable(logging.CRITICAL)


def _chunk(jobs):
    out = [_one(j) for j in jobs]
    return out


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


def prepare(settings, store, start, workers) -> dict:
    from acceptance import fast
    from analyser import context as cx, features
    from levels import current
    eng = cx.ContextEngine(settings, store); anchor, week = eng.anchor_for(start), eng.hours.session(start)[0]
    five = [c for d in store.days("5m") for c in store.read_day("5m", d)]
    G.update(s=settings, folder=store.folder, five=five, window=cx.FEATURE_WINDOW, build=current.build, higher=cx.higher_layers,
             compute=features.compute)
    have, f = {}, os.environ.get("ACCEPTANCE_SHARED")
    if f:                                                   # worked out once for all the days (shared.py): only for the very same candles
        import pickle
        got = pickle.load(open(f, "rb"))
        if got["five"][:len(five)] == five: have = got["windows"]
    key = lambda i: (five[max(0, i - cx.FEATURE_WINDOW)].start, min(i, cx.FEATURE_WINDOW) + 1, five[i].start)               # noqa: E731
    marks = sorted({cx.hour_mark(settings, c.end) for c in five if c.end > anchor} | {eng._h4_mark(c.end) for c in five if c.end > anchor})
    groups = [("higher", marks), ("levels", [c.start for c in five if c.start >= week] + [start]),
              ("window", [i for i, c in enumerate(five) if c.start >= anchor and key(i) not in have])]
    # neighbours stay together: a worker carries its indicators and counts on from one time to the next
    jobs = [[(k, a) for a in xs[i:i + n]] for k, xs in groups for n in (max(1, -(-len(xs) // (workers * 2))),) for i in range(0, len(xs), n)]
    count = {}
    done = parallel(_chunk, jobs, max(1, workers))
    for part in done:
        for kind, at, v in part:
            fast.READY[kind](at, store.folder, v); count[kind] = count.get(kind, 0) + 1
    for i, c in enumerate(five):
        if c.start >= anchor and key(i) in have:
            k = key(i); fast.READY["window"](k, store.folder, [None] * (k[1] - 1) + have[k]); count["window, shared"] = count.get("window, shared", 0) + 1
    G.clear()
    return count
