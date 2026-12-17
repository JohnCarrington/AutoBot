"""The STP projection engine: compute(settings, store, as_of) -> ProjectionState.

Design: autobot_reports stp_projection_functional_design_step1_20261216.md revision 2 (082760d), F1-F4.
Pure Python (stdlib + Decimal). The definitions are the research references', ported and tested for equality
(research/stp_projection/EQUIVALENCE.md):
  td.py       DeMark (demark_methodology_20261205/td.py, 1dc1fb0), with amendment A1 applied when reading events;
  bars.py     bar building (demark_methodology_20261205/bars.py);
  swings.py   S1 zigzag 1.5 x ATR14, legs, Fibonacci extensions (termination_model_20261206/dataset.py, b458cfd),
              with the owner-approved swing-flip correction (16 Dec; original=True keeps the recorder rule);
  features.py the reversal-model features and every row gate of the recorder;
  extent.py   the frozen 1h/4h reversal models as JSON trees.

Data: 5-minute candles (sell = chart price; buy for the mid check) from `store`, plus, for days the store does
not hold, from the optional `history` store(s) (the STP validation store has the same layout). The recorder reads
the validation store before 18 Nov 2026 and the production store from then; both hold identical candles where they
overlap (checked in EQUIVALENCE.md), so "the store first, history for the days it lacks" reads the same candles.
In production the engine reads ONLY the production store (history=None, the default; roadmap ruling, 16 Dec 2026:
reading any other store is the owner's decision). `history` exists for tests and equivalence checks.

Windows, as the live recorder (observe.py swing_records): the 1h analysis reads 5-minute candles from the UTC date
(as_of - 160 days), the 4h analysis from (as_of - 400 days). The TD block reads 5m/15m/30m from (as_of - N days),
N = 10/30/60 (settable), and 1h from the 1h analysis window.

Causality: only 5-minute candles that had finished by as_of (start + 5 min <= as_of) are read, and a bar is used
only once it is known (its close time <= as_of): a bar is known at its end, not its start.

Times: move origin / A / B / extreme times are bar STARTS (the recorder's convention: the bar holding that price);
event times (reversal_utc, from_utc, cd13 utc, perfected_utc, completed_bar_end_utc) are bar ENDS, when the event
became known; completed_utc is the start of the setup's bar 9.
"""
import csv
import gzip
import os
from bisect import bisect_left
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from planner.projection import bars as bars_mod
from planner.projection import extent as extent_mod
from planner.projection import swings as sw
from planner.projection import td
from planner.projection.features import Frame

UTC = timezone.utc
FIVE = timedelta(minutes=5)
DEFAULTS = dict(swing_1h_days=160, swing_4h_days=400, td_5m_days=10, td_15m_days=30, td_30m_days=60, cd13_keep=3)
TD_TFS = ("5m", "15m", "30m", "1h")


# ---------------------------------------------------------------------------------------------------------------
# candle access, with a per-day cache of parsed files (deterministic: keyed by the file's size and change time)
# ---------------------------------------------------------------------------------------------------------------
_DAY_CACHE: dict = {}


def _stamp(store, day):
    folder = getattr(store, "folder", None)
    if folder is None:
        return None
    for p in (os.path.join(folder, "5m", f"{day.isoformat()}.csv"), os.path.join(folder, "5m", f"{day.isoformat()}.csv.gz")):
        try:
            s = os.stat(p)
        except OSError:
            continue
        return (p, s.st_mtime_ns, s.st_size)
    return None


_COLUMNS = ("start_utc", "end_utc", "buy_open", "buy_high", "buy_low", "buy_close",
            "sell_open", "sell_high", "sell_low", "sell_close", "parts", "expected_parts")


def _read_store(store, day):
    for c in store.read_day("5m", day):
        yield (c.start, float(c.buy_open), float(c.buy_high), float(c.buy_low), float(c.buy_close),
               float(c.sell_open), float(c.sell_high), float(c.sell_low), float(c.sell_close))


def _read_file(path):
    """A store day file read directly (the store's own format, prices/store.py; plain file preferred over .gz as
    the store does). float(text) equals float(Decimal(text)), so the prices are the store reader's."""
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", newline="") as fh:
        r = csv.reader(fh)
        head = next(r, None)
        if head is None or tuple(head) != _COLUMNS:
            raise ValueError(f"{path}: not a candle store file")
        for row in r:
            t = datetime.fromisoformat(row[0])          # "...Z" -> UTC (Python 3.11+)
            yield (t, float(row[2]), float(row[3]), float(row[4]), float(row[5]),
                   float(row[6]), float(row[7]), float(row[8]), float(row[9]))


def _read_day(store, day):
    """[(sell dict, mid dict)] for one day file, floats; cached while the file is unchanged."""
    st = _stamp(store, day)
    key = (str(getattr(store, "folder", id(store))), day)
    if st is not None:
        hit = _DAY_CACHE.get(key)
        if hit is not None and hit[0] == st:
            return hit[1]
    rows = []
    for t, bo, bh, bl, bc, so, sh, sl, sc in (_read_file(st[0]) if st is not None else _read_store(store, day)):
        rows.append((dict(t=t, o=so, h=sh, l=sl, c=sc),
                     dict(t=t, o=(bo + so) / 2, h=(bh + sh) / 2, l=(bl + sl) / 2, c=(bc + sc) / 2)))
    if st is not None:
        _DAY_CACHE[key] = (st, rows)
    return rows


def load_candles(store, history, start_day, as_of, history_first_before=None):
    """(sell, mid): 5-minute candles from start_day (UTC date of the candle start) that had finished by as_of,
    oldest first. Days come from `store`, else from the first `history` store that holds them; for days before
    history_first_before (a date), history wins over the store (the recorder's 18 Nov 2026 switch)."""
    sources = [store] + list(history or [])
    have = {}
    for s in reversed(sources):          # the store wins over history
        for d in s.days("5m"):
            if start_day <= d <= as_of.date():
                have[d] = s
    if history_first_before is not None:
        for s in reversed(list(history or [])):
            for d in s.days("5m"):
                if start_day <= d <= as_of.date() and d < history_first_before:
                    have[d] = s
    rows = {}
    for d in sorted(have):
        for sell, mid in _read_day(have[d], d):
            rows[sell["t"]] = (sell, mid)
    sell, mid = [], []
    for t in sorted(rows):
        if t + FIVE > as_of:
            continue
        a, b = rows[t]
        sell.append(a)
        mid.append(b)
    return sell, mid


# ---------------------------------------------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------------------------------------------
def P(x):
    """float price -> Decimal at 0.1 point (exactly round(x, 1))."""
    return None if x is None else extent_mod.price(x)


def _iso(t):
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _plain(v):
    if isinstance(v, Decimal):
        return format(v, "f")
    if isinstance(v, datetime):
        return _iso(v)
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, float):
        return v if v == v else None
    return v


def _setting(settings, name, override):
    if name in override:
        return override[name]
    sec = getattr(settings, "stp_projection", None) if settings is not None else None
    v = getattr(sec, name, None) if sec is not None else None
    return DEFAULTS[name] if v is None else type(DEFAULTS[name])(v)


# ---------------------------------------------------------------------------------------------------------------
# the S1 move, Fibonacci levels and the reversal extent
# ---------------------------------------------------------------------------------------------------------------
def move_of(frame):
    """The active move at the frame's last bar, or None (ATR not ready or fewer than 3 swings)."""
    if not frame.B:
        return None, None
    s = frame.st[-1]
    if s is None:
        return None, None
    ls = sw.leg_stats(frame.swings, s["nsw"], s["d"])
    if ls is None:
        return None, None
    O, A, Bp, legn = ls
    B = frame.B
    conf = O[3]
    began_by_reversal = frame.st[conf] is not None and frame.st[conf]["rev"] and frame.st[conf]["nsw"] == s["nsw"]
    mv = dict(dir=s["d"],
              origin=dict(price=P(O[1]), utc=B[O[2]]["t"]),
              A=dict(price=P(A[1]), utc=B[A[2]]["t"]),
              B=dict(price=P(Bp[1]), utc=B[Bp[2]]["t"]),
              extreme=P(s["E"]), extreme_utc=B[s["iE"]]["t"],
              atr=P(frame.atr[-1]),
              reversal_utc=B[conf]["known"] if began_by_reversal else None,
              terminated_extreme=P(frame.st[conf]["term"][1]) if began_by_reversal else None,
              leg_n=legn)
    raw = dict(O=O, A=A, B=Bp, E=s["E"], d=s["d"], conf=conf if began_by_reversal else None)
    return mv, raw


def fib_of(raw):
    if raw is None:
        return {}, []
    fl = sw.fib_levels(raw["O"], raw["A"], raw["B"], raw["d"])
    sg = -1 if raw["d"] == "down" else 1
    E = raw["E"]
    ahead = sorted(((k, v) for k, v in fl.items() if sg * (v - E) > 0), key=lambda kv: sg * (kv[1] - E))
    return {k: P(v) for k, v in fl.items()}, [(k, P(v)) for k, v in ahead]


def extent_of(frame, raw):
    """The reversal-model projection of the current move (from its own reversal row), or None."""
    if raw is None or raw["conf"] is None:
        return None
    row = frame.reversal_row(raw["conf"])
    if row is None:
        return None
    sg = -1 if row["dir"] == "down" else 1
    q = extent_mod.project(frame.tf, row["feats"], row["E0"], sg, row["atr"])
    out = {k: q[k] for k in extent_mod.Q_KEYS}
    out.update(from_utc=frame.B[row["i"]]["known"], terminated_extreme=P(row["E0"]), dir=row["dir"],
               atr=P(row["atr"]), y=[float(v) for v in q["y"]],
               features={k: (None if v != v else v) for k, v in row["feats"].items()})
    return out


# ---------------------------------------------------------------------------------------------------------------
# the TD block
# ---------------------------------------------------------------------------------------------------------------
def _prior_move(B, atr, i):
    """Stage 1 precompute ext_up / ext_down at bar i: 'down' if ext_down >= ext_up else 'up' (None without ATR)."""
    a = atr[i]
    if a != a or not a:
        return None
    lo20 = min(x["l"] for x in B[max(0, i - 19):i + 1])
    hi20 = max(x["h"] for x in B[max(0, i - 19):i + 1])
    c = B[i]["c"]
    return "down" if (hi20 - c) / a >= (c - lo20) / a else "up"


def td_block(B, S, E, keep=3):
    """{buy, sell, tdst_active, cd13, _latest} from one timeframe's bars and td events (sell price)."""
    C = [b["c"] for b in B]
    atr = None
    out = dict(buy=None, sell=None, tdst_active=dict(buy=None, sell=None), cd13=[])
    latest_any = None
    for side in ("buy", "sell"):
        setups = [e for e in E if e["kind"] == "setup9" and e["side"] == side]
        if not setups:
            continue
        e = setups[-1]
        i = e["i"]
        if latest_any is None or i > latest_any[1]:
            latest_any = (side, i)
        # A1: a deferred perfection counts only while its setup is still the latest same-side setup 9; the latest
        # setup is, by construction, still the latest, so its own perfected_later event (if any) counts.
        later = [x for x in E if x["kind"] == "perfected_later" and x["side"] == side and x["setup_i"] == i]
        if e["perfected"]:
            perfected, perf_at = True, B[i]["known"]
        elif later:
            perfected, perf_at = True, B[later[0]["i"]]["known"]
        else:
            pend = S[-1]["pending_perfection"][side] is not None and S[-1]["last_setup"][side] == i
            perfected, perf_at = (None if pend else False), None
        after = C[i + 1:]
        if side == "buy":
            risk_intact = not any(c < e["risk"] for c in after)
            tdst_open = not any(c > e["tdst"] for c in after)
        else:
            risk_intact = not any(c > e["risk"] for c in after)
            tdst_open = not any(c < e["tdst"] for c in after)
        if atr is None:
            atr = sw.atr14(B)
        out[side] = dict(completed_utc=B[i]["t"], completed_bar_end_utc=B[i]["known"], perfected=perfected,
                         perfected_at_completion=bool(e["perfected"]), perfected_utc=perf_at,
                         tdst=P(e["tdst"]), risk=P(e["risk"]), risk_intact=risk_intact, size=P(e["size"]),
                         prior_move=_prior_move(B, atr, i))
        out["tdst_active"][side] = P(e["tdst"]) if tdst_open else None
    cds = [x for x in E if x["kind"] == "cd13"]
    out["cd13"] = [dict(side=x["side"], utc=B[x["i"]]["known"], risk=P(x["risk"])) for x in cds[-keep:]]
    out["_latest"] = None if latest_any is None else (latest_any[0], B[latest_any[1]]["t"])
    return out


def _latest_setup9(B, E):
    s = [e for e in E if e["kind"] == "setup9"]
    return None if not s else (s[-1]["side"], B[s[-1]["i"]]["t"])


# ---------------------------------------------------------------------------------------------------------------
# the state and the API
# ---------------------------------------------------------------------------------------------------------------
@dataclass
class ProjectionState:
    as_of: datetime
    move_1h: dict | None
    fib: dict
    fib_ahead: list
    extent: dict
    td: dict
    move_4h: dict | None = None
    meta: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return _plain(dict(as_of=self.as_of, move_1h=self.move_1h, fib=self.fib, fib_ahead=self.fib_ahead,
                           extent=self.extent, td=self.td, move_4h=self.move_4h, meta=self.meta))


def compute(settings: Any, store: Any, as_of: datetime, *, history=None, history_first_before=None,
            mid: bool = True, s1_original: bool = False, **override) -> ProjectionState:
    """The projection state at as_of from finished candles only.

    history: optional store or list of stores read for the days `store` does not hold (the recorder's 160- and
    400-day windows reach back before the production 5-minute store begins).
    history_first_before: optional date; days before it are read from history even where the store holds them
    (date(2026, 11, 18) reproduces the recorder's file choice exactly; default None: the store wins).
    mid: also compute the TD counts on mid prices and report whether the latest setup 9 agrees (td[tf].mid_agrees).
    s1_original: the recorder's uncorrected S1 zigzag, for tests and the equivalence checks only (the engine's S1 is
    the owner-approved swing-flip correction; swings.zigzag, S1_CORRECTION.md).
    override: any DEFAULTS key (window days, cd13_keep), else [stp_projection] in settings, else DEFAULTS.
    """
    as_of = as_of.astimezone(UTC)
    if history is not None and not isinstance(history, (list, tuple)):
        history = [history]
    cfg = {k: _setting(settings, k, override) for k in DEFAULTS}
    longest = max(cfg["swing_1h_days"], cfg["swing_4h_days"], cfg["td_5m_days"], cfg["td_15m_days"],
                  cfg["td_30m_days"])
    start_all = (as_of - timedelta(days=longest)).date()
    sell_all, mid_all = load_candles(store, history, start_all, as_of, history_first_before)
    starts = [c["t"] for c in sell_all]

    def window(days):
        d = (as_of - timedelta(days=days)).date()          # the recorder: files from this UTC date on
        return bisect_left(starts, datetime(d.year, d.month, d.day, tzinfo=UTC))

    k1 = window(cfg["swing_1h_days"])
    k4 = window(cfg["swing_4h_days"])
    c5_1h, c5_4h = sell_all[k1:], sell_all[k4:]
    f1 = Frame(c5_1h, "1h", as_of, original=s1_original) if c5_1h else None
    f4 = Frame(c5_4h, "4h", as_of, original=s1_original) if c5_4h else None
    move_1h, raw1 = move_of(f1) if f1 else (None, None)
    move_4h, raw4 = move_of(f4) if f4 else (None, None)
    fib, fib_ahead = fib_of(raw1)
    ext = {"1h": extent_of(f1, raw1) if f1 else None, "4h": extent_of(f4, raw4) if f4 else None}

    tdb = {}
    for tf in TD_TFS:
        if tf == "1h":
            k = k1
        else:
            k = window(cfg[f"td_{tf}_days"])
        cs = sell_all[k:]
        if tf == "1h" and f1 is not None:
            B, S, E = f1.B, f1.S, f1.E
        else:
            B = [b for b in bars_mod.build(cs, tf) if b["known"] <= as_of]
            S, E = td.sequential(B, dict(light=True, last_state_only=True))
        blk = td_block(B, S, E, cfg["cd13_keep"]) if B else dict(buy=None, sell=None,
                                                                 tdst_active=dict(buy=None, sell=None), cd13=[],
                                                                 _latest=None)
        agrees = None
        if mid:
            Bm = [b for b in bars_mod.build(mid_all[k:], tf) if b["known"] <= as_of]
            _, Em = td.sequential(Bm, dict(light=True, last_state_only=True))
            lm = _latest_setup9(Bm, Em)
            ls = blk["_latest"]
            agrees = None if (ls is None and lm is None) else (ls == lm)
        blk.pop("_latest")
        blk["mid_agrees"] = agrees
        tdb[tf] = blk

    meta = dict(basis="S1" if not s1_original else "S1-original", windows=cfg, candles=len(sell_all),
                first_candle_utc=sell_all[0]["t"] if sell_all else None,
                last_candle_utc=sell_all[-1]["t"] if sell_all else None,
                models={tf: extent_mod.load(tf).source_sha256 for tf in ("1h", "4h")})
    return ProjectionState(as_of=as_of, move_1h=move_1h, fib=fib, fib_ahead=fib_ahead, extent=ext, td=tdb,
                           move_4h=move_4h, meta=meta)
