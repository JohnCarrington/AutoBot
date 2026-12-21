"""One replay week through the REAL engine (trading/engine.py, paper mode, stored 5-minute candles) with the
prospective-movement recording switched on for every strategy (PROSPECTIVE_RECORD_*; owner, 20 Dec 2026: F-14..F-17,
recording only), and the same week with every switch off, to show the recorded fields on the engine's own journal
ideas and that nothing else changes.

The planner's published file is replayed from the approved sequential STP Build 2 replay records (the current plan per
direction from its movement.jsonl "current plans" events, the plans as issued in issued.jsonl), given to the recorder
only (engine.prospective.source): STP's own authorisation is not switched on and no strategy reads it.

Usage: python prospective_engine_week.py <out dir> <end ISO> <FP day dir> [...] [--fixture <path> <from ISO> <to ISO>]
Research only; nothing under /opt/autobot is written (every record goes to a temporary folder)."""
from __future__ import annotations

import json
import sys
import tempfile
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))


def T(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def snapshots(day_dirs) -> list[dict]:
    """The planner file as it stood after each "current plans" change of the replayed STP (written_utc, opportunities:
    the current plan in each direction, as issued)."""
    import pma_stp_trace as TR
    issued, tl = {}, []
    for d in day_dirs:
        *_, extra = TR.load_day(Path(d))
        issued.update(extra["issued"])
        tl += extra["current"]
    tl.sort(key=lambda x: x[0])
    out = []
    for t, cur in tl:
        opps = [issued[p] for p in (cur.get("down"), cur.get("up")) if p and p in issued]
        out.append({"written_utc": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "current": True, "opportunities": opps})
    return out


def trim(o: dict) -> dict:
    """A plan cut down to the fields planner.prospective.from_plan copies (a test fixture of reasonable size)."""
    z, inv, dest = o.get("entry_zone") or {}, o.get("invalidation") or {}, o.get("destinations") or {}
    proj = o.get("projection") or {}
    r1 = ((proj.get("uses") or {}).get("R1") or {})
    six = o.get("six_factors") or {}
    return {"id": o["id"], "trade": o["trade"], "created_utc": o["created_utc"], "status": o.get("status"),
            "opportunity": o.get("opportunity"), "expected_movement": o.get("expected_movement"),
            "reachability": o.get("reachability"), "dominant_direction": o.get("dominant_direction"),
            "condition": o.get("condition"), "h4_last_swing": o.get("h4_last_swing"),
            "reference_entry": o.get("reference_entry"),
            "entry_zone": {k: z.get(k) for k in ("low", "high", "class")},
            "invalidation": {k: inv.get(k) for k in ("zone_break_close", "structure_break_close",
                                                     "structure_reference")},
            "destinations": {"ranked": [{k: x.get(k) for k in ("price", "source", "rank")}
                                        for x in dest.get("ranked", [])]}
            | {k: {"price": (dest.get(k) or {}).get("price")} if dest.get(k) else None
               for k in ("primary", "intermediate", "extended")},
            "observations": {k: (o.get("observations") or {}).get(k) for k in ("reward_to_invalidation",
                                                                               "daily_structure")},
            "six_factors": {"2_higher_timeframe_direction": six.get("2_higher_timeframe_direction")},
            "projection": {"r2": {k: (proj.get("r2") or {}).get(k) for k in ("applied", "reward_to_risk")},
                           "uses": {"R1": {"pi_candidates": [{k: x.get(k) for k in ("price", "families", "class")}
                                                             for x in r1.get("pi_candidates") or []]}}}}


def point_news_at_copy() -> None:
    """The recorder's news read from this worktree's read-only copy of the calendar (data/news), so that
    news.table.UnmatchedLog can never write into the production data folder."""
    from types import SimpleNamespace
    import trading.prospective_recording as pr
    folder = ROOT / "data" / "news"

    def settings(s):
        class P:
            news = SimpleNamespace(**(vars(s.news) | {"folder": folder}))

            def __getattr__(self, k):
                return getattr(s, k)
        return P()
    pr.news_settings = settings


def run(tmp: Path, end: datetime, snaps: list[dict] | None, on: bool) -> dict:
    from stp.source import ReplaySource
    from tests.stp.harness import Alerts, Over, PretendIG, live_settings, live_store, read_records
    from prices.calendar import MarketHours
    from trading.engine import Trading
    from trading.prospective_recording import RECORDED, switch_name
    sw = {switch_name(x): on for x in RECORDED}
    s = Over(live_settings(tmp / "env", **sw), tmp / "run")
    store = live_store(s)
    hours = MarketHours(s.market_hours)
    week_open, week_close = hours.session(end - timedelta(minutes=1))
    clock = {"t": week_open}
    e = Trading(s, store, PretendIG(), Alerts(), trading_on=False, now=lambda: clock["t"], replay_end=week_close)
    if snaps is not None:
        e.prospective.source = ReplaySource(snaps)
    e.start(week_open)
    for c in store.read_range("5m", week_open, end):
        if c.end > end:
            break
        clock["t"] = c.start
        e.on_candle(c.end)
    return {"engine": e, "records": read_records(s)}


def load(x: str):
    try:
        return json.loads(x)
    except ValueError:
        return x


def main(argv):
    fixture = None
    if "--fixture" in argv:
        i = argv.index("--fixture")
        fixture = (Path(argv[i + 1]), T(argv[i + 2]), T(argv[i + 3]))
        argv = argv[:i] + argv[i + 4:]
    reuse_off = None
    if "--off-records" in argv:                       # the switches-off run's records, already made (every switch
        i = argv.index("--off-records")               # off builds nothing: its records do not change)
        reuse_off = Path(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    out, end, days = Path(argv[0]), T(argv[1]), argv[2:]
    out.mkdir(parents=True, exist_ok=True)
    snaps = snapshots(days)
    if fixture:
        p, a, b = fixture
        keep = [x | {"opportunities": [trim(o) for o in x["opportunities"]]} for x in snaps
                if a <= T(x["written_utc"]) <= b]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(keep, sort_keys=True) + "\n")
        print("fixture", p, len(keep), "snapshots", p.stat().st_size, "bytes")
        return
    point_news_at_copy()
    tmp = Path(tempfile.mkdtemp(prefix="prospective_week_"))
    on = run(tmp / "on", end, snaps, True)
    if reuse_off is not None:
        off = {"records": {str(q.relative_to(reuse_off)): q.read_text().splitlines()
                           for q in sorted(reuse_off.rglob("*")) if q.is_file() and q.suffix in (".jsonl", ".json", ".txt")
                           and q.relative_to(reuse_off).parts[0] in ("records", "orders", "trade_manager", "safety")}}
    else:
        off = run(tmp / "off", end, snaps, False)
    from trading.prospective_recording import FIELD
    diffs, ideas = [], []
    compared = Counter()
    for name in sorted(set(on["records"]) | set(off["records"])):
        a = [load(x) for x in off["records"].get(name, [])]
        b = [load(x) for x in on["records"].get(name, [])]
        # the queue (f70476e): idea and open records are separate "prospective" rows after the event's orders;
        # with them left out and FIELD stripped, the switch-on records must equal the switch-off ones
        b0 = [{k: v for k, v in x.items() if k != FIELD} if isinstance(x, dict) else x for x in b
              if not (isinstance(x, dict) and x.get("kind") == "prospective")]
        import re
        ref = re.compile(r"[A-Z]{2}\d{12}-[0-9a-f]{8}")

        def norm(rows):
            seen: dict = {}
            return json.loads(ref.sub(lambda m: f"REF{seen.setdefault(m.group(0), len(seen))}", json.dumps(rows)))
        na, nb = norm(a), norm(b0)
        compared["files"] += 1
        compared["rows"] += max(len(na), len(nb))
        for x, y in zip(na, nb):                      # field by field, every row of every record file
            if isinstance(x, dict) and isinstance(y, dict):
                for k in set(x) | set(y):
                    compared["fields"] += 1
                    if x.get(k) != y.get(k) or (k in x) != (k in y):
                        compared["fields differing"] += 1
            else:
                compared["fields"] += 1
                compared["fields differing"] += int(x != y)
        compared["rows differing in count"] += abs(len(na) - len(nb))
        if na != nb:
            diffs.append(name)
        if any(isinstance(x, dict) and FIELD in x for x in a):
            diffs.append(name + " (field present while off)")
        for x in b:
            if isinstance(x, dict) and FIELD in x and (x.get("kind") == "prospective" or x.get("event") == "closed"):
                kind = x.get("event") or ("opened" if x.get("at_open") else "idea")
                ideas.append(dict(file=name, kind=kind, time=x.get("time_utc") or
                                  x.get("opened_utc"), strategy=x.get("strategy"), direction=x.get("direction"),
                                  allowed=x.get("allowed"), reference=x.get("reference"), prospective=x[FIELD]))
    from planner.prospective import from_plan
    recs = {}
    for x in snaps:
        for o in x["opportunities"]:
            recs.setdefault(o["id"], from_plan(o).to_dict())
    (out / "records.json").write_text(json.dumps(recs, sort_keys=True, default=str) + "\n")
    (out / "recorded.jsonl").write_text("".join(json.dumps(x, sort_keys=True) + "\n" for x in ideas))
    by = Counter((x["kind"], x["strategy"], x["prospective"]["record"] if x["prospective"] else "null")
                 for x in ideas)
    summary = dict(end=end.isoformat(), snapshots=len(snaps), day_dirs=days, records_identical_but_field=not diffs,
                   differing=diffs, recorded=len(ideas),
                   by_kind_strategy=Counter(f"{k} | {s}" for k, s, _ in by.elements()),
                   with_record=sum(1 for x in ideas if x["prospective"] and not x["prospective"]["record"].startswith("no ")),
                   no_anticipated_movement=sum(1 for x in ideas if x["prospective"] and
                                               x["prospective"]["record"].startswith("no ")),
                   record_pma_status=Counter((x["prospective"].get("record_pma") or {}).get("movement_status", "none")
                                             for x in ideas if x["prospective"]),
                   comparison=compared,
                   membership=Counter(f"{x['strategy']} | {x['prospective'].get('membership')}" for x in ideas
                                      if x["prospective"] and x["kind"] == "idea"),
                   rr_state=Counter(f"{x['strategy']} | {x['prospective'].get('rr_state')}" for x in ideas
                                    if x["prospective"] and x["kind"] == "idea"),
                   strategy_pma_at_close=Counter((x["prospective"].get("strategy_pma") or {}).get("movement_status", "none")
                                                 for x in ideas if x["prospective"] and x["kind"] == "closed"))
    (out / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True, default=str) + "\n")
    print(json.dumps(summary, indent=1, sort_keys=True, default=str))


if __name__ == "__main__":
    main(sys.argv[1:])
