"""Earlier watcher study (owner, 19 Dec 2026: "The price watcher is late because it measures against the last confirmed
swing. Don't stop at 'it fails'. Find ways to make it react earlier and test them on the stored prices from 14 December
onwards. Add no rule and pick no number yourself. Where a number is needed, show me a range to choose from.")

Research only: nothing here is a rule, a filter or a trade. Every candidate is an EXISTING idea in the codebase or the
research sources, with its one free number swept over a range, and every candidate is scored by Build 1's own measures
(build1_accept.py: the same reference turns, the same "already turned / continued" split, lag in minutes and pips).

Two things decide how early the watcher can react; each is varied separately and together:

  REFERENCE (what price is watched against the frame's established leg):
    protected    the leg's protected reference (Build 1 baseline: the last confirmed swing)
    pivot_k      the latest k-bar fractal pivot against the leg on the frame's OWN bars, formed after the leg's origin
                 (Williams/fractal swing; Build 1b's W1 is the k=1 case on its ledger). k = 1, 2, 3
    retrace_f    the leg's observed extreme retraced by a share f of the leg (extreme - origin) (Fibonacci shares of the
                 STP projection techniques). f = 0.236, 0.382, 0.5, 0.618, 0.786

  RESOLUTION (when a breach of that reference counts as held):
    m5close      the M5 close beyond it (Build 1)
    hold_T       price stays beyond it continuously for T seconds of tick time (0 = the first crossing). T = 0, 60, 300

    williams_r   the latest Williams swing against the leg known at rank >= r on the frame's own bars, after the leg's
                 origin: the supplied research ledger (autobot_reports h4_research_review/comparison/swing_ledger.py,
                 strict mother-bar W1 with W2 promotions), unchanged. r = 1, 2 (ranks, not tuned numbers)

  LOWER-FRAME FLIP (no number): the frame below establishes a leg opposite to this frame's leg (5m against 1h, 1h
  against 4h), from the same five-scale reading.

For each frame (5m, 1h, 4h) and each candidate: signals held against the leg; of these, how many came when the
reference turn had ALREADY happened (useful) or the leg then CONTINUED (false); median lag after the turn in minutes and
pips; turns with no signal (missed). The owner chooses from the trade-off; nothing is selected here.

  python earlier_watch.py <name> <start ISO> <end ISO> [--warm-days N]
"""
from __future__ import annotations

import json
import statistics as stx
import sys
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import htf_context as H  # noqa: E402
import study as S  # noqa: E402

OUT = HERE / "out" / "earlier"
FRAMES3 = ("5m", "1h", "4h")
K = (1, 2, 3)
F = (Decimal("0.236"), Decimal("0.382"), Decimal("0.5"), Decimal("0.618"), Decimal("0.786"))
HOLD = (0, 60, 300)


def med(xs):
    return round(stx.median(xs), 1) if xs else None


LEDGER_DIR = Path.home() / "autobot_reports" / "h4_research_review" / "comparison"   # the supplied Williams ledger
RANKS = (1, 2)


def _ledger_module():
    sys.path.insert(0, str(LEDGER_DIR))
    import swing_ledger  # noqa: E402  (research-only extraction of C1's mother-bar hierarchy, 19 Dec 2026)
    return swing_ledger


class Bars:
    """Each frame's own finished bars (chart side), as they become known at M5 closes; each frame also feeds the
    supplied Williams swing ledger (strict mother-bar W1, promoted to W2/W3), unchanged, with the bar's end as the time
    it became known (it is added at the M5 close that completes it)."""
    def __init__(self, side):
        self.side, self.b = side, {tf: [] for tf in FRAMES3}
        self.SL = _ledger_module()
        self.ledger = {tf: self.SL.SwingLedger(tf) for tf in FRAMES3}
        self.rank = {tf: {} for tf in FRAMES3}         # formation id -> (highest rank known, ref)

    def add(self, tf, c):
        hi, lo = getattr(c, f"{self.side}_high"), getattr(c, f"{self.side}_low")
        self.b[tf].append((c.start, c.end, hi, lo))
        for pr in self.ledger[tf].update(self.SL.Bar(end=c.end, high=hi, low=lo, known_at=c.end)):
            r = self.rank[tf].get(pr.ref.id)
            if r is None or pr.rank > r[0]:
                self.rank[tf][pr.ref.id] = (pr.rank, pr.ref)

    def williams(self, tf, side, rank, since):
        """The latest formation of this side, known now at rank >= rank, formed after `since`."""
        best = None
        for rk, ref in self.rank[tf].values():
            if ref.side == side and rk >= rank and ref.formation > since and (best is None or ref.formation >
                                                                                best.formation):
                best = ref
        return best


def pivots(bars, k, kind):
    """k-bar fractal pivots (strict both sides), each with its confirmation time (the k-th bar after it closes)."""
    out = []
    for i in range(k, len(bars) - k):
        v = bars[i][3] if kind == "low" else bars[i][2]
        side = [bars[j][3] if kind == "low" else bars[j][2] for j in range(i - k, i + k + 1) if j != i]
        if all((v < x) if kind == "low" else (v > x) for x in side):
            out.append((bars[i][0], v, bars[i + k][1]))
    return out


class Tracker:
    """One candidate (reference kind + resolution) on each frame. An episode opens when price is beyond the reference
    against the frame's established leg and ends, as in Build 1, at an M5 close back inside (or when the leg or the
    reference changes). Only the moment it counts as HELD differs: m5close, the first M5 close beyond; hold_T, the
    first moment price has stayed beyond for T seconds (0: the crossing itself)."""

    def __init__(self, ob, bars, ref, p, res, T):
        self.ob, self.bars, self.ref_kind, self.p, self.res, self.T = ob, bars, ref, p, res, T
        self.name = f"{ref}{'' if p is None else '_' + str(p)}|{res}{'' if T is None else '_' + str(T)}"
        self.open, self.closed, self.cache = {}, [], {}

    def reference(self, tf):
        leg = self.ob.ctx.frames[tf].leg
        if leg is None or leg.invalidated:
            return None, None, None
        d = leg.direction
        if self.ref_kind == "protected":
            return leg.protected.price, ("p", id(leg), leg.protected.price), d
        if self.ref_kind == "retrace":
            if leg.extreme is None:
                return None, None, d
            span = leg.extreme - leg.origin.price
            return leg.extreme - self.p * span, ("r", id(leg)), d
        ck = (tf, id(leg), len(self.bars.b[tf]))
        got = self.cache.get(ck)
        if got is None and self.ref_kind == "williams":
            since = leg.origin.pivot or leg.origin.known
            w = self.bars.williams(tf, "low" if d == "up" else "high", self.p, since)
            got = (w.price, ("w", id(leg), w.formation), d) if w else (None, None, d)
            self.cache = {ck: got}
        if got is None:
            kind = "low" if d == "up" else "high"
            since = leg.origin.pivot or leg.origin.known
            ps = [x for x in pivots(self.bars.b[tf][-400:], self.p, kind) if x[0] > since]
            got = (ps[-1][1], ("k", id(leg), ps[-1][0]), d) if ps else (None, None, d)
            self.cache = {ck: got}
        return got

    @staticmethod
    def beyond(d, price, ref):
        return price < ref if d == "up" else price > ref

    def _end(self, tf, t, how):
        ep = self.open.pop(tf)
        ep.update(resolved=t, how=how)
        self.closed.append(ep)

    def observe(self, t, price):
        for tf in FRAMES3:
            ref, rid, d = self.reference(tf)
            ep = self.open.get(tf)
            if ep is not None and (rid is None or ep["rid"] != rid or ep["leg"] != d):
                self._end(tf, t, "superseded")
                ep = None
            if ref is None:
                continue
            b = self.beyond(d, price, ref)
            if ep is None:
                if b:
                    ep = self.open[tf] = dict(tf=tf, opened=t, open_price=price, ref=ref, rid=rid, leg=d,
                                              since=t, held_at=None)
                    if self.res == "hold" and self.T == 0:
                        ep["held_at"], ep["held_price"] = t, price
                continue
            if b:
                if ep["since"] is None:
                    ep["since"] = t
                if self.res == "hold" and ep["held_at"] is None and (t - ep["since"]).total_seconds() >= self.T:
                    ep["held_at"], ep["held_price"] = t, price
            else:
                ep["since"] = None

    def m5_close(self, t, close):
        for tf in FRAMES3:
            ref, rid, d = self.reference(tf)
            ep = self.open.get(tf)
            if ep is None:
                continue
            if rid is None or ep["rid"] != rid or ep["leg"] != d:
                self._end(tf, t, "superseded")
                continue
            if not self.beyond(d, close, ref):          # Build 1's lifecycle for every candidate
                self._end(tf, t, "m5 close inside")
            elif self.res == "m5close" and ep["held_at"] is None:
                ep["held_at"], ep["held_price"] = t, close

    def held(self):
        return [e for e in self.closed + list(self.open.values()) if e.get("held_at")]


class Flip:
    """Lower-frame flip: the frame below holds an established leg opposite to this frame's leg."""
    PAIRS = (("5m", "1h"), ("1h", "4h"))

    def __init__(self, ob):
        self.ob, self.state, self.events = ob, {}, []
        self.name = "lower_frame_flip"

    def m5_close(self, t, close):
        fr = self.ob.ctx.frames
        for lo, hi in self.PAIRS:
            a, b = fr[lo].leg, fr[hi].leg
            on = a is not None and b is not None and not a.invalidated and not b.invalidated and \
                a.direction != b.direction
            if on and not self.state.get(hi):
                self.events.append(dict(tf=hi, leg=b.direction, held_at=t, held_price=close, opened=t))
            self.state[hi] = on

    def observe(self, t, price):
        pass

    def held(self):
        return self.events


def score(held, legs, clk, ppp, tf, a, b):
    """Build 1's split on HELD signals against the leg: already turned (the reference turn happened) or continued."""
    rows = []
    for e in held:
        if e["tf"] != tf or not (a <= e["held_at"] < b):
            continue
        L = next((x for x in legs if x["t0"] < e["held_at"] <= x["t1"]), None)
        if L is None:
            continue
        turned = L["dir"] != e["leg"]
        rows.append(dict(t=e["held_at"], turned=turned,
                         lag_min=clk.minutes(L["t0"], e["held_at"]) if turned else None,
                         lag_pips=float(abs(clk.price(e["held_at"]) - L["p0"]) / ppp) if turned else None))
    turns_ = [L for L in legs[1:] if a <= L["t0"] < b]
    first = []
    for L in turns_:
        old = "down" if L["dir"] == "up" else "up"
        hs = [e["held_at"] for e in held if e["tf"] == tf and e["leg"] == old and L["t0"] < e["held_at"] <= L["t1"]]
        if hs:
            t = min(hs)
            first.append(dict(min=clk.minutes(L["t0"], t), pips=float(abs(clk.price(t) - L["p0"]) / ppp),
                              share_of_leg=round(float(abs(clk.price(t) - L["p0"]) / abs(L["p1"] - L["p0"])), 2)
                              if L["p1"] != L["p0"] else None))
    at = [r for r in rows if r["turned"]]
    return dict(signals=len(rows), already_turned=len(at), continued=len(rows) - len(at),
                share_useful=round(100 * len(at) / len(rows), 1) if rows else None,
                turns=len(turns_), turns_signalled=len(first), turns_missed=len(turns_) - len(first),
                first_signal_lag_min_median=med([x["min"] for x in first]),
                first_signal_lag_pips_median=med([x["pips"] for x in first]),
                first_signal_share_of_leg_median=med([x["share_of_leg"] for x in first if x["share_of_leg"] is not None]))


def main(argv):
    name, a, b = argv[0], datetime.fromisoformat(argv[1]), datetime.fromisoformat(argv[2])
    warm = timedelta(days=int(argv[argv.index("--warm-days") + 1])) if "--warm-days" in argv else timedelta(days=7)
    out = OUT / name
    out.mkdir(parents=True, exist_ok=True)
    holder = {}

    # attach the trackers through the observer's own two entry points (quote, five_minute_close), like attach_local
    orig_run_attach = H.attach_local

    def attach(ob):
        bars = Bars(ob.s.chart.price)
        ts = [Tracker(ob, bars, "protected", None, "m5close", None)]
        ts += [Tracker(ob, bars, "protected", None, "hold", T) for T in HOLD]
        for k in K:
            ts += [Tracker(ob, bars, "pivot", k, "m5close", None)] + [Tracker(ob, bars, "pivot", k, "hold", T)
                                                                      for T in HOLD]
        for f in F:
            ts += [Tracker(ob, bars, "retrace", f, "m5close", None)] + [Tracker(ob, bars, "retrace", f, "hold", T)
                                                                        for T in HOLD]
        for r in RANKS:
            ts += [Tracker(ob, bars, "williams", r, "m5close", None)] + [Tracker(ob, bars, "williams", r, "hold", T)
                                                                         for T in HOLD]
        ts.append(Flip(ob))
        holder["ts"], holder["bars"] = ts, bars
        q, f5 = ob.quote, ob.five_minute_close
        side = ob.s.chart.price

        def quote(t, bid, offer):
            q(t, bid, offer)
            if offer >= bid:
                p = bid if side == "sell" else offer
                for x in ts:
                    x.observe(t, p)

        def five(c, ticks):
            f5(c, ticks)
            bars.add("5m", c)
            if c.end in ob.h1_by_end:
                bars.add("1h", ob.h1_by_end[c.end])
            if c.end in ob.h4_by_end:
                bars.add("4h", ob.h4_by_end[c.end])
            if not ticks:                            # no ticks: the bar's close is the only price
                for x in ts:
                    x.observe(c.end, getattr(c, f"{side}_close"))
            for x in ts:
                x.m5_close(c.end, getattr(c, f"{side}_close"))
        ob.quote, ob.five_minute_close = quote, five
        ob.local = None
        return ob

    H.attach_local = attach
    try:
        ob, _ = H.run(a, b, warm=warm, ticks="--bars" not in argv, local=True)
    finally:
        H.attach_local = orig_run_attach
    s, m5 = ob.s, ob.m5
    ppp = Decimal(s.market.points_per_pip)
    clk = S.Clock(m5)
    h1 = sorted(ob.h1_by_end.values(), key=lambda c: c.start)
    h4 = sorted(ob.h4_by_end.values(), key=lambda c: c.start)
    piv = S.reference_pivots(s, m5, h1, h4)
    legs = {tf: S.legs_of(p) for tf, p in piv.items()}
    rep = {"window": [a.isoformat(), b.isoformat()], "tick_bars": ob.tick_bars,
           "m5_bars": sum(1 for c in m5 if c.end > a), "reference_turns": {tf: sum(1 for L in legs[tf][1:]
                                                                                if a <= L["t0"] < b) for tf in FRAMES3},
           "candidates": {}}
    for x in holder["ts"]:
        rep["candidates"][x.name] = {tf: score(x.held(), legs[tf], clk, ppp, tf, a, b) for tf in FRAMES3}
    (out / "summary.json").write_text(json.dumps(rep, indent=1, default=str))
    print(json.dumps({"reference_turns": rep["reference_turns"], "tick_bars": rep["tick_bars"]}))
    return rep


if __name__ == "__main__":
    main(sys.argv[1:])
