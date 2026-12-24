"""Where the processor's time goes: the main thread's stack every 5 ms of its own CPU time (a signal, so that work which holds
the interpreter is not under-counted, as it is by a sampling thread)."""
import atexit, collections, signal, sys, threading, time
PHASE = ["load"]


def start(folder):
    got = {}

    def name(f): return f"{f.f_code.co_filename.rsplit('/', 1)[-1]}:{f.f_code.co_firstlineno}({f.f_code.co_name})"

    def hit(_sig, f):
        if f.f_code.co_name == "_wait_for_tstate_lock":     # waiting for another thread: that one is doing the work
            f = next((x for t, x in sys._current_frames().items() if t != threading.main_thread().ident), f)
        g = got.setdefault(PHASE[0], [0, collections.Counter(), collections.Counter()]); g[0] += 1; g[2][name(f)] += 1; done = set()
        while f:
            k = name(f)
            if k not in done: done.add(k); g[1][k] += 1
            f = f.f_back

    def write():
        signal.setitimer(signal.ITIMER_PROF, 0)
        with open(f"{folder}/profile.txt", "w") as h:
            for p, (n, seen, leaf) in got.items():
                h.write(f"=== {p}: {n} samples, {n * 0.005:.1f} s of CPU\nCUMULATIVE\n" + "".join(f"{100 * c / n:5.1f}% {k}\n" for k, c in seen.most_common(90))
                        + "SELF\n" + "".join(f"{100 * c / n:5.1f}% {k}\n" for k, c in leaf.most_common(35)))
    signal.signal(signal.SIGPROF, hit); signal.setitimer(signal.ITIMER_PROF, 0.005, 0.005); atexit.register(write)
