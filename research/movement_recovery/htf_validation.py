"""Weekly-vs-weekly and daily-vs-daily recognition scoring (pre-registered: PREREGISTRATION_HTF_VALIDATION.md).

Research only; reads the server's candle store read only. No trade, no P&L, no tuning: every number comes from the
existing settings or the pre-registration. The selected 1w/1d readings come from the shared assessment
(htf_context.SharedContext providers, fed through the broker feed at each candle's availability time). Comparators,
used ONLY here for scoring (they never drive the shared assessment):
  B1  Build 1's 19 Dec definitions: 1d planner.structure sequence over the last indicators.history_candles daily
      candles, the leg kept through mixed and invalidated at the planner structure's own first `broken`;
      1w Williams W1 (swing_ledger) + P-B12 sequence, no break event, leg kept through mixed.
  C1  the native C1 campaign direction on the same candles (recognition_context.EvidenceEngine).
References (retrospective, never an input), per the pre-registration:
  1d  planner.structure.swings (approved daily rule 3/110/6) over all stored daily candles, in hindsight,
      alternated (consecutive same-kind swings: the more extreme kept, the earlier on a tie).
  1w  NO approved weekly swing rule exists: Williams W1 weekly formations (swing_ledger) in hindsight, alternated the
      same way. Not independent of S/B1 (they read the same W1 family): disclosed, not repaired.

  python htf_validation.py OUT_DIR [--debug]   (--debug: harness check on already-used periods only)
"""
from __future__ import annotations

import json
import statistics as stx
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adapters as A  # noqa: E402
import htf_context as H  # noqa: E402
from movement import MovementContext, Reference, Structure  # noqa: E402
from swing_ledger import Bar as LBar, SwingLedger  # noqa: E402

from planner.structure import structure as p_structure, swings as p_swings  # noqa: E402
from prices.calendar import MarketHours  # noqa: E402

UTC = timezone.utc
T = lambda *a: datetime(*a, tzinfo=UTC)  # noqa: E731
BLOCKS = {
    "1d": [("D-A", T(2026, 3, 2), T(2026, 6, 29)), ("D-B", T(2026, 6, 29), T(2026, 10, 30, 22))],
    "1w": [("W-A", T(2023, 1, 1), T(2023, 12, 31)), ("W-B", T(2026, 3, 1), T(2026, 10, 30, 22))],
}
HISTORY_END = T(2026, 12, 19)


# ---- readings ------------------------------------------------------------------------------------------------------

class Timeline:
    """Changes of one reading: [(t, value, price at t)]; value up / down / unresolved."""

    def __init__(self):
        self.ch = []

    def put(self, t, v, price):
        if not self.ch or self.ch[-1][1] != v:
            self.ch.append((t, v, price))

    def at(self, t):
        v = "unresolved"
        for ct, cv, _ in self.ch:
            if ct <= t:
                v = cv
            else:
                break
        return v


def readings(s):
    """S, B1 and C1 readings for 1w and 1d from the whole stored weekly/daily history, at availability time."""
    ob = H.FiveScaleObserver(s, H.open_store(), [], [])
    st = ob.store
    cs = st.read_range("1w", T(2000, 1, 1), HISTORY_END) + st.read_range("1d", T(2000, 1, 1), HISTORY_END)
    m5_starts = [c.start for c in st.read_range("5m", T(2026, 10, 1), HISTORY_END)]
    pts = sorted(((H.available_at(s, c, m5_starts), 0 if c.timeframe == "1w" else 1, c) for c in cs),
                 key=lambda x: (x[0], x[1]))
    side = s.chart.price
    tl = {(tf, m): Timeline() for tf in ("1w", "1d") for m in ("S", "B1", "C1")}
    # B1 comparators: the foundation frame fed by Build 1's definitions
    b1 = MovementContext(Decimal(s.market.points_per_pip), side, timeframes=("1w", "1d"))
    ledger = SwingLedger("1w")
    daily: list = []
    last_break = None
    hist = s.indicators.history_candles
    candles = {"1w": [], "1d": []}
    for t, _, c in pts:
        tf = c.timeframe
        candles[tf].append(c)
        close = getattr(c, f"{side}_close")
        ob._candle(c, t, "validation")
        d = ob.rc.providers[tf].last
        tl[(tf, "S")].put(t, d.direction, close)
        camp = ob.rc.engines[tf].campaign
        tl[(tf, "C1")].put(t, "unresolved" if camp is None else camp.direction.lower(), close)
        if tf == "1d":
            daily.append(c)
            cs_ = daily[-hist:]
            found = p_swings(s, cs_, "1d")
            ps = p_structure(s, cs_, "1d", found)
            hs, ls = ps.highs, ps.lows
            b = None if ps.broken is None else (ps.broken[0], ps.broken[2].candle_utc)
            first = b is not None and b != last_break
            last_break = b
            R = lambda sw, src: Reference(sw.price, sw.known_utc, src, sw.candle_utc)  # noqa: E731
            if ps.sequence in ("up", "down") and len(hs) >= 2 and len(ls) >= 2:
                o, p = (ls[0], ls[-1]) if ps.sequence == "up" else (hs[0], hs[-1])
                fact = Structure("1d", t, ps.sequence, "B1 1d", R(o, "o"), R(p, "p"), invalidates_previous=first)
            else:
                fact = Structure("1d", t, "mixed" if len(hs) >= 2 and len(ls) >= 2 else "unknown", "B1 1d")
        else:
            ledger.update(LBar(c.end, getattr(c, f"{side}_high"), getattr(c, f"{side}_low"), t))
            refs = sorted((p.ref for p in ledger.references_asof(t)), key=lambda r: r.formation)
            known = {p.ref.id: p.known_at for p in ledger.history if p.rank == 1}
            hs = [r for r in refs if r.side == "high"][-2:]
            ls = [r for r in refs if r.side == "low"][-2:]
            R = lambda r: Reference(r.price, known[r.id], "w1", None)  # noqa: E731
            if len(hs) == 2 == len(ls) and hs[1].price > hs[0].price and ls[1].price > ls[0].price:
                fact = Structure("1w", t, "up", "B1 1w", R(ls[0]), R(ls[1]))
            elif len(hs) == 2 == len(ls) and hs[1].price < hs[0].price and ls[1].price < ls[0].price:
                fact = Structure("1w", t, "down", "B1 1w", R(hs[0]), R(hs[1]))
            else:
                fact = Structure("1w", t, "mixed" if len(hs) == 2 == len(ls) else "unknown", "B1 1w")
        b1.structure(fact)
        leg = b1.frames[tf].leg
        tl[(tf, "B1")].put(t, "unresolved" if leg is None or leg.invalidated else leg.direction, close)
    return tl, candles, ob


# ---- references ----------------------------------------------------------------------------------------------------

def alternate(sw):
    """[(kind, price, pivot_end)] in time order -> alternating zigzag (more extreme kept; earlier on a tie)."""
    out = []
    for k, p, t in sw:
        if out and out[-1][0] == k:
            if (k == "high" and p > out[-1][1]) or (k == "low" and p < out[-1][1]):
                out[-1] = (k, p, t)
            continue
        out.append((k, p, t))
    return out


def reference_legs(s, tf, cs):
    side = s.chart.price
    if tf == "1d":
        end_of = {c.start: c.end for c in cs}
        sw = [(x.kind, x.price, end_of[x.candle_utc]) for x in p_swings(s, cs, "1d")]
    else:
        lg = SwingLedger("1w")
        for c in cs:
            lg.update(LBar(c.end, getattr(c, f"{side}_high"), getattr(c, f"{side}_low"), c.end))
        sw = sorted(((p.ref.side, p.ref.price, p.ref.formation) for p in lg.history if p.rank == 1),
                    key=lambda x: (x[2], x[0]))
    z = alternate(sw)
    return [dict(direction="up" if a[0] == "low" else "down", start=a[2], end=b[2], origin=a[1], target=b[1])
            for a, b in zip(z, z[1:])]


# ---- measures ------------------------------------------------------------------------------------------------------

class Minutes:
    def __init__(self, s):
        self.h = MarketHours(s.market_hours)
        self.cache = {}

    def between(self, a, b):
        if b <= a:
            return 0
        k = (a, b)
        if k not in self.cache:
            self.cache[k] = 5 * sum(1 for _ in self.h.open_slots(a, b))
        return self.cache[k]


def score(tl: Timeline, legs, block, mins: Minutes, ppp):
    name, b0, b1 = block
    in_block = [L for L in legs if b0 <= L["start"] < b1]
    per_leg = []
    for L in in_block:
        d = L["direction"]
        carried = tl.at(L["start"]) == d
        rec = None
        if carried:
            rec = (L["start"], 0, Decimal(0))
        else:
            for t, v, price in tl.ch:
                if L["start"] < t <= L["end"] and v == d:
                    sign = 1 if d == "up" else -1
                    rec = (t, mins.between(L["start"], t), sign * (price - L["origin"]) / ppp)
                    break
        per_leg.append(dict(direction=d, start=L["start"].isoformat(), end=L["end"].isoformat(),
                            origin=str(L["origin"]), carried_in=carried, recognised=rec is not None,
                            at=None if rec is None else rec[0].isoformat(),
                            delay_min=None if rec is None else rec[1],
                            delay_pips=None if rec is None else float(round(rec[2], 1))))
    # changes inside the block
    def leg_at(t):
        for L in legs:
            if L["start"] <= t < L["end"]:
                return L
        return None
    changes = {"with": 0, "early": 0, "false": 0, "to_unresolved": 0, "no_reference": 0}
    for i, (t, v, _) in enumerate(tl.ch):
        if not (b0 <= t < b1):
            continue
        if v == "unresolved":
            changes["to_unresolved"] += 1
            continue
        L = leg_at(t)
        if L is None:
            changes["no_reference"] += 1
        elif L["direction"] == v:
            changes["with"] += 1
        else:
            nxt = next((M for M in legs if M["start"] > t and M["direction"] == v), None)
            held_until = tl.ch[i + 1][0] if i + 1 < len(tl.ch) else HISTORY_END
            changes["early" if nxt is not None and held_until >= nxt["start"] else "false"] += 1
    # time with / against / neutral, market minutes inside the block, from the first reference leg start
    pts = sorted({b0, b1} | {t for t, _, _ in tl.ch if b0 < t < b1} | {L["start"] for L in legs if b0 < L["start"] < b1})
    w = a = n = 0
    for x, y in zip(pts, pts[1:]):
        L = leg_at(x)
        if L is None:
            continue
        m = mins.between(x, y)
        v = tl.at(x)
        if v == "unresolved":
            n += m
        elif v == L["direction"]:
            w += m
        else:
            a += m
    tot = w + a + n
    rec = [p for p in per_leg if p["recognised"]]
    fresh = [p for p in rec if not p["carried_in"]]
    med = lambda xs: None if not xs else float(stx.median(xs))  # noqa: E731
    return dict(block=name, legs=len(per_leg), recognised=len(rec), missed=len(per_leg) - len(rec),
                carried_in=sum(p["carried_in"] for p in per_leg),
                # primary (pre-registered): recognitions by a change after the leg's origin; carried-in legs count
                # as recognised (not missed) but have no recognition delay; secondary: carried-in as 0
                median_delay_min=med([p["delay_min"] for p in fresh]),
                median_delay_pips=med([p["delay_pips"] for p in fresh]),
                median_delay_min_carried_as_zero=med([p["delay_min"] for p in rec]),
                median_delay_pips_carried_as_zero=med([p["delay_pips"] for p in rec]),
                changes=changes, false_changes=changes["false"],
                share_with=None if not tot else round(w / tot, 3), share_against=None if not tot else round(a / tot, 3),
                share_unresolved=None if not tot else round(n / tot, 3), per_leg=per_leg)


def pareto(sel, cmp_):
    """The owner's frozen rule (PREREGISTRATION.md 2): lower median delay in minutes AND pips, no more misses,
    no more false changes, no larger share against. None medians cannot pass."""
    if sel["median_delay_min"] is None or cmp_["median_delay_min"] is None:
        lower = sel["median_delay_min"] is not None and cmp_["median_delay_min"] is None
        lower_p = lower
    else:
        lower = sel["median_delay_min"] < cmp_["median_delay_min"]
        lower_p = sel["median_delay_pips"] < cmp_["median_delay_pips"]
    sa = sel["share_against"] if sel["share_against"] is not None else 1
    ca = cmp_["share_against"] if cmp_["share_against"] is not None else 1
    parts = dict(delay_min_lower=lower, delay_pips_lower=lower_p, misses_not_more=sel["missed"] <= cmp_["missed"],
                 false_not_more=sel["false_changes"] <= cmp_["false_changes"], against_not_larger=sa <= ca)
    return dict(passes=all(parts.values()), **parts)


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    s = A.settings()
    ppp = Decimal(s.market.points_per_pip)
    tl, candles, ob = readings(s)
    mins = Minutes(s)
    res = {"data": {tf: dict(candles=len(candles[tf]), first=candles[tf][0].start.isoformat(),
                             last=candles[tf][-1].end.isoformat(),
                             imported_whole=sum(1 for c in candles[tf] if c.parts == 0 == c.expected_parts),
                             partial=sum(1 for c in candles[tf] if 0 < c.parts < c.expected_parts))
                    for tf in ("1w", "1d")},
           "feed_rejected": [list(map(str, r)) for r in ob.feed.rejected], "scales": {}}
    for tf in ("1d", "1w"):
        legs = reference_legs(s, tf, candles[tf])
        r = {"reference_legs_total": len(legs), "blocks": {}}
        for blk in BLOCKS[tf]:
            sc = {m: score(tl[(tf, m)], legs, blk, mins, ppp) for m in ("S", "B1", "C1")}
            sc["pareto_S_vs_B1"] = pareto(sc["S"], sc["B1"])
            sc["pareto_S_vs_C1"] = pareto(sc["S"], sc["C1"])
            r["blocks"][blk[0]] = sc
        r["validated"] = all(r["blocks"][b[0]][k]["passes"] for b in BLOCKS[tf]
                             for k in ("pareto_S_vs_B1", "pareto_S_vs_C1"))
        r["timelines"] = {m: [(t.isoformat(), v, str(p)) for t, v, p in tl[(tf, m)].ch] for m in ("S", "B1", "C1")}
        r["legs"] = [dict(L, start=L["start"].isoformat(), end=L["end"].isoformat(), origin=str(L["origin"]),
                          target=str(L["target"])) for L in legs]
        res["scales"][tf] = r
    (out / "htf_validation.json").write_text(json.dumps(res, indent=1, default=str))
    for tf in ("1d", "1w"):
        print(tf, "validated" if res["scales"][tf]["validated"] else "NOT validated")
        for b, sc in res["scales"][tf]["blocks"].items():
            for m in ("S", "B1", "C1"):
                x = sc[m]
                print(f"  {b} {m}: legs {x['legs']} rec {x['recognised']} miss {x['missed']} carried {x['carried_in']} "
                      f"delay {x['median_delay_min']} min / {x['median_delay_pips']} pips "
                      f"(carried as 0: {x['median_delay_min_carried_as_zero']} / {x['median_delay_pips_carried_as_zero']}) "
                      f"changes {x['changes']} with/against/unres {x['share_with']}/{x['share_against']}/"
                      f"{x['share_unresolved']}")
            print("   S vs B1", sc["pareto_S_vs_B1"], "\n   S vs C1", sc["pareto_S_vs_C1"])
    return res


DEBUG_BLOCKS = {   # harness debugging ONLY, on periods already used by earlier work (never the scored blocks)
    "1d": [("DBG-2025", T(2025, 1, 6), T(2025, 4, 1))], "1w": [("DBG-2024", T(2024, 1, 1), T(2024, 12, 31))]}

if __name__ == "__main__":
    if "--debug" in sys.argv:
        BLOCKS = DEBUG_BLOCKS
    main(sys.argv[1])
