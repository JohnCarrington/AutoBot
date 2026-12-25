"""The 2023 holdout again on its complete part only: 1 August to 30 November (February to July 2023 miss up to 32% of their hours)."""
from research.profitability.stage_trend2 import *
if __name__ == "__main__":
    D = Data(); G = gates(D)
    s = lambda x: list(zip(x.at, x.v)); z = np.load(STUDY / "data/atr_x8.npz"); atr = list(zip(z["t"].tolist(), z["d"].tolist()))
    for n, f, dd in (("SWING_BASE", s(G["swing"]), None), ("SWING_slow_only", s(slow_only(D.hour)), None), ("ATR8_DAY_BASE", atr, ("00:00", "20:30")), ("ATR8_HELD_BASE", atr, None)):
        tr, op = follow(D, f, date(2023, 8, 1), date(2023, 12, 1), dd); report(n, "holdout2023_aug_nov", [{"period": x["closed"][:4]} | x for x in tr], [op] if op else [])
    k = datetime(2026, 7, 14, tzinfo=U).timestamp(); T, b, a = D.ticks(date(2026, 7, 12), date(2026, 7, 18)); w = (T >= datetime(2026, 7, 12, 21, tzinfo=U).timestamp()) & (T < datetime(2026, 7, 17, 21, tzinfo=U).timestamp())
    print("swing side in the week of 13 July 2026:", G["swing"](k), "value over the week", round(b[w][-1] - a[w][0], 1), "(the other session's engine: buy, +59.6)")
