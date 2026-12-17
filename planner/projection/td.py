"""DeMark TD Sequential and TD Combo, computed causally bar by bar (each bar's state uses that bar and earlier bars).

A line-by-line port of the frozen stage 1 reference
(research/demark_methodology_20261205/td.py, commit 1dc1fb0; 187 lines of pure Python).
The rules, options, events and state structures are the reference's, unchanged; only the layout is reformatted.
Arithmetic is in float, exactly as in the reference, so every comparison (including the recycle size ratio)
takes the same branch. Callers convert prices to Decimal at the output.

A bar is a dict with at least "h", "l", "c" (the chart, i.e. sell, price).

Amendment A1 (stage 1, superseded deferred perfection) is NOT applied here, exactly as in the reference
("td.py itself stays unchanged and frozen; the filter is applied in the analysis"); it is applied by
planner/projection/engine.py when it reads the events.

Buy side = exhaustion of a DOWN move; the sell side mirrors it.
"""

DEFAULT = dict(
    cancel="true",          # an incomplete countdown is cancelled by a TRUE LOW above (buy) the TDST of its setup;
                            # "close": a close beyond it; "none"
    recycle="perl2008",     # a new same-side setup of size >= 1.0x and < 1.618x, or a setup extending to 18 bars,
                            # recycles the countdown. "da": 1.0x-2.0x or 22 bars. "none": never
    combo="v1",             # Combo Version I (strict). "v2a" / "v2b": Version II readings for bars 11-13
    aggressive=False,       # TD Aggressive Sequential
    light=False,            # True: skip the per-bar running risk level in the state (speed only; events unchanged)
    last_state_only=False,  # (port addition, speed only; events unchanged) True: S holds only the final bar's state
)


def true_high(B, j):
    return max(B[j]["h"], B[j - 1]["c"]) if j > 0 else B[j]["h"]


def true_low(B, j):
    return min(B[j]["l"], B[j - 1]["c"]) if j > 0 else B[j]["l"]


def true_range(B, j):
    return true_high(B, j) - true_low(B, j)


def risk_level(B, side, a, i):
    """The bar with the lowest true low between a and i, minus that bar's true range (sell: highest true high plus
    its true range). Returns (risk, bar index)."""
    if side == "buy":
        j = min(range(a, i + 1), key=lambda k: true_low(B, k))
        return true_low(B, j) - true_range(B, j), j
    j = max(range(a, i + 1), key=lambda k: true_high(B, k))
    return true_high(B, j) + true_range(B, j), j


def _new_cd(st):
    return dict(count=0, bars=[], first=None, setup=st, deferred=0)


def _new_combo(st):
    return dict(count=0, bars=[], first=None, setup=st, lastc=None)


def sequential(B, opt=None):
    """Returns (S, E): S the state after each bar, E the events (each with "i", the bar index)."""
    o = dict(DEFAULT, **(opt or {}))
    n = len(B)
    C = [b["c"] for b in B]
    H = [b["h"] for b in B]
    L = [b["l"] for b in B]
    rec_ratio = 1.618 if o["recycle"] == "perl2008" else 2.0
    rec_bars = 18 if o["recycle"] == "perl2008" else 22
    S, E = [], []
    setup = {"buy": 0, "sell": 0}
    last = {"buy": None, "sell": None}            # last completed setup per side
    unperf = {"buy": None, "sell": None}          # completed setup awaiting (deferred) perfection
    cd = {"buy": None, "sell": None}
    cb = {"buy": None, "sell": None}
    for i in range(n):
        ev = []
        for side in ("buy", "sell"):
            sg = -1 if side == "buy" else 1
            if i >= 4 and (C[i] - C[i - 4]) * sg > 0:
                if setup[side] > 0:
                    setup[side] += 1
                elif i >= 5 and (C[i - 1] - C[i - 5]) * sg < 0:
                    setup[side] = 1                                  # price flip = bar 1
            else:
                setup[side] = 0
        for side in ("buy", "sell"):
            opp = "sell" if side == "buy" else "buy"
            # a price flip the other way ends a pending perfection
            if setup[opp] == 1 and unperf[side] is not None:
                unperf[side] = None
            if unperf[side] is not None:
                u = unperf[side]
                if (side == "buy" and L[i] <= u["need"]) or (side == "sell" and H[i] >= u["need"]):
                    ev.append(dict(kind="perfected_later", side=side, setup_i=u["i"]))
                    unperf[side] = None
            k = setup[side]
            if k == 9:
                a = i - 8
                th = max(true_high(B, j) for j in range(a, i + 1))
                tl = min(true_low(B, j) for j in range(a, i + 1))
                if side == "buy":
                    need = min(L[i - 3], L[i - 2])
                    perf = L[i - 1] <= need or L[i] <= need
                    tdst = th
                else:
                    need = max(H[i - 3], H[i - 2])
                    perf = H[i - 1] >= need or H[i] >= need
                    tdst = tl
                risk, jr = risk_level(B, side, a, i)
                st = dict(side=side, i=i, start=a, th=th, tl=tl, size=th - tl, perfected=perf, perf_need=need,
                          risk=risk, tdst=tdst)
                ev.append(dict(kind="setup9", **st))
                if not perf:
                    unperf[side] = dict(i=i, need=need)
                last[side] = st
                for D, nm in ((cd, "cd"), (cb, "combo")):
                    if D[opp] is not None:
                        ev.append(dict(kind=nm + "_cancel", side=opp, why="opposite setup 9"))
                        D[opp] = None
                for D, nm in ((cd, "cd"), (cb, "combo")):
                    cur = D[side]
                    new = cur is None
                    if cur is not None:
                        old = cur["setup"]
                        ratio = st["size"] / old["size"] if old["size"] else 99.0
                        within = st["th"] <= old["th"] and st["tl"] >= old["tl"]
                        if o["recycle"] != "none" and 1.0 <= ratio < rec_ratio:
                            ev.append(dict(kind=nm + "_recycle", side=side, why=f"size ratio {ratio:.2f}",
                                           old=cur["count"]))
                            new = True
                        else:
                            cur.setdefault("later_setups", []).append(dict(i=i, ratio=round(ratio, 2), within=within))
                    if new:
                        if nm == "cd":
                            D[side] = _new_cd(st)
                        else:
                            c = _new_combo(st)
                            for j in range(a, i + 1):
                                _combo_bar(c, side, B, j, o)
                            D[side] = c
            if o["recycle"] != "none" and k == rec_bars:
                for D, nm in ((cd, "cd"), (cb, "combo")):
                    if D[side] is not None:
                        ev.append(dict(kind=nm + "_recycle", side=side, why=f"setup extended to {rec_bars} bars",
                                       old=D[side]["count"]))
                        a = i - rec_bars + 1
                        th = max(true_high(B, j) for j in range(a, i + 1))
                        tl = min(true_low(B, j) for j in range(a, i + 1))
                        st = dict(side=side, i=i, start=a, th=th, tl=tl, size=th - tl, perfected=None, perf_need=None,
                                  risk=risk_level(B, side, a, i)[0], tdst=th if side == "buy" else tl)
                        D[side] = _new_cd(st) if nm == "cd" else _new_combo(st)
        # ---- Sequential countdown
        for side in ("buy", "sell"):
            for D, nm in ((cd, "cd"), (cb, "combo")):
                cur = D[side]
                if cur is None:
                    continue
                td = cur["setup"]["tdst"]
                if (o["cancel"] == "true" and ((side == "buy" and true_low(B, i) > td)
                                               or (side == "sell" and true_high(B, i) < td))) or \
                   (o["cancel"] == "close" and ((side == "buy" and C[i] > td) or (side == "sell" and C[i] < td))):
                    ev.append(dict(kind=nm + "_cancel", side=side, why=f"beyond TDST {td} ({o['cancel']})"))
                    D[side] = None
            cur = cd[side]
            if cur is None or i < 2:
                continue
            if side == "buy":
                ok = (L[i] <= L[i - 2]) if o["aggressive"] else (C[i] <= L[i - 2])
            else:
                ok = (H[i] >= H[i - 2]) if o["aggressive"] else (C[i] >= H[i - 2])
            if not ok:
                continue
            if cur["first"] is None:
                cur["first"] = i
            if cur["count"] < 12:
                cur["count"] += 1
                cur["bars"].append(i)
            else:
                c8 = C[cur["bars"][7]]
                if (side == "buy" and L[i] <= c8) or (side == "sell" and H[i] >= c8):
                    cur["count"] = 13
                    cur["bars"].append(i)
                    risk, jr = risk_level(B, side, cur["first"], i)
                    if side == "buy":
                        xj = min(range(cur["first"], i + 1), key=lambda j: L[j])
                        X = L[xj]
                    else:
                        xj = max(range(cur["first"], i + 1), key=lambda j: H[j])
                        X = H[xj]
                    ev.append(dict(kind="cd13", side=side, deferred=cur["deferred"], bar8_close=c8, risk=risk,
                                   X=X, setup_i=cur["setup"]["i"], bars=list(cur["bars"])))
                    cd[side] = None
                else:
                    cur["deferred"] += 1
        # ---- Combo countdown
        for side in ("buy", "sell"):
            c = cb[side]
            if c is None or c["setup"]["i"] == i:
                continue
            _combo_bar(c, side, B, i, o)
            if c["count"] >= 13:
                risk, jr = risk_level(B, side, c["bars"][0], i)
                ev.append(dict(kind="combo13", side=side, risk=risk, bars=list(c["bars"]), setup_i=c["setup"]["i"]))
                cb[side] = None
        for side in ("buy", "sell"):         # a Combo that already reached 13 inside its own setup replay
            c = cb[side]
            if c is not None and c["count"] >= 13 and c["setup"]["i"] == i:
                risk, jr = risk_level(B, side, c["bars"][0], i)
                ev.append(dict(kind="combo13", side=side, risk=risk, bars=list(c["bars"]), setup_i=i))
                cb[side] = None
        for e in ev:
            e.setdefault("i", i)
        E += ev
        if o["last_state_only"] and i < n - 1:
            continue
        S.append(dict(
            setup=dict(setup),
            cd={s: (cd[s]["count"] if cd[s] else None) for s in cd},
            cd_deferred={s: (cd[s]["deferred"] if cd[s] else 0) for s in cd},
            cd_bar8_close={s: (C[cd[s]["bars"][7]] if cd[s] and len(cd[s]["bars"]) >= 8 else None) for s in cd},
            cd_tdst={s: (cd[s]["setup"]["tdst"] if cd[s] else None) for s in cd},
            cd_setup={s: (cd[s]["setup"]["i"] if cd[s] else None) for s in cd},
            cd_risk={s: (risk_level(B, s, cd[s]["first"], i)[0]
                         if not o["light"] and cd[s] and cd[s]["first"] is not None else None) for s in cd},
            combo={s: (cb[s]["count"] if cb[s] else None) for s in cb},
            combo_lastc={s: (cb[s]["lastc"] if cb[s] else None) for s in cb},
            combo_setup={s: (cb[s]["setup"]["i"] if cb[s] else None) for s in cb},
            tdst={s: (last[s]["tdst"] if last[s] else None) for s in last},
            last_setup={s: (last[s]["i"] if last[s] else None) for s in last},
            pending_perfection={s: (unperf[s]["need"] if unperf[s] else None) for s in unperf}))
    return S, E


def _combo_bar(c, side, B, j, o):
    if j < 2 or c["count"] >= 13:
        return
    Cc = B[j]["c"]
    first = c["lastc"] is None
    late = c["count"] >= 10 and o["combo"] in ("v2a", "v2b")
    if side == "buy":
        if late and o["combo"] == "v2a":
            ok = Cc < c["lastc"]
        elif late and o["combo"] == "v2b":
            ok = Cc <= B[j - 2]["l"]
        else:
            ok = (Cc <= B[j - 2]["l"] and B[j]["l"] < B[j - 1]["l"] and Cc < B[j - 1]["c"]
                  and (first or Cc < c["lastc"]))
    else:
        if late and o["combo"] == "v2a":
            ok = Cc > c["lastc"]
        elif late and o["combo"] == "v2b":
            ok = Cc >= B[j - 2]["h"]
        else:
            ok = (Cc >= B[j - 2]["h"] and B[j]["h"] > B[j - 1]["h"] and Cc > B[j - 1]["c"]
                  and (first or Cc > c["lastc"]))
    if ok:
        c["count"] += 1
        c["bars"].append(j)
        c["lastc"] = Cc
        if c["first"] is None:
            c["first"] = j
