"""The recorded market of the financial tests: real two-sided ticks with their verified clock correction, the economic calendar,
and the dollar comparison's daily series. All read, never written."""
from __future__ import annotations

import csv
import json
import math
from bisect import bisect_right
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np

UTC = timezone.utc
TICKS = Path("/opt/autobot/data/research/ig161/ticks_2024_2026/GBPUSD")
MANIFEST = Path.home() / "autobot_reports/tick_correction_manifest_3e51faf/tick_correction_manifest.csv"
MANIFEST_SHA = "16701ce7"
NEWS = Path("/opt/autobot/data/research/news/finnhub_calendar.json")
STORE = Path("/opt/autobot/data/research/stp_phase_store/GBPUSD")


def manifest() -> dict[date, dict]:
    import hashlib
    raw = MANIFEST.read_bytes()
    if not hashlib.sha256(raw).hexdigest().startswith(MANIFEST_SHA):
        raise ValueError("the tick correction manifest is not the verified one")
    return {date.fromisoformat(r["date"]): r for r in csv.DictReader(raw.decode().splitlines())}


def clean(r: dict | None) -> bool:
    return r is not None and r["status"] == "ok" and r["regime_match"] == "True"


def lag_seconds(d: date) -> int:
    """What is taken from UTC in a file's stamps: they are London's clock less five hours, all year. Measured on 24 December 2026:
    on every one of the 565 weekdays that have candles, the ticks and the candles agree at exactly this lag (to the tenth of a pip
    until the end of 2025), and the 12:30/13:30 UTC releases move the price at it. The manifest's expected lag is an hour out between
    the American and the British clock changes, and five hours out in January and February 2026, so it is not used."""
    noon = datetime(d.year, d.month, d.day, 12, tzinfo=ZoneInfo("Europe/London"))
    return int(noon.utcoffset().total_seconds()) - 5 * 3600


class Ticks:
    """UTC nanoseconds, bid and offer in tenths of a point, one trading week in memory."""

    def __init__(self, days: dict | None = None, spread: float = 1.0):
        self.days, self.spread, self.key = days or manifest(), spread, None
        self.t = self.bid = self.offer = np.zeros(0, np.int64)

    def week(self, start: datetime, end: datetime) -> None:
        if self.key == (start, end):
            return
        parts, d = [], start.date() - timedelta(days=1)
        a, b = int(start.timestamp()) * 10**9, int(end.timestamp()) * 10**9
        while d <= end.date() + timedelta(days=1):
            r, f = self.days.get(d), TICKS / f"{d}.npy"
            if clean(r) and f.exists():
                x = np.load(f)
                t = x[:, 0].astype(np.int64) - lag_seconds(d) * 10**9
                keep = (t >= a) & (t < b)
                parts.append((t[keep], x[keep, 1], x[keep, 2]))
            d += timedelta(days=1)
        if parts:
            t, p, q = (np.concatenate(z) for z in zip(*parts))
            o = np.argsort(t, kind="stable")
            t, p, q = t[o], np.rint(p[o] * 1e5), np.rint(q[o] * 1e5)
            if self.spread != 1.0:                          # wider about the same middle
                m, h = (p + q) / 2, (q - p) / 2 * self.spread
                p, q = np.floor(m - h), np.ceil(m + h)
            ok = q >= p
            self.t, self.bid, self.offer = t[ok], p[ok].astype(np.int64), q[ok].astype(np.int64)
        else:
            self.t = self.bid = self.offer = np.zeros(0, np.int64)
        self.key = (start, end)


def big_news(settings: Any, start: datetime, end: datetime) -> tuple[list, list]:
    """(the big releases of GBP/USD as (time, name), the calendar itself)."""
    from news.calendar import big_news_windows
    events = json.loads(NEWS.read_text())["events"]
    got = {}
    for w in big_news_windows(settings, "GBPUSD", start, end, events):
        got.setdefault(w.release_utc, getattr(w, "event", None) or getattr(w, "name", "") or "big release")
    return sorted(got.items()), events


class DollarProxy:
    """Stage 4's comparison exactly: five-observation returns of the published noon rates, usable from the next calendar day.
    A proxy for rates seen live, not proof that they could have been had then."""

    def __init__(self, folder: Path, lag_days: int = 1):
        def read(n: str) -> dict:
            return {date.fromisoformat(r["date"]): float(r["value"]) for r in csv.DictReader((folder / n).open()) if r["value"] not in ("", ".")}
        e, j = read("eurusd_fred.csv"), read("usdjpy_fred.csv")
        ds = sorted(set(e) & set(j))
        self.at, self.say = [], []
        for k in range(5, len(ds)):
            a, b = math.log(e[ds[k]] / e[ds[k - 5]]), math.log(j[ds[k]] / j[ds[k - 5]])
            self.at.append(datetime(ds[k].year, ds[k].month, ds[k].day, tzinfo=UTC) + timedelta(days=lag_days))
            self.say.append("up" if a > 0 > b else "down" if a < 0 < b else "unresolved")

    def __call__(self, t: datetime) -> str:
        k = bisect_right(self.at, t) - 1
        return "unresolved" if k < 0 or t - self.at[k] > timedelta(days=7) else self.say[k]
