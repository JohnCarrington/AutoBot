"""Functional regression (owner, 9 December 2026: priority production correction). Live on 9 December the STP
structural buy AB261209070745-68dc2060 was half closed at 07:16 (13010.9, +2.7 pips on half), taken over at the 09:35
restart (saved state: half_done, half_pips 2.7, half_share 0.5) and closed by IG at its take profit 13035.5 at 11:56:24;
booking that close raised StopIteration in trading/engine.py _after_bars (the half close was in the saved state but not
among the restored trade's decisions), and trading stopped for the rest of the day.

Here, through the real engine, order sender and trade manager, with a pretend IG (nothing contacts IG), one trade's
whole life: it opens; it is half closed; the service restarts and the rest is taken over; IG closes the rest at its
take profit; the trade is booked once, with the half at its own level and the rest at IG's; and trading carries on
(the next idea is opened). Also: an older order journal with no level for its half close, and no saved state."""

import json
from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from config.settings_loader import load_settings
from strategies.common import BREAKOUT, BUY, SELL, STP_STRUCTURAL
from tests.technical import test_trading as tt
from tests.technical.test_orders import Over, PretendIG

WED = tt.WED
ON = ("slow_grind", "ema_pullback", "bollinger_bounce", "range_trade", "breakout", "level_reversal",
      "bollinger_bounce_5m", "stp_structural", "stp_opportunities", "stp_bidirectional")
PLAN = {"opportunity": "STP-T-2", "lineage": "STP-T-2", "test": 1, "key": "STP-T-2#t1",
        "type": "countertrend reversal", "trade": "BUY", "zone": ["13395", "13405"], "zone_break": "13392",
        "structure_break": "13350", "stop_buffer_pips": "4", "stop_price": "13388", "intermediate": "13408",
        "primary": "13420", "extended": "13440", "planned_utc": "2026-11-04T10:00:00Z"}
FILL = D("13400.5")                                         # the pretend IG's fill
HALF_AT, TP_AT = D("13420"), D("13440")                     # +19.5 pips on half, +39.5 pips on the rest


@pytest.fixture
def S(pretend_switches, tmp_path):
    s = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    return Over(s, switches={k: True for k in ON} | {"trading": True},
                orders={"folder": tmp_path / "orders"}, trade_manager={"folder": tmp_path / "tm"},
                safety={"folder": tmp_path / "safety"}, records={"folder": tmp_path / "records"},
                trading={"pause_file": tmp_path / "control" / "pause_new_trades"},
                dashboard={"status_folder": tmp_path / "status"})


class HalfIG(PretendIG):
    """The pretend IG, confirming a bot's close at the level the trade manager asked for (as IG did at 07:16)."""
    def __init__(self):
        super().__init__(available=95000.0)
        self.close_level = None

    def request(self, method, path, version, body=None, *, what, headers=None):
        r = super().request(method, path, version, body, what=what, headers=headers)
        if method == "POST" and path == "/positions/otc" and (headers or {}).get("_method") == "DELETE":
            ref = r.body["dealReference"]
            if self.confirms.get(ref, {}).get("dealStatus") == "ACCEPTED":
                self.confirms[ref] |= {"level": float(self.close_level), "profit": None}
        return r


def bar(k, o, h, l, c):
    return tt.candle(WED + timedelta(minutes=5 * k), o, h, l, c)


def stp_idea(t):
    i = tt.idea(STP_STRUCTURAL, t, BUY, "13400")
    i.context = {"stp_plan": dict(PLAN), "stop_price": D(PLAN["stop_price"])}
    return i


def engine(S, monkeypatch, candles, ideas, ig, clock):
    from strategies.stp_structural import strategy as stp
    monkeypatch.setattr(stp, "entry_check", lambda *a, **k: SimpleNamespace(ok=True, plan=dict(PLAN), steps=[], reasons=[]))
    monkeypatch.setattr(stp, "structural_break", lambda *a, **k: None)      # no hourly or 4-hour candles here
    e, ig, tracker, clock, quote = tt.make(S, monkeypatch, candles, ideas, trading_on=True, ig=ig, clock=clock)
    quote["q"] = (D("13399.0"), D("13400.5"))               # the ask inside the zone
    return e, quote


def feed(e, ig, clock, quote, candles):
    for c in candles:
        clock["t"] = c.end
        quote["q"] = (c.sell_close, c.buy_close)
        ig.close_level = HALF_AT
        e.on_candle(c.end)
        e.on_price(SimpleNamespace(time=c.end, sell=c.sell_close, buy=c.buy_close))   # the 11:56 path: on_price


def trades_rows(S):
    f = S.records.folder / "GBPUSD" / "trades.jsonl"
    return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []


def the_day(S, monkeypatch, *, journal_level=True, saved_state=True):
    """Open, half close, restart, IG's take profit, and the next idea after it. Returns what is needed to check."""
    ig, clock = HalfIG(), {"t": WED}
    before = [bar(0, 13399, 13401, 13398, 13399),             # the idea in the candle at 0; opened at its close
              bar(1, 13401, 13410, 13400, 13409),
              bar(2, 13409, 13421, 13408, 13419)]             # the bid reaches the primary 13420: half closed
    e, quote = engine(S, monkeypatch, before, {before[0].start: [stp_idea(before[0].start)]}, ig, clock)
    e.start(WED)
    feed(e, ig, clock, quote, before)
    (ref,) = [r for r, t in e.sender.trades.items() if t.strategy == STP_STRUCTURAL]
    first = e.manager.trades[ref]
    assert first.half_done and first.half_pips == D("19.5") and first.open

    if not journal_level:                                    # an older journal: the half close without its level
        f = e.sender.journal
        rows = [json.loads(x) for x in f.read_text().splitlines()]
        for r in rows:
            if r["event"] == "half closed":
                r["level"] = None
        f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    if not saved_state:
        (S.trade_manager.folder / "GBPUSD" / "open_trades.json").write_text("{}\n")

    # the service restarts: a new engine on the same records and the same IG
    after = [bar(3, 13419, 13430, 13415, 13428),
             bar(4, 13428, 13441, 13427, 13439),             # IG's take profit 13440 (the bid), closed by IG
             bar(5, 13439, 13440, 13436, 13437),
             bar(6, 13437, 13438, 13434, 13435)]             # a breakout idea: trading carries on
    clock["t"] = before[-1].end
    again, quote = engine(S, monkeypatch, after, {after[2].start: [tt.idea(BREAKOUT, after[2].start, SELL, "13437")]},
                          ig, clock)
    again.start(before[-1].end)
    rest = again.manager.trades[ref]
    feed(again, ig, clock, quote, after[:1])
    (pos,) = [p for p in ig.positions if p["position"]["dealReference"] == ref or p["position"]["size"] == 5.0]
    ig.system_close(pos["position"]["dealId"], float(TP_AT), "2026-11-04T10:24:10", stop=float(FILL),
                    limit=float(TP_AT))
    feed(again, ig, clock, quote, after[1:])
    return SimpleNamespace(e=again, ig=ig, ref=ref, rest=rest, rows=trades_rows(S))


def test_a_half_closed_trade_taken_over_at_a_restart_is_booked_once_when_ig_closes_the_rest(S, monkeypatch):
    d = the_day(S, monkeypatch)
    assert d.e.trading_on and d.e.alerts.sent == []                         # no "Trading stopped" problem
    assert not d.rest.open and d.rest.decisions[-1].kind == "take profit hit at IG"
    (opened,) = [r for r in d.rows if r["event"] == "opened" and r["reference"] == d.ref]
    (closed,) = [r for r in d.rows if r["event"] == "closed" and r["reference"] == d.ref]
    assert D(closed["close_price"]) == TP_AT
    assert D(closed["half_close"]["price"]) == HALF_AT and D(closed["half_close"]["pips"]) == D("19.5")
    assert D(closed["rest"]["pips"]) == D("39.5")
    assert D(closed["pips"]) == D("29.5")                                    # 19.5 x 0.5 + 39.5 x 0.5
    assert D(closed["gbp"]) == D("295.00")                                   # £10 a pip
    assert D(closed["half_close"]["gbp"]) + D(closed["rest"]["gbp"]) == D(closed["gbp"])
    assert closed["result"] == "win" and closed["closed_by"] == "bot"


def test_the_earlier_half_close_is_never_booked_twice(S, monkeypatch):
    d = the_day(S, monkeypatch)
    mine = [r for r in d.rows if r["reference"] == d.ref]
    assert [r["event"] for r in mine] == ["opened", "closed"]
    assert [x.kind for x in d.rest.decisions].count("half close") == 1
    halves = [r for r in tt.journal(d.e) if r["event"] == "half closed"]
    assert len(halves) == 1                                                  # sent to IG once, before the restart


def test_trading_carries_on_after_the_final_close(S, monkeypatch):
    d = the_day(S, monkeypatch)
    later = [r for r in d.rows if r["event"] == "opened" and r["strategy"] == BREAKOUT]
    assert len(later) == 1                                                   # the next idea is opened and sent
    assert d.e.ready and d.e.alerts.closed[-1].pips == D("29.5")


def test_without_a_saved_state_the_half_comes_from_the_order_journal(S, monkeypatch):
    d = the_day(S, monkeypatch, saved_state=False)
    (closed,) = [r for r in d.rows if r["event"] == "closed" and r["reference"] == d.ref]
    assert D(closed["pips"]) == D("29.5") and D(closed["half_close"]["price"]) == HALF_AT
    assert d.e.alerts.sent == []


def test_an_older_journal_without_the_halfs_level_uses_the_saved_half_pips(S, monkeypatch):
    d = the_day(S, monkeypatch, journal_level=False)
    (closed,) = [r for r in d.rows if r["event"] == "closed" and r["reference"] == d.ref]
    assert D(closed["pips"]) == D("29.5") and D(closed["half_close"]["price"]) == HALF_AT


def test_with_neither_the_half_is_unknown_never_the_whole_trade_and_trading_carries_on(S, monkeypatch):
    d = the_day(S, monkeypatch, journal_level=False, saved_state=False)
    (closed,) = [r for r in d.rows if r["event"] == "closed" and r["reference"] == d.ref]
    assert closed["pips"] is None and closed["result"] == "unknown"
    assert d.e.alerts.sent == [] and [r for r in d.rows if r["event"] == "opened" and r["strategy"] == BREAKOUT]
