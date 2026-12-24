"""What production really did on the mandatory days, and what the rebuild says of each of those trades at its own moment.
usage: original.py freeze RECORDS INPUTS   production's trade records (read only) -> INPUTS/original_trades.json
In the replay (replay.py): Ask puts every original trade to the one shared decision at its signal's tick, before that tick is
traded on. The question changes nothing: no order, no state."""
from __future__ import annotations
import json, re, sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
DAYS_ = ("2026-12-22", "2026-12-23"); UTC = timezone.utc
KEEP = ("reference", "strategy", "direction", "market_state", "opened_utc", "entry_price", "open_price", "stop_pips", "stop_price", "take_profit_pips",
        "take_profit_price", "size_gbp_per_pip", "reason", "level", "steps", "premise", "stp", "tick", "opportunity_context", "structural_opportunity", "execution_assessment")
CLOSED = ("closed_utc", "close_price", "how_closed", "close_reason", "pips", "gbp", "result", "best_pips", "half_close", "rest", "closed_by", "stop_moves", "price_source")


def freeze(records: Path, inputs: Path) -> None:
    rows: dict = {}
    for line in records.open():
        r = json.loads(line)
        if (r.get("opened_utc") or "")[:10] not in DAYS_: continue
        x = rows.setdefault(r["reference"], {})
        x.update({k: r[k] for k in (KEEP if r["event"] == "opened" else CLOSED) if k in r})
    out = sorted(rows.values(), key=lambda r: r["opened_utc"])
    assert all(set(CLOSED[:1]) <= set(r) and "strategy" in r for r in out), "a trade without its open or its close"
    (inputs / "original_trades.json").write_text(json.dumps(out, indent=1) + "\n")
    print(len(out), "original trades")


def signal(r: dict) -> datetime:
    """The moment production decided: the tick it names; for the others, the order's reference (made when it was sent)."""
    t = (r.get("tick") or {}).get("signal_utc")
    if t: return datetime.fromisoformat(t.replace("Z", "+00:00"))
    return datetime.strptime(r["reference"][2:14], "%y%m%d%H%M%S").replace(tzinfo=UTC)


def context(r: dict) -> dict:
    """What the strategy knew, from its own record."""
    ctx: dict = {}; steps = " ".join(r.get("steps") or [])
    m = re.findall(r"(\d\d) \w{3} (\d\d):(\d\d) GMT  #\d+ \w+ \w+ reversal", steps)
    if m: ctx["setup_known_utc"] = datetime(2026, 12, int(m[-1][0]), int(m[-1][1]), int(m[-1][2]), tzinfo=UTC) + timedelta(minutes=5)
    m = re.search(r"authorised zone ([\d.]+)-([\d.]+)", steps)
    if m: ctx["stp_plan"] = {"zone": [m[1], m[2]]}
    return ctx


class Ask:
    def __init__(self, inputs: Path, out: Path, start: datetime, end: datetime):
        f = inputs / "original_trades.json"; rows = json.loads(f.read_text()) if f.exists() else []
        self.todo = sorted(((signal(r), r) for r in rows if start <= signal(r) < end), key=lambda x: x[0]); self.out = out; self.done: list = []; self.engine = None
        self.cross: tuple | None = None

    def watch(self, e) -> None:
        """The direct strategy's own crossings, with what the flat-market guard said (it is asked once per crossing only)."""
        self.engine = e; d = e.direct_movement
        if d is None: return
        real = e.authority.crossing

        def crossing(t, direction, *a):
            got = real(t, direction, *a); self.cross = (t, direction, got); return got
        e.authority.crossing = crossing

    def before(self, t: datetime, bid, offer) -> None:
        """Just before the tick at t is given to the engine: the trades decided up to now."""
        while self.todo and self.todo[0][0] <= t: at, r = self.todo.pop(0); self.done.append((at, r, self._one(at, r, bid, offer)))

    def _one(self, at, r, bid, offer) -> dict:
        from types import SimpleNamespace
        e, a = self.engine, self.engine.authority; want = "up" if r["direction"] == "buy" else "down"; ctx = context(r); native = None
        if r["strategy"] == "direct price movement":
            if "EMA pullback" in r["reason"][:40]: ctx["direct_basis"] = "pullback"
            else:
                g = a.guard; b = g.broke; flat, why = g.flat()
                if b is not None and b.used is None: native = None if b.direction == want else f"the unused {b.direction} break comes first"; ctx["direct_basis"] = "break"
                elif flat is not False:
                    from strategies.flat_guard import rotation
                    rr, w = rotation(want, bid, offer if want == "up" else bid, a.ranges(at)); ctx["direct_basis"] = "rotation" if rr else None
                    native = None if rr else f"flat market ({why}); {w}"
                else: ctx["direct_basis"] = "ordinary"
        ppp = Decimal(self.engine.s.market.points_per_pip)
        idea = SimpleNamespace(strategy=r["strategy"], direction=r["direction"], entry_price=bid if a.side == "sell" else offer, context=dict(ctx, edge_entry=True))
        try: why, rec = a._judge(idea, at, (bid, offer), Decimal(r["stop_pips"]) * ppp, None if r["take_profit_pips"] is None else Decimal(r["take_profit_pips"]))
        except Exception as ex: why, rec = f"could not be judged: {type(ex).__name__} {ex}", {}
        uk = at.astimezone(e.s.hours.timezone).time(); sw = e.s.switches; common = []
        if not sw.new_trades_from <= uk < sw.new_trades_until: common.append(f"outside the entry hours {sw.new_trades_from:%H:%M} to {sw.new_trades_until:%H:%M} UK")
        from strategies.common import SWITCH
        key = SWITCH.get(r["strategy"])
        if key is not None and not getattr(sw, key, False): common.append("the strategy is OFF in the rebuild")
        held = [t for t in e.manager.trades.values() if t.open]
        if r["strategy"] != "STP structural" and any(t.direction != r["direction"] and t.strategy != "STP structural" for t in held): common.append("the rebuild holds a trade the other way")
        row = lambda tf: {k: (a.rows.get(tf) or {}).get(k) for k in ("direction", "status")}    # noqa: E731
        d = e.prospective.direction_now() or {}
        return {"common": common, "native": native, "movement": why, "record": rec,
                "held": [f"{t.strategy} {t.direction}" for t in held],
                "evidence": {"1w": row("1w"), "1d": row("1d"), "4h": {k: a.h4.reading().get(k) for k in ("direction", "status", "protected")}, "1h": row("1h"), "5m": row("5m"),
                             "h1_channel": a.h1.candidate(), "immediate": d.get("materialising"), "stopped": a.life.as_dict()["stopped"], "price": [str(bid), str(offer)]}}

    def write(self) -> None:
        (self.out / "original.json").write_text(json.dumps([{"signal_utc": at.isoformat(), "trade": r, "rebuild": x} for at, r, x in self.done], indent=1, default=str) + "\n")


if __name__ == "__main__":
    if sys.argv[1] == "freeze": freeze(Path(sys.argv[2]), Path(sys.argv[3]))
