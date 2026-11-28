"""Phase 3 historical functional replay (owner's implementation approval of 28 November 2026, section 5).

Read only, offline: IG is never contacted; production files are only read (from copies); every output goes to OUT.
Run from the implementation worktree:
    .venv/bin/python docs/research/phase3_structural_coherence_20261127/implementation/replay/phase3_replay.py \
        <journal copy dir: data/records, data/orders, data/planner> <candle store copy: .../GBPUSD> <research forensic.json> <OUT>

What it does:
  1. STP's lifecycle on the FINAL RECOVERED Phase 2 candle dataset (the production store after the Saturday 28 Nov
     recovery, copied), on the deployed Phase 2 code (695cfed, this tree): Phase 2's own offline replay
     (tests/stp/lifecycle_replay.py) from production's first opportunity-tracker run (25 Nov 09:15:03) to 27 Nov 20:35,
     with STP's plans computed by STP's unchanged planner on that store at production's recorded analysis times (the
     Saturday maintenance method, saturday_20261128/scripts/computed_planner.py), the price service down 27 Nov
     12:01:58-12:20 as it was. Snapshots of current.json after every tracker run.
  2. Before 25 Nov 09:15 (single-tracker STP): STP's state at each moment reconstructed from production's own journal
     (recommendations.jsonl): each opportunity's trade, zone and status; its zone-break price = far edge +/- planner.
     break_beyond_pips (STP's D-20 rule; the single tracker did not publish it). No Phase 2 lineage or gap fields
     existed. Recorded as an evidence limitation.
  3. Every idea that reached Trading._place in production, 18-27 Nov (decisions.jsonl "order" records, each paired with
     its idea), with production's recorded result. Rejection candles: the strategies re-run on the recovered store with
     this tree (WP-2: every reversal strategy carries its rejection candle), matched on strategy, direction and candle;
     cross-checked against the journal where production recorded one (STP decisions, signal keys).
  4. Each idea assessed by the real structure.coherence.assess at its own time against STP's file as it stood then;
     for the three gated strategies also the real Phase 2 STP check (stp.authorise.authorise) and rule 11 on the keys
     of the gated ideas admitted before it (as if STP_AUTHORISES_ENTRIES were on).
  5. Reports: structural decisions; Phase 2 authorisation and duplicate decisions; overall admission (production
     configuration: STP authorisation OFF, STRUCTURAL_COHERENCE ON, every other layer as production recorded it);
     winners preserved, losers prevented, winners prevented (IG-reconciled figures from the research pack); changed
     behaviour; limitations.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
UTC = timezone.utc
JOURNALS, STORE, FORENSIC, OUT = (Path(x) for x in sys.argv[1:5])
OUT.mkdir(parents=True, exist_ok=True)
FIRST = datetime(2026, 11, 18, tzinfo=UTC)
TRACKER_START = datetime(2026, 11, 25, 9, 15, tzinfo=UTC)
END = datetime(2026, 11, 27, 20, 35, tzinfo=UTC)
DOWN = (datetime(2026, 11, 27, 12, 1, 58, tzinfo=UTC), datetime(2026, 11, 27, 12, 20, tzinfo=UTC))
GATED = ("Bollinger bounce", "Bollinger bounce 5m", "level reversal")


def P(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


def iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


# ---- settings (the real settings.toml; the deployed switch values; folders in OUT) ---------------------------------

from tests.stp import lifecycle_replay as R            # noqa: E402
from tests.stp.harness import Over, live_settings      # noqa: E402
from prices.store import CandleStore                    # noqa: E402

FIX = ROOT / "tests" / "stp" / "fixtures" / "lifecycle_20261127_1830"
R.use_fixtures(FIX)


def sca_settings(folder: Path, gate: bool):
    s = live_settings(folder / "s", stp_opportunities=True, stp_bidirectional=True, stp_authorises_entries=gate,
                      structural_coherence=True)
    return Over(s, folder)


base_store = CandleStore(STORE, 10**6, warn=lambda m: None)


# ---- 1. STP on the recovered dataset, Phase 2 code -----------------------------------------------------------------

def computed_planner(log: list):
    from planner.assess import plan_at
    from tests.technical.test_planner import FakePlan
    KEEP = ("trade", "dominant_direction", "condition", "opportunity", "expected_movement", "entry_zone",
            "reference_entry", "reachability", "selection_reason", "destinations", "invalidation", "observations",
            "direction_evidence", "condition_evidence", "alternative", "market_data_utc", "no_recommendation",
            "destination_reached", "relation_to_h4", "condition_unclassified", "fresh", "as_of_utc", "threshold_misses",
            "warming_up", "h4_last_swing")
    ps = R.settings(Path(tempfile.mkdtemp(prefix="p3-plan-")))

    class Computed:
        def __init__(self):
            self.p = R.plans()                       # production's recorded analysis times (the tracker runs at them)

        def __call__(self, settings, st, now, *a, trade=None):
            log.append((iso(now), trade))
            p = plan_at(ps, base_store, now, None, trade=trade).as_dict()
            keep = {k: p.get(k) for k in KEEP}
            keep["structure"] = {"levels": [{"name": m.get("name"), "price": m.get("price")}
                                            for m in ((p.get("structure") or {}).get("levels") or [])]}
            return FakePlan(json.loads(json.dumps(keep, default=str)))
    return Computed


def stp_replay():
    log: list = []
    R.RecordedPlanner = computed_planner(log)
    tmp = Path(tempfile.mkdtemp(prefix="p3-stp-"))
    s = R.settings(tmp)
    store = R.AvailStore(base_store)
    # production's STP-authorised trades offered at their own times, so their execution acknowledgements reach STP's
    # lifecycle as they did (the Saturday maintenance replay's method)
    r = R.replay(s, END, store=store, ideas=R.trades(), down=DOWN)
    ev = r["events"]
    upto = [e for e in ev if e["time_utc"] <= "2026-11-27T18:30:03Z"]
    sha = hashlib.sha256(json.dumps(upto, sort_keys=True).encode()).hexdigest()
    return r["snapshots"], ev, sha, sorted({k for k, _ in log}), store, s


# ---- 2. single-tracker STP before 25 Nov 09:15, from its own journal ------------------------------------------------

def reconstructed_states(rec_path: Path, settings) -> callable:
    """The shared reconstruction (tests/structure/single_tracker.py), on production's journal copy."""
    from tests.structure.single_tracker import states
    return states(settings, rec_path)


def held_before(rec_path: Path):
    from structure.coherence import HeldBreaks
    hb = HeldBreaks(SimpleNamespace(planner=SimpleNamespace(folder=rec_path.parent.parent),
                                    market=SimpleNamespace(pair="GBPUSD")))
    return hb


# ---- 3. production's ideas that reached Trading._place ---------------------------------------------------------------

def production_ideas(dec_path: Path) -> list[dict]:
    rows = [json.loads(x) for x in dec_path.read_text().splitlines()]
    last: dict = {}
    pending: dict = {}
    out = []
    for r in rows:
        if r["time_utc"] < iso(FIRST) or r["time_utc"] > iso(END):
            continue
        k = r["kind"]
        key = (r.get("strategy"), r.get("direction"))
        if k == "idea" and r.get("allowed"):
            last[key] = r
        elif k in ("STP refused", "STP authorised", "entry filter refused"):
            pending[key] = r
        elif k == "order":
            i = last.get(key)
            if i is None:
                continue
            p = pending.pop(key, None)
            out.append({"time": (p or {}).get("idea_time") or i["time_utc"], "strategy": key[0], "direction": key[1],
                        "entry": str(i["entry_price"]), "live": bool(i.get("live")), "result": r["result"],
                        "reasons": r.get("reasons") or [], "reference": r.get("reference") or "",
                        "stp_decision": (p or {}).get("kind"), "stp_why": (p or {}).get("why"),
                        "stp_signal": (p or {}).get("signal"), "order_time": r["time_utc"],
                        "stp_time": (p or {}).get("time_utc")})
    return out


def journal_rejection(i: dict) -> str | None:
    """A rejection candle production itself recorded for this idea (STP's decisions, or a signal key)."""
    import re
    from zoneinfo import ZoneInfo
    for text in (i.get("stp_why") or "", i.get("stp_signal") or ""):
        m = re.search(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)", text)
        if m:
            return m.group(1)
        m = re.search(r"rejection candle \(?(\w{3} \d\d \w{3} \d\d:\d\d) (GMT|BST)", text)
        if m:
            t = datetime.strptime("2026 " + m.group(1), "%Y %a %d %b %H:%M").replace(tzinfo=ZoneInfo("Europe/London"))
            return iso(t.astimezone(UTC))
    return None


def rerun_rejections(settings) -> dict:
    """{(strategy, direction, candle start): rejection candle} from the strategies re-run on the recovered store."""
    from strategies.replay import run
    out = {}
    for a, b in ((datetime(2026, 11, 18, tzinfo=UTC), datetime(2026, 11, 20, 22, tzinfo=UTC)),
                 (datetime(2026, 11, 22, 22, tzinfo=UTC), END)):
        for x in run(settings, base_store, a, b).ideas:
            rc = (x.context or {}).get("rejection_candle")
            if rc:
                out[(x.strategy, x.direction, iso(x.time))] = rc
    return out


# ---- 4. the assessment, the gate, rule 11 ------------------------------------------------------------------------

def main() -> None:
    from prices.calendar import floor_5m
    from safety.rules import _one_signal
    from orders.sender import OrderSender
    from stp.authorise import authorise
    from structure import coherence as sca
    from strategies.common import Idea
    t0 = datetime.now(UTC)
    cache = OUT / "stp_replay_cache.json.gz"
    if cache.exists():                               # the same replay, already run (deterministic: Phase 2 R-tests)
        c = json.loads(gzip.decompress(cache.read_bytes()))
        snaps, events, sha, replans = c["snaps"], c["events"], c["sha"], c["replans"]
        stp_s = R.settings(Path(tempfile.mkdtemp(prefix="p3-stp-")))
        f = Path(stp_s.planner.folder) / "GBPUSD"
        f.mkdir(parents=True, exist_ok=True)
        (f / "recommendations.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
        avail = R.AvailStore(base_store)
    else:
        snaps, events, sha, replans, avail, stp_s = stp_replay()
        cache.write_bytes(gzip.compress(json.dumps({"snaps": snaps, "events": events, "sha": sha,
                                                    "replans": replans}).encode()))
    print(f"STP replay: {len(snaps)} runs, {len(events)} events; events to 18:30 sha256 {sha[:16]}", flush=True)
    folder = Path(stp_s.planner.folder) / "GBPUSD"
    snap_times = [P(x["written_utc"]) for x in snaps]
    pre = reconstructed_states(JOURNALS / "planner" / "GBPUSD" / "recommendations.jsonl", stp_s)
    held_pre = held_before(JOURNALS / "planner" / "GBPUSD" / "recommendations.jsonl")
    held_post = sca.HeldBreaks(stp_s)
    S_off = sca_settings(Path(tempfile.mkdtemp(prefix="p3-s-")), gate=False)
    S_on = sca_settings(Path(tempfile.mkdtemp(prefix="p3-g-")), gate=True)
    ideas = production_ideas(JOURNALS / "records" / "GBPUSD" / "decisions.jsonl")
    rer = rerun_rejections(S_off)
    forensic = {r["reference"]: r for r in json.loads(FORENSIC.read_text())}
    stp_rej = {x["reference"]: x["rejection_candle"] for x in json.loads((FIX / "stp_trades.json").read_text())}
    used: dict = {}
    rows = []
    for i in ideas:
        # when _place began, where the SCA runs: a live idea's own tick time (its "order" line is written only after IG
        # replied, seconds later); a finished-candle idea's STP or filter decision time if one was written, else its
        # "order" time (no earlier record of that moment exists; for a safety refusal it is the same second)
        T = P(i["time"]) if i["live"] else P(i["stp_time"] or i["order_time"])
        if T < TRACKER_START:
            st, src, held = pre(T), "reconstructed (single tracker)", held_pre.at(T)
            store, tick = base_store, None
        else:
            k = max((n for n, w in enumerate(snap_times) if w <= T), default=None)
            st = snaps[k] if k is not None else None
            src, held = "Phase 2 replay, recovered candles", held_post.at(T)
            avail.t = T
            store, tick = avail, None
        cand = floor_5m(P(i["time"]))
        rc = rer.get((i["strategy"], i["direction"], iso(cand))) or rer.get((i["strategy"], i["direction"], iso(T)))
        # what production itself used comes first: an STP-authorised trade's recorded rejection candle, then one named
        # in STP's decision or a signal key; the strategies' re-run only where production recorded none (while STP
        # authorisation was on, STP's zones were in the strategies' levels, so a re-run without them can differ)
        jr = stp_rej.get(i["reference"]) or journal_rejection(i)
        use = jr or rc
        idea = Idea("GBPUSD", i["strategy"], i["direction"], T, D(i["entry"]), "", "", None, "", [], True, "",
                    {"rejection_candle": use} if use else {})
        a = sca.assess(S_off, store, idea, st, T, None, tick, held=held)
        gate = None
        if i["strategy"] in GATED and st is not None and not st.get("reconstructed"):
            v = authorise(S_on, store, idea, T, SimpleNamespace(state_at=lambda t=None, st=st: st), None, None)
            r11 = []
            if v.allowed:
                r11 = _one_signal(SimpleNamespace(switches=SimpleNamespace(one_signal_one_trade=True)),
                                  SimpleNamespace(context={"signal": v.signal}),
                                  OrderSender.used_signals(SimpleNamespace(unresolved={}, trades=used)))
            gate = {"allowed": v.allowed, "reasons": list(v.reasons), "key": v.signal, "rule_11": r11,
                    "opportunity": (v.opportunity or {}).get("id")}
            if v.allowed and not r11 and not a.refused and i["result"] == "opened":
                used[f"{i['time']}-{i['strategy']}"] = SimpleNamespace(signal=v.signal, strategy=i["strategy"])
        f = forensic.get(i["reference"]) if i["reference"] else None
        rec = i["result"]
        reached_sca = rec not in ("STP refused", "entry filter refused")
        overall = (sca.RESULT if (reached_sca and a.refused) else rec) if reached_sca else f"{rec} (recorded; filters not re-evaluated)"
        rows.append(i | {"stp_source": src, "rejection_candle": use, "rejection_from": "journal" if jr else ("re-run" if rc else None),
                         "rejection_rerun": rc, "rejection_journal": jr, "sca": a.record() | {"step": a.step()}, "gate_on": gate,
                         "reached_sca_in_production": reached_sca, "overall_production_config": overall,
                         "trade": None if f is None else {k: f.get(k) for k in ("pips", "gbp", "closed_by", "stop_pips",
                                                                                 "fill", "opened_utc", "closed_utc",
                                                                                 "how_closed")}})
    (OUT / "phase3_replay_ideas.json").write_text(json.dumps(rows, indent=1, default=str))
    (OUT / "stp_replay_events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
    summary(rows, sha, replans, len(snaps), t0)


def summary(rows: list[dict], sha: str, replans: list, nsnap: int, t0) -> None:
    from structure.coherence import NAMES
    L = []
    trades = [r for r in rows if r["trade"] is not None]          # opened, and the 25 Nov 18:02 order IG accounted for late
    bot = [r for r in trades if (r["trade"] or {}).get("closed_by") != "owner"]
    owner = [r for r in trades if (r["trade"] or {}).get("closed_by") == "owner"]
    reached = [r for r in rows if r["reached_sca_in_production"]]
    L.append(f"# Phase 3 historical replay, 18-27 Nov 2026 (generated {iso(datetime.now(UTC))})\n")
    L.append(f"STP replay on the recovered store: {nsnap} tracker runs; events to 27 Nov 18:30 sha256 `{sha}`; "
             f"re-plan times computed: {len(replans)}.\n")
    L.append(f"Ideas that reached Trading._place: {len(rows)}; reached the SCA position in production (not refused by "
             f"the then-active STP gate or an entry filter): {len(reached)}.\n")
    by = Counter(r["sca"]["state"] for r in reached)
    L.append("## Structural decisions (ideas that reached the SCA position)\n")
    L.append("| State | Ideas | BUY | SELL |\n|---|---|---|---|")
    for s_ in ("S1", "S2", "S3", "S4", "S5", "S6", "S7", "UNKNOWN"):
        xs = [r for r in reached if r["sca"]["state"] == s_]
        L.append(f"| {s_} {NAMES[s_]} | {len(xs)} | {sum(r['direction'] == 'buy' for r in xs)} | "
                 f"{sum(r['direction'] == 'sell' for r in xs)} |")
    L.append(f"\nUnverifiable S4: {sum(r['sca']['unverifiable'] for r in reached)}.\n")
    L.append("## Trades (IG-reconciled figures)\n")
    L.append("| Opened (UTC) | Strategy | Dir | Entry | Pips | By | SCA | Why | Gate on (Phase 2) |\n|---|---|---|---|---|---|---|---|---|")
    for r in trades:
        g = r["gate_on"]
        gtxt = "n/a" if g is None else ("authorised " + (g["key"] or "") if g["allowed"] and not g["rule_11"]
                                        else "refused: " + "; ".join((g["rule_11"] or g["reasons"]))[:90])
        L.append(f"| {r['time'][5:19]} | {r['strategy']} | {r['direction']} | {r['entry']} | {(r['trade'] or {}).get('pips')} | "
                 f"{(r['trade'] or {}).get('closed_by')} | {r['sca']['state']} {r['sca']['verdict']} | "
                 f"{r['sca']['why'][:110]} | {gtxt} |")
    def pips(r):
        return D(str((r["trade"] or {}).get("pips") or 0))
    ref = [r for r in bot if r["sca"]["verdict"] == "watch and wait"]
    L.append("\n## Outcome counts (bot trades; owner closes kept apart)\n")
    L.append(f"- bot trades {len(bot)}: refused by the SCA {len(ref)} (losers {sum(pips(r) < 0 for r in ref)}, "
             f"winners {sum(pips(r) > 0 for r in ref)}, pips {sum((pips(r) for r in ref), D(0))}); "
             f"permitted {len(bot) - len(ref)} (winners preserved {sum(pips(r) > 0 for r in bot if r not in ref)})")
    oref = [r for r in owner if r["sca"]["verdict"] == "watch and wait"]
    L.append(f"- owner-closed trades {len(owner)}: the SCA would refuse {len(oref)}")
    # all ideas that reached _place (also those the then-active gate or a filter refused): breadth of S4
    L.append("\n## Breadth over every idea that reached Trading._place (495)\n")
    L.append("| State | Ideas | BUY | SELL |\n|---|---|---|---|")
    for s_ in ("S1", "S2", "S3", "S4", "S5", "S6", "S7", "UNKNOWN"):
        xs = [r for r in rows if r["sca"]["state"] == s_]
        L.append(f"| {s_} {NAMES[s_]} | {len(xs)} | {sum(r['direction'] == 'buy' for r in xs)} | "
                 f"{sum(r['direction'] == 'sell' for r in xs)} |")
    # changed behaviour: an idea production refused ONLY because a trade the SCA now refuses was open (the per-strategy
    # limit) or had used its key (rule 11) could now reach the order sender. Not simulated (that needs the trade
    # manager re-run on the changed trade set); listed so the reviewer sees each one.
    refused_refs = {r["reference"] for r in trades if r["sca"]["verdict"] == "watch and wait"}
    opened = [r for r in trades]
    L.append("\n## Ideas that could be released by an SCA refusal (changed behaviour, not simulated)\n")
    L.append("| Idea (UTC) | Strategy | Dir | Recorded refusal | Blocking trade(s), all refused by the SCA | SCA state of the idea |\n|---|---|---|---|---|---|")
    n = 0
    for r in rows:
        if r["result"] != "safety refused" or not r["reached_sca_in_production"]:
            continue
        why = " ".join(r["reasons"])
        T = P(r["time"])
        if "already has" in why and "open" in why:
            block = [o for o in opened if o["strategy"] == r["strategy"] and P(o["time"]) < T
                     and (o["trade"].get("closed_utc") is None or P(o["trade"]["closed_utc"]) > T)]
        elif "same signal already traded" in why:
            block = [o for o in opened if P(o["time"]) < T and o["rejection_candle"] and o["rejection_candle"] == r["rejection_candle"]]
        else:
            continue
        if block and all(o["reference"] in refused_refs for o in block):
            n += 1
            L.append(f"| {r['time'][5:19]} | {r['strategy']} | {r['direction']} | {why[:70]} | "
                     f"{', '.join(o['time'][5:16] + ' ' + o['strategy'] for o in block)} | {r['sca']['state']} |")
    L.append(f"\n{n} idea(s). Any of them would still need every later rule to pass at its own time.\n")
    L.append(f"\nRun time {datetime.now(UTC) - t0}.\n")
    (OUT / "phase3_replay_summary.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
