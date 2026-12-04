from load import *
T = P("2026-12-04T06:13:00Z")
c5 = five(T); d1 = [b for b in agg(c5, D1)[:-1]]
# daily swing points (fractal 3 each side) between 12880 and 12975
print("daily fractal swings (3 each side) in 12880-12975, 2024 onward:")
for i in range(3, len(d1) - 3):
    b = d1[i]
    if all(b["l"] <= d1[j]["l"] for j in range(i-3, i+4)) and 12880 <= b["l"] <= 12975: print("  LOW ", b["t"], f"{b['l']:.1f}")
    if all(b["h"] >= d1[j]["h"] for j in range(i-3, i+4)) and 12880 <= b["h"] <= 12975: print("  HIGH", b["t"], f"{b['h']:.1f}")
# days whose range touched 12915-12935
touch = [b for b in d1 if b["l"] <= 12935 and b["h"] >= 12915]
print("days trading through 12915-12935:", len(touch), "first", touch[0]["t"] if touch else None, "last", touch[-1]["t"] if touch else None)
import itertools
for k, g in itertools.groupby(touch, key=lambda b: (b["t"].year, b["t"].month)): print("  ", k, len(list(g)))
lo = min(d1, key=lambda b: b["l"]); hi = max(d1, key=lambda b: b["h"])
print("history low", lo["t"], lo["l"], "high", hi["t"], hi["h"])
# 2026 year range
y = [b for b in d1 if b["t"].year == 2026]
print("2026 low", min(y, key=lambda b: b["l"])["t"], min(b["l"] for b in y), "2026 high", max(b["h"] for b in y), max(y, key=lambda b: b["h"])["t"])
# lowest daily low since when? i.e. last time price was below 12943
below = [b for b in d1 if b["l"] < 12943.1]
print("last day with low below 12943.1 before today:", below[-1]["t"] if below else None, below[-1]["l"] if below else "")
below2 = [b for b in d1 if b["l"] < 12925]
print("last day with low below 12925:", below2[-1]["t"], below2[-1]["l"])
# Fibonacci retracements of the big up-moves ending at the year high
for a, b in ((lo, hi),):
    pass
yl = min(y, key=lambda b: b["l"]); yh = max(y, key=lambda b: b["h"])
print("2026: low", yl["t"], yl["l"], "high", yh["t"], yh["h"])
for low_b in [b for b in d1 if b["t"] >= yl["t"]][:1]:
    rng = yh["h"] - yl["l"]
    for f in (0.382, 0.5, 0.618, 0.786): print(f"   retrace {f}: {yh['h'] - f*rng:.1f}")
# swing low before the Aug high
