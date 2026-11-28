"""The structural coherence assessment (SCA): STRUCTURAL_COHERENCE (owner's approval of 28 November 2026; design
docs/research/phase3_structural_coherence_20261127/03_ARCHITECTURE.md, revision 2 at 1964fc2; decisions D-1 to D-17).

One check for all ten strategies, called once from trading/engine.py _place after the entry filters and before the
day's directions and the order sender. It can only REFUSE (Watch & Wait) or CONTINUE (D-16): it never admits,
authorises or bypasses anything, and every later layer (the safety rules, rule 11 included) still decides.

It adds no forecasting, threshold, direction, timer or queue. It reads only what STP has already published:
  * STP's opportunities (current.json opportunities[]: trade label, status, entry zone, invalidation.zone_break_close)
    and Phase 2's lineages and data gaps (stp.authorise.unreconciled, unchanged);
  * STP's own catch-up over the tracker's lag (stp.authorise._catch_up, unchanged), read through a pinned adapter
    (catch_up_reasons) that recognises exactly Phase 2's wording; an unrecognised line never resolves anything;
  * STP's journal (recommendations.jsonl) only to NAME S7 (a held break of an opportunity that has ended): naming only,
    never a verdict;
  * STP's NEAR (rejection.near_level_within_pips, planner.zones.interacts) and its D-20 break price.

Every live opportunity (WAITING, ACTIVE, BROKEN) is judged ON ITS OWN against the idea (R2):
  position of the entry against that opportunity's zone, in the trade's direction:
    AHEAD       the zone is more than NEAR in front of the entry
    NEAR_AHEAD  the zone is within NEAR in front
    AT          inside the zone, or past its far edge but short of its own zone-break price
    PAST        at or beyond the opportunity's own invalidation.zone_break_close (R1; for an agreeing opportunity,
                whose break price lies behind the trade, the far edge plus planner.break_beyond_pips, STP's own D-20
                distance: it only names S1 and changes no verdict)
  its finding:
    S1  AT a live (WAITING/ACTIVE) agreeing opportunity
    S3  a live opposing opportunity NEAR_AHEAD (recorded, permits: D-8)
    S4  (a) AT a live opposing opportunity this trade's evidence does not resolve; (b) PAST an opposing opportunity STP
        holds ACTIVE with no D-20 break; (c) AT or PAST an agreeing opportunity STP holds BROKEN (or whose break the
        catch-up reports on complete data); (d) any of these where the resolving evidence is unreconciled or
        incomplete: "resolution unverifiable" (R3, D-14)
    S5  resolves ONE opposing opportunity O that would give S4(a)/(b): a reversal-family idea whose own rejection candle
        reached O's zone AND a live agreeing opportunity whose zone DIRECTLY overlaps O's (PD-2 strict overlap; an edge
        only, or a chain through a third zone, is no pair) and was reached by the same candle; neither unreconciled
    S6  AT or PAST an opposing opportunity STP has BROKEN (its own D-20, in the trade's direction), or whose break the
        catch-up reports on complete data, with reconciled evidence; resolves that opportunity only
    S7  naming only: AT or PAST an ENDED opposing opportunity whose break in the trade's direction STP held, with no
        later live opportunity on an overlapping zone
The verdict is Watch & Wait if ANY opportunity's finding is S4; the reported state is the highest finding in
S4 > S3 > S5 > S6 > S7 > S1, else S2 (neutral). Ended opportunities are never barriers and never resolve one (D-17).
STP unavailable (the gate's own checks, with its own settings and words; R5, D-9): UNKNOWN, permitted, never S2.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

S1, S2, S3, S4, S5, S6, S7, UNKNOWN = "S1", "S2", "S3", "S4", "S5", "S6", "S7", "UNKNOWN"
NAMES = {S1: "aligned", S2: "neutral", S3: "approaching opposing", S4: "within unresolved opposing",
         S5: "confirmed rejection", S6: "confirmed breakout", S7: "confirmed continuation", UNKNOWN: "structure unknown"}
PRECEDENCE = (S4, S3, S5, S6, S7, S1)
PERMIT, WATCH_AND_WAIT = "permit", "watch and wait"
AHEAD, NEAR_AHEAD, AT, PAST = "AHEAD", "NEAR_AHEAD", "AT", "PAST"
LIVE = ("WAITING", "ACTIVE", "BROKEN")
UNBROKEN = ("WAITING", "ACTIVE")
# The reversal family (D-5 C-1): the strategies whose own confirmation is a rejection
REVERSAL_FAMILY = ("Bollinger bounce", "Bollinger bounce 5m", "level reversal", "session sweep",
                   "New York open reversal", "range trade")
REFUSED = "structure refused"                       # journal kinds (trading/engine.py)
ASSESSED = "structure assessed"
UNKNOWN_KIND = "structure unknown"
RESULT = "structure: watch and wait"                # the order result of a Watch & Wait refusal


def switched_on(settings: Any) -> bool:
    """STRUCTURAL_COHERENCE (off if left out: D-10)."""
    return bool(getattr(getattr(settings, "switches", None), "structural_coherence", False))


# ---- the pinned adapter over Phase 2's catch-up reasons (R3, TS-27) -------------------------------------------------
# stp/authorise.py _catch_up returns text. These are its four reason forms, word for word (695cfed). Only ZONE_BREAK
# can ever contribute to a resolution, and only when no PD-5 line and no unrecognised line came with it.

ZONE_BREAK = re.compile(r"^the .+ hourly candle closed at -?[0-9.]+, at or (above|below) the zone break -?[0-9.]+, "
                        r"after the tracker's last re-plan$")
MISSING_FIVE = re.compile(r"^IG's 5-minute candle for .+ is not stored yet, after the tracker's last step: the "
                          r"opportunity's state cannot be checked until it is \(PD-5\)$")
DESTINATION = re.compile(r"^the primary destination -?[0-9.]+ was reached by .+, after the tracker's last step: the "
                         r"opportunity has ended$")
STRUCTURE_BREAK = re.compile(r"^the .+ 4-hour candle closed at -?[0-9.]+, at or (above|below) the structure break "
                             r"-?[0-9.]+, after the tracker's last check$")


@dataclass
class CatchUp:
    zone_break: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)          # PD-5: the state cannot be checked
    known: list[str] = field(default_factory=list)            # destination / structure break: recognised, never resolving
    unrecognised: list[str] = field(default_factory=list)     # never resolving; makes a pending break unverifiable

    @property
    def complete_break(self) -> bool:
        """A pending D-20 break on complete data: the zone-break line with no PD-5 line and nothing unrecognised."""
        return bool(self.zone_break) and not self.missing and not self.unrecognised

    @property
    def incomplete(self) -> list[str]:
        return self.missing + [f"unrecognised STP catch-up reason (not treated as evidence): {x}" for x in self.unrecognised]


def catch_up_reasons(lines: Iterable[str]) -> CatchUp:
    out = CatchUp()
    for x in lines:
        if ZONE_BREAK.match(x):
            out.zone_break.append(x)
        elif MISSING_FIVE.match(x):
            out.missing.append(x)
        elif DESTINATION.match(x) or STRUCTURE_BREAK.match(x):
            out.known.append(x)
        else:
            out.unrecognised.append(x)
    return out


# ---- availability: the gate's own steps 1-2, same settings, same words (R5, TS-30) ----------------------------------

def unavailable(settings: Any, store: Any, state: dict | None, now: datetime, tick: Any = None) -> str | None:
    """Why STP gives no verdict to read now (None: available). The same checks and texts as stp.authorise.authorise
    steps 1-2, except ONE_SIGNAL_ONE_TRADE, which is about duplicates, not structure."""
    from datetime import timedelta
    from prices.model import parse_iso
    sw = settings.switches
    limit = timedelta(minutes=int(settings.analyser.out_of_date_after_minutes))
    if not (getattr(sw, "stp_opportunities", False) and getattr(sw, "stp_bidirectional", False)):
        return "STP's opportunities need STP_OPPORTUNITIES and STP_BIDIRECTIONAL on (OD-24, OD-29)"
    if not state or not isinstance(state.get("opportunities"), list) or not state.get("written_utc"):
        return "STP not current: its opportunities file is missing or unreadable"
    try:
        age = now - parse_iso(state["written_utc"])
    except (TypeError, ValueError):
        return "STP not current: its opportunities file is missing or unreadable"
    if age > limit:
        return (f"STP not current: its tracker last ran {int(age.total_seconds() // 60)} minutes ago "
                f"(more than {limit.seconds // 60})")
    if state.get("current") is not True:
        why = "; ".join(state.get("not_current_reasons") or []) or (
            "its data is not fresh" if state.get("data_fresh") is False else "it is not marked current")
        return f"STP not current: the tracker's last run says {why}"
    if tick is not None:
        if now - tick.time > limit:
            return f"stale price: the live price is from {tick.time:%H:%M:%S} UTC"
    else:
        from analyser.indicators import last_candles
        last = last_candles(store, "5m", now, 1)
        if not last or now - last[-1].end > limit:
            return "stale price: no 5-minute candle within the freshness limit"
    return None


# ---- S7 naming: STP's own record of held breaks (read only) --------------------------------------------------------

class HeldBreaks:
    """STP's journal (planner.folder/<PAIR>/recommendations.jsonl), read only and incrementally: for each opportunity
    that ended "confirmed break held", its trade, zone and ending time. Used ONLY to name S7."""

    def __init__(self, settings: Any):
        self.path = Path(settings.planner.folder) / settings.market.pair / "recommendations.jsonl"
        self._pos, self._zone, self._trade, self._held = 0, {}, {}, []

    def _read(self) -> None:
        try:
            size = self.path.stat().st_size
        except OSError:
            return
        if size < self._pos:                         # rewritten: read again from the start
            self._pos, self._zone, self._trade, self._held = 0, {}, {}, []
        if size == self._pos:
            return
        with self.path.open("rb") as f:
            f.seek(self._pos)
            data = f.read()
        end = data.rfind(b"\n") + 1                  # only whole lines (a line being written is read next time)
        for raw in data[:end].splitlines():
            try:
                r = json.loads(raw)
            except ValueError:
                continue
            i = r.get("id")
            if not i:
                continue
            z = ((r.get("plan") or {}).get("zone") or {})
            if z.get("low") is not None and z.get("high") is not None:
                self._zone[i] = (Decimal(str(z["low"])), Decimal(str(z["high"])))
            if (r.get("plan") or {}).get("trade"):
                self._trade[i] = r["plan"]["trade"]
            if r.get("event") == "invalidated" and "confirmed break held" in (r.get("why") or ""):
                self._held.append((r["time_utc"], i))
        self._pos += end

    def at(self, now: datetime) -> list[dict]:
        from prices.model import parse_iso
        self._read()
        out = []
        for t, i in self._held:
            if parse_iso(t) <= now and i in self._zone and i in self._trade:
                out.append({"id": i, "trade": self._trade[i], "zone": self._zone[i], "ended_utc": t})
        return out


# ---- the assessment -------------------------------------------------------------------------------------------------

@dataclass
class Finding:
    opportunity: str
    trade: str
    status: str
    zone: tuple[str, str]
    position: str
    state: str | None = None
    form: str | None = None                        # S4: a, b, c or d
    why: str = ""
    unverifiable: list[str] = field(default_factory=list)
    pair: str | None = None                        # S5: the agreeing opportunity of the contested pair

    def as_dict(self) -> dict:
        return {"opportunity": self.opportunity, "trade": self.trade, "status": self.status,
                "zone": list(self.zone), "position": self.position, "state": self.state, "form": self.form,
                "why": self.why, "unverifiable": list(self.unverifiable), "pair": self.pair}


@dataclass
class Assessment:
    state: str
    verdict: str
    findings: list[Finding] = field(default_factory=list)
    why: str = ""
    unknown: str | None = None                     # UNKNOWN: why STP is unavailable (the gate's words)
    written_utc: str | None = None                 # the STP file the assessment read
    opposite_open: list[dict] = field(default_factory=list)

    @property
    def refused(self) -> bool:
        return self.verdict == WATCH_AND_WAIT

    @property
    def unverifiable(self) -> bool:
        return any(f.state == S4 and f.form == "d" for f in self.findings)

    @property
    def deciding(self) -> Finding | None:
        for s in PRECEDENCE:
            for f in self.findings:
                if f.state == s:
                    return f
        return None

    def step(self) -> str:
        """The idea's one structure step line (kept apart from the order's result: R4)."""
        if self.state == UNKNOWN:
            return f"structure: unknown (STP unavailable: {self.unknown}), permitted"
        f = self.deciding
        head = f"structure: {self.state} {NAMES[self.state]}"
        if self.unverifiable:
            head += " (resolution unverifiable: data gap)"
        tail = f" ({f.opportunity}: {f.why})" if f is not None else " (no STP opportunity in a conflicting position)"
        return head + tail + (", watch and wait" if self.refused else ", permit")

    def record(self) -> dict:
        return {"state": self.state, "state_name": NAMES[self.state], "verdict": self.verdict, "why": self.why,
                "unknown": self.unknown, "unverifiable": self.unverifiable, "stp_written_utc": self.written_utc,
                "findings": [f.as_dict() for f in self.findings if f.state is not None],
                "opposite_open": list(self.opposite_open)}


def _d(x: Any) -> Decimal:
    return Decimal(str(x))


def _zone(o: dict) -> tuple[Decimal, Decimal]:
    z = o["entry_zone"]
    return _d(z["low"]), _d(z["high"])


def overlaps(a: tuple[Decimal, Decimal], b: tuple[Decimal, Decimal]) -> bool:
    """PD-2 strict overlap; zones that only share an edge do not overlap (PD-3)."""
    return a[0] < b[1] and b[0] < a[1]


def position(settings: Any, buy: bool, entry: Decimal, zone: tuple[Decimal, Decimal], break_price: Decimal | None,
             ) -> str:
    """The entry's position against one zone, in the trade's direction. `break_price`: the opportunity's own
    zone-break price in the trade's direction (opposing: invalidation.zone_break_close); None: the far edge plus
    planner.break_beyond_pips (STP's D-20 distance)."""
    from planner.measure import ppp
    lo, hi = zone
    near = _d(settings.rejection.near_level_within_pips) * ppp(settings)
    ahead = (lo - entry) if buy else (entry - hi)
    if ahead > near:
        return AHEAD
    if ahead > 0:
        return NEAR_AHEAD
    far = hi if buy else lo
    if ((entry - far) if buy else (far - entry)) <= 0:
        return AT
    if break_price is None:
        beyond = _d(settings.planner.break_beyond_pips) * ppp(settings)
        break_price = far + beyond if buy else far - beyond
    return PAST if ((entry >= break_price) if buy else (entry <= break_price)) else AT


def _opposing_break_price(o: dict) -> Decimal | None:
    zb = (o.get("invalidation") or {}).get("zone_break_close")
    return None if zb is None else _d(zb)


def rejection_candle(store: Any, idea: Any, partial: Any = None) -> Any:
    """The idea's own rejection candle (context["rejection_candle"]), from the store or the forming candle."""
    from datetime import timedelta
    from prices.model import parse_iso
    text = (getattr(idea, "context", None) or {}).get("rejection_candle")
    if not text:
        return None
    try:
        start = parse_iso(text)
    except (TypeError, ValueError):
        return None
    got = [c for c in store.read_range("5m", start, start + timedelta(minutes=5)) if c.start == start]
    if got:
        return got[0]
    if partial is not None and partial.start == start:
        return partial
    return None


def assess(settings: Any, store: Any, idea: Any, state: dict | None, now: datetime, partial: Any = None,
           tick: Any = None, held: list[dict] | None = None, opposite_open: list[dict] | None = None) -> Assessment:
    """The SCA for one idea at `now`, from STP's file as it stands (`state`). Pure apart from reading the store."""
    from planner.zones import interacts
    from stp.authorise import _catch_up, unreconciled
    opp_open = list(opposite_open or [])
    why_unknown = unavailable(settings, store, state, now, tick)
    if why_unknown is not None:
        return Assessment(UNKNOWN, PERMIT, [], f"STP unavailable: {why_unknown}", why_unknown,
                          (state or {}).get("written_utc") if isinstance(state, dict) else None, opp_open)
    buy = idea.direction == "buy"
    want = "BUY" if buy else "SELL"
    entry = _d(idea.entry_price)
    rc = rejection_candle(store, idea, partial)
    reversal = idea.strategy in REVERSAL_FAMILY
    live = sorted((o for o in state["opportunities"] if o.get("status") in LIVE and o.get("entry_zone")
                   and o.get("trade") in ("BUY", "SELL")), key=lambda o: str(o.get("id")))
    info = {}
    for o in live:
        z = _zone(o)
        cu = catch_up_reasons(_catch_up(settings, store, state, o, now, partial, tick))
        info[o["id"]] = {"zone": z, "unrec": unreconciled(state, o), "cu": cu,
                         "reached": rc is not None and interacts(settings, rc, z[0], z[1], from_below=not buy)}
    findings: list[Finding] = []
    for o in live:
        x = info[o["id"]]
        z, unrec, cu = x["zone"], x["unrec"], x["cu"]
        opposing = o["trade"] != want
        status = o["status"]
        pos = position(settings, buy, entry, z, _opposing_break_price(o) if opposing else None)
        f = Finding(o["id"], o["trade"], status, (format(z[0], "f"), format(z[1], "f")), pos)
        if opposing:
            broken = status == "BROKEN"
            pending = status in UNBROKEN and bool(cu.zone_break)
            if pos in (AT, PAST) and (broken or (pending and cu.complete_break)):
                if unrec or cu.incomplete:                 # D-14: never resolved on unreconciled or incomplete evidence
                    f.state, f.form, f.unverifiable = S4, "d", list(unrec) + cu.incomplete
                    f.why = "STP's break of this opposing zone cannot be relied on: its evidence is unreconciled"
                else:
                    f.state = S6
                    f.why = ("STP broke this opposing zone in the trade's direction (D-20)" if broken else
                             "an hourly close beyond its zone break, after the tracker's last re-plan (STP's D-20, "
                             "on complete data)")
            elif status in UNBROKEN and (pos == AT or (pos == PAST and status == "ACTIVE")):
                f.state, f.form = S4, ("a" if pos == AT else "b")
                f.why = ("the entry is at this live opposing zone, unresolved" if pos == AT else
                         "the entry is beyond this opposing zone's break price, which STP holds in Watch & Wait with "
                         "no D-20 break")
                blocked = list(unrec) + cu.incomplete
                if reversal and x["reached"]:
                    pairs = [a for a in live if a["trade"] == want and a["status"] in UNBROKEN
                             and overlaps(info[a["id"]]["zone"], z) and info[a["id"]]["reached"]]
                    # review R3: an agreeing opportunity STP's own D-20 has broken against the trade (a pending break
                    # the catch-up reports) is no longer a live agreeing place and never resolves an opposing barrier
                    good = [a for a in pairs if not info[a["id"]]["unrec"] and not info[a["id"]]["cu"].incomplete
                            and not info[a["id"]]["cu"].zone_break]
                    if pairs and not blocked and good:
                        f.state, f.form, f.pair = S5, None, good[0]["id"]
                        f.why = (f"contested zone: the strategy's own rejection candle reached this opposing zone and "
                                 f"the directly overlapping live agreeing opportunity {good[0]['id']}")
                    elif pairs:
                        blocked += [f"{a['id']}: {w}" for a in pairs
                                    for w in info[a["id"]]["unrec"] + info[a["id"]]["cu"].incomplete]
                if f.state == S4 and blocked:
                    f.form, f.unverifiable = "d", blocked
                    f.why += "; its resolution cannot be verified (data gap)"
            elif status in UNBROKEN and pos == NEAR_AHEAD:
                f.state, f.why = S3, "a live opposing zone within NEAR ahead of the entry"
        else:
            broken_against = status == "BROKEN" or (status in UNBROKEN and cu.complete_break)
            # review R1 (D-14): zone-break evidence against the trade that cannot be verified (a PD-5 missing candle
            # or an unrecognised reason came with it) is an unverifiable conflict, never alignment; missing data
            # without any zone-break evidence changes nothing
            unverified_break = status in UNBROKEN and bool(cu.zone_break) and not cu.complete_break
            if broken_against and pos in (AT, PAST):
                f.state, f.form = S4, "c"
                f.why = "STP has broken this agreeing zone against the trade (live break window)"
            elif unverified_break and pos in (AT, PAST):
                f.state, f.form, f.unverifiable = S4, "d", cu.incomplete
                f.why = ("an hourly close beyond this agreeing zone's break, against the trade, after the tracker's "
                         "last re-plan, on evidence that cannot be verified (data gap)")
            elif status in UNBROKEN and pos == AT:
                f.state, f.why = S1, "the entry is at this live agreeing zone"
        findings.append(f)
    for h in sorted(held or [], key=lambda h: h["id"]):            # S7: naming only
        if h["trade"] == want or any(o["id"] == h["id"] for o in live):
            continue
        z = h["zone"]
        pos = position(settings, buy, entry, z, None)
        if pos not in (AT, PAST):
            continue
        later = [o for o in live if overlaps(info[o["id"]]["zone"], z)
                 and str(o.get("created_utc") or "") > str(h["ended_utc"])]
        if not later:
            findings.append(Finding(h["id"], h["trade"], "INVALIDATED", (format(z[0], "f"), format(z[1], "f")), pos,
                                    S7, None, "STP's break of this ended opposing zone was held (naming only)"))
    got = {f.state for f in findings if f.state}
    st = next((s for s in PRECEDENCE if s in got), S2)
    verdict = WATCH_AND_WAIT if S4 in got else PERMIT
    blocking = [f for f in findings if f.state == S4]
    why = ("; ".join(f"{f.opportunity} S4({f.form}): {f.why}" for f in blocking) if blocking else
           (f"{st} {NAMES[st]}" if st != S2 else "S2 neutral: no live STP opportunity in a conflicting position"))
    return Assessment(st, verdict, findings, why, None, state.get("written_utc"), opp_open)
