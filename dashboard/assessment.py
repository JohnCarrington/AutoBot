"""The AutoBot market assessment for the dashboard's "Market assessment" tab (owner's brief, 21 December 2026:
"Integrate the new AutoBot market assessment into the existing dashboard ... Use the existing architecture and published
data. Do not duplicate analysis engines or modify trading functionality").

READ ONLY and DISPLAY ONLY (roadmap 7.3/7.4: "the dashboard, as a display"). It never writes anything, never contacts
IG, never imports order, trade-management or safety code, and never runs a structure, PMA or planner engine of its own.
Every direction, status, level, verdict and destination shown is the one its producer published:

  * shared H4 / H1 / M5 market structure, and the weekly and daily context (labelled NOT VALIDATED: prereg 02cac122,
    20 Dec 2026; context only): the engine's market-assessment snapshot (data/market_assessment/<PAIR>/current.json,
    SNAPSHOT below), written by the engine's recorder when the relevant candles finish, from the ONE shared observer
    (market_structure/htf.py);
  * the PMA's latest tick-level assessment: its own file (pma.json, PMA_SCHEMA below), written by the recorder from its
    ONE PMA, in memory, after each price event's orders, at most once every dashboard.status_every_seconds (the
    dashboard's existing refresh cadence), independently of candle completion (owner, 21 December 2026);
  * while either is not published, its sections say "not published by the engine": nothing is worked out here
    instead (a second, bar-only PMA or observer would be a second reading);
  * anticipated movements and destinations: the planner's published file (planner.folder/<PAIR>/current.json) read
    through planner.prospective.live_from_state, the record's one producer function (read only);
  * STP's active sequential movement: the zone-entry state file's "movement" (trading/stp_zone_entry.py, saved there
    by STP), and its prospective opposing plans: the planner's live opportunities in the other direction, classed by
    STP's own rule stp.movement.classify (a pure function: alternative / behind / obstacle / terminal), with the
    "STP movement" events STP recorded (records.folder/<PAIR>/decisions.jsonl);
  * news: the calendar copy (news.folder) through news.context.news_context, the shared news reader (forecast,
    actual with its availability, raw price facts, kept apart), with the PMA's observed reaction from the snapshot
    when published. The news reader is given a settings view whose news.folder is a private temporary folder, so its
    "unmatched release" log can never write into AutoBot's news folder; the calendar itself is read from the real one.

The production Market Intelligence context (market_context.folder/<PAIR>/current.json) is shown separately and labelled
as such: it is not the shared assessment.

    GET /api/assessment/overview      everything above, as at now
    GET /api/assessment/pma           the PMA alone (the tab polls it every dashboard.status_every_seconds)
    GET /api/assessment/lib/<name>    the tab's own script and style (static/assessment/); a fixed list
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import asdict, is_dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

UTC = timezone.utc
LABEL = "DISPLAY ONLY — THE ASSESSMENT ANTICIPATES; IT DOES NOT AUTHORISE OR CONTROL TRADING"
UNVALIDATED = "NOT VALIDATED — CONTEXT ONLY (weekly/daily recognition did not pass its pre-registered test, 20 Dec 2026)"
NOT_PUBLISHED = "not published by the engine"
SNAPSHOT_SCHEMA = "market_assessment/1"
SNAPSHOT = "current.json"
PMA_SCHEMA = "market_assessment_pma/1"
PMA_FILE = "pma.json"
SHARED = ("4h", "1h", "5m")
CONTEXT = ("1w", "1d")
TF_NAME = {"1w": "Weekly", "1d": "Daily", "4h": "H4", "1h": "H1", "5m": "M5"}
MOVEMENT_KIND = "STP movement"

_STATIC = Path(__file__).resolve().parent / "static" / "assessment"
STATIC = {"assessment.js": _STATIC / "assessment.js", "assessment.css": _STATIC / "assessment.css"}


# ---- small helpers ---------------------------------------------------------------------------------------------

def _iso(t: datetime | None) -> str | None:
    return None if t is None else t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(t: Any) -> datetime | None:
    if not isinstance(t, str):
        return None
    try:
        d = datetime.fromisoformat(t.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def plain(x: Any) -> Any:
    """JSON-safe copy (dataclasses, Decimals, datetimes, tuples), values unchanged."""
    if is_dataclass(x) and not isinstance(x, type):
        return plain(asdict(x))
    if isinstance(x, dict):
        return {str(k): plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [plain(v) for v in x]
    if isinstance(x, Decimal):
        return str(x)
    if isinstance(x, datetime):
        return _iso(x)
    return x


def _json(path: Path) -> Any:
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError, OSError):
        return None


def _section(available: bool, data: Any = None, why: str | None = None, source: str | None = None) -> dict:
    return {"available": available, "data": data, "why": why, "source": source}


# ---- the engine's snapshot (shared structure, weekly/daily context, PMA) ----------------------------------------

def snapshot_path(settings: Any) -> Path:
    """<parent of dashboard.status_folder>/market_assessment/<PAIR>/current.json: the folder the engine writes
    (trading/prospective_recording.py assessment_folder; live /opt/autobot/data/market_assessment/GBPUSD)."""
    folder = getattr(getattr(settings, "market_assessment", None), "folder", None)      # tests only
    base = Path(folder) if folder else Path(settings.dashboard.status_folder).parent / "market_assessment"
    return base / settings.market.pair / SNAPSHOT


def read_snapshot(settings: Any, now: datetime) -> tuple[dict | None, dict]:
    """(snapshot or None, its freshness). Only a snapshot of this pair and schema is used; anything else is reported."""
    p = snapshot_path(settings)
    snap = _json(p)
    if snap is None:
        return None, {"published": False, "why": NOT_PUBLISHED + f" (no {p.name} in {p.parent})"}
    if not isinstance(snap, dict) or snap.get("pair") != settings.market.pair or snap.get("schema") != SNAPSHOT_SCHEMA:
        return None, {"published": False, "why": NOT_PUBLISHED + " (the file there is not a "
                                                                 f"{SNAPSHOT_SCHEMA} snapshot for this pair)"}
    at = _parse(snap.get("as_of_utc"))
    age = None if at is None else int((now - at).total_seconds() // 60)
    return snap, {"published": True, "as_of_utc": snap.get("as_of_utc"), "written_utc": snap.get("written_utc"),
                  "age_minutes": age, "producer": snap.get("producer")}


def _scale(row: dict | None) -> dict | None:
    if not isinstance(row, dict):
        return None
    keep = ("timeframe", "selected_source", "source_status", "direction", "status", "status_rule", "phase", "leg",
            "reading", "origin", "protected", "established", "observed_extreme", "extreme_known", "travelled_pips",
            "retracement_pips", "swing_high", "swing_low", "range", "price", "price_at", "price_quality",
            "relative_to_parents", "missing_rule", "defining_event", "provider_decision")
    out = {k: row.get(k) for k in keep if k in row}
    if isinstance(row.get("hourly_layer"), dict):
        out["hourly_layer"] = row["hourly_layer"]
    return out


def structure(snap: dict | None, fresh: dict) -> dict:
    """Shared H4/H1/M5 and the weekly/daily context, exactly as the snapshot holds them (the observer's assessment)."""
    st = (snap or {}).get("structure")
    if not isinstance(st, dict):
        why = fresh.get("why") if snap is None else ((snap or {}).get("structure_unavailable") or NOT_PUBLISHED
                                                     + " (the snapshot carries no structure)")
        return {"shared": _section(False, why=why), "context": _section(False, why=why), "unvalidated_label": UNVALIDATED}
    src = "engine snapshot: market_structure/htf.py FiveScaleObserver.assessment (the shared observer)"
    return {"shared": _section(True, {tf: _scale(st.get(tf)) for tf in SHARED}, source=src),
            "context": _section(True, {tf: (_scale(st.get(tf)) or {}) | {"validated": False, "label": UNVALIDATED}
                                       for tf in CONTEXT}, source=src),
            "market_intelligence": st.get("market_intelligence"),
            "unvalidated_label": UNVALIDATED}


def read_pma(settings: Any, now: datetime) -> tuple[dict | None, dict]:
    """The PMA's latest tick-level assessment (pma.json): stale when older than dashboard.status_stale_seconds (the
    status file's own rule; outside market hours no price arrives, so it goes stale and says so)."""
    p = snapshot_path(settings).with_name(PMA_FILE)
    d = _json(p)
    if not isinstance(d, dict) or d.get("pair") != settings.market.pair or d.get("schema") != PMA_SCHEMA:
        return None, {"published": False, "why": NOT_PUBLISHED + (f" (no {p.name} in {p.parent})" if d is None
                                                                  else f" (not a {PMA_SCHEMA} file for this pair)")}
    w = _parse(d.get("written_utc"))
    age = None if w is None else int((now - w).total_seconds())
    stale_after = int(getattr(getattr(settings, "dashboard", None), "status_stale_seconds", 30))
    return d, {"published": True, "written_utc": d.get("written_utc"), "age_seconds": age,
               "stale": age is None or age > stale_after, "stale_after_seconds": stale_after}


def pma(d: dict | None, fresh: dict) -> dict:
    if d is None:
        return _section(False, {"freshness": fresh}, why=fresh.get("why"))
    if not isinstance(d.get("records"), dict):
        return _section(False, {"freshness": fresh}, why=d.get("pma_unavailable") or NOT_PUBLISHED)
    return _section(True, {"freshness": fresh, "clock_utc": d.get("clock_utc"), "last_price_utc": d.get("last_price_utc"),
                           "records": d.get("records") or {}, "trades": d.get("trades") or {}},
                    source="engine pma.json: the recorder's PMA (pma/evidence.py PMA.assess) after each price event's "
                           "orders, every dashboard.status_every_seconds")


def pma_only(settings: Any, now: datetime) -> dict:
    """GET /api/assessment/pma: the PMA alone, polled at the status cadence (no other file is read)."""
    d, fresh = read_pma(settings, now)
    return {"ok": True, "as_of_utc": _iso(now), "pma": pma(d, fresh)}


# ---- anticipated movements (the planner's published file) --------------------------------------------------------

def planner_state(settings: Any) -> dict | None:
    st = _json(Path(settings.planner.folder) / settings.market.pair / "current.json")
    return st if isinstance(st, dict) and st.get("pair") == settings.market.pair else None


def anticipated(st: dict | None, readings: dict) -> dict:
    """Every live anticipated movement per direction (planner.prospective.live_from_state, read only), each with the
    PMA's reading of it when pma.json holds one."""
    if st is None:
        return _section(False, why="the planner's file (current.json) is not available")
    from planner.prospective import live_from_state
    live = live_from_state(st)
    out = {}
    for d, rs in live.items():
        out[d] = [plain(r.to_dict()) | {"pma": readings.get(r.identity) or readings.get("P:" + r.identity)}
                  for r in rs]
    return _section(True, out | {"last_analysis_utc": st.get("last_analysis_utc"), "data_fresh": st.get("data_fresh")},
                    source="planner current.json via planner.prospective.live_from_state (the record's producer)")


# ---- STP's sequential movement -----------------------------------------------------------------------------------

def zone_entry_state(settings: Any) -> dict | None:
    folder = getattr(getattr(settings, "trade_manager", None), "folder", None) or "data/trade_manager"
    st = _json(Path(folder) / settings.market.pair / "stp_zone_entry.json")
    return st if isinstance(st, dict) else None


def movement_events(settings: Any, limit: int = 30) -> list[dict]:
    """The latest "STP movement" events STP recorded (live only), newest first."""
    from dashboard.stp_trades import _lines
    path = Path(settings.records.folder) / settings.market.pair / "decisions.jsonl"
    rows = [r for r in _lines(path, '"' + MOVEMENT_KIND + '"') if r.get("kind") == MOVEMENT_KIND and not r.get("paper")]
    rows.sort(key=lambda r: r.get("time_utc") or "", reverse=True)
    return [plain(r) for r in rows[:limit]]


def sequential(settings: Any, st: dict | None, ze: dict | None) -> dict:
    on = bool(getattr(getattr(settings, "switches", None), "stp_sequential_movement", False))
    m = (ze or {}).get("movement") if isinstance(ze, dict) else None
    base = {"switch_on": on, "events": movement_events(settings)}
    if not on or not isinstance(m, dict) or not m.get("dir"):     # off: a saved movement is not STP's (not loaded)
        why = ("STP_SEQUENTIAL_MOVEMENT is off" if not on else "no active movement in STP's state file "
               "(first activation, or ended with no successor yet)")
        return _section(False, base | {"movement": None, "opposing": []}, why=why,
                        source="trade_manager stp_zone_entry.json \"movement\"")
    from stp.movement import classify
    opposing = []
    for o in (st or {}).get("opportunities") or []:
        if not isinstance(o, dict) or o.get("trade") not in ("BUY", "SELL") or o.get("trade") == m.get("dir"):
            continue
        z = o.get("entry_zone") or {}
        try:
            cls = classify(m, o["trade"], z.get("low"), z.get("high"))
        except (KeyError, TypeError, ValueError, ArithmeticError):
            cls = "unclassified (zone missing)"
        opposing.append({"id": o.get("id"), "trade": o.get("trade"), "status": o.get("status"),
                         "entry_zone": [z.get("low"), z.get("high"), z.get("class")],
                         "destination": ((o.get("destinations") or {}).get("primary") or {}).get("price"),
                         "invalidation": (o.get("invalidation") or {}).get("zone_break_close"),
                         "created_utc": o.get("created_utc"), "class": cls})
    return _section(True, base | {"movement": plain(m), "aux": plain((ze or {}).get("movement_aux")),
                                  "opposing": opposing},
                    source="STP state file \"movement\"; opposing plans from planner current.json classed by "
                           "stp.movement.classify (STP's own rule)")


# ---- news -------------------------------------------------------------------------------------------------------

class _View:
    """A read-through view of an object with some attributes replaced (nothing in the original is changed)."""

    def __init__(self, base: Any, **over: Any):
        self._base, self._over = base, over

    def __getattr__(self, name: str) -> Any:
        if name in self._over:
            return self._over[name]
        return getattr(self._base, name)


_PRIVATE = tempfile.mkdtemp(prefix="autobot-dashboard-news-")


def news_view(settings: Any) -> Any:
    """Settings whose news.folder is the dashboard's private temporary folder: the shared news reader's unmatched-
    release log (news/table.py UnmatchedLog) can only write there, never into AutoBot's news folder."""
    return _View(settings, news=_View(settings.news, folder=_PRIVATE))


def news(settings: Any, now: datetime, snap: dict | None, store: Any = None) -> dict:
    from news.context import news_context, Prices
    from news.finnhub import read_store
    cal = read_store(settings)                          # the real calendar copy, read only
    if store is None:
        from dashboard.stp import _store
        store = _store(settings)
    ctx = news_context(news_view(settings), cal, as_of=now, prices=Prices(settings, None, store))
    rec = ctx.record_field()
    reactions = (snap or {}).get("news_pma") if isinstance((snap or {}).get("news_pma"), dict) else None
    releases = []
    for r in ctx.releases:
        rid = r.forecast.release_id
        releases.append({"release_id": rid, "forecast": plain(r.forecast), "actual": plain(r.actual),
                         "price_facts": plain(r.reaction), "agreement": plain(r.agreement),
                         "pma_reaction": (reactions or {}).get(rid)})
    return _section(True, {"as_of_utc": _iso(ctx.as_of), "calendar": ctx.calendar,
                           "day_news_direction_live": rec.get("day_news_direction_live"),
                           "small_releases": ctx.small_releases, "notes": list(ctx.notes), "releases": releases,
                           "pma_reactions_published": reactions is not None,
                           "pma_reactions_why": None if reactions is not None else NOT_PUBLISHED},
                    source="news calendar copy via news.context.news_context (forecast, actual and raw price facts "
                           "kept apart; the PMA's reaction from the engine snapshot)")


# ---- production Market Intelligence (separate, labelled) ---------------------------------------------------------

def market_intelligence(settings: Any) -> dict:
    folder = getattr(getattr(settings, "market_context", None), "folder", None) or "data/market_context"
    mc = _json(Path(folder) / settings.market.pair / "current.json")
    if not isinstance(mc, dict):
        return _section(False, why="the Market Context file is not available")
    keep = {k: mc.get(k) for k in ("as_of_utc", "candle_utc", "price", "daily", "h4", "hourly", "m5")}
    return _section(True, keep, source="production Market Intelligence (market_context current.json): context, "
                                       "NOT the shared assessment")


# ---- the other pairs' market data and the portfolio profile (multi-currency specification, 24 December 2026) --------

def portfolio(settings: Any, now: datetime) -> dict:
    """The collection of the 28 pairs (prices/collector.py) and, when a portfolio profile runs, its positions, room and
    refusals (trading/portfolio_runtime.py Runtime.view). Reads two files; shows what they say and how old they are."""
    base = Path(settings.dashboard.status_folder)
    out = {}
    for name, file in (("collection", "collection.json"), ("profile", "portfolio.json")):
        d = _json(base / file)
        if not isinstance(d, dict) or d.get("schema") != 1:
            out[name] = None
            continue
        at = _parse(d.get("written_utc"))
        out[name] = d | {"age_minutes": None if at is None else int((now - at).total_seconds() // 60)}
    if out["collection"] is None and out["profile"] is None:
        return _section(False, why="no other pair is collected and no portfolio profile is running")
    return _section(True, out, source="the price service's own status and the portfolio profile's record: GBPUSD only may trade "
                                      "unless a profile says otherwise")


# ---- the overview -----------------------------------------------------------------------------------------------

def _guard(name: str, f, *a) -> dict:
    try:
        return f(*a)
    except Exception as e:                              # noqa: BLE001  one section never breaks the others
        return _section(False, why=f"{name} could not be read ({type(e).__name__})")


def overview(settings: Any, now: datetime, store: Any = None) -> dict:
    snap, fresh = read_snapshot(settings, now)
    pd, pfresh = read_pma(settings, now)
    st = planner_state(settings)
    readings = dict(pd["records"]) if pd is not None and isinstance(pd.get("records"), dict) else {}
    return {"ok": True, "label": LABEL, "pair": settings.market.pair, "as_of_utc": _iso(now), "snapshot": fresh,
            "price_scale": str(settings.market.price_scale), "unvalidated_label": UNVALIDATED,
            "pma_refresh_seconds": int(getattr(getattr(settings, "dashboard", None), "status_every_seconds", 5)),
            "structure": _guard("the structure", structure, snap, fresh),
            "pma": _guard("the PMA", pma, pd, pfresh),
            "anticipated": _guard("the anticipated movements", anticipated, st, readings),
            "stp": _guard("STP's movement", sequential, settings, st, zone_entry_state(settings)),
            "news": _guard("the news", news, settings, now, snap, store),
            "portfolio": _guard("the portfolio", portfolio, settings, now),
            "market_intelligence": _guard("Market Intelligence", market_intelligence, settings)}
