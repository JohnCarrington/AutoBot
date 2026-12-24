"""Two runs of the same window: every decision, every file write (in order) and every final file. usage: compare.py OUT_A BOX_A OUT_B BOX_B"""
import gzip, sys
from pathlib import Path
oa, ba, ob, bb = (Path(x) for x in sys.argv[1:5])
a, b = ((o / "trace.txt").read_text().splitlines() for o in (oa, ob)); bad = 0
print(f"trace lines {len(a)} and {len(b)}")
for x, y in zip(a, b):
    if x != y:
        bad += 1
        if bad <= 5: print("DIFFERENT\n  A", x[:400], "\n  B", y[:400])
bad += abs(len(a) - len(b))


def tree(box):
    out = {}
    for p in sorted(box.rglob("*")):
        if p.is_file():
            d = p.read_bytes(); d = gzip.decompress(d) if p.suffix == ".gz" else d
            out[str(p.relative_to(box)).removesuffix(".gz")] = d.replace(str(box).encode(), b"BOX")
    return out


ta, tb = tree(ba), tree(bb)
diff = [k for k in sorted(ta.keys() | tb.keys()) if ta.get(k) != tb.get(k)]
print(f"trace differences {bad}; files {len(ta)} and {len(tb)}, different: {diff}")
print("last line A", a[-1][:900]); print("IDENTICAL" if not bad and not diff else "NOT IDENTICAL"); sys.exit(bool(bad or diff))
