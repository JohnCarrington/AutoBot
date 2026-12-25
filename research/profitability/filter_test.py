"""Does a currency reading choose better trades than chance? Every allowed signal is traded on its own (no position limit), in the 11 weeks and 3 months.
The range of the difference comes from resampling whole days, 10,000 draws. (A first version, which compared against shuffled days, used one reading a
day and was wrong; its numbers are not used.)"""
from research.profitability.batch import *
if __name__ == "__main__":
    D = Data(); G = gates(D); r = np.random.default_rng(25)
    for s in ("EMA_B", "SG"):
        tr = {}
        for w in ("weeks", "months"):
            for a, b in periods(w).values(): tr |= {(x["signal"], x["side"]): x for x in run(D, Cfg(source=s, one_at_a_time=False), a, b)[0]}
        tr = list(tr.values()); p = np.array([x["pips"] for x in tr]); d = np.array([1 if x["side"] == "BUY" else -1 for x in tr]); days = np.array([x["opened"][:10] for x in tr]); u, ix = np.unique(days, return_inverse=True)
        print(s, "signals", len(p), "days", len(u), "mean", round(p.mean(), 2))
        for g in ("six", "six_d5", "six_h4", "six_h1", "original_pair", "swing", "atr"):
            v = np.array([G[g](datetime.fromisoformat(x["signal"]).timestamp()) for x in tr]); ok = v == d; n = len(u)
            S = np.array([[p[(ix == k) & ok].sum(), ((ix == k) & ok).sum(), p[(ix == k) & ~ok].sum(), ((ix == k) & ~ok).sum()] for k in range(n)]); B = S[r.integers(0, n, (10000, n))].sum(1)
            z = B[:, 0] / np.maximum(B[:, 1], 1) - B[:, 2] / np.maximum(B[:, 3], 1)
            print(f"   {g:<14} supported n={ok.sum():<4} mean {p[ok].mean():+.2f}; the rest n={(~ok).sum():<4} mean {p[~ok].mean():+.2f}; difference {p[ok].mean() - p[~ok].mean():+.2f}, 95% range {np.quantile(z, .025):+.2f} to {np.quantile(z, .975):+.2f}")
