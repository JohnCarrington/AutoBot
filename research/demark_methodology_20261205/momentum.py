"""DeMark momentum oscillators, causal (each value uses that bar and earlier bars). Formulas and sources: METHOD.md
section 2.7.

TD REI (Range Expansion Index), default 5 bars:
  per bar i:  v_i = (H_i - H_{i-2}) + (L_i - L_{i-2})
  kept only if BOTH conditions hold (DeMark, DeMark on Day-Trading Options, as quoted; SOURCES.md 7.1), else 0:
      1: H_{i-2} >= C_{i-7} or H_{i-2} >= C_{i-8} or H_i >= L_{i-5} or H_i >= L_{i-6}
      2: L_{i-2} <= C_{i-7} or L_{i-2} <= C_{i-8} or L_i <= H_{i-5} or L_i <= H_{i-6}
  REI = 100 * sum(v, n) / sum(|H_i - H_{i-2}| + |L_i - L_{i-2}|, n); overbought > +45, oversold < -45 (DeMark's books; +-40 in later usage).
TD DeMarker I, default 13 bars (14 is also common):
  DeMax_i = H_i - H_{i-1} if > 0 else 0; DeMin_i = L_{i-1} - L_i if > 0 else 0
  DeM = SMA(DeMax, n) / (SMA(DeMax, n) + SMA(DeMin, n)); zones 0.60/0.40 in DeMark usage, 0.70/0.30 generic (secondary sources only).
Duration (DeMark, via snippets of New Market Timing Techniques): 6 or more bars in the extreme zone ("severe") warns that the move is
strong (continuation), whereas a brief excursion and return marks a "mild" reading that suits exhaustion.
"""


def rei(B, n=5):
    H = [b["h"] for b in B]; L = [b["l"] for b in B]; C = [b["c"] for b in B]
    out = [None] * len(B)
    num = [0.0] * len(B); den = [0.0] * len(B)
    for i in range(8, len(B)):
        a = (H[i] - H[i - 2]); b = (L[i] - L[i - 2])
        c1 = (H[i - 2] >= C[i - 7] or H[i - 2] >= C[i - 8]) or (H[i] >= L[i - 5] or H[i] >= L[i - 6])
        c2 = (L[i - 2] <= C[i - 7] or L[i - 2] <= C[i - 8]) or (L[i] <= H[i - 5] or L[i] <= H[i - 6])
        num[i] = (a + b) if (c1 and c2) else 0.0
        den[i] = abs(a) + abs(b)
        if i >= 8 + n - 1:
            d = sum(den[i - n + 1:i + 1])
            out[i] = 100.0 * sum(num[i - n + 1:i + 1]) / d if d else 0.0
    return out


def demarker(B, n=13):
    H = [b["h"] for b in B]; L = [b["l"] for b in B]
    mx = [0.0] + [max(H[i] - H[i - 1], 0.0) for i in range(1, len(B))]
    mn = [0.0] + [max(L[i - 1] - L[i], 0.0) for i in range(1, len(B))]
    out = [None] * len(B)
    for i in range(n, len(B)):
        a = sum(mx[i - n + 1:i + 1]) / n; b = sum(mn[i - n + 1:i + 1]) / n
        out[i] = a / (a + b) if (a + b) else 0.5
    return out


def run_below(x, i, level):
    """How many consecutive bars up to i the series has stayed below `level` (0 if not below now)."""
    k = 0
    while i - k >= 0 and x[i - k] is not None and x[i - k] < level: k += 1
    return k
