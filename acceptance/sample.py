"""A light sampler: where every thread is, 100 times a second; written every 10 s, so a slow run always says where."""
import collections, sys, threading, time


PHASE = ["load"]


def start(folder):
    t0 = time.perf_counter()

    def name(f): return f"{f.f_code.co_filename.rsplit('/', 1)[-1]}:{f.f_code.co_firstlineno}({f.f_code.co_name})"

    def run():
        got, mark = {}, time.perf_counter()
        while True:
            time.sleep(0.005); phase = PHASE[0]
            if phase not in got: got[phase] = [0, collections.Counter(), collections.Counter()]
            g = got[phase]; g[0] += 1
            for tid, f in sys._current_frames().items():
                if tid == threading.get_ident(): continue
                tag = "M " if tid == threading.main_thread().ident else "T "; done = set(); g[2][tag + name(f)] += 1
                while f:
                    k = tag + name(f)
                    if k not in done: done.add(k); g[1][k] += 1
                    f = f.f_back
            if time.perf_counter() - mark > 5:
                mark = time.perf_counter()
                with open(f"{folder}/profile.txt", "w") as h:
                    for p, (n, seen, leaf) in got.items():
                        h.write(f"=== {p}: {n} samples, at {mark - t0:.0f}s\nCUMULATIVE\n" + "".join(f"{100*c/n:5.1f}% {k}\n" for k, c in seen.most_common(70))
                                + "SELF\n" + "".join(f"{100*c/n:5.1f}% {k}\n" for k, c in leaf.most_common(25)))
    threading.Thread(target=run, daemon=True).start()
