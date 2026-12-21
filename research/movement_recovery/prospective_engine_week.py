"""One replay week through the REAL engine (trading/engine.py, paper mode, stored 5-minute candles) with the
prospective-movement recording switched on for every strategy (PROSPECTIVE_RECORD_*; owner, 20 Dec 2026: F-14..F-17,
recording only), and the same week with every switch off, to show the recorded fields on the engine's own journal
ideas and that nothing else changes.

The planner's published file is replayed from the approved sequential STP Build 2 replay records (the current plan per
direction from its movement.jsonl "current plans" events, the plans as issued in issued.jsonl), given to the recorder
only (engine.prospective.source): STP's own authorisation is not switched on and no strategy reads it.

Usage: python prospective_engine_week.py <out dir> <end ISO> <FP day dir> [...] [--fixture <path> <from ISO> <to ISO>]
           [--switches <env file> [--ticks] [--planner-inline]]
Research only; nothing under /opt/autobot is written (every record goes to a temporary folder).

--switches <env file>: the switch set of that file instead of tests/stp/harness LIVE_SWITCHES_20261124: "on" is the file
as given, "off" the same file with every PROSPECTIVE_RECORD_* and MARKET_ASSESSMENT_PUBLISH off. Every folder of
settings.toml is moved into the temporary folder (candles, history, levels and ticks read from their stored copies by
symbolic link; the news calendar from this tree's data/news copy), so no part of the engine can write to production.
entries.json: every trade the "on" run opened, with its initial stop and take profit. Without --switches nothing changes.
  --ticks: before each 5-minute candle, its recorded broker ticks (tick_strategies.log_folder; four synthetic ticks from the
  candle's bid and offer where none are recorded, as the STP Build 2 replay) go to engine.on_tick, the last tick of each
  second to engine.on_price: the tick strategies, EMA_PULLBACK_INTRABAR and STP zone entry run.
  --planner-inline: the real planner (planner.opportunities.make_keeper) runs 3 s after each candle end, with a guard
  that hides candles not yet finished; STP zone entry and the recorder read its current.json (the FP snapshots are then
  used for records.json only)."""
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


RECORDING_SWITCHES = ("PROSPECTIVE_RECORD_", "MARKET_ASSESSMENT_PUBLISH")


def switches_text(path: Path, on: bool) -> str:
    """The --switches file: as given ("on"), or with every recording switch off ("off")."""
    out = []
    for line in path.read_text().splitlines():
        k = line.split("=", 1)[0].strip()
        if not on and "=" in line and not line.lstrip().startswith("#") and k.startswith(RECORDING_SWITCHES):
            line = f"{k}=off"
        out.append(line)
    return "\n".join(out) + "\n"


def sandbox_settings(tmp: Path, env: Path, on: bool):
    """settings.toml with every /opt/autobot/ folder moved into tmp/sandbox; stored prices read by symbolic link."""
    from config.settings_loader import load_settings
    box = tmp / "sandbox"
    data = box / "data"
    data.mkdir(parents=True, exist_ok=True)
    for sub in ("candles", "history", "levels", "ticks"):
        (data / sub).symlink_to(Path("/opt/autobot/data") / sub)
    import shutil
    shutil.copytree(ROOT / "data" / "news", data / "news")
    text = (ROOT / "config" / "settings.toml").read_text().replace("/opt/autobot/", str(box) + "/")
    assert "/opt/autobot" not in text
    (box / "settings.toml").write_text(text)
    (box / "switches.env").write_text(switches_text(env, on))
    return load_settings(box / "settings.toml", switches_from=box / "switches.env").for_pair("GBPUSD")


NOW = {"t": None}


def future_guard() -> None:
    """Candles ending after the replay's current time are unreadable (the STP Build 2 replay's guard)."""
    from prices.store import CandleStore
    if getattr(CandleStore, "_future_guard", False):
        return
    days0, rd0 = CandleStore.days, CandleStore.read_day

    def days(self, tf):
        v = days0(self, tf)
        return v if NOW["t"] is None else [d for d in v if d <= NOW["t"].date()]

    def read_day(self, tf, day):
        v = rd0(self, tf, day)
        return v if NOW["t"] is None else [c for c in v if c.end <= NOW["t"]]
    CandleStore.days, CandleStore.read_day, CandleStore._future_guard = days, read_day, True


def candle_ticks(s, c, cache: dict):
    """The candle's recorded broker ticks, else four synthetic ticks from its own bid and offer (STP Build 2 replay)."""
    import bisect
    import csv
    from decimal import Decimal
    from datetime import timezone
    day = c.start.date()
    if day not in cache:
        cache.clear()
        p = Path(s.tick_strategies.log_folder) / s.market.pair / f"{day.isoformat()}.csv"
        rows = []
        if p.exists():
            with open(p) as f:
                for r in csv.reader(f):
                    try:
                        rows.append((int(r[0]), Decimal(r[1]), Decimal(r[2])))
                    except (ValueError, IndexError):
                        continue
        cache[day] = (rows, [x[0] for x in rows])
    rows, keys = cache[day]
    a, b = int(c.start.timestamp() * 1000), int(c.end.timestamp() * 1000)
    i, j = bisect.bisect_left(keys, a), bisect.bisect_left(keys, b)
    if j - i >= 4 and rows[i][0] - a < 60000:
        for ms, bid, ask in rows[i:j]:
            yield datetime.fromtimestamp(ms / 1000, timezone.utc), bid, ask, "broker"
        return
    up = c.sell_close >= c.sell_open
    for nm, sec in [("open", 0), ("low", 75) if up else ("high", 75), ("high", 150) if up else ("low", 150),
                    ("close", 295)]:
        yield c.start + timedelta(seconds=sec), getattr(c, f"sell_{nm}"), getattr(c, f"buy_{nm}"), "synthetic"


def run(tmp: Path, end: datetime, snaps: list[dict] | None, on: bool, env: Path | None = None,
        feed_ticks: bool = False, planner_inline: bool = False) -> dict:
    from stp.source import ReplaySource
    from tests.stp.harness import Alerts, Over, PretendIG, live_settings, live_store, read_records
    from prices.calendar import MarketHours
    from trading.engine import Trading
    from trading.prospective_recording import RECORDED, switch_name
    if env is None:
        sw = {switch_name(x): on for x in RECORDED}
        s = Over(live_settings(tmp / "env", **sw), tmp / "run")
    else:
        s = Over(sandbox_settings(tmp, env, on), tmp / "run")
    store = live_store(s)
    hours = MarketHours(s.market_hours)
    week_open, week_close = hours.session(end - timedelta(minutes=1))
    clock = {"t": week_open}
    if planner_inline:
        future_guard()
    e = Trading(s, store, PretendIG(), Alerts(), trading_on=False, now=lambda: clock["t"], replay_end=week_close)
    if snaps is not None and not planner_inline:
        e.prospective.source = ReplaySource(snaps)
    e.start(week_open)
    keeper, keeper_errors, n_ticks, cache = None, [], Counter(), {}
    if planner_inline:
        from planner.opportunities import make_keeper
        keeper = lambda t: make_keeper(s, store).run(t)       # noqa: E731
    if feed_ticks:
        from prices.model import Tick

    def live(f, *a):                                  # the tick paths as live (STP Build 2 replay)
        e.replay = False
        try:
            f(*a)
        finally:
            e.replay = True
    for c in store.read_range("5m", week_open, end):
        if c.end > end:
            break
        if feed_ticks:
            last_sec, last = None, None
            for t, bid, ask, src in candle_ticks(s, c, cache):
                n_ticks[src] += 1
                sec = t.replace(microsecond=0)
                if last_sec is not None and sec != last_sec:
                    clock["t"] = NOW["t"] = last.time
                    live(e.on_price, last)
                clock["t"] = NOW["t"] = t
                q = (bid, ask)
                e.sender.quote = (lambda q=q: q)
                e.quote = (lambda q=q: q)
                tk = Tick(t, buy=ask, sell=bid)
                live(e.on_tick, tk)
                last_sec, last = sec, tk
            if last is not None:
                clock["t"] = NOW["t"] = last.time
                live(e.on_price, last)
        clock["t"] = c.start
        NOW["t"] = c.end
        e.on_candle(c.end)
        if keeper is not None:
            clock["t"] = NOW["t"] = c.end + timedelta(seconds=3)
            try:
                keeper(c.end + timedelta(seconds=3))
            except Exception as x:                    # noqa: BLE001 (recorded, as the STP Build 2 replay)
                keeper_errors.append(f"{c.end.isoformat()} {type(x).__name__}: {x}")
    NOW["t"] = None
    ze = e.zone_entry
    return {"engine": e, "records": read_records(s), "ticks": dict(n_ticks), "keeper_errors": keeper_errors,
            "zone_entry": None if ze is None else {"built": True, "sequential": bool(getattr(ze, "seq", False)),
                                                   "failed_passage": bool(getattr(ze, "fp", False)),
                                                   "disabled": getattr(ze, "disabled", None)},
            "settings": s}


def entries(r: dict) -> list[dict]:
    """Every trade the run opened: time, strategy, direction, fill and its initial stop and take profit (prices)."""
    from decimal import Decimal
    s, out = r["settings"], []
    ppp = Decimal(s.market.points_per_pip)
    for idea, mt in r["engine"].opened:
        sign = 1 if mt.direction == "buy" else -1
        stop = mt.fill - sign * mt.stop_pips * ppp
        tp = None if mt.take_profit_pips is None else mt.fill + sign * mt.take_profit_pips * ppp
        out.append({"reference": mt.reference, "strategy": mt.strategy, "direction": mt.direction,
                    "idea_time": str(getattr(idea, "time", None)), "opened_at": mt.opened_at.isoformat(),
                    "entry_price": str(mt.entry_price), "fill": str(mt.fill), "stop": str(stop),
                    "take_profit": None if tp is None else str(tp), "stop_pips": str(mt.stop_pips),
                    "take_profit_pips": None if mt.take_profit_pips is None else str(mt.take_profit_pips),
                    "open_at_end": getattr(mt, "state", None), "stp_plan": ((getattr(idea, "context", None) or {})
                                                                            .get("stp_plan") or {}).get("key")})
    return out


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
    off_only = None
    if "--off-only" in argv:                          # only the switches-off run; its record folders copied to <dir>
        i = argv.index("--off-only")                  # (with DONE written last) for a parallel --off-records run
        off_only = Path(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    reuse_off = None
    if "--off-records" in argv:                       # the switches-off run's records, already made (every switch
        i = argv.index("--off-records")               # off builds nothing: its records do not change)
        reuse_off = Path(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    env, feed_ticks, inline = None, False, False
    if "--switches" in argv:                          # the deployment's own switch set (see the module text)
        i = argv.index("--switches")
        env = Path(argv[i + 1]).resolve()
        argv = argv[:i] + argv[i + 2:]
    for flag in ("--ticks", "--planner-inline"):
        if flag in argv:
            assert env is not None, f"{flag} needs --switches"
            feed_ticks, inline = feed_ticks or flag == "--ticks", inline or flag == "--planner-inline"
            argv = [x for x in argv if x != flag]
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
    warned = []
    if env is not None:                               # every warning or error the engine logs, kept for the summary
        import logging

        class Keep(logging.Handler):
            def emit(self, rec):
                warned.append(f"{rec.levelname} {rec.name}: {rec.getMessage()}"[:500])
        logging.getLogger().addHandler(Keep(level=logging.WARNING))
    if off_only is not None:
        import shutil
        r = run(tmp / "off", end, snaps, False, env, feed_ticks, inline)
        off_only.mkdir(parents=True, exist_ok=True)
        for name in ("records", "orders", "trade_manager", "safety"):
            src = Path(getattr(r["settings"], name).folder)
            if src.exists():
                shutil.copytree(src, off_only / name)
        (off_only / "off_run.json").write_text(json.dumps(dict(
            opened=len(r["engine"].opened), keeper_errors=r["keeper_errors"], ticks_fed=r["ticks"],
            zone_entry=r["zone_entry"], warnings=Counter(warned)), indent=1, sort_keys=True, default=str) + "\n")
        (off_only / "DONE").write_text("done\n")
        return
    on = run(tmp / "on", end, snaps, True, env, feed_ticks, inline)
    n_on_warnings = len(warned)
    if reuse_off is not None:
        import time
        while not (reuse_off / "DONE").exists():      # a parallel --off-only run still going
            time.sleep(30)
        off = {"records": {str(q.relative_to(reuse_off)): q.read_text().splitlines()
                           for q in sorted(reuse_off.rglob("*")) if q.is_file() and q.suffix in (".jsonl", ".json", ".txt")
                           and q.relative_to(reuse_off).parts[0] in ("records", "orders", "trade_manager", "safety")}}
        if (reuse_off / "off_run.json").exists():
            off["run"] = json.loads((reuse_off / "off_run.json").read_text())
    else:
        off = run(tmp / "off", end, snaps, False, env, feed_ticks, inline)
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
    if env is not None:
        (out / "entries.json").write_text(json.dumps(entries(on), indent=1, sort_keys=True) + "\n")
        summary |= dict(switches=str(env), ticks=feed_ticks, planner_inline=inline, ticks_fed=on["ticks"],
                        keeper_errors=on["keeper_errors"], keeper_errors_off=off.get("keeper_errors"), off_run=off.get("run"),
                        zone_entry=on["zone_entry"], opened=len(on["engine"].opened),
                        opened_off=len(off["engine"].opened) if "engine" in off else None,
                        warnings_on=Counter(warned[:n_on_warnings]), warnings_off=Counter(warned[n_on_warnings:]),
                        prospective_failed=[w for w in warned if "PROSPECTIVE_RECORD" in w and "fail" in w])
    (out / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True, default=str) + "\n")
    print(json.dumps(summary, indent=1, sort_keys=True, default=str))


if __name__ == "__main__":
    main(sys.argv[1:])
