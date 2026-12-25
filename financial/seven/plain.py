"""The fast replay against a plain one: python -m financial.seven.plain ROOT PROFILE UNTIL [PROFILE ...]

The plain run takes every recorded quote of a held position by itself, in exact numbers, and gives it to the rules in the order it came:
no search, no arrays. Same decisions, same runtime. It prints whether every trade, refusal and account mark is the same."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from financial.replay import COSTS
from financial.seven.replay import Run, Shared, go


class Plain(Run):
    def scan(self, x: str, j: int) -> tuple | None:
        p, t = self.rt.positions[x], self.t[x]
        up = p.direction == "up"
        for i in range(self.i[x], j):
            price = Decimal(int((t.bid if up else t.offer)[i])) / 10
            if price <= p.stop if up else price >= p.stop:
                return i, 0
            if p.target is not None and (price >= p.target if up else price <= p.target):
                return i, 1
            if p.lock is not None and x not in self.rt.pending:
                won = price - p.entry if up else p.entry - price
                if won <= p.lock[1] if p.key in self.rt.armed else won >= p.lock[0]:
                    return i, 2
        return None

    def seen(self, x: str, j: int) -> None:
        p = self.rt.positions.get(x)
        if p is not None:
            m = self.best.setdefault(p.key, [0, 0])
            for i in range(self.i[x], j):
                won = int(self.t[x].bid[i]) - int(p.entry * 10) if p.sign > 0 else int(p.entry * 10) - int(self.t[x].offer[i])
                m[0], m[1] = max(m[0], won), min(m[1], won)
        self.i[x] = max(self.i[x], j)


def main(argv: list[str]) -> int:
    from config import profile as pf
    root, until, names = Path(argv[0]), datetime.fromisoformat(argv[1]).replace(tzinfo=timezone.utc), argv[2:]
    out = root / "plain"
    out.mkdir(exist_ok=True)
    sh = Shared(root)
    pairs: list[Any] = [(c(sh, n, pf.load(n, pf.FOLDER_2), COSTS["spread"], out)) for n in names for c in (Run, Plain)]
    said: dict = {}
    for r in pairs:
        r.kept = said.setdefault(id(r), [])
        r.drain = (lambda r=r, old=r.drain: (r.kept.extend(json.dumps(x, sort_keys=True) for x in r.rt.rows), old()))
    go(sh, pairs, stop=until)
    ok = True
    for a, b in zip(pairs[::2], pairs[1::2]):
        same = json.dumps(a.results) == json.dumps(b.results) and a.kept == b.kept
        ok &= same
        n = sum(len(p["trades"]) for p in a.results.values())
        print(a.name, "trades", n, "journal lines", len(a.kept), "the same" if same else "DIFFERENT")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
