"""Summary statistics for validation_events.csv (VALIDATION_SPEC.md section 6). Read-only."""
import csv, json, statistics as st, sys
from collections import defaultdict

f = sys.argv[1] if len(sys.argv) > 1 else "validation_events.csv"
R = list(csv.DictReader(open(f)))
cnt = json.load(open(f.replace(".csv", "_counts.json")))
DEV = "2026-12-04"
def dev(r): return r["event"][:10] == DEV or r["actual_t"][:10] == DEV
for r in R:
    for k in ("err", "remaining", "warn_min", "width", "adr", "ref", "current", "actual", "zone_lo", "zone_hi"):
        r[k] = float(r[k]) if r[k] not in ("", None) else None
    r["year"] = int(r["year"]); r["rank"] = int(r["rank"])
P = [r for r in R if r["rank"] == 0]
print(f"rows {len(R)}; preferred-count events {len(P)}")
for d, c in cnt.items(): print(f"  {d}: events found {c['groups']}, no impulse count {c['no_impulse']}, no valid projection {c['no_ref']}")
use = lambda rows: [r for r in rows if r["resolved"] == "1" and r["adr"] and not dev(r)]
unres = [r for r in P if r["resolved"] != "1"]; nadr = [r for r in P if r["resolved"] == "1" and not r["adr"]]
devs = [r for r in P if dev(r)]
print(f"  preferred events excluded: unresolved at data end {len(unres)}, no ADR yet (Jan 2024) {len(nadr)}, 4 Dec development case {len(devs)}")

# baseline 2: median remaining extension (in ADR) of other years' events at the same chart (degree)
rem = defaultdict(list)
for r in use(P): rem[(r["year"], r["tf"])].append(r["remaining"] / r["adr"])
def b2(r):
    xs = [x for (y, tf), v in rem.items() if y != r["year"] and tf == r["tf"] for x in v]
    return st.median(xs) * r["adr"] if xs else None

def pct(xs, n): return f"{100*xs/n:5.1f}%" if n else "  -  "
def block(name, rows):
    n = len(rows)
    if not n: print(f"\n{name}: none"); return
    ae = [abs(r["err"]) for r in rows]
    b1 = [abs(r["remaining"]) for r in rows]
    b2e = [abs(r["remaining"] - b2(r)) for r in rows if b2(r) is not None]
    print(f"\n{name}: n = {n}")
    print(f"   reference error (pips): median {st.median(ae):6.1f}  mean {st.mean(ae):6.1f}  signed median {st.median(r['err'] for r in rows):+6.1f} (+ = went further)")
    print("   within 5/10/15/20 pips: " + "  ".join(pct(sum(x <= k for x in ae), n) for k in (5, 10, 15, 20)))
    print(f"   inside zone {pct(sum(r['in_zone']=='1' for r in rows), n)}   median zone width {st.median(r['width'] for r in rows):5.1f} pips"
          f"   invalidated (beyond far edge) {pct(sum(r['invalidated']=='1' for r in rows), n)}")
    print(f"   advance warning: median {st.median(r['warn_min'] for r in rows):6.0f} min, {st.median(r['remaining'] for r in rows):5.1f} pips"
          f"  (mean {st.mean(r['warn_min'] for r in rows):6.0f} min, {st.mean(r['remaining'] for r in rows):5.1f} pips)")
    print(f"   baseline 1 (ends at current extreme): median {st.median(b1):6.1f}  mean {st.mean(b1):6.1f}  within 5/10/15/20: "
          + "  ".join(pct(sum(x <= k for x in b1), n) for k in (5, 10, 15, 20)))
    if b2e:
        m = len(b2e)
        print(f"   baseline 2 (median remaining extension, other years, same degree): median {st.median(b2e):6.1f}  mean {st.mean(b2e):6.1f}  within 5/10/15/20: "
              + "  ".join(pct(sum(x <= k for x in b2e), m) for k in (5, 10, 15, 20)))
    better = sum(abs(r["err"]) < abs(r["remaining"]) for r in rows)
    print(f"   method closer than baseline 1 in {pct(better, n)} of events")

def table(title, rows, key):
    print(f"\n{title}")
    print("   group            n   med err  mean err  <=5    <=10   <=15   <=20   zone   width  inval  base1 med  base2 med")
    g = defaultdict(list)
    for r in rows: g[key(r)].append(r)
    for k in sorted(g):
        rs = g[k]; n = len(rs); ae = [abs(r["err"]) for r in rs]
        b2e = [abs(r["remaining"] - b2(r)) for r in rs if b2(r) is not None]
        print(f"   {str(k):14s} {n:5d}  {st.median(ae):7.1f}  {st.mean(ae):8.1f}  " + " ".join(pct(sum(x <= q for x in ae), n) for q in (5, 10, 15, 20))
              + f" {pct(sum(r['in_zone']=='1' for r in rs), n)} {st.median(r['width'] for r in rs):6.1f} {pct(sum(r['invalidated']=='1' for r in rs), n)}"
              + f"  {st.median(abs(r['remaining']) for r in rs):8.1f}  {st.median(b2e) if b2e else float('nan'):8.1f}")

for name, sel in (("INDEPENDENT VALIDATION 2024-2025", lambda r: r["year"] in (2024, 2025)),
                  ("2026 (to 3 Dec; 4 Dec excluded)", lambda r: r["year"] == 2026)):
    rows = [r for r in use(P) if sel(r)]
    print("\n" + "=" * 100 + f"\n{name}")
    block("all preferred-count projections", rows)
    table("by year", rows, lambda r: r["year"])
    table("by direction", rows, lambda r: r["dir"])
    table("by wave degree (oscillator chart chosen by the 100-150 bar rule)", rows, lambda r: int(r["tf"]))
    table("by projection branch", rows, lambda r: r["branch"])
    table("exhaustion: wave-5 momentum divergence on the count's chart at the event", rows, lambda r: "divergence" if r["div_own"] == "1" else "no divergence")
    table("exhaustion: terminal at two degrees (a higher-degree count is in its fifth wave)", rows, lambda r: "two degrees" if int(r["n_higher"]) else "one degree")
    table("exhaustion: both", rows, lambda r: ("div" if r["div_own"] == "1" else "nodiv") + "+" + ("2deg" if int(r["n_higher"]) else "1deg"))
    # preferred versus alternate
    A = {(r["dir"], r["event"]): r for r in use([x for x in R if x["rank"] == 1])}
    pairs = [(r, A[(r["dir"], r["event"])]) for r in rows if (r["dir"], r["event"]) in A]
    if pairs:
        n = len(pairs)
        common = sum(abs(p["ref"] - p["actual"]) < abs(a["ref"] - p["actual"]) for p, a in pairs)
        tie = sum(abs(p["ref"] - p["actual"]) == abs(a["ref"] - p["actual"]) for p, a in pairs)
        pz = sum(p["in_zone"] == "1" for p, a in pairs); az = sum(a["zone_lo"] <= p["actual"] <= a["zone_hi"] for p, a in pairs)
        azo = sum(a["in_zone"] == "1" for p, a in pairs)
        print(f"\npreferred versus alternate count ({n} events with both)")
        print(f"   preferred reference closer to the actual end: {pct(common, n)} (ties {pct(tie, n)}); alternate closer {pct(n-common-tie, n)}")
        print(f"   actual end inside preferred zone {pct(pz, n)}; inside alternate zone {pct(az, n)} (alternate judged by its own confirmation: {pct(azo, n)})")
        print(f"   median error: preferred {st.median(abs(p['ref']-p['actual']) for p, a in pairs):.1f}, alternate {st.median(abs(a['ref']-p['actual']) for p, a in pairs):.1f}")
