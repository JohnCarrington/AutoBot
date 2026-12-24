"""G: the frozen control of 22 December 2026 (E04: hourly ATR trail x8, first signal, 00:00 to 20:30 UK, the broker's typical
spread), run again by its own unchanged code; then the same with the ticks' verified clock (financial/market.py lag_seconds).

    python -m financial.control STUDY_FOLDER YEAR OUT        (SAR_WORK: a folder of its own for the study's engine)"""
import json
import sys
from datetime import date
from pathlib import Path



def main(argv: list[str]) -> int:
    from financial.market import lag_seconds
    sys.path.insert(0, argv[0])
    year, out = argv[1], Path(argv[2])
    sys.argv = ["year.py", year]
    import sar
    name, lib = "ATR trail 1h x8", sar.lib()
    found, real = {}, sar.manifest_days
    for clock in ("as archived", "verified clock"):
        if clock != "as archived":
            sar.manifest_days = lambda y: [r | {"expected_regime_lag_s": str(lag_seconds(date.fromisoformat(r["date"])))} for r in real(y)]
        m = sar.Market(*sar.archive_year(year))
        days = sar.trading_days(m, f"{year}-01-08", "00:00", "20:30")
        tr = sar.trades(m, sar.signals(lib, m, sar.SPECS[name]), days, "fresh")
        pn = sar.pips(m, tr)
        month: dict = {}
        for x, p in zip(tr, pn):
            month[x[4][:7]] = round(month.get(x[4][:7], 0) + float(p), 1)
        w, lost = pn[pn > 0].sum(), -pn[pn <= 0].sum()
        found[clock] = {"days": len(days), "trades": len(tr), "net_pips": round(float(pn.sum()), 1), "per_day": round(float(pn.sum()) / len(days), 2),
                        "profit_factor": round(float(w / lost), 3), "max_drawdown_pips": round(sar.drawdown(m, tr, pn), 1),
                        "extra_1_pip": round(float(pn.sum()) - len(tr), 1), "months": month}
    out.write_text(json.dumps(found, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
