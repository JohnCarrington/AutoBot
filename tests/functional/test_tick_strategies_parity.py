"""Functional: parity of the production tick strategies with the research (owner, 11 December 2026: "First prove exact
LSR parity against the +742.80 reference and Momentum parity against the original +348.50 reference. Then verify
Momentum's selected trading window against the +398.50 vendor-tick benchmark").

The production recognition and exit code (strategies/tick lsr.py, momentum.py), with the research's conventions around
it (strategies/tick/replay.py: the 2-tick entry and exit delay, 0.3 slippage, the busy rule, float32 prices), on the
tick vendor's archive with the settled clock (2024-25: UK local - 5 h; 2026: fixed UTC-5; D-00, autobot_reports
69ac203), over the research's 50 days. Compared trade by trade (signal, entry and exit nanoseconds, pips, reason) with:

  1. tz_audit_d00/results/recovered_50.csv (autobot_reports 417f1e4): the research's effective hours on the settled
     clock. LSR with the production settings (07:00-18:00 UK, closed 18:55 BST / 19:55 GMT): 148 trades, +742.80.
     Momentum with the research's effective hours (06:00 GMT / 05:00 BST to 19:55 GMT / 18:55 BST): 135, +348.50;
  2. momentum_uk_05_18_50.csv, the reference port's Momentum with the selected window (session 05:00 UK, first entry
     05:30, closed 18:00 UK), the production settings: 134 trades, +398.50.

The archive (98 daily .npy files, 190 MB) is not in the repository: set LSR_MOMENTUM_TICK_ARCHIVE to its folder
(extracted from data/research/ig161/gbpusd_ticks_2024_2026.tar.gz). Without it the test is skipped. About 5 minutes.
"""

import ast
import csv
import os
import struct
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import pytest

from strategies.tick.lsr import LSRParams
from strategies.tick.momentum import MomentumParams
from strategies.tick.replay import run_day
from strategies.tick.session import Seasonal

FIX = Path(__file__).parent / "fixtures" / "tick_parity"
ARCHIVE = os.environ.get("LSR_MOMENTUM_TICK_ARCHIVE")
NS = 1_000_000_000
pytestmark = pytest.mark.skipif(not ARCHIVE, reason="LSR_MOMENTUM_TICK_ARCHIVE (the tick vendor's archive) not given")


def _read_npy(path: Path):
    raw = path.read_bytes()
    assert raw[:6] == b"\x93NUMPY"
    if raw[6] == 1:
        hlen, off = struct.unpack("<H", raw[8:10])[0], 10
    else:
        hlen, off = struct.unpack("<I", raw[8:12])[0], 12
    hdr = ast.literal_eval(raw[off:off + hlen].decode("latin1"))
    assert hdr["descr"] == "<f8" and hdr["shape"][1] == 3
    n = hdr["shape"][0]
    vals = struct.unpack(f"<{3 * n}d", raw[off + hlen: off + hlen + 24 * n])
    return [int(round(vals[3 * k] / 1e6)) * 1_000_000 for k in range(n)], list(vals[1::3]), list(vals[2::3])


def _last_sunday(y, m):
    d = date(y, m, 31)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def true_shift_h(file_date: str) -> int:
    """The settled clock (D-00): 2024-25 labels UK local - 5 h, 2026 fixed UTC-5."""
    d = date.fromisoformat(file_date)
    if d.year >= 2026:
        return 5
    return 4 if _last_sunday(d.year, 3) <= d < _last_sunday(d.year, 10) else 5


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def utc_day(d: str):
    prev = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
    ts, bid, ask = [], [], []
    for fd in (prev, d):
        f = Path(ARCHIVE) / f"{fd}.npy"
        if f.exists():
            t, b, a = _read_npy(f)
            sh = true_shift_h(fd) * 3600 * NS
            ts += [x + sh for x in t]
            bid += b
            ask += a
    y, m, dd = map(int, d.split("-"))
    lo = int(datetime(y, m, dd, tzinfo=timezone.utc).timestamp()) * NS
    keep = sorted((k for k in range(len(ts)) if lo <= ts[k] < lo + 86400 * NS), key=lambda k: ts[k])
    return [ts[k] for k in keep], [f32(bid[k]) for k in keep], [f32(ask[k]) for k in keep]


RESEARCH_HOURS = MomentumParams(session_start=Seasonal(time(5), time(6)), entries_until=Seasonal(time(18, 55), time(19, 55)),
                                close_at=Seasonal(time(18, 55), time(19, 55)))


def _key(strategy, r):
    return (strategy, r["date"], r["side"], int(r["sig_ns"]), int(r["entry_ns"]), int(r["exit_ns"]),
            round(float(r["pips"]), 2), r["reason"])


@pytest.fixture(scope="module")
def runs():
    from tests.stp.harness import live_settings
    s = live_settings()
    lsr, mom = LSRParams.from_settings(s), MomentumParams.from_settings(s)
    lsr = LSRParams(**{k: (float(v) if not isinstance(v, Seasonal) else v) for k, v in vars(lsr).items()})
    mom = MomentumParams(**{k: (float(v) if not isinstance(v, (Seasonal, bool)) else v) for k, v in vars(mom).items()})
    out = {"lsr": [], "research_hours": [], "production": []}
    for d in (FIX / "dates_50.txt").read_text().split():
        ts, bid, ask = utc_day(d)
        for name, kw in (("lsr", {"lsr": lsr}), ("research_hours", {"momentum": RESEARCH_HOURS}),
                         ("production", {"momentum": mom})):
            trades, _ = run_day(ts, bid, ask, 1e-4, **kw)
            out[name] += [dict(t, date=d, side="LONG" if t["side"] == 1 else "SHORT") for t in trades]
    return out


def test_lsr_exact_parity_148_trades_742_80(runs):
    ref = [r for r in csv.DictReader((FIX / "recovered_50.csv").open()) if r["strategy"] == "LSR"]
    assert sorted(_key("LSR", r) for r in runs["lsr"]) == sorted(_key("LSR", r) for r in ref)
    assert len(runs["lsr"]) == 148 and round(sum(t["pips"] for t in runs["lsr"]), 2) == 742.80


def test_momentum_exact_parity_135_trades_348_50_on_the_research_hours(runs):
    ref = [r for r in csv.DictReader((FIX / "recovered_50.csv").open()) if r["strategy"] == "M"]
    assert sorted(_key("M", r) for r in runs["research_hours"]) == sorted(_key("M", r) for r in ref)
    assert len(ref) == 135 and round(sum(t["pips"] for t in runs["research_hours"]), 2) == 348.50


def test_momentum_selected_window_05_18_uk_134_trades_398_50(runs):
    ref = list(csv.DictReader((FIX / "momentum_uk_05_18_50.csv").open()))
    assert sorted(_key("M", r) for r in runs["production"]) == sorted(_key("M", r) for r in ref)
    assert len(ref) == 134 and round(sum(t["pips"] for t in runs["production"]), 2) == 398.50
