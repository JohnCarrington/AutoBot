"""Annotated per-day SVG charts from out/<name>/timeline.json (no plotting library on the host).

  python chart.py <name> [YYYY-MM-DD ...]

Top: the 5-minute bid closes, the retrospective reference pivots (4H large, 1H medium, 5M zigzag thin).
Below: one strip per method and timeframe (green up, red down, grey none) and C's immediate observations
(orange triangles: protection breached; blue: reclaimed; black cross: confirmed invalidation; dot: new movement).
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
UTC = timezone.utc
ROWS = [("B4", "4H  B current (planner direction)"), ("C4", "4H  C movement model"),
        ("B1", "1H  B current (hourly layer)"), ("C1", "1H  C movement model"),
        ("A5", "5M  A original NMS"), ("B5", "5M  B current analyser"), ("C5", "5M  C movement model"),
        ("C5b", "5M  C + original 3-close break")]
COL = {"up": "#2e9d57", "down": "#d1453b", "none": "#dcdcdc"}
W, LEFT, RIGHT, PH, RH, TOP = 1500, 230, 20, 360, 18, 40


def T(s):
    return datetime.fromisoformat(s)


def day_svg(tl, day):
    a = datetime.combine(day, datetime.min.time(), UTC)
    b = a + timedelta(hours=22)
    px = [p for p in tl["price"] if a < T(p[0]) <= b]
    if len(px) < 10:
        return None
    lo = min(p[2] for p in px) - 3
    hi = max(p[1] for p in px) + 3
    X = lambda t: LEFT + (t - a).total_seconds() / (b - a).total_seconds() * (W - LEFT - RIGHT)  # noqa: E731
    Y = lambda v: TOP + (hi - v) / (hi - lo) * PH  # noqa: E731
    H = TOP + PH + 30 + len(ROWS) * (RH + 6) + 60
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="sans-serif" font-size="11">',
         f'<rect width="{W}" height="{H}" fill="white"/>',
         f'<text x="{LEFT}" y="22" font-size="15" font-weight="bold">GBPUSD bid, {day:%a %d %b %Y} (UTC): three '
         f'timeframe readings against actual price</text>']
    for h in range(0, 23):
        x = X(a + timedelta(hours=h))
        o.append(f'<line x1="{x:.1f}" y1="{TOP}" x2="{x:.1f}" y2="{H - 50}" stroke="#f0f0f0"/>')
        o.append(f'<text x="{x:.1f}" y="{H - 36}" text-anchor="middle" fill="#666">{h:02d}</text>')
    step = 10 if hi - lo > 60 else 5
    v = int(lo // step + 1) * step
    while v < hi:
        o.append(f'<text x="{LEFT - 6}" y="{Y(v) + 4:.1f}" text-anchor="end" fill="#888">{v / 10000:.4f}</text>')
        o.append(f'<line x1="{LEFT}" y1="{Y(v):.1f}" x2="{W - RIGHT}" y2="{Y(v):.1f}" stroke="#f4f4f4"/>')
        v += step
    for p in px:                                             # 5m range
        x = X(T(p[0]))
        o.append(f'<line x1="{x:.1f}" y1="{Y(p[1]):.1f}" x2="{x:.1f}" y2="{Y(p[2]):.1f}" stroke="#c9d3e0" stroke-width="2"/>')
    o.append('<polyline fill="none" stroke="#33415c" stroke-width="1.2" points="' +
             " ".join(f"{X(T(p[0])):.1f},{Y(p[3]):.1f}" for p in px) + '"/>')
    for tf, w, r in (("5m", 0.8, 0), ("1h", 2.2, 4), ("4h", 3.5, 7)):
        pv = [p for p in tl["pivots"][tf]]
        pts = [(T(t), k, pr) for t, k, pr in pv]
        seg = [(t, pr) for i, (t, k, pr) in enumerate(pts)
               if a - timedelta(days=3) <= t <= b + timedelta(days=3)]
        clip = [(max(min(X(t), W - RIGHT), LEFT), Y(pr)) for t, pr in seg]
        dash = ' stroke-dasharray="3,2"' if tf == "5m" else ""
        colr = {"5m": "#9a7fd1", "1h": "#e08a00", "4h": "#111"}[tf]
        if len(clip) > 1:
            o.append(f'<polyline fill="none" stroke="{colr}" stroke-width="{w}" opacity="0.75"{dash} points="' +
                     " ".join(f"{x:.1f},{y:.1f}" for x, y in clip) + '"/>')
        for t, pr in seg:
            if a <= t <= b and r:
                o.append(f'<circle cx="{X(t):.1f}" cy="{Y(pr):.1f}" r="{r}" fill="{colr}"/>')
    y0 = TOP + PH + 24
    tfmap = {"B4": "4h", "C4": "4h", "B1": "1h", "C1": "1h", "A5": "5m", "B5": "5m", "C5": "5m", "C5b": "5m"}
    for i, (m, label) in enumerate(ROWS):
        y = y0 + i * (RH + 6)
        o.append(f'<text x="{LEFT - 6}" y="{y + RH - 5}" text-anchor="end">{label}</text>')
        ser = [(T(t), v) for t, v in tl["series"][m]]
        cur = "none"
        for t, v in ser:
            if t <= a:
                cur = v
        pts = [(a, cur)] + [(t, v) for t, v in ser if a < t < b] + [(b, None)]
        for (t1, v1), (t2, _) in zip(pts, pts[1:]):
            o.append(f'<rect x="{X(t1):.1f}" y="{y}" width="{max(X(t2) - X(t1), 0.5):.1f}" height="{RH}" fill="{COL[v1]}"/>')
        if m.startswith("C"):
            tf = tfmap[m]
            for t, etf, kind, pr in tl["c_events"]:
                if etf != tf or m == "C5b":
                    continue
                t = T(t)
                if not (a < t <= b):
                    continue
                x = X(t)
                if kind in ("protection_breach_observed", "beyond_protection_at_observation"):
                    o.append(f'<path d="M{x - 4:.1f},{y + RH} L{x + 4:.1f},{y + RH} L{x:.1f},{y + RH - 9} Z" fill="#f28c00"/>')
                elif kind == "protection_reclaim_observed":
                    o.append(f'<path d="M{x - 4:.1f},{y} L{x + 4:.1f},{y} L{x:.1f},{y + 9} Z" fill="#2a6fdb"/>')
                elif kind == "structural_invalidation":
                    o.append(f'<text x="{x:.1f}" y="{y + RH - 4}" text-anchor="middle" font-weight="bold">×</text>')
                elif kind == "structure_established":
                    o.append(f'<circle cx="{x:.1f}" cy="{y + RH / 2}" r="3" fill="black"/>')
                if kind in ("protection_breach_observed", "structural_invalidation") and pr is not None:
                    o.append(f'<line x1="{x:.1f}" y1="{Y(pr):.1f}" x2="{x:.1f}" y2="{Y(pr) + 0.1:.1f}" '
                             f'stroke="#f28c00" stroke-width="6" stroke-linecap="round" opacity="0.8"/>')
    ly = H - 16
    o.append(f'<text x="{LEFT}" y="{ly}" fill="#444">Reference movements (after the fact): black 4H swings, orange 1H '
             f'swings, purple dashed 5M zigzag. Strips: green up, red down, grey none. C markers: orange ▲ protection '
             f'breached (also dotted on price), blue ▼ reclaimed, × confirmed invalidation, ● new movement established. '
             f'Readings are drawn from the time they were knowable.</text>')
    o.append("</svg>")
    return "\n".join(o)


def main(argv):
    name = argv[0]
    d = HERE / "out" / name
    tl = json.loads((d / "timeline.json").read_text())
    days = sorted({T(p[0]).date() for p in tl["price"]})
    if len(argv) > 1:
        want = set(argv[1:])
        days = [x for x in days if x.isoformat() in want]
    made = []
    for day in days:
        svg = day_svg(tl, day)
        if svg:
            f = d / f"chart_{day.isoformat()}.svg"
            f.write_text(svg)
            made.append(f.name)
    print(made)


if __name__ == "__main__":
    main(sys.argv[1:])
