"""4 December 2026 reconstruction, part 1: the DeMark count and momentum state on every timeframe at each decision
point, using only bars closed by that moment (bars.closed / B[k]["known"] <= T). Writes recon_counts_output.txt.

Decision points: every hour from 3 Dec 20:00 to 4 Dec 14:00 UTC, plus 06:13 (the reference forecast's time).
"""
import sys
from datetime import datetime, timedelta, timezone
import bars, td, momentum as mo

UTC = timezone.utc
TFS = ["15m", "30m", "1h", "2h", "4h", "1d", "1w"]
POINTS = [datetime(2026, 12, 3, 20, tzinfo=UTC) + timedelta(hours=h) for h in range(19)]
POINTS.insert(POINTS.index(datetime(2026, 12, 4, 7, tzinfo=UTC)), datetime(2026, 12, 4, 6, 13, tzinfo=UTC))
OPTS = {"default": {}, "combo_v2": {"combo": "v2a"}, "combo_v2b": {"combo": "v2b"}, "recycle_da": {"recycle": "da"},
        "no_recycle": {"recycle": "none"}, "cancel_close": {"cancel": "close"}, "aggressive": {"aggressive": True}}


def last_known(B, T):
    k = None
    for j, b in enumerate(B):
        if b["known"] <= T: k = j
        else: break
    return k


def fmt_t(t): return t.strftime("%a %d %H:%M")


def main(out=sys.stdout):
    c5 = bars.load5("2025-01-01")
    data = {}
    for tf in TFS:
        B = bars.build(c5, tf)
        runs = {name: td.sequential(B, o) for name, o in OPTS.items()}
        data[tf] = dict(B=B, runs=runs, rei=mo.rei(B), dem=mo.demarker(B))
    print("# Events (completions, cancellations, recycles), 1 Nov to 4 Dec, default rules\n", file=out)
    for tf in TFS:
        B = data[tf]["B"]; S, E = data[tf]["runs"]["default"]
        lo = datetime(2026, 12, 2, 12, tzinfo=UTC) if tf in ("15m", "30m") else datetime(2026, 11, 20, tzinfo=UTC)
        if tf in ("1d",): lo = datetime(2026, 10, 1, tzinfo=UTC)
        if tf == "1w": lo = datetime(2026, 6, 1, tzinfo=UTC)
        print(f"## {tf}", file=out)
        for e in E:
            if B[e["i"]]["t"] < lo or e["kind"] not in ("setup9", "cd13", "combo13", "cd_cancel", "combo_cancel", "cd_recycle", "combo_recycle", "perfected_later"): continue
            extra = {k: (round(v, 1) if isinstance(v, float) else v) for k, v in e.items()
                     if k in ("perfected", "perf_need", "tdst", "risk", "why", "deferred", "size", "X", "bar8_close")}
            print(f"  known {fmt_t(B[e['i']]['known'])}  {e['kind']:12s} {e['side']:4s} {extra}", file=out)
        for name in [k for k in OPTS if k != "default"]:
            S2, E2 = data[tf]["runs"][name]
            d = [e for e in E2 if B[e["i"]]["t"] >= lo and e["kind"] in ("cd13", "combo13")]
            d0 = [e for e in E if B[e["i"]]["t"] >= lo and e["kind"] in ("cd13", "combo13")]
            key = lambda L: [(fmt_t(B[e["i"]]["known"]), e["kind"], e["side"]) for e in L]
            if key(d) != key(d0): print(f"  variant {name}: {key(d)}", file=out)
        print(file=out)
    print("# State at each decision point (buy side = the down move's exhaustion count)\n", file=out)
    print("setup = buy setup count in progress; cd = Sequential buy countdown (+n = bars deferred at 13); combo v1/v2;"
          " REI/DeM = TD REI(5) and TD DeMarker(13) of the last closed bar, with consecutive bars below -45 / 0.30\n", file=out)
    for T in POINTS:
        print(f"## {fmt_t(T)} UTC", file=out)
        for tf in TFS:
            B = data[tf]["B"]; k = last_known(B, T)
            S = data[tf]["runs"]["default"][0][k]; S2 = data[tf]["runs"]["combo_v2"][0][k]
            R = data[tf]["rei"]; D = data[tf]["dem"]
            cd = S["cd"]["buy"]; dfr = S["cd_deferred"]["buy"]
            cds = "-" if cd is None else (f"{cd}" + (f"+{dfr}" if dfr else ""))
            print(f"  {tf:4s} last bar closed {fmt_t(B[k]['known'])}: setup buy {S['setup']['buy']} sell {S['setup']['sell']}; "
                  f"cd {cds}; combo v1 {S['combo']['buy'] or '-'} v2 {S2['combo']['buy'] or '-'}; TDST(buy) {S['tdst']['buy']}; "
                  f"REI {R[k]:.0f} ({mo.run_below(R, k, -45)}) DeM {D[k]:.2f} ({mo.run_below(D, k, 0.30)})", file=out)
            req = []
            sb = S["setup"]["buy"]
            if 1 <= sb < 9:
                req.append(f"next setup bar needs close < {B[k - 3]['c']}")
            if 6 <= sb <= 8:
                lo67 = min(B[k - sb + 6]["l"], B[k - sb + 7]["l"]) if sb >= 7 else None
                if lo67: req.append(f"perfection needs low <= {lo67}")
            if S["cd_bar8_close"]["buy"] is not None and cd is not None and cd >= 12:
                req.append(f"countdown 13 needs low <= {S['cd_bar8_close']['buy']} (bar 8 close)")
            if cd is not None:
                req.append(f"next countdown bar needs close <= {B[k - 1]['l']}")
            if req: print("        " + "; ".join(req), file=out)
        print(file=out)


if __name__ == "__main__":
    with open("recon_counts_output.txt", "w") as f: main(f)
