"""Relative strength of the eight currencies (multi-currency specification section 4.2; policy P: proposed, not validated).

One log-return model over the pairs that have a finished candle at both ends of the horizon: the scores s minimise
sum w (r_XY - (s_X - s_Y))^2 with sum s = 0. A score is relative to the other seven currencies; it is not a probability, not a
sum of pips, and the pairs are not independent votes. A candidate pair is never evidence for itself: its own edge is left out
and the model solved again. Whatever is missing gives "unknown", never a guess. Reads what it is given; trades nothing."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Mapping, Sequence

from config.pairs import CURRENCIES

HORIZONS = {"D5": ("1d", 5), "H4_6": ("4h", 6), "H1_6": ("1h", 6)}
HISTORY = 60                                    # the returns before the current one that set an edge's weight
FLOOR_VARIANCE, CLIP = 1e-8, (0.25, 4.0)
FLOOR_SD = 1e-4
TOP = 3
UNKNOWN = "unknown"


@dataclass(frozen=True)
class Edge:
    pair: str
    r: float                                    # the log return over the horizon
    before: tuple = ()                          # the returns before it, oldest first (its weight; never the current one)
    previous: float | None = None               # the return one candle earlier, for the change of the scores
    previous_before: tuple = ()

    @property
    def base(self) -> str:
        return self.pair[:3]

    @property
    def quote(self) -> str:
        return self.pair[3:]


@dataclass(frozen=True)
class Scores:
    ok: bool
    why: str = ""
    s: Mapping[str, float] = field(default_factory=dict)
    edges: tuple = ()
    weights: Mapping[str, float] = field(default_factory=dict)
    rms: float | None = None
    condition: float | None = None              # the largest over the smallest pivot of the solve

    def rank(self) -> list[str]:
        return sorted(self.s, key=lambda c: (-self.s[c], c))


def returns(ends: Sequence[tuple[datetime, float]], n: int, expected: Sequence[datetime] | None = None) -> list[tuple[datetime, float]]:
    """(end, ln(close / close n candles before)) of finished candles in time order. With `expected`, the market's own finished
    candle ends: a return is given only where every one of the n + 1 ends is there."""
    at = dict(ends)
    order = list(expected) if expected is not None else [e for e, _ in ends]
    out = []
    for i in range(n, len(order)):
        if all(t in at for t in order[i - n:i + 1]) and at[order[i]] > 0 and at[order[i - n]] > 0:
            out.append((order[i], math.log(at[order[i]] / at[order[i - n]])))
    return out


def edge(pair: str, closes: Sequence[tuple[datetime, float]], n: int, expected: Sequence[datetime]) -> Edge | None:
    """The pair's edge at the last expected end, or None: a missing end or a short history is not filled in."""
    got = dict(returns(closes, n, expected))
    need = list(expected)[-(HISTORY + 2):]
    if len(need) < HISTORY + 1 or any(t not in got for t in need[-(HISTORY + 1):]):
        return None
    now, before = got[need[-1]], tuple(got[t] for t in need[-(HISTORY + 1):-1])
    older = tuple(got[t] for t in need[:-2]) if len(need) == HISTORY + 2 and need[0] in got else ()
    return Edge(pair, now, before, before[-1] if older else None, older)


def _variance(x: Sequence[float]) -> float:
    m = math.fsum(x) / len(x)
    return math.fsum((v - m) ** 2 for v in x) / (len(x) - 1)


def weights(edges: Sequence[Edge], previous: bool = False) -> dict[str, float]:
    raw = {}
    for e in edges:
        h = e.previous_before if previous else e.before
        raw[e.pair] = 1 / max(_variance(h), FLOOR_VARIANCE)
    order = sorted(raw.values())
    k = len(order)
    mid = order[k // 2] if k % 2 else (order[k // 2 - 1] + order[k // 2]) / 2
    return {p: min(max(w / mid, CLIP[0]), CLIP[1]) for p, w in raw.items()}


def _covered(edges: Sequence[Edge]) -> str | None:
    near: dict[str, set] = {c: set() for c in CURRENCIES}
    for e in edges:
        near[e.base].add(e.quote)
        near[e.quote].add(e.base)
    thin = [c for c in CURRENCIES if len(near[c]) < 2]
    if thin:
        return f"fewer than two usable pairs for {', '.join(thin)}"
    seen, todo = set(), [CURRENCIES[0]]
    while todo:
        c = todo.pop()
        if c not in seen:
            seen.add(c)
            todo += near[c] - seen
    return None if len(seen) == len(CURRENCIES) else "the pairs do not connect all eight currencies"


def solve(edges: Sequence[Edge], previous: bool = False) -> Scores:
    """The constrained least squares. One currency is held at nothing, the other seven solved (elimination with the largest
    pivot first), and the mean taken off, which is the same as sum s = 0."""
    edges = sorted(edges, key=lambda e: e.pair)
    why = _covered(edges)
    if why:
        return Scores(False, why, edges=tuple(e.pair for e in edges))
    w = weights(edges, previous)
    n = len(CURRENCIES) - 1
    ix = {c: i for i, c in enumerate(CURRENCIES)}
    a = [[0.0] * n for _ in range(n)]
    b = [0.0] * n
    val = (lambda e: e.previous) if previous else (lambda e: e.r)
    for e in edges:
        i, j, k, r = ix[e.base], ix[e.quote], w[e.pair], val(e)
        for x, sx in ((i, 1), (j, -1)):
            if x < n:
                b[x] += sx * k * r
                for y, sy in ((i, 1), (j, -1)):
                    if y < n:
                        a[x][y] += sx * sy * k
    pivots = []
    for c in range(n):
        p = max(range(c, n), key=lambda q: abs(a[q][c]))
        if abs(a[p][c]) < 1e-12:
            return Scores(False, "the scores cannot be worked out from these pairs", edges=tuple(e.pair for e in edges))
        a[c], a[p], b[c], b[p] = a[p], a[c], b[p], b[c]
        pivots.append(abs(a[c][c]))
        for q in range(c + 1, n):
            f = a[q][c] / a[c][c]
            if f:
                for y in range(c, n):
                    a[q][y] -= f * a[c][y]
                b[q] -= f * b[c]
    s = [0.0] * (n + 1)
    for c in range(n - 1, -1, -1):
        s[c] = (b[c] - math.fsum(a[c][y] * s[y] for y in range(c + 1, n))) / a[c][c]
    m = math.fsum(s) / (n + 1)
    got = {c: s[i] - m for c, i in ix.items()}
    res = [val(e) - (got[e.base] - got[e.quote]) for e in edges]
    rms = math.sqrt(math.fsum(w[e.pair] * r * r for e, r in zip(edges, res)) / math.fsum(w.values()))
    return Scores(True, "", got, tuple(e.pair for e in edges), w, rms, max(pivots) / min(pivots))


@dataclass(frozen=True)
class View:
    """One horizon's evidence about a candidate pair, its own edge left out."""
    horizon: str
    known: bool
    why: str = ""
    base: float | None = None
    quote: float | None = None
    differential: float | None = None
    change: float | None = None                 # None: unknown (the usable pairs changed)
    base_rank: int | None = None                # 1 the strongest; None when tied
    quote_rank: int | None = None
    base_support: tuple = (0, 0)                # its other pairs that rose with it / fell
    quote_support: tuple = (0, 0)
    end: datetime | None = None


def _support(edges: Sequence[Edge], c: str) -> tuple[int, int]:
    """(up, down): how many of c's own pairs show it rising or falling; unchanged ones count in neither, but stay in the
    total the majority is taken of (len of its pairs)."""
    up = down = 0
    for e in edges:
        r = e.r if e.base == c else -e.r if e.quote == c else 0.0
        up, down = up + (r > 0), down + (r < 0)
    return up, down


def majority(edges: Sequence[Edge], c: str, strong: bool) -> bool:
    n = sum(c in (e.base, e.quote) for e in edges)
    up, down = _support(edges, c)
    return 2 * (up if strong else down) > n


def _rank(s: Mapping[str, float], c: str) -> int | None:
    if any(o != c and math.isclose(v, s[c], rel_tol=0, abs_tol=1e-15) for o, v in s.items()):
        return None                             # an exact tie is not an extreme
    return 1 + sum(v > s[c] for o, v in s.items() if o != c)


def look(horizon: str, edges: Sequence[Edge], pair: str, end: datetime | None = None) -> View:
    """The evidence for a candidate pair without its own edge."""
    rest = [e for e in edges if e.pair != pair]
    got = solve(rest)
    if not got.ok:
        return View(horizon, False, got.why, end=end)
    x, y = pair[:3], pair[3:]
    change = None
    if all(e.previous is not None for e in rest):       # the same pairs one candle earlier, or no answer
        was = solve(rest, previous=True)
        if was.ok:
            change = (got.s[x] - got.s[y]) - (was.s[x] - was.s[y])
    return View(horizon, True, "", got.s[x], got.s[y], got.s[x] - got.s[y], change, _rank(got.s, x), _rank(got.s, y),
                _support(rest, x), _support(rest, y), end)


def opposed_or_unknown(views: Mapping[str, View], edges: Mapping[str, Sequence[Edge]], pair: str, direction: str) -> str | None:
    """Why the currencies do not back `direction` ("up"/"down") for opening the pair; None: they do."""
    up, x, y = direction == "up", pair[:3], pair[3:]
    for h in ("D5", "H4_6"):
        v = views.get(h)
        if v is None or not v.known:
            return f"{h}: {UNKNOWN} ({'not worked out' if v is None else v.why})"
        a, b = (v.base, v.quote) if up else (v.quote, v.base)
        if not a > 0 > b:
            return f"{h}: {x} {v.base:+.5f} and {y} {v.quote:+.5f} do not back {direction}"
        if v.change is None:
            return f"{h}: the change of the difference is {UNKNOWN}"
        if (v.change < 0) if up else (v.change > 0):
            return f"{h}: the difference is shrinking"
        rest = [e for e in edges[h] if e.pair != pair]
        strong, weak = (x, y) if up else (y, x)
        if not majority(rest, strong, True) or not majority(rest, weak, False):
            return f"{h}: most of the pairs of {strong} or {weak} do not show it"
    d = views["D5"]
    s_rank, w_rank = (d.base_rank, d.quote_rank) if up else (d.quote_rank, d.base_rank)
    if s_rank is None or w_rank is None:
        return "D5: tied ranks"
    if s_rank > TOP or w_rank <= len(CURRENCIES) - TOP:
        return f"D5: ranks {s_rank} and {w_rank}: not one of the {TOP} strongest against one of the {TOP} weakest"
    return None


def backs(v: View | None, pair: str, direction: str) -> bool | None:
    """H1_6 for the intraday model: the difference has the direction's sign. None: unknown."""
    return None if v is None or not v.known else (v.differential > 0) if direction == "up" else (v.differential < 0)


def order(cands: Sequence[Mapping]) -> list[Mapping]:
    """Candidates of the same moment, best first. Each: pair, direction, D5 and H4_6 (View), D5_sd and H4_6_sd (the pair's own
    standard deviation of its returns over the last 60), spread_atr."""
    def key(c: Mapping) -> tuple:
        sign = 1 if c["direction"] == "up" else -1
        return (-sign * c["D5"].differential / max(c["D5_sd"], FLOOR_SD), -sign * c["H4_6"].differential / max(c["H4_6_sd"], FLOOR_SD),
                c["spread_atr"], c["pair"])
    return sorted(cands, key=key)


def sd(before: Sequence[float]) -> float:
    return math.sqrt(_variance(before))
