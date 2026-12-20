"""Diagnosis of the failed weekly/daily recognition validation (owner, 20 Dec 2026: "Investigate why weekly and daily
recognition failed, specifically distinguishing dominant trend reversals from minor swings and corrections").

Research only. A DIAGNOSIS, not a re-run or retune of the pre-registered validation (PREREGISTRATION_HTF_VALIDATION.md):
the scored result stands as "not validated". Every re-count here on a subset of legs is POST HOC.

No new threshold, parameter or rank cut-off. Every classification uses existing definitions only:
  - planner P-B12 sequence (last two swing highs / lows) and the P-B10/P-B11 confirmed-close break rule
    (planner.structure_break_closes closes at least planner.break_beyond_pips beyond the level), applied in hindsight
    to the validation's OWN reference swings (the alternated zigzag of htf_validation.reference_legs);
  - Williams W1/W2/W3 ranks and promotion times (swing_ledger.SwingLedger, the C1 hierarchy), in hindsight over all
    stored candles of the scale;
  - C1 F1/F2/state events from the native engines that the validation itself ran (recognition_context.EvidenceEngine).
The reversal-extent model of the termination study exists only at 1h/4h (research/termination_model_20261206); it has
no daily/weekly implementation, so it is not used.

Reads the server's candle store read only (adapters.STORE). Writes only OUT_DIR.

    python htf_diagnosis.py OUT_DIR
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
import htf_validation as V  # noqa: E402
from swing_ledger import Bar as LBar, SwingLedger  # noqa: E402
from planner.structure import structure as p_structure, swings as p_swings  # noqa: E402

UTC = timezone.utc
EXTERNAL_H4 = Path("/home/autobot/autobot_reports/movement_delivery_htf_build/validation/historical_recognition.json")
OPP = {"up": "down", "down": "up"}


def iso(t):
    return None if t is None else t.isoformat()


# ---- hindsight structure on the reference zigzag (existing P-B12 / P-B10/11 rules) ---------------------------------

def zigzag(s, tf, cs):
    """The validation's own alternated reference swings [(kind, price, pivot_end)] (same code path as its legs)."""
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
    return V.alternate(sw)


def pb12(points):
    """P-B12 on a list of (kind, price, t): last two highs and last two lows -> up / down / mixed / unknown."""
    hs = [p for p in points if p[0] == "high"][-2:]
    ls = [p for p in points if p[0] == "low"][-2:]
    if len(hs) < 2 or len(ls) < 2:
        return "unknown"
    if hs[1][1] > hs[0][1] and ls[1][1] > ls[0][1]:
        return "up"
    if hs[1][1] < hs[0][1] and ls[1][1] < ls[0][1]:
        return "down"
    return "mixed"


def dominant_before(z, i):
    """The last directional P-B12 sequence over the reference swings up to and including z[i], carried through
    mixed (the provider's own retention semantics, applied in hindsight); with the index where that run began."""
    dom, began = "unknown", None
    for k in range(i + 1):
        q = pb12(z[:k + 1])
        if q in ("up", "down") and q != dom:
            dom, began = q, k
    return dom, began


def close_break(s, cs, level, direction, t0, t1):
    """First candle ending in (t0, t1] whose close is a confirmed P-B10/P-B11 break of `level` (existing settings)."""
    side = s.chart.price
    ppp = Decimal(s.market.points_per_pip)
    beyond = Decimal(s.planner.break_beyond_pips) * ppp
    need = s.planner.structure_break_closes
    run = 0
    for c in cs:
        if c.end <= t0 or c.end > t1:
            continue
        x = getattr(c, f"{side}_close")
        ok = x >= level + beyond if direction == "up" else x <= level - beyond
        run = run + 1 if ok else 0
        if run >= need:
            return c
    return None


def dominant_states(z, s, cs):
    """Hindsight dominant direction in force at each reference leg, by the existing rules applied in sequence: the
    first directional P-B12 sequence starts it; it is carried through mixed (the provider's retention semantics); it
    changes only at a leg classified as a dominant reversal (protecting swing broken by the P-B10/P-B11 close rule
    AND the opposite P-B12 sequence confirmed by the next swing). Returns [(dom, run_start_index)] per leg."""
    out, dom, began = [], "unknown", None
    for i in range(len(z) - 1):
        if dom == "unknown":
            q = pb12(z[:i + 1])
            if q in ("up", "down"):
                dom, began = q, i
        out.append((dom, began))
        d = "up" if z[i][0] == "low" else "down"
        if dom == OPP.get(d) and i >= 1 and i + 2 < len(z) and pb12(z[:i + 3]) == d \
                and close_break(s, cs, z[i - 1][1], d, z[i][2], z[i + 1][2]) is not None:
            dom, began = d, i
    return out


def classify_leg(s, cs, z, i, ranks, doms):
    """Structural class of reference leg z[i] -> z[i+1] by existing definitions (hindsight)."""
    a, b = z[i], z[i + 1]
    d = "up" if a[0] == "low" else "down"
    dom, began = doms[i]
    seq_before = pb12(z[:i + 1])
    seq_confirm = pb12(z[:i + 3]) if i + 2 < len(z) else None          # after the next swing (the pullback)
    prior = z[i - 1] if i >= 1 else None                                # the latest opposite-kind swing = protection
    brk = close_break(s, cs, prior[1], d, a[2], b[2]) if prior else None
    # campaign origin of the dominant run (the swing where the dominant sequence's run began: its first leg's origin)
    origin = None
    if dom in ("up", "down") and began is not None:
        # the first swing of the run on the protected side: lowest low (up) / highest high (down) of the run's 4 swings
        run_pts = z[max(0, began - 3):began + 2]
        kind = "low" if dom == "up" else "high"
        cand = [p for p in run_pts if p[0] == kind]
        if cand:
            origin = (min if dom == "up" else max)(cand, key=lambda p: p[1])
    obrk = close_break(s, cs, origin[1], d, a[2], b[2]) if origin and dom == OPP[d] else None
    resumed = None
    if i + 2 < len(z):
        nxt = z[i + 2]                                                  # end of the following leg (trend direction)
        resumed = (nxt[1] < a[1]) if d == "up" else (nxt[1] > a[1])     # the prior trend made a new extreme
    rk = (ranks.get((a[0], a[2]), 0), ranks.get((b[0], b[2]), 0))
    if dom == "unknown":
        cls, why = "no_prior_structure", "fewer than two reference highs and lows before the leg"
    elif dom == d:
        cls, why = "continuation", f"leg in the direction of the dominant {dom} sequence"
    else:
        if brk is not None and seq_confirm == d:
            cls, why = "dominant_reversal", (f"closed beyond the protecting swing {prior[1]} at {iso(brk.end)}; the next "
                                             f"swing confirmed the {d} sequence (P-B12)")
        elif brk is not None and resumed:
            cls, why = "correction_beyond_protection", "broke the protecting swing by close, then the prior trend resumed"
        elif brk is not None:
            cls, why = "break_unconfirmed", "broke the protecting swing; opposite sequence not confirmed, no resumption"
        elif resumed:
            cls, why = "correction", "protecting swing held; the prior trend then made a new extreme"
        elif resumed is None:
            cls, why = "open_at_data_end", "no following swing in the stored data"
        else:
            cls, why = "correction_no_resumption", "protecting swing held; the next leg made no new trend extreme"
    minor = max(rk) <= 1
    # the owner's three-way label (precedence: reversal; then counter-trend legs by rank; continuation separate)
    if cls == "dominant_reversal":
        owner = "dominant_reversal"
    elif cls == "continuation":
        owner = "continuation"
    elif cls in ("correction", "correction_beyond_protection", "correction_no_resumption", "break_unconfirmed"):
        owner = "minor_swing" if minor else "correction"
    else:
        owner = cls
    return dict(direction=d, start=iso(a[2]), end=iso(b[2]), origin=str(a[1]), target=str(b[1]),
                dominant_before=dom, seq_before=seq_before, seq_after_next_swing=seq_confirm,
                protecting=None if prior is None else dict(kind=prior[0], price=str(prior[1]), pivot=iso(prior[2])),
                protect_break_close=None if brk is None else iso(brk.end),
                campaign_origin=None if origin is None else dict(price=str(origin[1]), pivot=iso(origin[2])),
                campaign_origin_break_close=None if obrk is None else iso(obrk.end),
                prior_trend_resumed=resumed, rank_origin=rk[0], rank_end=rk[1], structural_class=cls,
                label=owner, why=why)


# ---- Williams ranks in hindsight and their promotion times ---------------------------------------------------------

def williams(s, cs, tf):
    side = s.chart.price
    lg = SwingLedger(tf)
    for c in cs:
        lg.update(LBar(c.end, getattr(c, f"{side}_high"), getattr(c, f"{side}_low"), c.end))
    rank, known = {}, {}
    for p in lg.history:
        key = (p.ref.side, p.ref.formation)
        rank[key] = max(rank.get(key, 0), p.rank)
        known.setdefault(key, {})[p.rank] = p.known_at
    return rank, known, lg


def rank_zigzag(lg, r):
    sw = sorted({(p.ref.side, p.ref.price, p.ref.formation) for p in lg.history if p.rank >= r},
                key=lambda x: (x[2], x[0]))
    return V.alternate(sw)


def enclosing(zr, t0, t1):
    """Direction of the rank-r zigzag leg that contains the reference leg's midpoint (None outside)."""
    mid = t0 + (t1 - t0) / 2
    for a, b in zip(zr, zr[1:]):
        if a[2] <= mid < b[2]:
            return "up" if a[0] == "low" else "down"
    return None


# ---- per-leg mechanism from the shared provider's own decisions ----------------------------------------------------

def decisions_between(runs, t0, t1):
    return [r for r in runs if t0 < r.asof <= t1]


def state_at(runs, t):
    last = None
    for r in runs:
        if r.asof <= t:
            last = r
        else:
            break
    return last


def mechanism(leg, runs, t_end_next, c1_states):
    """Name the provider rule that kept the leg's direction from the shared reading (existing rules only)."""
    t0, t1 = datetime.fromisoformat(leg["start"]), datetime.fromisoformat(leg["end"])
    d = leg["direction"]
    st0 = state_at(runs, t0)
    inside = decisions_between(runs, t0, t1)
    est = next((r for r in inside if r.direction == d and r.change in (
        "sequence_established", "opposing_sequence_established", "prior_direction_reestablished")), None)
    brk = next((r for r in inside if r.change == "confirmed_protection_break"), None)
    later = next((r for r in runs if r.asof > t1 and r.direction == d), None)
    observed_d = next((r for r in inside if r.observed == d), None)
    out = dict(state_at_start=None if st0 is None else st0.direction,
               observed_at_start=None if st0 is None else st0.observed,
               protected_at_start=None if (st0 is None or st0.protected is None) else str(st0.protected.price),
               protected_pivot_at_start=None if (st0 is None or st0.protected is None) else iso(st0.protected.pivot),
               break_in_leg=None if brk is None else iso(brk.asof),
               established_in_leg=None if est is None else iso(est.asof),
               first_observed_leg_direction=None if observed_d is None else iso(observed_d.asof),
               first_reading_after_leg_end=None if later is None else iso(later.asof),
               observed_sequence_days={})
    for r in inside:
        out["observed_sequence_days"][r.observed] = out["observed_sequence_days"].get(r.observed, 0) + 1
    if st0 is not None and st0.direction == d:
        out["mechanism"] = "carried_in"
    elif est is not None:
        out["mechanism"] = "recognised_in_leg"
    elif st0 is not None and st0.observed == "unknown" and not inside:
        out["mechanism"] = "history_warm_up"
    elif st0 is not None and st0.direction == OPP[d] and brk is None:
        out["mechanism"] = "protection_not_breached_in_leg"
    elif brk is not None or (st0 is not None and st0.direction == "unresolved"):
        if observed_d is None:
            out["mechanism"] = "unresolved: leg-direction P-B12 sequence never observed in leg (F2-equivalent missing)"
        else:
            out["mechanism"] = "unresolved: sequence observed but establishment blocked (planner broken / no new swing)"
    else:
        out["mechanism"] = "other"
    # native C1 on the same candles: last state row before the leg end
    c1_in = [r for r in c1_states if t0.isoformat(sep=" ") < r["time"] <= t1.isoformat(sep=" ")]
    out["c1_state_changes_in_leg"] = [dict(time=r["time"], dir=r["new_direction"], reason=r["reason"]) for r in c1_in]
    return out


# ---- unresolved intervals of the shared reading ---------------------------------------------------------------------

def unresolved_intervals(s, runs, cs):
    """Every interval the shared reading spends unresolved after a confirmed protection break; per daily/weekly
    decision inside it, which condition of protected_context.ProtectedSequence.update prevented establishment."""
    out = []
    cur = None
    for k, r in enumerate(runs):
        if r.change == "confirmed_protection_break":
            cur = dict(break_at=r.asof, broken_level=None if r.break_level is None else str(r.break_level.price),
                       broken_pivot=None if r.break_level is None else iso(r.break_level.pivot),
                       previous=None, blockers={}, observed=[])
            cur["previous"] = runs[k - 1].direction if k else None
            if r.direction != "unresolved":
                cur["end_at"], cur["ended_by"] = r.asof, r.change + " (same candle)"
                out.append(cur)
                cur = None
            continue
        if cur is None:
            continue
        if r.direction != "unresolved":
            cur["end_at"], cur["ended_by"] = r.asof, f"{r.change} -> {r.direction}"
            out.append(cur)
            cur = None
            continue
        obs = r.observed
        cur["observed"].append(obs)
        cur["blockers"][obs] = cur["blockers"].get(obs, 0) + 1
    if cur is not None:
        cur["end_at"], cur["ended_by"] = None, "still unresolved at data end"
        out.append(cur)
    return out


def blocker_detail(s, prov_runs, seq_runs, iv):
    """For unresolved decisions where the observed sequence WAS directional: why not established
    (planner structure's own `broken`, or no swing known after the break)."""
    det = {"observed_directional_but_planner_broken": 0, "observed_directional_no_swing_after_break": 0}
    for r, st in zip(prov_runs, seq_runs):
        if not (iv["break_at"] < r.asof and (iv["end_at"] is None or r.asof < iv["end_at"])):
            continue
        if r.observed in ("up", "down") and r.direction == "unresolved":
            if st is not None and st.broken is not None:
                det["observed_directional_but_planner_broken"] += 1
            else:
                det["observed_directional_no_swing_after_break"] += 1
    return det


# ---- main -------------------------------------------------------------------------------------------------------------

def price_at(cs, t, side):
    last = None
    for c in cs:
        if c.end <= t:
            last = c
        else:
            break
    return None if last is None else getattr(last, f"{side}_close")


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    s = A.settings()
    side = s.chart.price
    ppp = Decimal(s.market.points_per_pip)
    # The validation's own readings (same code, same candles, same availability) - instrumented, not re-scored.
    seq_capture = {"1w": [], "1d": []}
    import protected_context as P
    orig_update = P.ProtectedSequence.update

    def update(self, engine, availability):
        d = orig_update(self, engine, availability)
        seq_capture[self.tf].append(self.sequence)
        return d
    P.ProtectedSequence.update = update
    tl, candles, ob = V.readings(s)
    P.ProtectedSequence.update = orig_update
    mins = V.Minutes(s)
    stored = json.loads((HERE / "out/htf_validation/htf_validation.json").read_text())
    res = {"note": "DIAGNOSIS of the failed pre-registered validation; every subset count is post hoc.",
           "scales": {}}
    for tf in ("1d", "1w"):
        cs = candles[tf]
        runs = ob.rc.providers[tf].runs
        z = zigzag(s, tf, cs)
        legs_v = V.reference_legs(s, tf, cs)
        assert len(legs_v) == len(z) - 1 == stored["scales"][tf]["reference_legs_total"], "reference mismatch"
        rank, known, lg = williams(s, cs, tf)
        z2, z3 = rank_zigzag(lg, 2), rank_zigzag(lg, 3)
        # for daily planner swings: Williams rank of the same candle (end) and side
        ranks = {(k[0], k[1]): v for k, v in rank.items()}
        c1_states = ob.rc.engines[tf].states
        c1_f = ob.rc.engines[tf].f1_history, ob.rc.engines[tf].f2_history
        rows = []
        doms = dominant_states(z, s, cs)
        for i in range(len(z) - 1):
            L = classify_leg(s, cs, z, i, ranks, doms)
            t0, t1 = datetime.fromisoformat(L["start"]), datetime.fromisoformat(L["end"])
            L["enclosing_W2"] = enclosing(z2, t0, t1)
            L["enclosing_W3"] = enclosing(z3, t0, t1)
            # rank promotion times of the leg's origin pivot (Williams on this scale)
            pk = (("low" if L["direction"] == "up" else "high"), t0)
            proms = known.get(pk, {})
            L["origin_promotions"] = {}
            for r, kt in sorted(proms.items()):
                px = price_at(cs, kt, side)
                sign = 1 if L["direction"] == "up" else -1
                L["origin_promotions"][f"W{r}"] = dict(
                    known=iso(kt), market_min=mins.between(t0, kt), days=round((kt - t0).total_seconds() / 86400, 2),
                    pips=None if px is None else float(round(sign * (px - Decimal(L["origin"])) / ppp, 1)),
                    before_leg_end=kt <= t1)
            nxt_end = datetime.fromisoformat(z[i + 2][2].isoformat()) if i + 2 < len(z) else None
            L.update(mechanism(L, runs, nxt_end, c1_states))
            L["c1_F1_in_leg"] = [f["time"] for f in c1_f[0] if L["start"].replace("T", " ") < f["time"] <= L["end"].replace("T", " ")]
            L["c1_F2_in_leg"] = [f["time"] for f in c1_f[1] if L["start"].replace("T", " ") < f["time"] <= L["end"].replace("T", " ")]
            rows.append(L)
        # C1 lens (hindsight, C1 protected-origin semantics): a leg whose origin pivot IS a native C1 campaign origin
        # on this scale (this run's engine, same candles) is a dominant reversal; otherwise the leg is judged against
        # the campaign whose origin is the latest one at or before the leg start (origin time, not confirmation time).
        # For daily also the independent research's H4 C1 campaign origins on its later block (Mar-Oct 2026, external
        # archive; times read from autobot_reports, never chosen here) located inside the leg's origin daily candle.
        origins = sorted((datetime.fromisoformat(x["campaign_origin"].replace(" ", "T")), x["new_direction"].lower())
                         for x in c1_states)
        start_of = {c.end: c.start for c in cs}
        ext = []
        if tf == "1d" and EXTERNAL_H4.exists():
            hr = json.loads(EXTERNAL_H4.read_text())
            ext = [(datetime.fromisoformat(x["campaign_origin"].replace(" ", "T")), x["new_direction"].lower())
                   for x in hr["later"]["comparison"]["C1"]["states"]]
        for r in rows:
            t0 = datetime.fromisoformat(r["start"])
            own = next((dn for o, dn in origins if o == t0), None)
            prev = [dn for o, dn in origins if o < t0]
            c0 = start_of.get(t0)
            ext_hit = next((dn for o, dn in ext if c0 is not None and c0 < o <= t0), None)
            r["c1_origin_here"] = own
            r["external_h4_c1_origin_here"] = ext_hit
            r["external_h4_window"] = bool(ext) and ext[0][0] - timedelta(days=60) <= t0 <= datetime(2026, 10, 31, tzinfo=UTC)
            if own == r["direction"]:
                lab = "dominant_reversal"
            elif not prev:
                lab = "no_c1_campaign"
            elif prev[-1] == r["direction"]:
                lab = "continuation"
            else:
                lab = "minor_swing" if max(r["rank_origin"], r["rank_end"]) <= 1 else "correction"
            r["label_c1_lens"] = lab
        # POST HOC extended recognition (diagnosis only, never a score): for a dominant-reversal leg, the first time
        # each reading shows the leg's direction after the leg start, up to the start of the next dominant reversal
        # (the end of the new dominant run in hindsight), with market minutes and pips from the leg origin.
        for lens, key in (("label", "extended_recognition_post_hoc"),
                          ("label_c1_lens", "extended_recognition_c1_lens_post_hoc")):
            dr_starts = [datetime.fromisoformat(r["start"]) for r in rows if r[lens] == "dominant_reversal"]
            for r in rows:
                t0 = datetime.fromisoformat(r["start"])
                nxt = next((t for t in dr_starts if t > t0), V.HISTORY_END)
                r["run_end" if lens == "label" else "run_end_c1_lens"] = iso(nxt)
                ext = {}
                for m in ("S", "B1", "C1"):
                    tlm = tl[(tf, m)]
                    hit = None
                    if tlm.at(t0) == r["direction"]:
                        hit = (t0, "carried_in")
                    else:
                        for t, v, _ in tlm.ch:
                            if t0 < t <= nxt and v == r["direction"]:
                                hit = (t, "change")
                                break
                    if hit is None:
                        ext[m] = None
                    else:
                        px = price_at(cs, hit[0], side)
                        sign = 1 if r["direction"] == "up" else -1
                        ext[m] = dict(at=iso(hit[0]), how=hit[1], market_min=mins.between(t0, hit[0]),
                                      days=round((hit[0] - t0).total_seconds() / 86400, 2),
                                      pips=None if px is None else float(round(sign * (px - Decimal(r["origin"])) / ppp, 1)),
                                      after_leg_end=hit[0] > datetime.fromisoformat(r["end"]))
                r[key] = ext
        # attach the stored validation outcome per block per method (unchanged numbers)
        blocks = {}
        for name, b0, b1 in V.BLOCKS[tf]:
            in_b = [r for r in rows if b0 <= datetime.fromisoformat(r["start"]) < b1]
            st = stored["scales"][tf]["blocks"][name]
            for r in in_b:
                for m in ("S", "B1", "C1"):
                    pl = next(p for p in st[m]["per_leg"] if p["start"] == r["start"])
                    r.setdefault("validation", {})[m] = dict(recognised=pl["recognised"], carried_in=pl["carried_in"],
                                                             at=pl["at"], delay_min=pl["delay_min"],
                                                             delay_pips=pl["delay_pips"])
            cnt, cnt_c1 = {}, {}
            for r in in_b:
                k = ("recognised" if r["validation"]["S"]["recognised"] else "missed", r["label"])
                cnt[f"{k[0]}|{k[1]}"] = cnt.get(f"{k[0]}|{k[1]}", 0) + 1
                k = ("recognised" if r["validation"]["S"]["recognised"] else "missed", r["label_c1_lens"])
                cnt_c1[f"{k[0]}|{k[1]}"] = cnt_c1.get(f"{k[0]}|{k[1]}", 0) + 1
            # delay by subset (post hoc), per method + Williams ranks
            delay = {}
            for sub in ("dominant_reversal", "correction", "minor_swing", "continuation"):
                xs = [r for r in in_b if r["label"] == sub]
                dd = {"legs": len(xs)}
                for m in ("S", "B1", "C1"):
                    fresh = [r["validation"][m] for r in xs if r["validation"][m]["recognised"]
                             and not r["validation"][m]["carried_in"]]
                    dd[m] = dict(recognised=sum(r["validation"][m]["recognised"] for r in xs),
                                 carried_in=sum(r["validation"][m]["carried_in"] for r in xs),
                                 by_change=len(fresh),
                                 median_min=None if not fresh else stx.median(f["delay_min"] for f in fresh),
                                 median_pips=None if not fresh else stx.median(f["delay_pips"] for f in fresh))
                    hit = [r["extended_recognition_post_hoc"][m] for r in xs if r["extended_recognition_post_hoc"][m]]
                    dd[m].update(reached_within_run=len(hit),
                                 median_days_ext=None if not hit else stx.median(x["days"] for x in hit),
                                 median_pips_ext=None if not hit else stx.median(x["pips"] for x in hit))
                for w in ("W1", "W2", "W3"):
                    p = [r["origin_promotions"][w] for r in xs if w in r["origin_promotions"]]
                    inleg = [q for q in p if q["before_leg_end"]]
                    dd[w] = dict(promoted=len(p), promoted_before_leg_end=len(inleg),
                                 median_min=None if not inleg else stx.median(q["market_min"] for q in inleg),
                                 median_days=None if not inleg else stx.median(q["days"] for q in inleg),
                                 median_pips=None if not inleg else stx.median(q["pips"] for q in inleg),
                                 median_days_all=None if not p else stx.median(q["days"] for q in p))
                delay[sub] = dd
            delay_c1 = {}
            for sub in ("dominant_reversal", "correction", "minor_swing", "continuation"):
                xs = [r for r in in_b if r["label_c1_lens"] == sub]
                dd = {"legs": len(xs)}
                for m in ("S", "B1", "C1"):
                    e = [r["extended_recognition_c1_lens_post_hoc"][m] for r in xs]
                    hit = [x for x in e if x]
                    dd[m] = dict(recognised_in_leg=sum(r["validation"][m]["recognised"] for r in xs),
                                 reached_within_run=len(hit),
                                 median_days_ext=None if not hit else stx.median(x["days"] for x in hit),
                                 median_pips_ext=None if not hit else stx.median(x["pips"] for x in hit))
                for w in ("W1", "W2", "W3"):
                    p = [r["origin_promotions"][w] for r in xs if w in r["origin_promotions"]]
                    dd[w] = dict(promoted=len(p), median_days=None if not p else stx.median(q["days"] for q in p),
                                 median_pips=None if not p else stx.median(q["pips"] for q in p))
                delay_c1[sub] = dd
            blocks[name] = dict(legs=len(in_b), counts=cnt, counts_c1_lens=cnt_c1, delay_post_hoc=delay,
                                delay_c1_lens_post_hoc=delay_c1,
                                legs_detail=[r["start"] for r in in_b])
        ivs = unresolved_intervals(s, runs, cs)
        for iv in ivs:
            iv["blocker_detail"] = blocker_detail(s, runs, seq_capture[tf], iv)
            e = iv["end_at"] or V.HISTORY_END
            iv["days"] = round((e - iv["break_at"]).total_seconds() / 86400, 2)
            iv["market_min"] = mins.between(iv["break_at"], e)
            iv["break_at"] = iso(iv["break_at"])
            iv["end_at"] = iso(iv["end_at"])
            del iv["observed"]
        res["scales"][tf] = dict(legs=rows, blocks=blocks, unresolved=ivs,
                                 provider_runs=[dict(asof=iso(r.asof), direction=r.direction, observed=r.observed,
                                                     change=r.change,
                                                     protected=None if r.protected is None else str(r.protected.price),
                                                     protected_pivot=None if r.protected is None else iso(r.protected.pivot),
                                                     planner_broken=None if st is None or st.broken is None else
                                                     [st.broken[0], iso(st.broken[1].end), str(st.broken[2].price)],
                                                     highs=[] if st is None else [str(h.price) for h in st.highs],
                                                     lows=[] if st is None else [str(x.price) for x in st.lows])
                                                for r, st in zip(runs, seq_capture[tf])],
                                 c1_states=c1_states, c1_F1=[dict(time=f["time"], side=f["side"], anchor=f["anchor_price"]) for f in c1_f[0]],
                                 c1_F2=[dict(time=f["time"], side=f["side"], anchor=f["anchor_price"]) for f in c1_f[1]],
                                 williams_W2_zigzag=[(k, str(p), iso(t)) for k, p, t in z2],
                                 williams_W3_zigzag=[(k, str(p), iso(t)) for k, p, t in z3])
    (out / "htf_diagnosis.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    main(sys.argv[1])
