"""S1 swing basis: the recorder's causal zigzag (reversal K = 1.5 x ATR14 of the timeframe), with the owner-approved
swing-flip correction of 16 Dec 2026 (see zigzag), its leg statistics, the active move and its Fibonacci levels.

Ported from research/termination_model_20261206/dataset.py (commit b458cfd, the live recorder): atr14, rsi14,
zigzag, leg_stats, the Fibonacci levels F = O + sg x r x |B - A| of common(), and TD REI from
research/demark_methodology_20261205/momentum.py. Pure Python; the arithmetic is the reference's, in float, in the
same order, so the results are bit-identical (numpy float64 and Python float are the same IEEE double).
"""
import math

from planner.projection import td

K = 1.5                                         # zigzag reversal, x ATR14 of the timeframe
FIBS = (0.618, 1.0, 1.272, 1.618, 2.0, 2.618)
FIB_KEYS = tuple("F%.3f" % r for r in FIBS)     # "F0.618", "F1.000", ... as the recorder names them


def atr14(B):
    tr = [td.true_range(B, j) for j in range(len(B))]
    out = [math.nan] * len(B)
    for i in range(14, len(B)):
        out[i] = sum(tr[i - 13:i + 1]) / 14
    return out


def rsi14(C):
    out = [math.nan] * len(C)
    g = l = 0.0
    for i in range(1, len(C)):
        d = C[i] - C[i - 1]
        up, dn = max(d, 0), max(-d, 0)
        if i <= 14:
            g += up / 14
            l += dn / 14
        else:
            g = (g * 13 + up) / 14
            l = (l * 13 + dn) / 14
        if i >= 14:
            out[i] = 100 - 100 / (1 + g / l) if l else 100.0
    return out


def rei(B, n=5):
    """TD REI (momentum.py rei, default 5 bars)."""
    H = [b["h"] for b in B]
    L = [b["l"] for b in B]
    C = [b["c"] for b in B]
    out = [None] * len(B)
    num = [0.0] * len(B)
    den = [0.0] * len(B)
    for i in range(8, len(B)):
        a = (H[i] - H[i - 2])
        b = (L[i] - L[i - 2])
        c1 = (H[i - 2] >= C[i - 7] or H[i - 2] >= C[i - 8]) or (H[i] >= L[i - 5] or H[i] >= L[i - 6])
        c2 = (L[i - 2] <= C[i - 7] or L[i - 2] <= C[i - 8]) or (L[i] <= H[i - 5] or L[i] <= H[i - 6])
        num[i] = (a + b) if (c1 and c2) else 0.0
        den[i] = abs(a) + abs(b)
        if i >= 8 + n - 1:
            d = sum(den[i - n + 1:i + 1])
            out[i] = 100.0 * sum(num[i - n + 1:i + 1]) / d if d else 0.0
    return out


def zigzag(B, atr, original=False):
    """Causal zigzag on bar extremes. Returns (st, swings): st[i] the state after bar i
    (None while ATR is not ready): d, E, iE, nsw, fresh, rev and, on a reversal, term = (old dir, E0, iE0).
    Swing entries: (kind 'H'/'L', price, i_ext, i_conf).

    original=True: the recorder's dataset.zigzag (b458cfd, lines 84-108) unchanged; used only by tests and the
    equivalence checks against the recorder.
    original=False (the engine's only S1 behaviour; owner's S1 swing-flip correction, 16 Dec 2026):
      (a) no reversal on the bar that set the current extreme (iE == i): the test waits for a later bar;
      (b) the re-seed after a reversal reads only the bars after the terminated extreme: range(iE_old + 1, i + 1).
    Both change a result only when one bar's range is >= R (research/stp_projection/S1_CORRECTION.md)."""
    H = [b["h"] for b in B]
    L = [b["l"] for b in B]
    st = []
    swings = []
    d = None
    E = iE = None
    for i in range(len(B)):
        ev = dict(fresh=False, rev=False)
        if math.isnan(atr[i]):
            st.append(None)
            continue
        R = K * atr[i]
        if d is None:
            d, E, iE = "up", H[i], i
            swings.append(("L", L[i], i, i))
        elif d == "down":
            if L[i] < E:
                E, iE = L[i], i
                ev["fresh"] = True
            if H[i] >= E + R and (original or iE != i):
                swings.append(("L", E, iE, i))
                ev["rev"] = True
                ev["term"] = ("down", E, iE)
                j = max(range(iE if original else iE + 1, i + 1), key=lambda k: H[k])
                d, E, iE = "up", H[j], j
                ev["fresh"] = False
        else:
            if H[i] > E:
                E, iE = H[i], i
                ev["fresh"] = True
            if L[i] <= E - R and (original or iE != i):
                swings.append(("H", E, iE, i))
                ev["rev"] = True
                ev["term"] = ("up", E, iE)
                j = min(range(iE if original else iE + 1, i + 1), key=lambda k: L[k])
                d, E, iE = "down", L[j], j
                ev["fresh"] = False
        st.append(dict(d=d, E=E, iE=iE, nsw=len(swings), **ev))
    return st, swings


def leg_stats(swings, nsw, d):
    """(O, A, B, leg_n) known at a bar with nsw swings: O the origin (last swing), A -> B the previous
    same-direction leg, leg_n the wave-position proxy. None with fewer than 3 swings."""
    if nsw < 3:
        return None
    O = swings[nsw - 1]
    A = swings[nsw - 3]
    Bp = swings[nsw - 2]
    sg = -1 if d == "down" else 1
    n = 1
    k = nsw - 1
    while k - 2 >= 0:
        if (swings[k][1] - swings[k - 2][1]) * sg > 0 and k - 3 >= 0 and (swings[k - 1][1] - swings[k - 3][1]) * sg > 0:
            n += 1
            k -= 2
        else:
            break
    return O, A, Bp, n


def fib_levels(O, A, Bp, d):
    """{key: float} F = O + sg x r x |B - A| (dataset.common); empty when the previous leg has zero size."""
    sg = -1 if d == "down" else 1
    prev = abs(Bp[1] - A[1])
    if not prev:
        return {}
    return {"F%.3f" % r: O[1] + sg * r * prev for r in FIBS}
