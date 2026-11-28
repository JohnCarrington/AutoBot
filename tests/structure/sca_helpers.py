"""Synthetic helpers for the structural coherence tests (Phase 3; tests/technical/test_structural_coherence*.py). Prices
are chart (sell) prices in IG points; GBPUSD has 1 point per pip in these settings (market.points_per_pip), so 3 pips
of STP's NEAR and of its D-20 break are 3.0. Nothing here contacts IG or reads production files."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from prices.model import Candle

UTC = timezone.utc
NOW = datetime(2026, 11, 27, 14, 7, 30, tzinfo=UTC)          # a Friday, during trading hours


def iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def candle(start: datetime, o: Any, h: Any, l: Any, c: Any, tf: str = "5m", spread: Any = "1") -> Candle:
    minutes = {"5m": 5, "1h": 60, "4h": 240}[tf]
    sp = D(str(spread))
    o, h, l, c = (D(str(x)) for x in (o, h, l, c))
    return Candle(tf, start, start + timedelta(minutes=minutes), o + sp, h + sp, l + sp, c + sp, o, h, l, c)


class Store:
    """A candle store in memory: read_range, read_day, days, get."""

    folder = Path("/nonexistent/candles/GBPUSD")      # the pair's folder name (config.pairs.check_same_pair)

    def __init__(self, candles: list[Candle] | None = None):
        self.c: dict[str, dict[datetime, Candle]] = {}
        for x in candles or []:
            self.add(x)

    def add(self, x: Candle) -> None:
        self.c.setdefault(x.timeframe, {})[x.start] = x

    def read_range(self, tf: str, start: datetime, end: datetime) -> list[Candle]:
        return [v for k, v in sorted(self.c.get(tf, {}).items()) if start <= k < end]

    def days(self, tf: str) -> list:
        return sorted({k.date() for k in self.c.get(tf, {})})

    def read_day(self, tf: str, day: Any) -> list[Candle]:
        return [v for k, v in sorted(self.c.get(tf, {}).items()) if k.date() == day]

    def get(self, tf: str, start: datetime) -> Candle | None:
        return self.c.get(tf, {}).get(start)


def fresh_store(now: datetime = NOW, price: Any = "13100", extra: list[Candle] | None = None) -> Store:
    """Every 5-minute candle of the hour before `now` (so the price is fresh), flat at `price`, plus `extra`."""
    from prices.calendar import floor_5m
    end = floor_5m(now)
    xs = [candle(end - timedelta(minutes=5 * k), price, price, price, price) for k in range(1, 13)]
    st = Store(xs)
    for x in extra or []:
        st.add(x)
    return st


def opp(oid: str, trade: str, low: Any, high: Any, status: str = "ACTIVE", zbc: Any = "default",
        created: str = "2026-11-27T10:00:03Z", gaps: list | None = None, lineage: str | None = None) -> dict:
    """One STP opportunity as current.json carries it (only the fields STP's checks read)."""
    low, high = D(str(low)), D(str(high))
    sell = trade == "SELL"
    if zbc == "default":
        zbc = high + 3 if sell else low - 3
    dest = (low - 40, low - 35) if sell else (high + 35, high + 40)
    o = {"id": oid, "trade": trade, "status": status, "label": {"ACTIVE": "Watch & Wait"}.get(status, status.title()),
         "created_utc": created, "lineage": lineage or oid, "lineage_created_utc": created,
         "entry_zone": {"low": format(low, "f"), "high": format(high, "f"), "class": "Major"},
         "destinations": {"primary": {"price": format(dest[0] if sell else dest[1], "f"),
                                      "zone": {"low": format(dest[0], "f"), "high": format(dest[1], "f")}}},
         "invalidation": {"zone_break_close": None if zbc is None else format(D(str(zbc)), "f"),
                          "destination_first_applies": True}}
    if gaps is not None:
        o["data_gaps"] = gaps
    return o


def state(opps: list[dict], now: datetime = NOW, lineages: dict | None = None, **extra: Any) -> dict:
    return {"opportunities": opps, "written_utc": iso(now - timedelta(minutes=1)), "current": True,
            "lineages": lineages or {}} | extra


def idea(strategy: str, direction: str, entry: Any, t: datetime = NOW, rejection: datetime | None = None,
         context: dict | None = None) -> Any:
    from strategies.common import Idea
    ctx = dict(context or {})
    if rejection is not None:
        ctx["rejection_candle"] = iso(rejection)
    return Idea("GBPUSD", strategy, direction, t, D(str(entry)), "trend", "up", None, "no clear direction",
                [], True, "", ctx)


def settings(tmp: Path, **switches: Any) -> Any:
    """The real settings.toml with the pretend switches, STP's opportunities on, STRUCTURAL_COHERENCE on unless given;
    the record, order and planner folders in `tmp`."""
    from config.settings_loader import load_settings
    from tests.conftest import PRETEND_SWITCHES
    from tests.stp.harness import Over
    sw = {"STP_OPPORTUNITIES": "on", "STP_BIDIRECTIONAL": "on", "STRUCTURAL_COHERENCE": "on",
          "ONE_SIGNAL_ONE_TRADE": "on"} | {k.upper(): ("on" if v is True else "off" if v is False else v)
                                           for k, v in switches.items()}
    keep = [l for l in PRETEND_SWITCHES.splitlines() if l.split("=")[0] not in sw]
    tmp.mkdir(parents=True, exist_ok=True)
    p = tmp / "switches.env"
    p.write_text("\n".join(keep + [f"{k}={v}" for k, v in sw.items()]) + "\n")
    return Over(load_settings(switches_from=p).for_pair("GBPUSD"), tmp)


def findings(a: Any) -> dict[str, tuple]:
    """{opportunity: (state, form)} for every finding that has a state."""
    return {f.opportunity: (f.state, f.form) for f in a.findings if f.state}


def source(st: dict | None) -> Any:
    return SimpleNamespace(state_at=lambda t=None: st, version=lambda t=None: None)


def disk_store(folder: Path, mem: Store) -> Any:
    """The same candles in a real candle store on disk (what the engine's MemoStore reads)."""
    from prices.store import CandleStore
    st = CandleStore(Path(folder) / "candles" / "GBPUSD", 10**6, warn=lambda m: None)
    for tf in mem.c:
        for x in mem.read_range(tf, datetime(2000, 1, 1, tzinfo=UTC), datetime(2100, 1, 1, tzinfo=UTC)):
            st.add(x)
    return st
