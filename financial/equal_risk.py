"""A and A-risk: the v1.15 baseline's own trades of the acceptance days, as they were (a fixed £10 a pip, several at once) and with
the portfolio profiles' sizing and caps instead (£10,000, 0.25% to the stop, one at a time on the pair).

    python -m financial.equal_risk RUN_FOLDER OUT.json"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path


def trades(folder: Path) -> list[dict]:
    got: dict = {}
    for line in (folder / "trades.jsonl").read_text().splitlines():
        r = json.loads(line)
        k = r.get("reference")
        if r["event"] == "opened":
            got[k] = {"strategy": r["strategy"], "direction": r["direction"], "opened": r["opened_utc"], "price": D(r["open_price"]),
                      "stop_pips": abs(D(r["open_price"]) - D(r["stop_price"])), "gbp": D(0), "size": D(str(r["size_gbp_per_pip"])), "closed": None}
        elif k in got and r["event"] == "closed":           # its money includes a half closed before
            got[k]["gbp"], got[k]["closed"] = D(str(r["gbp"])), r["closed_utc"]
    return sorted(got.values(), key=lambda x: x["opened"])


def main(argv: list[str]) -> int:
    from financial.replay import MIN_STAKE
    rows, eq, days = [], D(10000), {}
    skipped: dict = defaultdict(int)
    for day in sorted(p for p in Path(argv[0]).iterdir() if (p / "trades.jsonl").exists()):
        busy, native, risked, n = "", D(0), D(0), 0
        for t in trades(day):
            pips = t["gbp"] / t["size"]                     # pips of the size it opened with, parts included
            native += pips
            row = {"day": day.name, "strategy": t["strategy"], "direction": t["direction"], "opened": t["opened"], "closed": t["closed"],
                   "stop_pips": str(t["stop_pips"]), "pips": str(round(pips, 2)), "gbp_at_10": str(t["gbp"])}
            if t["opened"] < busy:
                skipped["the pair is already held"] += 1
                rows.append(row | {"equal_risk": "refused: the pair is already held"})
                continue
            want = min(eq * D("0.0025") / (t["stop_pips"] + 1), eq * D("1.5") / t["price"])
            size = want // MIN_STAKE * MIN_STAKE
            if not size:
                skipped["under the smallest stake"] += 1
                rows.append(row | {"equal_risk": "refused: under the smallest stake"})
                continue
            busy, n = t["closed"] or day.name + "T23:59:59Z", n + 1
            risked += pips * size
            rows.append(row | {"equal_risk": f"£{size} a pip: £{pips * size:.2f}", "size": str(size), "gbp": str(round(pips * size, 2))})
        eq += risked
        days[day.name] = {"native_pips": str(round(native, 1)), "native_gbp_at_10": str(round(native * 10, 2)), "equal_risk_trades": n, "equal_risk_gbp": str(round(risked, 2))}
    won = sum(D(r["gbp"]) for r in rows if "gbp" in r and D(r["gbp"]) > 0)
    lost = -sum(D(r["gbp"]) for r in rows if "gbp" in r and D(r["gbp"]) < 0)
    nw, nl = (sum(abs(D(r["pips"])) for r in rows if (D(r["pips"]) > 0) is x) for x in (True, False))
    Path(argv[1]).write_text(json.dumps({"days": days, "trades": len(rows), "native_profit_factor": str(round(nw / nl, 3)), "equal_risk_trades": sum("size" in r for r in rows),
                                         "equal_risk_gbp": str(eq - 10000), "equal_risk_profit_factor": str(round(won / lost, 3)) if lost else None, "refused": skipped,
                                         "rows": rows}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
