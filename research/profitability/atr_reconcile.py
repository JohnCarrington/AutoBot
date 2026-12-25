"""Why ATR x8 (day version) gives a different 2024 here than in the 24 December control: start of the trail, missing days, or fill delay."""
import glob, os, sys
from research.profitability.trend import *
os.environ.setdefault("SAR_WORK", str(STUDY / "data")); sys.path.insert(0, "/home/autobot/dev/stop-and-reverse-20261222/research/stop_and_reverse")
sys.argv = ["year.py", "2024"]; import sar
Y = int(os.environ["Y"]); D = Data(); T, bid, ask = D.ticks(date(Y, 1, 1), date(Y + 1, 1, 1) if Y < 2026 else date(2026, 11, 1)); m = sar.Market(T, bid, ask); L = sar.lib()
own = sar.signals(L, m, sar.SPECS["ATR trail 1h x8"]); z = np.load(STUDY / "data/atr_x8.npz"); k = (z["t"] >= T[0]) & (z["t"] <= T[-1])
cont = (np.searchsorted(T, z["t"][k]), z["d"][k], None)
for whole in (True, False):
    days = sar.trading_days(m, f"{Y}-01-08", "00:00", "20:30", whole)
    for tag, s in (("trail started in January", own), ("trail continuous since 2023", cont)):
        tr = sar.trades(m, s, days, "fresh"); p = sar.pips(m, tr); print(Y, "days", len(days), "only days without gaps" if whole else "all days", "|", tag, "signals", len(s[0]), "trades", len(p), "net", round(p.sum(), 1))
a, b = set(np.round(T[own[0]]).tolist()), set(np.round(z["t"][k]).tolist()); print("   signals in common", len(a & b), "of", len(a), len(b), "last difference", max([iso(x) for x in a ^ b], default=None))
f = list(zip(T[own[0]].tolist(), own[1].tolist())); tr, _ = follow(D, [x for x in f if x[0] >= at_uk(date(Y, 1, 8), "00:00")], date(Y, 1, 1), date(Y, 12, 31), ("00:00", "20:30")); print("   this simulator on the January trail", len(tr), round(sum(x["pips"] for x in tr), 1))
