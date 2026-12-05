"""4 December 2026: DeMark confirmation readings, 3 Dec 20:00 to 4 Dec 14:00 UTC, on 15m, 30m and 1h, plus when the
TD Risk Levels of the completed buy counts were broken. Writes confirm_output.txt.

Confirmation (buy side, after a down move); sources METHOD.md 4:
  flip      bullish TD price flip: C > C[4] after C[-1] < C[-5] (P1: the conservative entry after a 13)
  refclose  close above the TD Reference Close: the highest close of the four bars before the trend low (P1, 12-bar rule)
  camouflage C < C[-1], C > O, L < true low two bars earlier (P1)
  clop      open below the prior close and the prior open, then trades above both (P1)
  clopwin   open and close inside the prior bar's open-close range, and C > C[-1] (P1)
  tdopen    open below the prior low, then trades above the prior low (P1)
  trap      open inside the prior bar's range, then trades above the prior high (P1)
  rei_mild  TD REI back above -45 after fewer than 6 bars below (duration analysis; DeMark via snippets)
Each reading is listed with whether price went on to a lower low afterwards (a false confirmation) - after the fact.
"""
from datetime import datetime, timedelta, timezone
import bars, td, momentum as mo

UTC = timezone.utc
A, Z = datetime(2026, 12, 3, 20, tzinfo=UTC), datetime(2026, 12, 4, 14, tzinfo=UTC)
LOW_T = datetime(2026, 12, 4, 10, 15, tzinfo=UTC)


def main():
    c5 = bars.load5("2026-10-01")
    out = []
    for tf in ("15m", "30m", "1h"):
        B = bars.build(c5, tf); R = mo.rei(B)
        S, E = td.sequential(B)
        out.append(f"## {tf}")
        for i in range(10, len(B)):
            b, q = B[i], B[i - 1]
            if not (A <= b["t"] < Z): continue
            sig = []
            if b["c"] > B[i - 4]["c"] and q["c"] < B[i - 5]["c"]: sig.append("flip")
            j0 = max(range(i - 30, i), key=lambda j: -B[j]["l"])          # lowest low of the 30 bars before
            if b["l"] > B[j0]["l"]:
                ref = max(B[j]["c"] for j in range(j0 - 4, j0))
                if b["c"] > ref and q["c"] <= ref: sig.append(f"refclose>{ref}")
            if b["c"] < q["c"] and b["c"] > b["o"] and b["l"] < td.true_low(B, i - 2): sig.append("camouflage")
            if b["o"] < q["c"] and b["o"] < q["o"] and b["h"] > max(q["c"], q["o"]): sig.append("clop")
            lo, hi = sorted((q["o"], q["c"]))
            if lo < b["o"] < hi and lo < b["c"] < hi and b["c"] > q["c"]: sig.append("clopwin")
            if b["o"] < q["l"] and b["h"] > q["l"]: sig.append("tdopen")
            if q["l"] < b["o"] < q["h"] and b["h"] > q["h"]: sig.append("trap")
            if R[i] is not None and R[i - 1] is not None and R[i] >= -45 and R[i - 1] < -45:
                k = mo.run_below(R, i - 1, -45)
                sig.append(f"rei_{'mild' if k < 6 else 'severe'}({k})")
            if not sig: continue
            later_low = min(c["l"] for c in c5 if b["known"] <= c["t"] < datetime(2026, 12, 4, 22, tzinfo=UTC))
            false = later_low < min(B[j]["l"] for j in range(i - 3, i + 1))
            out.append(f"  known {b['known'].strftime('%a %H:%M')}  close {b['c']}  {', '.join(sig)}"
                       f"{'   (price later went lower: false)' if false else '   (no lower low afterwards)'}")
        out.append("  TD Risk Levels of completed buy counts, 2 Dec 12:00 onward, and when first broken (a 5-minute low below):")
        for e in E:
            if e["side"] != "buy" or e["kind"] not in ("cd13", "combo13", "setup9"): continue
            if B[e["i"]]["known"] < datetime(2026, 12, 2, 12, tzinfo=UTC): continue
            brk = next((c["t"] for c in c5 if c["t"] >= B[e["i"]]["known"] and c["l"] < e["risk"]), None)
            out.append(f"    {e['kind']} known {B[e['i']]['known'].strftime('%a %d %H:%M')} risk {e['risk']:.1f}: "
                       f"{'broken ' + brk.strftime('%a %d %H:%M') if brk else 'not broken by 4 Dec 22:00'}")
    open("confirm_output.txt", "w").write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
