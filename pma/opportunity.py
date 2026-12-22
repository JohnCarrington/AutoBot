"""The structural opportunity assessment, RECORD ONLY (owner, 21 December 2026, proposal 1377a18 O1: "Record only first
at 0.5, Major zones only, all strategies"; STRUCTURAL_OPPORTUNITY_RECORD).

A COMPOSITION, not an analyser: it calculates no level, zone, swing or structure. For one idea or trade (direction, the
strategy's OWN entry, stop and target) it reads what Market Intelligence, STP and the PMA already publish:
  * Market Intelligence's barrier map (analyser.context.Barrier; the owner: MAJOR zones only) - the first Major zone
    strictly ahead of the entry is the OBSTACLE;
  * the PMA's interpreted movement (the reading of pma/direction.py, given by the recorder): its category and
    relations to the hourly and 4-hour;
  * for information only (not decided by the owner, never used in the reward): a Major zone CONTAINING the entry (its
    far edge), the opposing structure's protected levels (the hourly classifier's boundary, the 4-hour invalidation),
    the Market Intelligence journey's destination, and the STP plan the idea belongs to (its destination).
AVAILABLE REWARD = the entry to the obstacle's near edge, or the strategy's own target when that is nearer (no Major
zone ahead: the own target; no target either: unknown). RISK = the strategy's own stop. R:R by the planner's existing
formula (reward / risk, rounded to 0.1). `below_reference` says whether it is under the owner's reference minimum
(0.5). RECORDED ONLY: nothing reads it to admit, refuse, size or exit (no O2 until the owner decides it).
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

SCHEMA = "structural_opportunity/1"
REFERENCE_MIN_RR = Decimal("0.5")                  # the owner's reference minimum (21 December 2026), recorded only
MAJOR = "Major"


def _d(x: Any) -> Decimal | None:
    if x is None:
        return None
    try:
        return Decimal(str(x))
    except (InvalidOperation, ValueError):
        return None


def _rr(reward: Decimal | None, risk: Decimal | None) -> Decimal | None:
    if reward is None or risk is None or risk <= 0:
        return None
    return (reward / risk).quantize(Decimal("0.1"))


def _zone(b: Any) -> dict:
    return {"low": str(b.low), "high": str(b.high), "class": b.klass, "reference": b.reference}


def assess(direction: str, entry: Any, stop: Any, target: Any, mi: Any, reading: dict | None = None,
           stp_destination: Any = None, ppp: Any = None, range_dest: dict | None = None) -> dict:
    """`direction` buy/sell; `entry` the price; `stop` and `target` PRICES (None: unknown). `mi` the Market Context the
    idea was made with; `reading` the PMA directional assessment; `stp_destination` the STP plan's primary destination
    when the idea belongs to one; `range_dest` the range rotation's destination (pma/direction.py range_destination),
    information only. Distances are reported in pips when `ppp` (points per pip) is given."""
    up = direction in ("buy", "up", "BUY")
    e, s, tg = _d(entry), _d(stop), _d(target)
    unit = _d(ppp) or Decimal(1)
    pips = (lambda x: None if x is None else str((x / unit).quantize(Decimal("0.1"))))
    out: dict = {"schema": SCHEMA, "direction": "buy" if up else "sell", "entry": None if e is None else str(e),
                 "recorded_only": True, "reference_min_rr": str(REFERENCE_MIN_RR)}
    if e is None:
        return out | {"available_rr": None, "why": "no entry price"}
    risk = None if s is None else abs(e - s)
    own_reward = None if tg is None else abs(tg - e)
    exact = lambda x: None if x is None else str(x / unit)
    out |= {"risk_pips": pips(risk), "own_target_pips": pips(own_reward),
            "risk_pips_exact": exact(risk), "own_target_pips_exact": exact(own_reward)}
    bars = tuple(getattr(mi, "barriers", ()) or ())
    major = [b for b in bars if getattr(b, "klass", None) == MAJOR]
    ahead = sorted((b for b in major if (b.low > e if up else b.high < e)),
                   key=lambda b: (b.low - e) if up else (e - b.high))
    containing = [b for b in major if b.low <= e <= b.high]
    obstacle = ahead[0] if ahead else None
    room = None if obstacle is None else ((obstacle.low - e) if up else (e - obstacle.high))
    if room is not None and own_reward is not None:
        if room < own_reward:
            reward, by = room, "the first Major zone ahead"
        else:
            reward, by = own_reward, "the strategy's own target"
    elif room is not None:
        reward, by = room, "the first Major zone ahead"
    else:
        reward, by = own_reward, ("the strategy's own target (no Major zone ahead)" if own_reward is not None else None)
    rr = _rr(reward, risk)
    out |= {"obstacle": None if obstacle is None else _zone(obstacle), "room_pips": pips(room), "room_pips_exact": exact(room),
            "available_reward_pips": pips(reward), "reward_to": by, "available_rr": None if rr is None else str(rr),
            "below_reference": None if rr is None else reward < risk * REFERENCE_MIN_RR,
            "own_target_beyond_obstacle": None if room is None or own_reward is None else own_reward > room}
    # ---- information only (not decided: never used in the reward) ----
    info: dict = {}
    if containing:
        c = containing[0]
        far = (c.high - e) if up else (e - c.low)
        info["containing_zone"] = _zone(c) | {"far_edge_pips": pips(far),
                                              "rr_to_far_edge": None if _rr(far, risk) is None else str(_rr(far, risk))}
    prot = []
    h = getattr(mi, "hourly", None)
    hb, ht = _d(getattr(h, "boundary", None)), getattr(h, "trend", None) or getattr(h, "direction", None)
    if hb is not None and ht in ("up", "down") and (ht == "down") == up and ((hb > e) if up else (hb < e)):
        prot.append({"level": str(hb), "source": f"hourly {ht} trend's protecting level (the hourly classifier)",
                     "pips": pips(abs(hb - e)), "pips_exact": exact(abs(hb - e))})
    h4 = getattr(mi, "h4", None)
    inv = _d(getattr(h4, "invalidation", None))
    h4d = {"BEARISH": "down", "BULLISH": "up"}.get(getattr(h4, "direction", None))
    if inv is not None and h4d is not None and (h4d == "down") == up and ((inv > e) if up else (inv < e)):
        prot.append({"level": str(inv), "source": "4-hour invalidation (Market Intelligence)",
                     "pips": pips(abs(inv - e)), "pips_exact": exact(abs(inv - e))})
    if prot:
        info["opposing_protected_levels"] = prot
    j = getattr(mi, "journey", None)
    jd = getattr(j, "destination", None)
    if jd is not None:
        info["journey"] = {"direction": j.direction, "status": j.status, "destination": jd.text(),
                           "with_the_idea": (j.direction == "up") == up}
    sd = _d(stp_destination)
    if sd is not None:
        info["stp_destination"] = {"price": str(sd), "pips": pips(abs(sd - e)),
                                   "ahead": (sd > e) if up else (sd < e)}
    if range_dest:                                      # R2: the range rotation's destination (the opposite edge)
        room = _d(range_dest.get("room_pips"))
        info["range_destination"] = dict(range_dest) | {
            "rr_to_destination": None if room is None or risk is None or not risk
            else str(_rr(room * unit, risk))}
    if reading:
        m = reading.get("materialising") or {}
        info["movement"] = {k: m.get(k) for k in ("direction", "confirmation", "category", "relation_to_hourly",
                                                  "relation_to_prevailing")}
    out["information"] = info
    return out


def available(a: dict) -> dict:
    """Decision B (owner, 22 December 2026: the structural opportunity assessment made operational): the reward the
    structure leaves the idea, from an assess() result: the NEAREST of the first Major zone ahead, the range rotation's
    destination edge (Major or not), a level the opposing trend protects, and the strategy's own target; against the
    strategy's own stop. {reward_pips, reward_to, risk_pips, rr, below_reference}; rr None when the stop is unknown."""
    info = a.get("information") or {}
    cands: list[tuple[Decimal, str]] = []
    ob = a.get("obstacle")
    if ob and a.get("room_pips") is not None:
        cands.append((Decimal(a.get("room_pips_exact") or a["room_pips"]), f"the Major zone {ob['low']}-{ob['high']} ({ob.get('reference')})"))
    rd = info.get("range_destination")
    if rd and rd.get("room_pips") is not None:
        cands.append((Decimal(rd.get("room_pips_exact") or rd["room_pips"]), f"the range {rd['destination_edge']} {rd['destination']}"))
    for p in info.get("opposing_protected_levels") or ():
        if p.get("pips") is not None:
            cands.append((Decimal(p.get("pips_exact") or p["pips"]), f"{p['source']} {p['level']}"))
    if a.get("own_target_pips") is not None:
        cands.append((Decimal(a.get("own_target_pips_exact") or a["own_target_pips"]), "the strategy's own target"))
    risk = None if a.get("risk_pips") is None else Decimal(a.get("risk_pips_exact") or a["risk_pips"])
    if not cands:
        return {"reward_pips": None, "reward_to": None, "risk_pips": a.get("risk_pips"), "rr": None,
                "below_reference": None}
    reward, to = min(cands, key=lambda x: x[0])
    rr = _rr(reward, risk)
    return {"reward_pips": str(reward), "reward_to": to, "risk_pips": a.get("risk_pips"),
            "rr": None if rr is None else str(rr),
            # The display ratio is rounded; the admission threshold must not be.
            "below_reference": None if rr is None else reward < risk * REFERENCE_MIN_RR}
