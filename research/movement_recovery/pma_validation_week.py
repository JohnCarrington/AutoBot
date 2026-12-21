"""PMA_VALIDATION_SLOW_GRIND and PMA_VALIDATION_RANGE_TRADE (owner, 21 December 2026) over one replay week through the
REAL engine (trading/engine.py, paper mode, stored 5-minute candles), as the prospective-week demonstration
(research/pma-20261220 eb94088, prospective_engine_week.py): every PMA_VALIDATION switch off; both on with
pma_validation.unresolved = "refuse"; both on with "admit". The planner's file is replayed from the sequential STP
Build 2 records, given to the recorder only. Output: a per-idea table (no P&L totals or sums) and the switches-off
identity check (the off run against a run of the base commit's engine is the existing tests (c)/(d); here: the off
run's records against a second off run with the validation code path present but every switch off).

Usage: python pma_validation_week.py <out dir> <end ISO> <research movement_recovery dir (pma_stp_trace.py)> <FP day
dir> [...]. Research only; every record goes to a temporary folder."""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import os
ROOT = Path(os.environ.get("PMAVAL_ROOT") or Path(__file__).resolve().parents[2])   # PMAVAL_ROOT: the base commit's
sys.path.insert(0, str(ROOT))                                                       # tree (the off-identity check)


def T(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


class WithSetting:
    def __init__(self, base, unresolved):
        from types import SimpleNamespace
        self._b, self.pma_validation = base, SimpleNamespace(unresolved=unresolved)

    def __getattr__(self, k):
        return getattr(self._b, k)


def run(tmp: Path, end: datetime, snaps, on: bool, unresolved: str):
    from prices.calendar import MarketHours
    from stp.source import ReplaySource
    from tests.stp.harness import Alerts, Over, PretendIG, live_settings, live_store, read_records
    from trading.engine import Trading
    sw = {"pma_validation_slow_grind": on, "pma_validation_range_trade": on}
    s = WithSetting(Over(live_settings(tmp / "env", **sw), tmp / "run"), unresolved)
    store = live_store(s)
    week_open, week_close = MarketHours(s.market_hours).session(end - timedelta(minutes=1))
    clock = {"t": week_open}
    e = Trading(s, store, PretendIG(), Alerts(), trading_on=False, now=lambda: clock["t"], replay_end=week_close)
    if snaps is not None:
        e.prospective.source = ReplaySource(snaps)
    cost = []                                         # the decision read's measured cost per idea (seconds)
    if getattr(e.runner, "pma_validation", None) is not None:
        import time
        f = e.runner.pma_validation

        def timed(*a):
            t0 = time.perf_counter()
            try:
                return f(*a)
            finally:
                cost.append(time.perf_counter() - t0)
        e.runner.pma_validation = timed
    e.cost = cost
    e.start(week_open)
    for c in store.read_range("5m", week_open, end):
        if c.end > end:
            break
        clock["t"] = c.start
        e.on_candle(c.end)
    return {"s": s, "store": store, "records": read_records(s), "engine": e}


def load(x):
    try:
        return json.loads(x)
    except ValueError:
        return x


def ideas(recs):
    out = {}
    for name, rows in recs.items():
        if not name.startswith("records"):
            continue
        for x in map(load, rows):
            if isinstance(x, dict) and x.get("kind") == "idea" and x.get("strategy") in ("slow grind", "range trade"):
                out[(x["time_utc"], x["strategy"], x["direction"], x.get("live", False))] = x
    return out


def first_touch(s, store, strategy, direction, t, entry, end):
    from strategies.common import stop_loss_pips, take_profit_pips
    pip = Decimal(s.market.points_per_pip)
    sign = 1 if direction == "buy" else -1
    e = Decimal(entry)
    stop, tp = e - sign * pip * stop_loss_pips(s, strategy), e + sign * pip * take_profit_pips(s, strategy)
    side = s.chart.price
    for c in store.read_range("5m", t, end + timedelta(days=3)):
        if c.start < t:
            continue
        hi, lo = getattr(c, f"{side}_high"), getattr(c, f"{side}_low")
        hs = lo <= stop if sign > 0 else hi >= stop
        ht = hi >= tp if sign > 0 else lo <= tp
        if hs and ht:
            return f"both in {c.start:%a %H:%M} candle", str(stop), str(tp)
        if hs:
            return f"stop {c.start:%a %H:%M}", str(stop), str(tp)
        if ht:
            return f"TP {c.start:%a %H:%M}", str(stop), str(tp)
    return "neither", str(stop), str(tp)


def state_verdict(row):
    b = row.get("blocked_by") or ""
    parts = [p for p in b.split("; ") if "analyser's state" in p or "the trend's direction" in p]
    return "refused: " + "; ".join(parts) if parts else "passes"


def main(argv):
    dump = base = None
    if "--dump-off" in argv:                          # only the off run, its records written (run from the base tree)
        i = argv.index("--dump-off")
        dump = Path(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    only = None
    if "--only" in argv:
        i = argv.index("--only")
        only = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    if "--base-off" in argv:                          # the base commit's off records, compared with this tree's off run
        i = argv.index("--base-off")
        base = json.loads(Path(argv[i + 1]).read_text())
        argv = argv[:i] + argv[i + 2:]
    out, end, lib, days = Path(argv[0]), T(argv[1]), Path(argv[2]), argv[3:]
    sys.path.insert(0, str(lib))
    from prospective_engine_week import point_news_at_copy, snapshots
    out.mkdir(parents=True, exist_ok=True)
    snaps = snapshots(days)
    point_news_at_copy()
    tmp = Path(tempfile.mkdtemp(prefix="pma_validation_week_"))
    print("runs in", tmp, flush=True)
    if dump is not None:
        r = run(tmp / "base", end, snaps, False, "refuse")
        dump.write_text(json.dumps(r["records"]) + "\n")
        print("dumped", dump)
        return
    plan = (("off", False, "refuse"), ("refuse", True, "refuse"), ("admit", True, "admit"))
    if only is not None:                              # one run (runs can go in parallel), its records saved
        k, on, u = next(x for x in plan if x[0] == only)
        r = run(tmp / k, end, snaps, on, u)
        (out / f"_{k}_records.json").write_text(json.dumps(r["records"]) + "\n")
        (out / f"_{k}_opened.json").write_text(json.dumps([(i.strategy, i.direction, mt.opened_at.isoformat())
                                                          for i, mt in r["engine"].opened]) + "\n")
        c = sorted(r["engine"].cost)
        if c:
            (out / f"_{k}_cost.json").write_text(json.dumps(dict(
                reads=len(c), mean_ms=round(1000 * sum(c) / len(c), 3), median_ms=round(1000 * c[len(c) // 2], 3),
                p95_ms=round(1000 * c[int(len(c) * 0.95)], 3), max_ms=round(1000 * c[-1], 3))) + "\n")
        print("saved", k, flush=True)
        return
    from types import SimpleNamespace
    from tests.stp.harness import Over, live_settings, live_store
    s0 = Over(live_settings(tmp / "env"), tmp / "run")
    runs = {k: {"records": json.loads((out / f"_{k}_records.json").read_text()),
                "opened": json.loads((out / f"_{k}_opened.json").read_text())} for k, _, _ in plan}
    import re
    ref = re.compile(r"[A-Z]{2}\d{12}-[0-9a-f]{8}")

    def norm(rows):
        seen: dict = {}
        return ref.sub(lambda m: f"REF{seen.setdefault(m.group(0), len(seen))}", "\n".join(rows))
    a = runs["off"]["records"]
    off_identical = None
    if base is not None:                              # this tree, every switch off, against the base commit
        off_identical = set(a) == set(base) and all(norm(a[n]) == norm(base[n]) for n in a)
    off_field = any("pma_validation" in x for rows in a.values() for x in rows)
    I = {k: ideas(r["records"]) for k, r in runs.items()}
    del SimpleNamespace
    s, store = s0, live_store(s0)
    keys = sorted(set(I["off"]) | set(I["refuse"]) | set(I["admit"]))
    table = []
    for k in keys:
        t, strategy, direction, live = k
        o, r, ad = I["off"].get(k), I["refuse"].get(k), I["admit"].get(k)
        v = (r or ad or {}).get("pma_validation") or {}
        row = o or r or ad
        touch, stop, tp = first_touch(s, store, strategy, direction, T(t), row["entry_price"], end)
        table.append(dict(time=t, strategy=strategy, direction=direction, live=live, entry=row["entry_price"],
                          state_table=state_verdict(o) if o else "(no off row)",
                          off_admitted=None if o is None else o["allowed"],
                          basis=v.get("basis"), membership=v.get("membership"), pma_outcome=v.get("outcome"),
                          pma_why=v.get("why"), refuse_admitted=None if r is None else r["allowed"],
                          refuse_blocked_by=None if r is None else r["blocked_by"],
                          admit_admitted=None if ad is None else ad["allowed"],
                          admit_blocked_by=None if ad is None else ad["blocked_by"],
                          stop=stop, tp=tp, first_touch=touch))
    opened = {k: r["opened"] for k, r in runs.items()}
    cost = {k: json.loads((out / f"_{k}_cost.json").read_text()) for k, _, _ in plan
            if (out / f"_{k}_cost.json").exists()}
    (out / "ideas.json").write_text(json.dumps(table, indent=1, default=str) + "\n")
    (out / "summary.json").write_text(json.dumps(dict(end=end.isoformat(), days=days, snapshots=len(snaps),
                                                      off_identical_records=off_identical,
                                                      pma_validation_field_while_off=off_field,
                                                      decision_read_cost=cost,
                                                      opened=opened), indent=1, default=str) + "\n")
    yn = lambda x: "-" if x is None else ("yes" if x else "no")  # noqa: E731
    lines = ["# PMA validation, slow grind and range trade, 14-18 Dec 2026 (replay, real engine, paper)", "",
             "Every idea of the two strategies; no P&L totals or sums. State table = the Market Analyser's 5-minute "
             "state-table verdict with every PMA_VALIDATION switch off. Off/admit/refuse = admitted by every check "
             "in that run. First touch = the first of the strategy's own stop or take profit reached on the chart "
             "price from the idea's candle on (stored 5-minute candles; 'both' = both in one candle, order unknown).",
             "", f"Switches-off identity (this build, every switch off, against the base commit ac9fac0; every record file, "
             "byte-identical up to order references): "
             f"{off_identical}; pma_validation field while off: {off_field}.", "",
             f"Decision read cost per idea (the one recorder call before a send; in memory): {json.dumps(cost)}.", "",
             "Owner's decision of 21 December 2026 (RC-5): unresolved admits, contradicted refuses: the `admit` column "
             "is the decided option; `refuse` is shown for comparison. The PMA_VALIDATION switches stay off until the "
             "owner has seen this table (RC-4).", "",
             "| time (UTC) | strategy | dir | entry | state table | basis | membership | PMA outcome | why | off | "
             "admit | refuse | stop | TP | first touch |", "|" + "---|" * 15]
    for x in table:
        lines.append(f"| {x['time'][5:16].replace('T', ' ')}{' L' if x['live'] else ''} | {x['strategy']} | "
                     f"{x['direction']} | {x['entry']} | {x['state_table']} | {x['basis'] or '-'} | "
                     f"{x['membership'] or '-'} | {x['pma_outcome'] or '-'} | {x['pma_why'] or '-'} | "
                     f"{yn(x['off_admitted'])} | {yn(x['admit_admitted'])} | {yn(x['refuse_admitted'])} | {x['stop']} | "
                     f"{x['tp']} | {x['first_touch']} |")
    (out / "week.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(json.loads((out / "summary.json").read_text()), indent=1)[:3000])


if __name__ == "__main__":
    main(sys.argv[1:])
