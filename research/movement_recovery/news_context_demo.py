"""News context demonstration (roadmap 7.7; owner 20 Dec 2026). Research runner for news/context.py, nothing more.

Reads only copies: the calendar copy and the price service's fetch log (news_data/, copied read-only on 20 Dec), the
copied candle/tick store of the movement-recovery worktree, and (for the STP-first and strategy sections) subsets of
the live planner and trade records copied into news_data/. Never contacts the news calendar provider or the broker,
never writes under /opt/autobot (the news table's unmatched-release log is redirected to out/news_context/state/).

  python news_context_demo.py extract   # copy the planner/trade subsets 7-18 Dec from /opt/autobot/data (read-only)
  python news_context_demo.py run       # tables -> out/news_context/
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from config.settings_loader import load_settings  # noqa: E402
from news.calendar import big_news_windows  # noqa: E402
from news.context import Prices, as_dict, fetch_times, news_context, uk_day  # noqa: E402
from prices.store import CandleStore  # noqa: E402
from prices.tick_log import TickLog  # noqa: E402

UTC = timezone.utc
DATA = HERE / "news_data"
CAL = DATA / "calendar_20261220.json"
FETCHES = DATA / "fetch_history_20261220.tsv"
PRICE_DATA = Path("/home/autobot/worktrees/movement-recovery-20261218/data")   # copied store (read-only)
OUT = HERE / "out" / "news_context"
LIVE = Path("/opt/autobot/data")                                                # read-only, extract only
TERMINAL = {"INVALIDATED", "COMPLETED", "BROKEN", "SUPERSEDED"}


class Over:
    """The settings with the news folder redirected (the news table's unmatched log is written there)."""

    def __init__(self, base, folder):
        n = {k: v for k, v in vars(base.news).items() if not k.startswith("_")}
        object.__setattr__(self, "_b", base)
        object.__setattr__(self, "news", SimpleNamespace(**(n | {"folder": str(folder)})))

    def __getattr__(self, k):
        return getattr(self._b, k)


def settings():
    s = load_settings(switches_from=HERE / "prod_switches.env").for_pair("GBPUSD")
    (OUT / "state").mkdir(parents=True, exist_ok=True)
    return Over(s, OUT / "state")


def T(s):
    return datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)


def uk(s, t):
    from news.context import _uk
    return t.astimezone(_uk(s)).strftime("%a %d %b %H:%M")


# ---- extract (read-only copies of live records) ---------------------------------------------------------------------

def extract():
    keep = ("id", "created_utc", "trade", "expected_movement", "opportunity", "entry_zone", "invalidation",
            "destinations", "dominant_direction", "condition")
    with open(LIVE / "planner/GBPUSD/issued.jsonl") as f, open(DATA / "stp_issued_20261031_1218.jsonl", "w") as o:
        for line in f:
            d = json.loads(line)
            if "2026-10-31" <= d.get("created_utc", "") < "2026-12-19":
                z = d.get("entry_zone") or {}
                d["entry_zone"] = {k: z.get(k) for k in ("low", "high", "class")}
                o.write(json.dumps({k: d.get(k) for k in keep}) + "\n")
    with open(LIVE / "planner/GBPUSD/recommendations.jsonl") as f, open(DATA / "stp_status_20261031_1218.jsonl", "w") as o:
        for line in f:
            d = json.loads(line)
            if d.get("status") and "2026-10-31" <= d.get("time_utc", "") < "2026-12-19":
                o.write(json.dumps({k: d.get(k) for k in ("time_utc", "id", "event", "status")}) + "\n")
    with open(LIVE / "records/GBPUSD/trades.jsonl") as f, open(DATA / "trades_opened_20261214_18.jsonl", "w") as o:
        for line in f:
            d = json.loads(line)
            if d.get("event") == "opened" and "2026-12-14" <= d.get("opened_utc", "") < "2026-12-19":
                o.write(json.dumps({k: d.get(k) for k in ("opened_utc", "strategy", "direction", "reference",
                                                          "market_state", "take_profit_kind",
                                                          "take_profit_pips")}) + "\n")
    print("extracted to", DATA)


# ---- run ------------------------------------------------------------------------------------------------------------

def big_releases(s, store, a, b):
    return sorted({w.release_utc for w in big_news_windows(s, "GBPUSD", a, b, store["events"]) if a <= w.release_utc < b})


def fmt_leg(leg):
    if leg is None:
        return "unavailable"
    tail = "" if leg.complete else " (incomplete)"
    return f"{leg.direction} {leg.change_pips:+} to {leg.end:%H:%M}{tail}"


def short(x):
    return x.split(" (")[0]


def run():
    s = settings()
    store = json.loads(CAL.read_text())
    fetches = fetch_times(FETCHES.read_text().splitlines())
    prices = Prices(s, TickLog(PRICE_DATA / "ticks", "GBPUSD", 10 ** 6), CandleStore(PRICE_DATA / "candles" / "GBPUSD", 10 ** 6))
    OUT.mkdir(parents=True, exist_ok=True)
    a, b = T("2026-10-31T00:00:00"), T("2026-12-19T00:00:00")
    lines, recs = [], []
    # actual population (GBP/USD, every tier; big)
    pop = Counter()
    for e in store["events"]:
        if e["country"] in ("GB", "UK", "US") and e["time_utc"] < "2026-12-20T13:41":
            k = e["time_utc"][:10]
            pop[(k, "all")] += 1
            pop[(k, "actual")] += e.get("actual") is not None
    rows = []
    for t in big_releases(s, store, a, b):
        d0, d1 = uk_day(s, t)
        pre = news_context(s, store, t - timedelta(minutes=1), d0, d1, fetches=fetches, prices=prices)
        post = news_context(s, store, d1 - timedelta(seconds=1), d0, d1, fetches=fetches, prices=prices)
        for r in post.releases:
            if r.forecast.release_utc != t or r.forecast.tier != "big":
                continue
            p = next((x for x in pre.releases if x.forecast.release_id == r.forecast.release_id), None)
            f, ac, rx, ag = r.forecast, r.actual, r.reaction, r.agreement
            rows.append(dict(t=t, ev=f.event, cur=f.currency, est=f.forecast, prev=f.previous, act=ac.actual,
                             fdir=f.direction, tdir=f.time_direction, known=f.known_from_utc,
                             pre_calendar=pre.calendar, pre_seen=p is not None,
                             pre_actual=(p.actual.status if p else "not in calendar at as_of"),
                             ek=ac.earliest_knowable_utc, pit="NOT supported" not in ac.knowable_basis, status=ac.status, sur=ac.surprise, tsur=ac.time_surprise,
                             rev=ac.revision, src=rx.source, before=rx.before, first=rx.first, later=rx.later,
                             ag=ag, dnd=post.day_news_direction))
            recs.append(dict(as_of_pre=as_dict(pre.as_of), as_of_post=as_dict(post.as_of),
                             pre_calendar=pre.calendar, record=as_dict(r), pre_actual_status=rows[-1]["pre_actual"],
                             day_news_direction_live=post.day_news_direction))
    (OUT / "releases_20261031_20261218.json").write_text(json.dumps(recs, indent=1) + "\n")

    L = lines.append
    L("# News context demonstration: every big GBP/USD release in the stored calendar copy, 31 Oct - 18 Dec 2026\n")
    L("Research output of `news/context.py` (roadmap 7.7). Context only: no authorisation, no refusal, no change to "
      "any window, direction rule or take profit. Generated by `research/movement_recovery/news_context_demo.py run` "
      "from the calendar copy `news_data/calendar_20261220.json` (sha256 4bb2b24d...; copied read-only 20 Dec "
      "10:51 UTC fetch) and the price service's fetch log `news_data/fetch_history_20261220.tsv`.\n")
    L("Labels: **FORECAST** = expected direction (forecast vs previous, existing rule) and the per-time headline decision; "
      "**ACTUAL FIGURE** = actual vs forecast by the same existing rule, available only from the earliest knowable "
      "time (first successful calendar fetch at or after the release); **PRICE REACTION** = raw chart-side (sell) price "
      "facts: first = release to +30 min (news.big_news_no_new_trades_after_minutes), later = +30 min to the next big "
      "release's window or the 20:30 UK close. Directions are signs of the change, no threshold. **AGREEMENT** pair by "
      "pair; never merged.\n")
    L("| Release (UK) | Ccy | Event | Forecast / prev | FORECAST dir (time decision) | Actual | Knowable from (UTC) | "
      "ACTUAL surprise (time) | PRICE first | PRICE later | F-S | F-R1 | S-R1 | R1-R2 | Price source |")
    L("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        ag = r["ag"]
        L(f"| {uk(s, r['t'])} | {r['cur']} | {r['ev']} | {r['est']} / {r['prev']} | {r['fdir']} ({r['tdir']}) | "
          f"{r['act'] if r['act'] is not None else 'n/a: ' + short(r['status'])} | "
          f"{r['ek']:%d %b %H:%M}{'' if r['pit'] else ' (not recorded: release time)'} | {r['sur']} ({r['tsur']}) | {fmt_leg(r['first'])} | {fmt_leg(r['later'])} | "
          f"{short(ag.forecast_vs_surprise)} | {short(ag.forecast_vs_first)} | {short(ag.surprise_vs_first)} | "
          f"{short(ag.first_vs_later)} | {short(r['src'])} |" if r["ek"] else
          f"| {uk(s, r['t'])} | {r['cur']} | {r['ev']} | {r['est']} / {r['prev']} | {r['fdir']} ({r['tdir']}) | "
          f"{r['act'] if r['act'] is not None else 'n/a'} | not recorded | {r['sur']} ({r['tsur']}) | "
          f"{fmt_leg(r['first'])} | {fmt_leg(r['later'])} | {short(ag.forecast_vs_surprise)} | "
          f"{short(ag.forecast_vs_first)} | {short(ag.surprise_vs_first)} | {short(ag.first_vs_later)} | {short(r['src'])} |")
    # summaries
    n = len(rows)
    times = sorted({r["t"] for r in rows})
    L(f"\n{n} big GBP/USD releases at {len(times)} release times.\n")
    c = Counter()
    for r in rows:
        c["pre-release: calendar unavailable at release-1min"] += r["pre_calendar"] != "available" and not r["pre_calendar"].startswith("available")
        c["pre-release: actual not shown before release (correct)"] += r["pre_actual"] in ("not yet released",)
        c["actual missing in the copy"] += r["act"] is None
        c["receipt time not recorded (before fetch history, 7 Nov 17:53)"] += not r["pit"]
        c["actual knowable later than release + 30 min (recorded fetches)"] += bool(r["pit"] and r["act"] is not None and r["ek"] > r["t"] + timedelta(minutes=30))
        c["price source ticks"] += r["src"] == "ticks"
        c["price source M5 candles"] += r["src"].startswith("M5")
        c["price unavailable"] += r["src"].startswith("unavailable")
        for k, v in (("F-S", r["ag"].forecast_vs_surprise), ("F-R1", r["ag"].forecast_vs_first),
                     ("S-R1", r["ag"].surprise_vs_first), ("R1-R2", r["ag"].first_vs_later)):
            c[f"{k} {short(v)}"] += 1
    L("| Count | n |\n|---|---|")
    for k in sorted(c):
        L(f"| {k} | {c[k]} |")
    lag = [(r["ek"] - r["t"]).total_seconds() / 3600 for r in rows if r["ek"] and r["pit"] and r["act"] is not None]
    if lag:
        lag.sort()
        L(f"\nEarliest knowable actual after release (hours): min {lag[0]:.2f}, median {lag[len(lag)//2]:.2f}, "
          f"max {lag[-1]:.2f}. The calendar is fetched every 6 hours (news.refresh_hours), so a live consumer could "
          "not have had the actual within the release's first-reaction window in any of these cases unless a fetch "
          "happened to fall there.")
    # actual population by week
    L("\n## Actuals in the calendar copy (GBP/USD releases of every tier, by week)\n")
    L("| Week from | Releases | With actual |\n|---|---|---|")
    wk = Counter(); wa = Counter()
    for (d, k), v in pop.items():
        w = (datetime.fromisoformat(d) - timedelta(days=datetime.fromisoformat(d).weekday())).date().isoformat()
        (wk if k == "all" else wa)[w] += v
    for w in sorted(wk):
        L(f"| {w} | {wk[w]} | {wa[w]} |")
    L("\n## What is and is not point in time\n")
    for x in (
        "The calendar copy is not a single 20 Dec snapshot: it is a merge. Each successful fetch (every 6 hours) covers "
        "7 days back and 14 ahead and overwrites the figures of every release in that range, so a release's stored "
        "forecast, previous and actual are the values of the LAST fetch that covered it (about 7 days after the release "
        "for releases before 13 Dec; the 20 Dec 10:51 fetch for 13 Dec onward). No per-release receipt time is stored.",
        "Point in time (supported): the release schedule and tier as known (first covering fetch, from the price "
        "service's fetch log from 7 Nov 17:53 UTC); the earliest time an actual COULD have reached AutoBot (first "
        "fetch at or after the release: a lower bound); price facts (only prices before as_of).",
        "NOT point in time: the forecast and previous figure (last fetched value; a pre-release change cannot be seen); "
        "the actual value (last fetched value, up to ~7 days later; a revision inside that period cannot be seen); "
        "whether the actual was already present in the first fetch after the release (only the bound is known); any "
        "release or actual before 7 Nov 17:53 UTC (no fetch log).",
    ):
        L(f"- {x}")
    L("\n## What is unavailable (missing capabilities, reported not filled)\n")
    for x in (
        "Receipt time of an actual: not recorded by the calendar copy. Earliest knowable = first successful fetch at or "
        "after the release, from the price service's journal (fetch history from 7 Nov 2026 17:53 UTC; earlier fetches "
        "existed but are not recorded, so releases before then are marked 'not recorded').",
        "Forecast at decision time: the copy keeps only the last fetched forecast and previous figure; no earlier "
        "snapshot exists, so whether the forecast changed before the release cannot be verified ('not verified').",
        "Revisions: only visible where a later release of the same name carries a different previous figure.",
        "Actuals missing in the copy for some big releases (shown 'n/a'); never inferred from price.",
        "The calendar is fetched every 6 hours (news.refresh_hours): live, no actual reaches AutoBot within the "
        "30-minute first-reaction window. A faster refresh would be a change to a news setting and needs the owner.",
        "Ticks are recorded from 14 Dec 2026 only; earlier reactions are from M5 candles (bar resolution).",
        "The Fed rate decision is named 'Interest Rate' (USD) by the news calendar provider and matches no row of the "
        "news table, so it is small (live unmatched log since 9 Dec). Placing it is the owner's decision; nothing changed.",
    ):
        L(f"- {x}")
    (OUT / "releases_20261031_20261218.md").write_text("\n".join(lines) + "\n")

    stp_and_strategies(s, store, fetches, prices, rows)
    print("written", OUT)


def stp_plans_at(t):
    issued = {}
    for line in open(DATA / "stp_issued_20261031_1218.jsonl"):
        d = json.loads(line)
        issued[d["id"]] = d
    last = {}
    for line in open(DATA / "stp_status_20261031_1218.jsonl"):
        d = json.loads(line)
        if T(d["time_utc"]) <= t:
            last[d["id"]] = d["status"]
    return [(issued[i], st) for i, st in last.items() if st not in TERMINAL and i in issued]


def stp_and_strategies(s, store, fetches, prices, rows):
    L = []
    A = L.append
    A("# News context beside STP plans (31 Oct - 18 Dec) and the other active strategies (14-18 Dec 2026)\n")
    A("STP first (roadmap 7.7). The STP columns are the planner's own live records (copied subset "
      "`news_data/stp_issued_20261031_1218.jsonl`, `stp_status_20261031_1218.jsonl`): the news record attaches to them and "
      "computes none of them. Relation columns are facts (same / opposite sign), not verdicts; the PMA owns the "
      "assessment of the response against structural references (`pma/`, research/pma-20261220).\n")
    A("| Release (UK) | Event | FORECAST (time) | ACTUAL surprise (time) | PRICE first | PRICE later | STP plans live at release: id, trade, status, zone, expected movement | Forecast vs STP | First reaction vs STP |")
    A("|---|---|---|---|---|---|---|---|---|")
    picks = []
    for r in rows:
        if r["t"] < T("2026-10-31T00:00:00"):
            continue
        plans = stp_plans_at(r["t"])
        desc, rel_f, rel_r = [], [], []
        for p, st in plans:
            z = p.get("entry_zone") or {}
            sd = "up" if p["trade"] == "BUY" else "down"
            desc.append(f"{p['id'][-8:]} {p['trade']} {st} {z.get('low')}-{z.get('high')} ({p.get('expected_movement')})")
            rel_f.append("same" if r["tdir"] == sd else "opposite" if r["tdir"] in ("up", "down") else "unresolved")
            fd = r["first"].direction if r["first"] else "unavailable"
            rel_r.append("same" if fd == sd else "opposite" if fd in ("up", "down") else "unresolved")
            picks.append((r, p, st, sd))
        A(f"| {uk(s, r['t'])} | {r['ev']} | {r['tdir']} | {r['sur']} ({r['tsur']}) | {fmt_leg(r['first'])} | "
          f"{fmt_leg(r['later'])} | {'<br>'.join(desc) or 'none live'} | {', '.join(rel_f) or '-'} | {', '.join(rel_r) or '-'} |")
    # one news-aligned case, one contradicting / not sustained
    def same(d, sd):
        return d == sd

    def fdir(x):
        return x[0]["first"].direction if x[0]["first"] else None

    def ldir(x):
        return x[0]["later"].direction if x[0]["later"] else None
    # news-aligned: the published news (surprise, else forecast) and the first reaction in the plan's direction
    # (whether the later window sustained it is shown with it)
    aligned = [x for x in picks if (same(x[0]["tsur"], x[3]) or same(x[0]["tdir"], x[3])) and same(fdir(x), x[3])]
    aligned.sort(key=lambda x: (not same(ldir(x), x[3]), x[0]["src"] != "ticks", x[0]["t"]))
    # contradicted: the forecast pointed the plan's way and the first reaction went against it; else not sustained
    contra = [x for x in picks if same(x[0]["tdir"], x[3]) and fdir(x) in ("up", "down") and not same(fdir(x), x[3])]
    unsus = [x for x in picks if same(fdir(x), x[3]) and ldir(x) in ("up", "down") and not same(ldir(x), x[3])]
    failed = contra + [x for x in unsus if x not in contra]
    A("\n## STP-first cases\n")
    for name, lst in (("News-aligned move (published news and the first reaction in the STP plan's direction)", aligned),
                      ("Response that contradicts the forecast (first), or does not sustain the move", failed)):
        A(f"### {name}\n")
        if not lst:
            A("None in the planner records 31 Oct - 18 Dec: reported as unavailable, not constructed.\n")
            continue
        r, p, st, sd = lst[0]
        A(f"- Release: {uk(s, r['t'])} UK, {r['cur']} {r['ev']} (tier big). Forecast {r['est']} vs previous {r['prev']}: "
          f"FORECAST {r['fdir']} (time decision {r['tdir']}). Day news direction (live rule 9 (b) / news-day TP input): "
          f"{r['dnd']}.")
        A(f"- STP plan live at release (planner's own record): {p['id']} {p['trade']} [{st}], entry zone "
          f"{(p.get('entry_zone') or {}).get('low')}-{(p.get('entry_zone') or {}).get('high')}, expected movement "
          f"\"{p.get('expected_movement')}\", invalidation {json.dumps((p.get('invalidation') or {}).get('conditions'))[:300]}.")
        A(f"- ACTUAL FIGURE: {r['act']} ({r['status']}); knowable from {r['ek']:%d %b %H:%M} UTC at the earliest; "
          f"surprise {r['sur']} (time {r['tsur']}); revision: {r['rev']}." if r["ek"] else f"- ACTUAL FIGURE: {r['status']}.")
        for k in ("before", "first", "later"):
            g = r[k]
            if g:
                A(f"- PRICE {k}: {g.start:%H:%M}-{g.end:%H:%M} UTC, {g.open_price} -> {g.close_price} ({g.change_pips:+} pips, "
                  f"{g.direction}); high {g.high} at {g.high_utc:%H:%M:%S}, low {g.low} at {g.low_utc:%H:%M:%S} ({r['src']}).")
        A(f"- AGREEMENT: forecast-surprise {r['ag'].forecast_vs_surprise}; forecast-first {r['ag'].forecast_vs_first}; "
          f"surprise-first {r['ag'].surprise_vs_first}; first-later {r['ag'].first_vs_later}.")
        A(f"- Other plan/release pairs of this kind: {len(lst) - 1}"
          + (": " + "; ".join(f"{uk(s, y[0]['t'])} {y[0]['ev']} / {y[1]['id'][-12:]} {y[1]['trade']}" for y in lst[1:6]) if len(lst) > 1 else "")
          + ".")
        A("- The PMA's own verdicts for the replayed STP scenarios on these days are in research/pma-20261220 "
          "`research/movement_recovery/out/pma/dec14_18/trace.md` (17 Dec 12:00: consolidation, unresolved); this "
          "record gives raw facts only and does not judge the response.\n")
    A("### Releases where forecast, surprise, first and later reaction all agree (no STP plan live)\n")
    full = [r for r in rows if r["tdir"] in ("up", "down") and r["tsur"] == r["tdir"] and r["first"] and r["later"]
            and r["first"].direction == r["tdir"] and r["later"].direction == r["tdir"]]
    for r in full:
        A(f"- {uk(s, r['t'])} UK {r['cur']} {r['ev']}: forecast {r['est']} vs previous {r['prev']} -> {r['fdir']} "
          f"(time decision {r['tdir']}); actual {r['act']}, surprise {r['sur']} (time {r['tsur']}); actual knowable "
          + (f"{r['ek']:%d %b %H:%M} UTC" if r["pit"] else "time NOT recorded (before the fetch history): not point in time")
          + f"; price source {r['src']} (bar resolution: extremes carry the candle's start time).")
        for k in ("before", "first", "later"):
            g = r[k]
            if g:
                A(f"  - PRICE {k}: {g.start:%d %b %H:%M}-{g.end:%H:%M} UTC, {g.open_price} -> {g.close_price} "
                  f"({g.change_pips:+} pips, {g.direction}); high {g.high} (bar {g.high_utc:%H:%M}), low {g.low} (bar {g.low_utc:%H:%M}).")
    A("\nPoint in time: in every case above the actual reached AutoBot's calendar copy hours after the release "
      "(fetch every 6 hours); during the first reaction only the FORECAST was knowable.\n")
    A("### The record's news entries at two moments on 17 Dec (planner/prospective.py `news`, kind \"actual\")\n")
    from news.context import record_news_entries
    d0, d1 = uk_day(s, T("2026-12-17T12:00:00"))
    for when in (T("2026-12-17T13:00:00"), T("2026-12-17T17:00:00")):
        for e in record_news_entries(news_context(s, store, when, d0, d1, fetches=fetches)):
            A(f"- as of {when:%H:%M} UTC: {json.dumps(as_dict(e))}")
    A("")
    # 18 Dec in full (every tier big/medium)
    A("## 18 Dec 2026 in full (big and medium GBP/USD releases; point in time at 23:59 UK)\n")
    d0, d1 = uk_day(s, T("2026-12-18T12:00:00"))
    ctx = news_context(s, store, d1 - timedelta(seconds=1), d0, d1, fetches=fetches, prices=prices)
    A(f"Calendar: {ctx.calendar}. Day news direction (live, unchanged): {ctx.day_news_direction}. Small releases not listed: {ctx.small_releases}.\n")
    A("| UK | Ccy | Event | Tier | Forecast / prev | FORECAST | Actual | Knowable | Surprise | PRICE first | PRICE later | Agreement F-S / F-R1 / S-R1 / R1-R2 |")
    A("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in ctx.releases:
        f, ac, rx, ag = r.forecast, r.actual, r.reaction, r.agreement
        A(f"| {uk(s, f.release_utc)} | {f.currency} | {f.event} | {f.tier} | {f.forecast} / {f.previous} | "
          f"{short(f.direction)} | {ac.actual} | {ac.earliest_knowable_utc:%H:%M} | {short(ac.surprise)} | "
          f"{fmt_leg(rx.first)} | {fmt_leg(rx.later)} | {short(ag.forecast_vs_surprise)} / {short(ag.forecast_vs_first)} / "
          f"{short(ag.surprise_vs_first)} / {short(ag.first_vs_later)} |")
    # other strategies
    A("\n## The other active strategies: news context at each trade opened 14-18 Dec (live trade records)\n")
    A("Existing news rules per strategy are unchanged (functional matrix HN-02 / MG-12 / D-18). The context below is "
      "what the record would carry at the trade's opening time; it changed nothing.\n")
    A("| Opened (UK) | Strategy | Dir | TP kind | Day news direction (live) | Big releases that UK day: FORECAST time decisions | Last big release before opening: surprise as knowable then / first reaction |")
    A("|---|---|---|---|---|---|---|")
    for line in open(DATA / "trades_opened_20261214_18.jsonl"):
        tr = json.loads(line)
        t = T(tr["opened_utc"])
        d0, d1 = uk_day(s, t)
        ctx = news_context(s, store, t, d0, d1, fetches=fetches, prices=prices)
        bigs = [r for r in ctx.releases if r.forecast.tier == "big"]
        times = sorted({(r.forecast.release_utc, r.forecast.time_direction) for r in bigs})
        last = [r for r in bigs if r.forecast.release_utc <= t]
        lr = last[-1] if last else None
        A(f"| {uk(s, t)} | {tr['strategy']} | {tr['direction']} | {tr.get('take_profit_kind')} | {ctx.day_news_direction} | "
          f"{', '.join(f'{x:%H:%M} UTC {d}' for x, d in times) or 'none'} | "
          + (f"{lr.forecast.event}: {short(lr.actual.surprise)} / {fmt_leg(lr.reaction.first)}" if lr else "none") + " |")
    (OUT / "stp_first_and_strategies_20261214_18.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    {"extract": extract, "run": run}[sys.argv[1]]()
