"""Trade lists: 22 December (standard and best setting per mechanism, every correction alone) and the frozen settings on every holdout day."""
import csv, json, sar, corrections as c
R = sar.HERE / "results"; F = json.load(open(sar.HERE / "frozen.json")); L = sar.lib()
def dump(w, m, tr, lab):
    for (i, j, d, rev, day), p in zip(tr, sar.pips(m, tr)):
        w.writerow([lab, day, "BUY" if d > 0 else "SELL", sar.dt.datetime.fromtimestamp(m.t[i], sar.UTC).isoformat(timespec="milliseconds"), f"{(m.ask if d>0 else m.bid)[i]:.1f}", sar.dt.datetime.fromtimestamp(m.t[j], sar.UTC).isoformat(timespec="milliseconds"), f"{(m.bid if d>0 else m.ask)[j]:.1f}", f"{p:.1f}"])
HEAD = ["setting", "day", "direction", "entry_utc", "entry", "exit_utc", "exit", "net_pips"]
def frozen(w, m, first, whole=True):
    for g, f in F.items(): dump(w, m, sar.trades(m, sar.signals(L, m, sar.SPECS[f["setting"]]), sar.trading_days(m, first, *f["hours"].split("-"), whole=whole), f["start"]), f["setting"] + " " + f["hours"] + " " + f["start"])
    dump(w, m, c.retest(m, sar.trades(m, c.signals(m, "DC15+15m r1", 0, 45, 0)[:3], sar.trading_days(m, first, "07:00", "17:00", whole=whole)), 10), "CORRECTED DC15+15m r1 mat45 retest10 07:00-17:00")
m = sar.Market(*sar.broker_days(c.BR)); J = json.load(open(sar.WORK / "day_2026-12-22.json"))["results"]; day = sar.trading_days(m, "2026-12-22", whole=False)
with open(R / "trades_2026-12-22.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(HEAD); names = list(sar.STANDARD)
    for g, f in sar.GROUPS.items(): names += [max((r for r in J if f(r["name"]) and r["prevailing"]["trades"]), key=lambda r: r["prevailing"]["net"])["name"]]
    for n in dict.fromkeys(names): dump(w, m, sar.trades(m, sar.signals(L, m, sar.SPECS[n]), day), n)
    for lab, a, x in (("cap 20", (20, 0, 0), 0), ("cap 25", (25, 0, 0), 0), ("cap 30", (30, 0, 0), 0), ("mat 30", (0, 30, 0), 0), ("mat 60", (0, 60, 0), 0), ("retest 5", (0, 0, 0), 5), ("retest 10", (0, 0, 0), 10)):
        dump(w, m, c.retest(m, sar.trades(m, c.signals(m, "15m r2", *a)[:3], day), x), "CORRECTION on 15m r2: " + lab)
    frozen(w, m, "2026-12-22", False)
with open(R / "trades_broker_15-22_dec.csv", "w", newline="") as fh: w = csv.writer(fh); w.writerow(HEAD); frozen(w, m, "2026-12-15", False)
m = sar.Market(*sar.archive_year(2025))
with open(R / "trades_2025_frozen.csv", "w", newline="") as fh: w = csv.writer(fh); w.writerow(HEAD); frozen(w, m, "2025-01-08")
