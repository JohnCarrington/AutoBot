"""STP's state before 25 Nov 09:15 (the single tracker, before the opportunity tracker started), rebuilt read-only from
its own journal (production's recommendations.jsonl; fixture stp_single_tracker_20261117_25.jsonl): each opportunity's
trade, entry zone and status as they stood at a moment. The single tracker published no zone-break price; it is set to
the far edge +/- planner.break_beyond_pips, STP's own D-20 rule. It had no Phase 2 lineages or data gaps. Used by the
Phase 3 functional tests and the historical replay; an evidence limitation (IMPLEMENTATION_REPORT section 7)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from typing import Any, Callable

UTC = timezone.utc
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "stp_single_tracker_20261117_25.jsonl"


def _p(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


def states(settings: Any, path: Path = FIXTURE) -> Callable[[datetime], dict]:
    rows = [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]
    beyond = D(str(settings.planner.break_beyond_pips)) * D(str(settings.market.points_per_pip))

    def at(t: datetime) -> dict:
        o: dict = {}
        for r in rows:
            if _p(r["time_utc"]) > t:
                break
            i = r.get("id")
            if not i:
                continue
            x = o.setdefault(i, {"id": i, "status": None})
            p = r.get("plan") or {}
            z = p.get("zone") or {}
            if z.get("low") is not None:
                x["trade"] = p.get("trade")
                x["entry_zone"] = {"low": z["low"], "high": z["high"], "class": z.get("class")}
                x["primary"] = r.get("primary")
                x["created_utc"] = x.get("created_utc") or r["time_utc"]
            if r.get("status"):
                x["status"] = r["status"]
        opps = []
        for x in o.values():
            if "entry_zone" not in x or x["status"] not in ("WAITING", "ACTIVE", "BROKEN"):
                continue
            lo, hi = D(x["entry_zone"]["low"]), D(x["entry_zone"]["high"])
            sell = x["trade"] == "SELL"
            prim = D(str(x.get("primary") or (lo - 40 if sell else hi + 40)))
            opps.append({"id": x["id"], "trade": x["trade"], "status": x["status"], "created_utc": x["created_utc"],
                         "entry_zone": x["entry_zone"], "lineage": x["id"],
                         "destinations": {"primary": {"price": str(prim), "zone": {"low": str(prim), "high": str(prim)}}},
                         "invalidation": {"zone_break_close": str(hi + beyond if sell else lo - beyond),
                                          "destination_first_applies": True}})
        return {"opportunities": opps, "written_utc": (t - timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "current": True, "lineages": {}, "reconstructed": True}
    return at
