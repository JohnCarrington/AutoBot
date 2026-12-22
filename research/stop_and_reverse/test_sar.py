"""python -m pytest research/stop_and_reverse/test_sar.py  (needs numpy and gcc; or run the file directly)"""
import numpy as np
import sar

def walk(n=60000, seed=1):
    r = np.random.default_rng(seed); t = 1.7978976e9 + np.cumsum(r.exponential(1.0, n))
    m = np.round((12750 + np.cumsum(r.choice([-.2, -.1, 0, .1, .2], n))) * 10) / 10
    return sar.Market(t, m - .7, m + .8)

def test_no_lookahead():
    """Cutting the data at any point leaves every earlier reversal unchanged, for every setting."""
    m, L = walk(), sar.lib()
    for cut in (20011, 41234):
        c = sar.Market(m.t[:cut], m.bid[:cut], m.ask[:cut])
        for n, s in sar.SPECS.items():
            a, b = sar.signals(L, m, s), sar.signals(L, c, s)
            k = a[0] < cut
            for x, y in zip(a, b): assert np.array_equal(x[k], y), (n, cut)

def test_alternating():
    m, L = walk(), sar.lib()
    for n, s in sar.SPECS.items():
        d = sar.signals(L, m, s)[1]
        assert (d[1:] == -d[:-1]).all(), n

def test_dc_against_plain_python():
    m, L = walk(), sar.lib()
    for th in (5, 12, 25):
        hi = lo = m.mid[0]; d = 0; out = []
        for i, p in enumerate(m.mid):
            hi, lo = max(hi, p), min(lo, p)
            if d >= 0 and hi - p >= th: d = -1; lo = p; out.append((i, -1))
            elif d <= 0 and p - lo >= th: d = 1; hi = p; out.append((i, 1))
            if d == 1: lo = p
            if d == -1: hi = p
        i, dd, _ = sar.signals(L, m, sar.SPECS["DC 5"][:1] + (th, 0, 0, 0))
        assert out == list(zip(i.tolist(), dd.tolist()))

def test_supertrend_and_psar_against_plain_python():
    m, L = walk(), sar.lib(); e, h, l, c = m.bars(900); a = m.atr(900, 10)
    fu = fl = None; d = 0; out = []
    for k in range(len(c) - 1):
        if np.isnan(a[k]): continue
        mid = (h[k] + l[k]) / 2; u, w = mid + 3 * a[k], mid - 3 * a[k]
        nu = u if fu is None or u < fu or c[k - 1] > fu else fu; nl = w if fl is None or w > fl or c[k - 1] < fl else fl
        if d != 1 and c[k] > nu: d = 1; out.append((k, 1))
        elif d != -1 and c[k] < nl: d = -1; out.append((k, -1))
        fu, fl = nu, nl
    i, dd, _ = sar.signals(L, m, (sar.SUPER, 3, 0, 900, 10))
    want = [(int(np.searchsorted(m.t, e[k])), x) for k, x in out]
    assert [x for x in want if x[0] < len(m.t)] == list(zip(i.tolist(), dd.tolist()))

def test_fills():
    """Buy at the ask, sell at the bid, on the tick after the decision; the day is flat at its end."""
    m, L = walk(), sar.lib(); sig = sar.signals(L, m, sar.SPECS["DC 10"]); day = [("x", 20000, 50000)]
    tr = sar.trades(m, sig, day); pn = sar.pips(m, tr)
    assert tr[-1][1] == 50000 and tr[0][0] == 20001
    dec = set((sig[0] + 1).tolist())
    for (i, j, d, rev, _), p in zip(tr, pn):
        assert not rev or i in dec
        assert abs(p - ((m.bid[j] - m.ask[i]) if d > 0 else (m.bid[i] - m.ask[j]))) < 1e-9
    assert all(a[1] == b[0] and a[2] == -b[2] for a, b in zip(tr, tr[1:]))

def test_corrections():
    """All corrections off = the plain swing break; each correction is unchanged by cutting the data."""
    import importlib; sar.sys.argv = ["x", "2026-12-22"]; c = importlib.import_module("corrections"); m = walk(200000)
    a = sar.signals(c.L, m, sar.SPECS["Williams break 15m r2"]); b = c.signals(m, "15m r2", 0, 0, 0)
    assert len(a[0]) > 5 and np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1])
    n = 120011; k = sar.Market(m.t[:n], m.bid[:n], m.ask[:n])
    for g in c.grid():
        x, y = c.signals(m, *g), c.signals(k, *g); q = x[0] < n
        assert np.array_equal(x[0][q], y[0]) and np.array_equal(x[1][q], y[1]), g

if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"): f(); print("ok", k)
