"""G on each pair: the frozen control of 22 December 2026 (hourly ATR trail x8, first signal, 00:00 to 20:30 UK) by its own unchanged code
(research/stop_and_reverse/sar.py), on this source's ticks and recorded spread, one unit a pair.

    SAR_WORK=FOLDER python -m financial.seven.control STUDY_FOLDER OUT PAIR YEAR"""
import json
import sys
from pathlib import Path

import numpy as np


def main(argv: list[str]) -> int:
    from financial.seven.market import ROOT
    study, out, pair, year = argv[0], Path(argv[1]), argv[2], argv[3]
    sys.path.insert(0, study)
    sys.argv = ["year.py", year]
    import sar
    x = np.concatenate([np.load(f) for f in sorted((ROOT / "ticks" / pair).glob(f"{year}*.npy")) if f.stem <= "202610"])
    x = x[x[:, 2] >= x[:, 1]]
    m = sar.Market(x[:, 0] / 1000, x[:, 1] / 10, x[:, 2] / 10)
    del x
    days = sar.trading_days(m, f"{year}-01-08", "00:00", "20:30")
    tr = sar.trades(m, sar.signals(sar.lib(), m, sar.SPECS["ATR trail 1h x8"]), days, "fresh")
    pn = sar.pips(m, tr)
    month: dict = {}
    for t, p in zip(tr, pn):
        month[t[4][:7]] = round(month.get(t[4][:7], 0) + float(p), 1)
    w, lost = pn[pn > 0].sum(), -pn[pn <= 0].sum()
    got = {"pair": pair, "year": year, "days": len(days), "trades": len(tr), "net_pips": round(float(pn.sum()), 1),
           "profit_factor": round(float(w / lost), 3) if lost else None, "max_drawdown_pips": round(sar.drawdown(m, tr, pn), 1),
           "extra_1_pip": round(float(pn.sum()) - len(tr), 1), "months": month}
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{pair}_{year}.json").write_text(json.dumps(got))
    print({k: v for k, v in got.items() if k != "months"}, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
