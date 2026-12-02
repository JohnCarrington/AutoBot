"""STP structural alignment on the live demo's own trades, 18 November - 1 December 2026 (owner's brief, 1 December
2026): every trade with STP's opportunities as production held them at its open (fixture built from production's
trades.jsonl and planner journal; see its "source"). Read only; the rule is stp/alignment.py, unchanged here.

Stage B gated strategies (bounces, level reversal) reach the check only when Stage B has authorised them at a live
opportunity in their own direction, so the check never refuses them; the trades below are the other strategies."""

from __future__ import annotations

import json
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from config.settings_loader import load_settings
from prices.model import parse_iso
from stp.alignment import check

FIX = Path(__file__).parent / "fixtures" / "stp_alignment_20261201" / "live_trades_20261118_20261201.json"
TRADES = json.loads(FIX.read_text())["trades"]

# the structurally inappropriate trades (entered into an unresolved opposing STP zone), all closed by the bot
REFUSED = {("2026-11-20T13:25:08Z", "slow grind"), ("2026-11-23T06:45:02Z", "EMA pullback"),
           ("2026-11-23T12:30:00Z", "session sweep"), ("2026-11-25T18:02:03Z", "slow grind"),
           ("2026-11-25T18:45:14Z", "slow grind"), ("2026-11-25T19:10:09Z", "EMA pullback"),
           ("2026-11-26T11:45:04Z", "breakout"), ("2026-11-26T11:55:01Z", "slow grind"),
           ("2026-12-01T09:03:43Z", "slow grind"), ("2026-12-01T09:16:05Z", "EMA pullback"),
           # closed by the owner by hand (kept out of the bot's results)
           ("2026-11-25T12:25:07Z", "session sweep"), ("2026-11-27T15:47:11Z", "slow grind")}


class NoUnseenCandles:
    def read_range(self, *a, **k):
        return []


@pytest.fixture(scope="module")
def settings():
    return load_settings(Path(__file__).parents[2] / "config" / "settings.toml").for_pair("GBPUSD")


def verdict(settings, t):
    now = parse_iso(t["opened_utc"])
    st = dict(t["stp"], written_utc=t["opened_utc"])
    p = D(t["entry_price"])
    return check(settings, NoUnseenCandles(), SimpleNamespace(direction=t["direction"], entry_price=p,
                                                              strategy=t["strategy"]),
                 now, SimpleNamespace(state_at=lambda _t: st), None, SimpleNamespace(time=now, buy=p, sell=p))


def key(t):
    return (t["opened_utc"], t["strategy"])


def test_the_fixture_covers_every_live_trade_and_its_stp_state():
    assert len(TRADES) == 94 and {(k[0][:16], k[1]) for k in map(key, TRADES)} >= {(k[0][:16], k[1]) for k in REFUSED}


def test_structurally_inappropriate_trades_are_refused_and_every_other_non_gated_trade_is_allowed(settings):
    got = {key(t) for t in TRADES if not t["gated"] and not verdict(settings, t).allowed}
    assert {(k[0][:16], k[1]) for k in got} == {(k[0][:16], k[1]) for k in REFUSED}


def test_no_trade_the_bot_closed_at_a_profit_is_refused(settings):
    winners = [t for t in TRADES if not t["gated"] and t["closed_by"] == "bot" and (t["pips"] or 0) > 0]
    assert len(winners) == 16
    assert [key(t) for t in winners if not verdict(settings, t).allowed] == []


@pytest.mark.parametrize("opened, strategy", [
    ("2026-11-23T01:47", "slow grind"),          # +20.0: 4.0 pips under a live SELL zone (room before it)
    ("2026-11-24T08:55", "breakout"),            # +50.0
    ("2026-11-25T15:05", "session sweep"),       # +61.4 reversal, no opposing zone reached
    ("2026-11-30T12:59", "slow grind"),          # +20.0
    ("2026-12-01T14:00", "slow grind"),          # +20.0: continuation after STP's confirmed break (BROKEN zone)
])
def test_named_successful_trades_remain_available(settings, opened, strategy):
    t = next(t for t in TRADES if t["opened_utc"].startswith(opened) and t["strategy"] == strategy)
    assert verdict(settings, t).allowed


def test_gated_reversals_are_left_to_stage_b(settings):
    """26 Nov 06:01 (+4.5) and 27 Nov 15:11 (+9.0) bounces sat in an opposing zone that overlapped their own: once
    Stage B authorised them at their own zone, the alignment check does not refuse them."""
    for opened in ("2026-11-26T06:01", "2026-11-27T15:11"):
        t = next(t for t in TRADES if t["opened_utc"].startswith(opened))
        assert t["gated"] and not verdict(settings, t).allowed            # the opposing zone was reached ...
        now = parse_iso(t["opened_utc"])
        st = dict(t["stp"], written_utc=t["opened_utc"])
        assert check(settings, NoUnseenCandles(), SimpleNamespace(direction=t["direction"], entry_price=D(t["entry_price"])),
                     now, SimpleNamespace(state_at=lambda _t: st), authorised=True).allowed   # ... but it is exempt
