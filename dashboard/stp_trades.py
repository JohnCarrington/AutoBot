"""The STP structural strategy's own executions against each recommendation, for the dashboard's STP tab (owner,
11 December 2026: "show each recommendation's actual fills and refused triggers, with the time, direction, price and
recorded refusal reason"). READ ONLY: it reads the bot's own records and never writes anything, never contacts IG and
never imports any trading, order or trade-management code (as dashboard/stp.py).

Sources (records.folder/<PAIR>/):
  * trades.jsonl: each live STP structural trade, opened ("stp" holds its opportunity, lineage and key) and closed
    (IG's close, pips and £; a later "close corrected" line applied as everywhere else, records/book.py);
  * decisions.jsonl: every refused trigger, live only:
      - "STP structural refused": the trigger was refused at the entry check (its "opportunity" and recorded "why");
      - "order" with an "stp_key" and a result other than "opened" or "STP structural refused" (that one is the same
        refusal as above): refused by a later check before sending (for example the trading hours) or by IG. The key
        names the lineage, the recommendation it began with ("<lineage>#t<test>"); the trigger price is the matching
        "idea" line's (same direction, at most 5 seconds earlier).
Paper (replay or TRADING off) lines are never shown here.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from records.book import apply_corrections

STP = "STP structural"
_CACHE: dict[str, tuple[tuple[int, int], Any]] = {}


def _parse(t: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(t).replace("Z", "+00:00"))
    except ValueError:
        return None


def _lines(path: Path, must: str) -> list[dict]:
    """The file's JSON lines that contain `must` (read again only when the file has changed)."""
    try:
        st = path.stat()
    except OSError:
        return []
    key = f"{path}|{must}"
    sig = (st.st_mtime_ns, st.st_size)
    hit = _CACHE.get(key)
    if hit and hit[0] == sig:
        return hit[1]
    out = []
    try:
        with path.open() as f:
            for line in f:
                if must not in line:
                    continue
                try:
                    e = json.loads(line)
                except ValueError:
                    continue                                     # a damaged line is left out, never guessed
                if isinstance(e, dict):
                    out.append(e)
    except OSError:
        return []
    _CACHE[key] = (sig, out)
    return out


def _rec_of_key(key: Any) -> str | None:
    return str(key).rsplit("#t", 1)[0] if key and "#t" in str(key) else None


def executions(settings: Any) -> dict[str, dict]:
    """{recommendation id: {"fills": [...], "refused": [...]}} for every recommendation with any execution record,
    each list oldest first."""
    base = Path(settings.records.folder) / settings.market.pair
    out: dict[str, dict] = {}
    slot = lambda rid: out.setdefault(rid, {"fills": [], "refused": []})          # noqa: E731

    trades = [r for r in _lines(base / "trades.jsonl", STP) if r.get("strategy") == STP and not r.get("paper")]
    closed = {r.get("reference"): r for r in apply_corrections(trades) if r.get("reference")}
    for r in trades:
        if r.get("event") != "opened":
            continue
        plan = r.get("stp") if isinstance(r.get("stp"), dict) else {}
        rid = plan.get("opportunity") or _rec_of_key(plan.get("key"))
        if not rid:
            continue
        c = closed.get(r.get("reference")) or {}
        slot(rid)["fills"].append({
            "opened_utc": r.get("opened_utc"), "direction": r.get("direction"),
            "fill": c.get("open_price") or r.get("open_price"), "trigger": r.get("entry_price"),
            "stop": c.get("stop_price") or r.get("stop_price"), "key": plan.get("key"), "deal_id": r.get("deal_id"),
            "reference": r.get("reference"), "open": not c,
            "closed_utc": c.get("closed_utc"), "close_price": c.get("close_price"), "pips": c.get("pips"),
            "gbp": c.get("gbp"), "result": c.get("result"), "how_closed": c.get("how_closed"),
            "close_reason": c.get("close_reason"), "price_source": c.get("price_source")})

    dec = [d for d in _lines(base / "decisions.jsonl", STP) if d.get("strategy") == STP and not d.get("paper")]
    ideas = [(_parse(d.get("time_utc")), d) for d in dec if d.get("kind") == "idea"]
    for d in dec:
        kind = d.get("kind")
        if kind == "STP structural refused" and d.get("opportunity"):
            slot(d["opportunity"])["refused"].append({
                "time_utc": d.get("time_utc"), "direction": d.get("direction"), "trigger": d.get("entry_price"),
                "check": "entry check", "reason": d.get("why"), "zone": d.get("entry_zone")})
        elif (kind == "order" and d.get("stp_key") and d.get("result") not in ("opened", "STP structural refused")):
            rid = _rec_of_key(d["stp_key"])
            if not rid:
                continue
            t = _parse(d.get("time_utc"))
            idea = next((i for ti, i in reversed(ideas) if t and ti and i.get("direction") == d.get("direction")
                         and timedelta(0) <= t - ti <= timedelta(seconds=5)), None)
            slot(rid)["refused"].append({
                "time_utc": d.get("time_utc"), "direction": d.get("direction"),
                "trigger": (idea or {}).get("entry_price"), "check": d.get("result"),
                "reason": "; ".join(str(x) for x in d.get("reasons") or []) or d.get("result"), "key": d["stp_key"]})
    for v in out.values():
        v["fills"].sort(key=lambda x: x.get("opened_utc") or "")
        v["refused"].sort(key=lambda x: x.get("time_utc") or "")
    return out


def summary(ex: dict | None) -> dict:
    """Counts and net pips of one recommendation's executions (closed fills only in the pips)."""
    ex = ex or {"fills": [], "refused": []}
    pips = [float(f["pips"]) for f in ex["fills"] if f.get("pips") not in (None, "")]
    return {"fills": len(ex["fills"]), "open": sum(1 for f in ex["fills"] if f.get("open")),
            "refused": len(ex["refused"]), "net_pips": round(sum(pips), 1) if pips else None}
