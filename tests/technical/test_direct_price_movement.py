"""Focused functional and native indicator parity tests. Synthetic prices
only: these tests do not claim historical trading performance.
"""
from datetime import datetime, timedelta, time, timezone
from decimal import Decimal as D
from types import SimpleNamespace as NS

import unittest

from config.settings_loader import load_settings
from prices.calendar import MarketHours
from prices.indicators import bollinger, macd, rsi, Band
from prices.model import Candle, Tick
from research.direct_price_movement.strategy import (
    HourlyReading, EmaSignals, Strategy, Momentum, UP, DOWN,
)

T = datetime(2026, 12, 22, 10, tzinfo=timezone.utc)


def settings():
    return load_settings(switches_from=".env.example").for_pair("GBPUSD")


def candle(t, o, c, tf="5m"):
    o, c = D(str(o)), D(str(c))
    h, lo = max(o, c), min(o, c)
    return Candle(tf, t, t + (timedelta(hours=1) if tf == "1h" else timedelta(minutes=5)),
                  o+1, h+1, lo+1, c+1, o, h, lo, c)


def tick(p, sec=0, at=T):
    return Tick(at + timedelta(seconds=sec), D(str(p)) + 1, D(str(p)))


def context(**directions):
    return {tf: {"direction": d} for tf, d in directions.items()}


def chart(settings, *, r=60, hist=1, old_r=50, old_hist=0, hi=13050, lo=12950):
    return NS(candles=[], at=lambda t, bid: (Band(t, D(13000), D(hi), D(lo)),
                 Momentum(D(r), D(hist), D(old_r), D(old_hist), D(hist), D(0))))


def strat(settings, hourly=None):
    s = Strategy(settings, hourly or chart(settings), stop_pips=15, entry_from=time(6), entry_until=time(20,30))
    s.warm([candle(T - timedelta(minutes=5*i), 13000, 13002 if i % 2 else 12998)
            for i in range(80, 0, -1)])
    # Synthetic setup: hold the EMA line still; real indicator parity below.
    s.signals.slow = D(13000)
    s.signals.side = DOWN
    s.signals.pullback.prev_slow = D(13000)
    return s


class TestStrategy(unittest.TestCase):
    def setUp(self):
        self.settings = settings()

    def test_native_hourly_indicators_equal_live_forming_values(self):
        settings = self.settings
        hours = MarketHours(settings.market_hours)
        starts = [T-timedelta(hours=k) for k in range(600,0,-1)
                  if hours.is_open(T-timedelta(hours=k))]
        cs = [candle(t, 13000+(i%17), 13000+((i*7)%23), "1h") for i,t in enumerate(starts)]
        live = HourlyReading(settings, cs)
        i = settings.indicators
        for price in (D("12995.3"), D("13005.7"), D("13027.9")):
            band, m = live.at(T+timedelta(minutes=4), price)
            forming = candle(T, 13000, price, "1h")
            arr = cs + [forming]
            b = bollinger(arr, "sell", i.bollinger_periods, i.bollinger_std_devs)[T]
            mm = macd(arr, "sell", i.macd_fast_periods, i.macd_slow_periods, i.macd_signal_periods)[T]
            rr = rsi(arr, "sell", i.rsi_periods)[T]
            assert band == b
            assert abs(m.histogram - mm.histogram) < D("1e-20")
            assert abs(m.rsi - rr) < D("1e-20")
        assert live.candles == cs


    def test_cross_buy_no_m5_confirmation(self):
        settings = self.settings
        s = strat(settings)
        a = s.on_tick(tick(13001), lambda: {}, entry_allowed=True)
        assert a.kind == "enter" and a.direction == UP and a.reason.startswith("EMA21")
        assert s.on_tick(tick(13002, 1), lambda: {}, entry_allowed=True) is None


    def test_cross_sell_mirror(self):
        settings = self.settings
        s = strat(settings, chart(settings,r=40,hist=-1))
        s.signals.side = UP
        a = s.on_tick(tick(12999), lambda: {}, entry_allowed=True)
        assert a.direction == DOWN


    def test_touch_is_not_cross(self):
        settings = self.settings
        s = strat(settings)
        assert s.on_tick(tick(13000), lambda: {}, entry_allowed=True) is None
        assert s.on_tick(tick(13001,1), lambda: {}, entry_allowed=True).direction == UP


    def test_no_signal_generated_by_ema_moving(self):
        settings = self.settings
        s = strat(settings)
        s.signals.last_price = D("13001")
        s.signals.slow = D("13002")
        s.signals._rebase()
        assert s.on_tick(tick("13001.5"), lambda: {}, entry_allowed=True) is None


    def test_each_higher_timeframe_influences_entry_without_blanket_veto(self):
        settings = self.settings
        for tf in ("1h", "4h", "1d", "1w"):
            # Neither higher-timeframe direction nor an indicator alone vetoes a cross.
            s = strat(settings, chart(settings,hist=-1))
            assert s.on_tick(tick(13001), lambda: {}, entry_allowed=True)
            s = strat(settings, chart(settings,hist=-1))
            assert s.on_tick(tick(13001), lambda: context(**{tf: DOWN}), entry_allowed=True)
            s = strat(settings)
            a = s.on_tick(tick(13001), lambda: context(**{tf: DOWN}), entry_allowed=True)
            assert a and tf in a.opposing_frames


    def test_near_upper_band_refuses(self):
        settings = self.settings
        s = strat(settings, chart(settings,hi=13002))
        assert s.on_tick(tick(13001), lambda: {}, entry_allowed=True) is None
        assert "Bollinger" in s.last_reason


    def test_long_candle_does_not_chase(self):
        settings = self.settings
        s = strat(settings)
        s.pace.tick(tick(12990))
        assert s.on_tick(tick(13001,10), lambda: {}, entry_allowed=True) is None
        assert "extended" in s.last_reason


    def test_rotation_entry_and_destination_exit(self):
        settings = self.settings
        s = strat(settings)
        box = {"1h":{"direction":"unresolved","range":{"lower":{"price":"12980"},"upper":{"price":"13020"}}}}
        a = s.on_tick(tick(13001), lambda: box, entry_allowed=True)
        assert a.destination == D(13020)
        s.filled(a,D(13002))
        assert s.on_tick(tick(13010,1), lambda: box, entry_allowed=True) is None
        a = s.on_tick(tick(13020,2), lambda: box, entry_allowed=True)
        assert a.kind == "close" and "destination" in a.reason


    def test_adverse_cross_holds_intact_buy_and_sell(self):
        settings = self.settings
        for direction, entry_px, crossing_px, protected, other in (
                (UP, 13001, 12999, 12990, DOWN),
                (DOWN, 12999, 13001, 13010, UP)):
            s = strat(settings, chart(settings,r=60 if direction == UP else 40,
                                      hist=1 if direction == UP else -1))
            s.signals.side = other
            a = s.on_tick(tick(entry_px),lambda: {},entry_allowed=True)
            assert a and a.direction == direction
            s.filled(a,D(entry_px))
            s.hourly.at = chart(settings,r=40 if direction == UP else 60,
                                hist=-1 if direction == UP else 1).at
            intact = {"5m":{"direction":direction,"protected":{"price":str(protected)},
                            "phase":"continuation"}}
            assert s.on_tick(tick(crossing_px,1),lambda: intact,entry_allowed=True) is None
            assert s.position.direction == direction


    def test_close_requires_movement_failure_not_ema_cross(self):
        settings = self.settings
        s = strat(settings)
        a = s.on_tick(tick(13001),lambda: {},entry_allowed=True)
        s.filled(a,D(13002))
        s.hourly.at = chart(settings,r=40,hist=-1).at
        intact = {"5m":{"direction":UP,"protected":{"price":"12996"},"phase":"continuation"}}
        assert s.on_tick(tick(12999,1),lambda: intact,entry_allowed=False) is None
        # An intrabar break is not enough. A completed candle confirms the loss.
        assert s.on_tick(tick(12995,2),lambda: intact,entry_allowed=False) is None
        s.close_m5(candle(T, 13001, 12995))
        a = s.on_tick(tick(12995, at=T+timedelta(minutes=5)),lambda: intact,entry_allowed=False)
        assert a.kind == "close" and "protected M5 swing" in a.reason
        assert s.position.direction == UP
        s.closed()
        assert s.position is None


    def test_overnight_and_news_gate(self):
        settings = self.settings
        s = strat(settings)
        assert s.on_tick(tick(13001,at=T.replace(hour=2)),lambda: {},entry_allowed=True) is None
        s = strat(settings)
        assert s.on_tick(tick(13001),lambda: {},entry_allowed=False) is None


    def test_native_pullback_candidate_not_reimplemented(self):
        settings = self.settings
        s = strat(settings)
        pb = s.signals.pullback
        pb.hourly = NS(at=lambda t: NS(direction="buy",qualified=True,why="test trend"))
        # Native touch arms a frozen five-bar high + 3 pips trigger.
        s.signals.side = UP
        s.signals.slow = pb.prev_slow = D(12990)
        s.signals.fast = pb.prev_fast = D(13000)
        assert s.on_tick(tick(13000),lambda: {},entry_allowed=True) is None
        assert pb.setups
        target = pb.setups[0].entry
        # Rebase the forming candle to normal size (the trigger is still native).
        s.pace.open = target
        a = s.on_tick(tick(target,1),lambda: {},entry_allowed=True)
        assert a and a.reason.startswith("EMA pullback")


    def test_failed_level_passage_both_ways_and_ten_pip_success(self):
        for direction in (UP, DOWN):
            for penetration in (D(9), D(10)):
                s = strat(self.settings)
                k = 1 if direction == UP else -1
                s.signals.side = DOWN if direction == UP else UP
                a = s.on_tick(tick(13000+k), lambda: {}, entry_allowed=True)
                assert a and a.direction == direction
                s.filled(a, D(13000+k))
                barrier = D(13005 if k==1 else 12995)
                s.levels = {"R1" if k==1 else "S1": barrier}
                s.on_tick(tick(barrier+k*penetration,1), lambda: {},entry_allowed=True)
                s.on_tick(tick(barrier-k,2),lambda: {},entry_allowed=True)
                s.close_m5(candle(T,barrier+k*2,barrier-k))
                a = s.on_tick(tick(barrier-k,at=T+timedelta(minutes=5)),lambda:{},entry_allowed=True)
                assert (a is not None and a.kind=="close") == (penetration<10)

    def test_macd_contraction_watches_but_does_not_close(self):
        s = strat(self.settings,chart(self.settings,hist=3,old_hist=2))
        a=s.on_tick(tick(13001),lambda:{},entry_allowed=True)
        s.filled(a,D(13002))
        s.on_tick(tick(13003,1),lambda:{},entry_allowed=True)
        s.hourly.at=chart(self.settings,hist=2,old_hist=3).at
        assert s.on_tick(tick(13002,2),lambda:{},entry_allowed=True) is None
        assert "H1" in s.position.reversal_watch

    def test_native_sender_safety_and_management_plan(self):
        from safety.rules import AccountFunds, decide, order_for
        from strategies.common import DIRECT_MOVEMENT, Idea
        from trade_manager.manager import TradeManager, plan
        settings = load_settings(switches_from=".env.example").for_pair("GBPUSD")
        idea = Idea("GBPUSD",DIRECT_MOVEMENT,"buy",T,D(13001),"price movement","up",None,
                    "price movement",["EMA21 cross"])
        order = order_for(settings,idea)
        funds = AccountFunds(D(1000000),T)
        # Existing sender safety, no new strategy switch or bypass.
        assert decide(settings,order,[],funds,T,False,calendar=[]).allowed
        assert not decide(settings,order,[],funds,T,True,calendar=[]).allowed
        assert not decide(settings,order,[],funds,T.replace(hour=2),False,calendar=[]).allowed
        mt = plan(settings,"test",DIRECT_MOVEMENT,"buy",T,D(13001),D(13001),order.stop_pips,[])
        assert mt.take_profit_pips == D(settings.switches.take_profit_pips) and not mt.ladder and not mt.level_close
        assert mt.stop_pips == D(settings.switches.stop_loss_pips)
        assert mt.close_at.time() == settings.hours.close_all_trades_at
        mt.direct_state = {"protected":"12990","attempts":{"R1":["13005","4"]}}
        assert TradeManager._snapshot(mt)["direct_state"] == mt.direct_state

    def test_live_adapter_sends_actual_idea_and_uses_confirmed_fill(self):
        from unittest.mock import Mock
        from trading.direct_movement import LiveMovement
        from strategies.common import DIRECT_MOVEMENT
        settings=self.settings
        s=strat(settings)
        s.hourly.chart=NS(hour_of=lambda t:(s.hourly.candles[-1].end,t))
        s.hourly.candles=[candle(T-timedelta(hours=1),13000,13000,"1h")]
        result=NS(ok=True,what="opened",reasons=[],reference="demo-order",level=D(13003))
        sender=NS(place=Mock(return_value=result),trades={})
        manager=NS(trades={})
        rows=[]
        engine=NS(s=settings,now=lambda:T,sender=sender,manager=manager,
                  book=NS(decision=lambda kind,t,**k: rows.append((kind,k.get("result")))),
                  prospective=NS(warm_status=lambda:{"state":"ready"}),
                  _paused=lambda:False,calendar=[],_opened=Mock())
        def opened(idea,r,at,td):
            sender.trades[r.reference]=NS(recovery={"tick":idea.context["tick"]})
            manager.trades[r.reference]=NS(reference=r.reference,open=True,strategy=DIRECT_MOVEMENT,
                     direction=idea.direction,fill=r.level,stop_level=None,stop_pips=D(15),direct_state=None)
        engine._opened.side_effect=opened
        live=LiveMovement(engine)
        live.strategy=s
        live.boundary=T
        live.shared=context(**{"1h":UP})
        live._refresh=lambda tick:None
        live._on_tick(tick(13001))
        assert sender.place.call_count == 1
        assert sender.place.call_args.args[0].strategy == DIRECT_MOVEMENT
        assert ("order", "opened") in rows
        assert live.strategy.position.entry == D(13003)
        live._on_tick(tick(12999,1))
        assert sender.place.call_count == 1

    def test_replay_holds_position_across_opposite_cross(self):
        from unittest.mock import patch
        from research.direct_price_movement.replay import run
        settings = load_settings(switches_from=".env.example").for_pair("GBPUSD")
        hours = MarketHours(settings.market_hours)
        hs = [candle(T-timedelta(hours=k), 13000, 13000+(k%7), "1h")
              for k in range(600,0,-1) if hours.is_open(T-timedelta(hours=k))]
        preceding = [candle(T-timedelta(minutes=5*k), 13020, 13000, "5m") for k in range(100,0,-1)]
        cs = [candle(T, 12999, 12999)]
        class Store:
            def read_range(self, tf, start, end):
                return cs if tf == "5m" and start == T else []
        obs = NS(assessment=lambda: {}, tick=lambda *args: True, close=lambda *args, **kw: None)
        def native_at(self, t, bid):
            return chart(settings,r=60 if bid > 13000 else 40,hist=1 if bid > 13000 else -1).at(t,bid)
        quotes = [tick(p,i) for i,p in enumerate((12999,13001,13002,12999,12998,12997))]
        with patch("research.direct_price_movement.replay.last_candles",
                   side_effect=lambda st,tf,at,count: hs if tf=="1h" else preceding), \
             patch("research.direct_price_movement.replay.Live.warmed",return_value=obs), \
             patch.object(HourlyReading,"at",native_at):
            result = run(settings,Store(),quotes,T,T+timedelta(minutes=5),[],stop_pips=15)
        assert result["ticks"] == 6
        assert result["trades"] == []
        assert result["open_position"]["entry_time"] == quotes[2].time.isoformat()
        assert result["open_position"]["entry"] == str(quotes[2].buy)
        assert result["open_position"]["direction"] == UP
        assert result["pending_at_end"] is None
