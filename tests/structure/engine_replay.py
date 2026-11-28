"""Review R5: the REAL engine over real days. trading.engine.Trading in replay mode (paper; IG never contacted) runs the
real analyser and the real ten strategies over the final recovered candles (the Phase 2 18:29 fixture with the
Saturday recovery's files), STP's file as Phase 2's replay published it after each tracker run (ReplaySource), and the
real STP gate, entry filters, structural coherence check, safety rules and order sender, as trading/replay_check.py
and tests/stp/harness.py replay_day do. No idea is constructed. Works on any tree from 695cfed (the switch is simply
left out where the tree has no STRUCTURAL_COHERENCE)."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

UTC = timezone.utc
WEEK_OPEN = datetime(2026, 11, 22, 22, 0, tzinfo=UTC)
END = datetime(2026, 11, 27, 18, 25, tzinfo=UTC)


def run(fixture_dir: Path, snapshots: list[dict], folder: Path, structure: bool | None, gate: bool,
        end: datetime = END) -> dict:
    from prices.store import CandleStore
    from stp.source import ReplaySource
    from tests.stp.harness import Alerts, Over, PretendIG, live_settings
    from trading.engine import Trading
    sw = {"stp_opportunities": True, "stp_bidirectional": True, "stp_authorises_entries": gate}
    if structure is not None:
        sw["structural_coherence"] = structure
    folder = Path(folder)
    s = Over(live_settings(folder / "s", **sw), folder)
    store = CandleStore(Path(fixture_dir) / "candles" / "GBPUSD", 10**6, warn=lambda m: None)
    clock = {"t": WEEK_OPEN, "processing": WEEK_OPEN}
    engine = Trading(s, store, PretendIG(), Alerts(), trading_on=False, now=lambda: clock["t"],
                     replay_end=datetime(2026, 11, 27, 22, 0, tzinfo=UTC), calendar=[])
    src = ReplaySource(snapshots, now=lambda: clock["processing"])
    if gate:
        engine.runner.stp = src
    if structure:
        engine.structure_source = src
        p = Path(s.planner.folder) / s.market.pair
        p.mkdir(parents=True, exist_ok=True)
    engine.start(WEEK_OPEN)
    for c in store.read_range("5m", WEEK_OPEN, end):
        if c.end > end:
            break
        clock["t"], clock["processing"] = c.start, c.end
        engine.on_candle(c.end)
    return {"settings": s, "engine": engine, "records": records(s)}


REF = re.compile(r"AB\d{12}-[0-9a-f]{8}|PAPER-AB\d{12}-[0-9a-f]{8}")


def records(s: Any) -> dict[str, list[dict]]:
    """decisions.jsonl, orders.jsonl and trades.jsonl the run wrote (paper), each line read back, references replaced
    by their order of appearance (they carry a random part)."""
    out = {}
    seen: dict[str, str] = {}

    def norm(text: str) -> str:
        return REF.sub(lambda m: seen.setdefault(m.group(0), f"REF{len(seen) + 1}"), text)
    for name, root in (("decisions", Path(s.records.folder) / s.market.pair / "paper" / "decisions.jsonl"),
                       ("trades", Path(s.records.folder) / s.market.pair / "paper" / "trades.jsonl"),
                       ("orders", Path(s.orders.folder) / s.market.pair / "paper_orders.jsonl")):
        out[name] = [json.loads(norm(x)) for x in root.read_text().splitlines()] if root.exists() else []
    return out


def without_structure(rows: list[dict]) -> list[dict]:
    """The decisions with the SCA's own lines and steps removed (what the run would have written without it)."""
    out = []
    for r in rows:
        if str(r.get("kind", "")).startswith("structure "):
            continue
        out.append(r)
    return out
