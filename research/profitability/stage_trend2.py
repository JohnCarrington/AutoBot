"""Swing and ATR: parts and neighbours on 2024-2026, then (argument `holdout`) the frozen originals once on January to November 2023."""
from research.profitability.trend import *
from research.profitability.gates import *
def slow_only(hour):
    from market_structure.channel import H1Channel
    ch, at, v = H1Channel(Decimal(1)), [], []
    for r in hour:
        ch.close(datetime.fromtimestamp(r[1], U), Decimal(str(r[3])), Decimal(str(r[4])), Decimal(str(r[5])))
        if not v or ch.slow != v[-1]: at.append(r[1]); v.append(ch.slow)
    return Steps(at, v)
def solid(tr):
    p = np.array([x["pips"] for x in tr]); r = np.random.default_rng(25); boot = r.choice(p, (20000, len(p))).sum(1); s = np.sort(p)[::-1]
    print(f"    95% range of the total by resampling trades {np.quantile(boot, .025):+.0f} to {np.quantile(boot, .975):+.0f}; without its 3 best trades {p.sum() - s[:3].sum():+.0f}; best 3 {s[:3].tolist()}; worst 3 {s[-3:].tolist()}; at 0.5 pip a night financing {p.sum() - .5 * sum(x['nights'] for x in tr):+.0f}")
if __name__ == "__main__":
    D = Data(); G = gates(D); st = lambda s: list(zip(s.at, s.v)); atr = lambda k: (lambda z: list(zip(z["t"].tolist(), z["d"].tolist())))(np.load(STUDY / f"data/atr_x{k}.npz")); day = ("00:00", "20:30")
    if sys.argv[1] == "holdout":
        a, b, tag = date(2023, 1, 1), date(2023, 12, 1), "holdout2023"
        V = [("SWING_BASE", st(G["swing"]), None), ("SWING_slow_only", st(slow_only(D.hour)), None), ("ATR8_DAY_BASE", atr(8), day), ("ATR8_HELD_BASE", atr(8), None)]
    else:
        a, b, tag = date(2024, 1, 1), date(2026, 10, 1), "2024-2026"
        V = [("SWING_BASE", st(G["swing"]), None), ("SWING_slow_only", st(slow_only(D.hour)), None), ("ATR6_DAY", atr(6), day), ("ATR4_DAY", atr(4), day), ("ATR6_HELD", atr(6), None), ("ATR4_HELD", atr(4), None)]
    for n, f, dd in V:
        tr, op = follow(D, f, a, b, dd); report(n, tag, [{"period": x["closed"][:4]} | x for x in tr], [op] if op else [])
        if dd is None: solid(tr)
