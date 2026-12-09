"""Non-repainting structural legs and paper-only bid/ask lifecycle."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace

import pytest
from analyser.price_legs import PriceLegTracker, LegSignal, Swing
from config.settings_loader import load_settings
from prices.model import Candle
from research.price_leg_replay import PriceLegReplay, Trade

T = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
S = load_settings(switches_from=".env.example").for_pair("GBPUSD")
FIVE = timedelta(minutes=5)


def candle(i, h, l, close=None, start=T):
    h, l = D(h), D(l)
    p = D(close) if close is not None else (h+l)/2
    t = start + i*FIVE
    return Candle("5m",t,t+FIVE,p+1,h+1,l+1,p+1,p,h,l,p)


def test_strict_swing_only_visible_three_completed_bars_later():
    tr=PriceLegTracker()
    for i,h in enumerate((10,11,12,16,14,13)):
        tr.advance(candle(i,h,h-2))
    assert not tr.highs
    tr.advance(candle(6,12,10))
    assert list(tr.highs)==[Swing(T+3*FIVE,D(16))]


def test_equal_high_is_not_confirmed():
    tr=PriceLegTracker()
    for i,h in enumerate((10,11,12,16,16,13,12)):
        tr.advance(candle(i,h,h-2))
    assert not tr.highs


def test_two_successively_higher_highs_and_lows_are_direction():
    tr=PriceLegTracker()
    tr.highs.extend((Swing(T,D(100)),Swing(T+FIVE,D(110))))
    tr.lows.extend((Swing(T,D(90)),Swing(T+FIVE,D(95))))
    assert tr._structure()=="buy"
    tr.lows.append(Swing(T+2*FIVE,D(85)))
    assert tr._structure() is None


def trending():
    tr=PriceLegTracker()
    tr.highs.extend((Swing(T-FIVE,D(105)),Swing(T,D(110))))
    tr.lows.extend((Swing(T-FIVE,D(95)),Swing(T,D(100))))
    tr.direction,tr.extreme,tr.protected="buy",D(110),D(100)
    return tr


def test_neutral_or_one_bar_breach_does_not_cancel_leg():
    tr=trending()
    for i,(h,l,c) in enumerate(((107,100,101),(100,96,97),(107,100,106))):
        tr.advance(candle(i,h,l,c))
    assert tr.direction=="buy" and tr.protected==100


def test_three_closes_beyond_protected_swing_confirm_reversal():
    tr=trending()
    for i in range(3):
        signal=tr.advance(candle(i,99,95,97))
        if i<2: assert signal is None and tr.direction=="buy"
    assert signal.direction=="sell" and tr.reversal=="sell"


def test_gap_invalidates_stale_structure():
    tr=trending()
    tr.advance(candle(0,110,101,105))
    tr.advance(candle(3,110,101,105))
    assert tr.direction is None and not tr.highs


def test_duplicate_completed_bar_rejected():
    tr=PriceLegTracker()
    c=candle(0,110,101,105)
    tr.advance(c)
    with pytest.raises(ValueError):
        tr.advance(c)


def test_buy_exit_uses_bid_sell_exit_uses_ask():
    for side in ("buy","sell"):
        r=PriceLegReplay(S,[])
        t=Trade(side,T,D(100),D(85 if side=="buy" else 115),D(20))
        r.open=t;r.trades.append(t)
        c=candle(0,110,90,105,start=T.replace(hour=20,minute=25))
        r.advance(c)
        assert t.exit == D(105 if side=="buy" else 106)
        assert r.open is None


def test_watch_at_twenty_is_not_take_profit():
    r=PriceLegReplay(S,[])
    t=Trade("buy",T,D(100),D(85),D(20))
    r.open=t;r.trades.append(t)
    c=candle(0,123,100,120)
    r.advance(c)
    assert r.open is t and t.watch_started==c.end
    assert t.exit is None


def test_stop_has_priority_over_intrabar_profit():
    r=PriceLegReplay(S,[])
    t=Trade("buy",T,D(100),D(85),D(20))
    r.open=t;r.trades.append(t)
    r.advance(candle(0,130,80,105))
    assert t.exit==85 and t.reason=="broker stop"
    assert t.watch_started is None


def test_tracker_has_same_state_on_prefix_replay():
    cs=[candle(i,100+i%7,90+i%7) for i in range(60)]
    a=PriceLegTracker()
    for c in cs[:31]:a.advance(c)
    b=PriceLegTracker()
    for c in cs[:31]:b.advance(c)
    assert a.direction==b.direction and a.protected==b.protected and a.highs==b.highs
    for c in cs[31:]:
        assert a.advance(c)==b.advance(c)


def test_scheduled_big_news_closes_position_and_blocks_entry(monkeypatch):
    event = {"country": "US", "event": "Nonfarm Payrolls", "impact": "high",
             "time_utc": "2026-12-09T10:20:00Z"}
    r = PriceLegReplay(S, [event])
    t = Trade("buy", T-FIVE, D(100), D(85), D(20))
    r.open = t
    r.trades.append(t)
    monkeypatch.setattr(r.tracker, "advance",
                        lambda c: LegSignal(c.end, "buy", D(90), "test"))
    r.advance(candle(0, 110, 90, 105))
    assert t.reason == "news close" and t.exit == 105
    assert r.open is None and len(r.trades) == 1


def test_ny_entry_watches_at_thirty_not_twenty(monkeypatch):
    r = PriceLegReplay(S, [])
    monkeypatch.setattr(r.tracker, "advance",
                        lambda c: LegSignal(c.end, "buy", D(90), "test"))
    r.advance(candle(0, 101, 99, 100, start=T.replace(hour=14)))
    assert r.open.watch_after == 30
    r.advance(candle(1, 125, 100, 120, start=T.replace(hour=14)))
    assert r.open.watch_started is None
    r.advance(candle(2, 132, 120, 130, start=T.replace(hour=14)))
    assert r.open.watch_started is not None
