"""Five scales side by side on real records (research only; stores read only): the shared assessment at every hour
and at STP Build 2's decision times (autobot_reports stp_sequential_amendment_verification_20261220.md, UTC), plus
the hourly definition comparison (Build 1 H1Provider vs the production ContextEngine hourly layer).

  python htf_demo.py NAME START_ISO END_ISO [--ticks] [--warm-days N]
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adapters as A  # noqa: E402
import htf_context as H  # noqa: E402

UTC = timezone.utc
OUT = HERE / "out" / "htf_integration"


def T(s):
    return datetime.fromisoformat(s).replace(tzinfo=UTC)


STP_DECISIONS = [T(x) for x in (
    "2026-12-07 13:00", "2026-12-07 14:00", "2026-12-07 20:30",
    "2026-12-09 15:51", "2026-12-09 16:20", "2026-12-09 20:01", "2026-12-09 20:27", "2026-12-09 20:30",
    "2026-12-10 13:00", "2026-12-10 15:04:55", "2026-12-10 21:00",
    "2026-12-11 09:00", "2026-12-11 11:00", "2026-12-11 13:00", "2026-12-11 14:00", "2026-12-11 15:05",
    "2026-12-14 07:35", "2026-12-14 12:18:05", "2026-12-14 14:20", "2026-12-14 16:00", "2026-12-14 19:00",
    "2026-12-15 19:00", "2026-12-15 19:20",
    "2026-12-16 10:00", "2026-12-16 10:52", "2026-12-16 19:00",
    "2026-12-17 08:35:11", "2026-12-17 08:37:55", "2026-12-17 09:00", "2026-12-17 12:00",
    "2026-12-18 06:12:07", "2026-12-18 07:20", "2026-12-18 07:25", "2026-12-18 09:01:04", "2026-12-18 10:14:11",
    "2026-12-18 14:00", "2026-12-18 14:38:23", "2026-12-18 15:00:14")]

ABBR = {"emerging_from_range": "emerging", "continuation": "cont", "correction": "corr", "reversal_in_development": "REV-dev",
        "confirmed_invalidation": "INVALID", "restored": "restored", "range": "range", "unresolved": "unres"}


def cell(a, tf):
    r = a[tf]
    d = {"up": "UP", "down": "DN", "unresolved": "--"}[r["direction"]]
    x = f"{d} {ABBR.get(r['status'], r['status'])}" if r["status"] != "range" else "RANGE"
    if tf in ("1w", "1d") and r["provider_decision"]:
        x += f" (obs {r['provider_decision']['observed']})"
    if tf == "1h":
        h = r["hourly_layer"]
        x += f" [{h['state']}]"
        if r["range"]:
            x += f" box {r['range']['lower']['price']}-{r['range']['upper']['price']}"
    if r["protected"]:
        x += f" p {r['protected']['price']}"
    return x


def table(marks, title):
    lines = [f"### {title}", "", "| UTC | price | 1w | 1d | 4h | 1h | 5m | MI 4h condition |", "|---|---|---|---|---|---|---|---|"]
    for t, a in marks:
        mi = a.get("market_intelligence")
        c = mi["h4"]["direction"] + " " + mi["h4"]["condition"] if isinstance(mi, dict) else "-"
        lines.append(f"| {t:%a %d %H:%M:%S} | {a['5m']['price']} | " + " | ".join(cell(a, tf) for tf in H.FRAMES)
                     + f" | {c} |")
    return "\n".join(lines) + "\n"


def main(argv):
    name, a, b = argv[0], T(argv[1]), T(argv[2])
    warm = timedelta(days=int(argv[argv.index("--warm-days") + 1])) if "--warm-days" in argv else timedelta(days=7)
    ticks = "--ticks" in argv
    out = OUT / name
    out.mkdir(parents=True, exist_ok=True)
    hours = []
    t = a
    while t <= b:
        hours.append(t)
        t += timedelta(hours=1)
    decisions = [x for x in STP_DECISIONS if a <= x <= b]
    marks = sorted(set(hours) | set(decisions))
    # Build 1's hourly definition stepped alongside (comparison only; never fed to the shared record)
    cmp_ = Counter()
    holder = {}
    orig = H.FiveScaleObserver.five_minute_close

    def five(self, c, tk, marks=()):
        orig(self, c, tk, marks) if marks else orig(self, c, tk)
        if "h1" not in holder:
            holder["h1"] = A.H1Provider(self.s, list(self.h1_by_end.values()))
        p = holder["h1"]
        st, _ = p.step(c)
        old = p.structure(c.end, st).direction
        new = self.ctx.frames["1h"].structure.direction
        if c.end >= a:
            cmp_[(old, new)] += 1
    H.FiveScaleObserver.five_minute_close = five
    try:
        ob, rows = H.run(a, b, warm=warm, ticks=ticks, at_times=marks, higher=True)
    finally:
        H.FiveScaleObserver.five_minute_close = orig
    marked = ob.marked
    by_t = dict(marked)
    (out / "assessments.json").write_text(json.dumps([(t.isoformat(), x) for t, x in marked], indent=1,
                                                     default=H.jsonable))
    (out / "trace.jsonl").write_text("\n".join(json.dumps(e, default=H.jsonable) for e in ob.trace))
    (out / "evidence_trace.jsonl").write_text("\n".join(json.dumps(e, default=H.jsonable) for e in ob.evidence_trace))
    agree = sum(v for (o, n), v in cmp_.items() if o == n)
    # the planner's own daily read (Market Intelligence higher layers: planner.structure on its daily window) against
    # the shared module's daily facts: reported, never blended
    daily_cmp = Counter()
    for t_, x in marked:
        mi = x.get("market_intelligence")
        if isinstance(mi, dict) and x["1d"]["provider_decision"]:
            daily_cmp[(f"planner/MI daily {mi['daily']['structure']} broken {mi['daily']['broken']}",
                       f"shared observed {x['1d']['provider_decision']['observed']}",
                       f"shared selected {x['1d']['direction']}")] += 1
    meta = dict(window=[a.isoformat(), b.isoformat()], warm_days=warm.days, ticks=ticks, tick_bars=ob.tick_bars,
                m5_bars=sum(1 for c in ob.m5 if c.end > a), feed_rejected=[list(map(str, r)) for r in ob.feed.rejected],
                imported_whole=ob.feed.imported_whole, late_candles=[list(map(str, x)) for x in ob.late_candles],
                partial_candles_read=sum(1 for k, m in ob.feed.metadata.items() if m["complete_parts"] is False),
                gaps=[e["detail"] for e in ob.trace if e["kind"] == "gap" and e["t"] >= a.isoformat()],
                hourly_definition_comparison=dict(
                    m5_closes=sum(cmp_.values()), same_direction_reading=agree,
                    pairs={f"build1 {o} / shared {n}": v for (o, n), v in sorted(cmp_.items())}),
                daily_definition_comparison={" | ".join(k): v for k, v in sorted(daily_cmp.items())},
                decisions=[x.isoformat() for x in decisions])
    (out / "meta.json").write_text(json.dumps(meta, indent=1, default=str))
    md = [f"# Five-scale shared assessment, {a:%d %b %Y %H:%M} – {b:%d %b %Y %H:%M} UTC "
          f"({'broker ticks where recorded' if ticks else 'completed bars only'})", "",
          "Direction / status per scale (status relative to that scale's own leg; never a permission); "
          "`obs` = the weekly/daily observed swing sequence; p = protected reference; 1h shows the hourly layer's state "
          "and its movement direction (the strategies' mapping). Weekly is a research reading with no approved rule.", ""]
    if decisions:
        md.append(table([(t, by_t[t]) for t in decisions if t in by_t], "At STP Build 2's decision times"))
    md.append(table([(t, by_t[t]) for t in hours if t in by_t], "Every hour"))
    md.append("### Data\n\n```\n" + json.dumps({k: v for k, v in meta.items() if k != "decisions"}, indent=1,
                                                 default=str)[:4000] + "\n```\n")
    (out / "tables.md").write_text("\n".join(md))
    print(json.dumps({k: meta[k] for k in ("tick_bars", "m5_bars", "imported_whole", "hourly_definition_comparison",
                                           "daily_definition_comparison")},
                     default=str))


if __name__ == "__main__":
    main(sys.argv[1:])
