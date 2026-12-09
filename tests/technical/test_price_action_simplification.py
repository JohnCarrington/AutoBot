"""Causal price-action regression tests, runnable with unittest or pytest."""
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace

from analyser.context import MarketContext, Barrier, SessionRead, session_start
from analyser.states import StateMachine, TREND, EMERGING, RANGING, POSSIBLE_REVERSAL, UP, DOWN, NONE
from config.settings_loader import load_settings
from strategies.common import allowed, take_profit_pips, trade_premise, SLOW_GRIND, EMA_PULLBACK, STP_STRUCTURAL
from trade_manager.manager import Bar, plan, step, CLOSE, STOPPED_BY_IG

S = load_settings(switches_from=".env.example").for_pair("GBPUSD")
T = datetime(2026, 12, 9, 5, 45, tzinfo=timezone.utc)
FIVE = timedelta(minutes=5)


def features(values, start=T):
    for i, (hi, lo, close) in enumerate(values):
        at = start + i * FIVE
        yield SimpleNamespace(candle=SimpleNamespace(start=at, end=at+FIVE),
                              h=D(str(hi)), l=D(str(lo)), o=D(str(close)), c=D(str(close)))


def context(at=T.replace(hour=10), **over):
    # Use real MarketContext methods with bounded synthetic facts for all four timeframes.
    name, start = session_start(at)
    d = dict(pair="GBPUSD", as_of=at, candle_utc=at-FIVE, price=D(100), points_per_pip=D(1),
             daily=SimpleNamespace(structure="up"), today_high=D(100), today_low=D(80),
             h4=SimpleNamespace(direction="BULLISH"), hourly=SimpleNamespace(state="temporary correction",direction="down"),
             m5=SimpleNamespace(state=TREND,direction=UP), barriers=(), session=SessionRead(name,start,D(95),D(100),D(94)))
    d.update(over)
    return MarketContext(**d)


def machine(values, start=T):
    m = StateMachine(S, start)
    for f in features(values, start):
        m.step(f, [], lambda _: None)
    return m


class PriceAction(unittest.TestCase):
    def test_slow_rise_recognised_with_no_indicators(self):
        m = machine([(100, 98, 99), (100.2, 98.2, 99.2), (100.4, 98.4, 99.4)])
        self.assertEqual((m.now.state, m.now.direction, m.now.trend_day), (TREND, UP, UP))

    def test_slow_fall_recognised(self):
        m = machine([(100, 98, 99), (99.8, 97.8, 98.8), (99.6, 97.6, 98.6)])
        self.assertEqual((m.now.state, m.now.direction, m.now.trend_day), (TREND, DOWN, DOWN))

    def test_first_move_allows_slow_grind_and_ema_even_with_wrong_pivot(self):
        m = machine([(100, 98, 99), (100.2, 98.2, 99.2)])
        self.assertEqual(m.now.state, EMERGING)
        for strategy in (SLOW_GRIND, EMA_PULLBACK):
            self.assertEqual(allowed(S, strategy, "buy", D(100), m.now, D(200), D(200), context=context())[0], [])
            self.assertTrue(allowed(S, strategy, "sell", D(100), m.now, D(200), D(200), context=context())[0])
        self.assertIsNone(trade_premise(S, SLOW_GRIND, "buy", object()))

    def test_break_of_pullback_stops_continuation(self):
        m = machine([(100, 98, 99), (101, 99, 100), (102, 100, 101), (101, 97, 98)])
        self.assertNotEqual(m.now.direction, UP)

    def test_rotating_range(self):
        m = machine([(100, 98, 99), (101, 99, 100), (100, 98, 99), (101, 99, 100),
                     (100, 98, 99), (101, 99, 100), (100, 98, 99)])
        self.assertEqual((m.now.state, m.now.direction), (RANGING, NONE))

    def test_range_rotation_is_not_breakout(self):
        m = machine([(100, 98, 99), (101, 99, 100), (100, 98, 99), (101, 99, 100),
                     (100, 98, 99), (101, 99, 100), (100, 98, 99),
                     (100.2, 98.2, 99.2), (100.4, 98.4, 99.4)])
        self.assertEqual(m.now.state, RANGING)

    def test_no_outer_band_chase_after_move(self):
        st = SimpleNamespace(state=TREND, direction=UP, upper=D(100), lower=D(90), extended=True)
        self.assertTrue(allowed(S, SLOW_GRIND, "buy", D(100), st, None, None, context=context())[0])
        self.assertFalse(allowed(S, SLOW_GRIND, "buy", D(97), st, None, None, context=context())[0])

    def test_higher_timeframes_provide_context_not_direction_veto(self):
        st = SimpleNamespace(state=TREND, direction=DOWN, since=T)
        c = context()
        self.assertEqual(c.read(st, "sell", D(100))["h4_relation"], "against")
        self.assertFalse(allowed(S, EMA_PULLBACK, "sell", D(100), st, None, None, context=c)[0])

    def test_arrival_is_not_rejection(self):
        st = SimpleNamespace(state=TREND, direction=UP, since=T)
        z = Barrier(D(100),D(102),"Major",(),"R1",(),True)
        j = SimpleNamespace(direction=UP, status="ARRIVED", live=True, rejected_at=None)
        c = context(barriers=(z,), journey=j)
        self.assertEqual(c.read(st, "buy", D(100))["room_pips"], 0)
        self.assertFalse(allowed(S, EMA_PULLBACK, "buy", D(100), st, None, None, context=c)[0])

    def test_confirmed_rejection_blocks_chasing_in_old_direction(self):
        st = SimpleNamespace(state=TREND, direction=UP, since=T)
        j = SimpleNamespace(direction=UP, status="REJECTED", live=True,
                            rejected_at={"time_utc": "2026-12-09T09:55:00Z", "low":100,"high":102})
        c = context(journey=j)
        self.assertIn("confirmed rejection", allowed(S, EMA_PULLBACK, "buy", D(100), st, None, None, context=c)[0][0])
        j.status = "UNDER WAY"
        self.assertFalse(allowed(S, EMA_PULLBACK, "buy", D(100), st, None, None, context=c)[0])

    def test_session_move_and_outer_band(self):
        st = SimpleNamespace(state=TREND, direction=UP, upper=D(100), lower=D(80))
        c = context(session=SessionRead("London",T.replace(hour=10,minute=0),D(80),D(101),D(79)))
        self.assertTrue(allowed(S, EMA_PULLBACK, "buy", D(100), st, None, None, context=c)[0])
        c = context(at=T.replace(hour=14,minute=0), session=c.session)
        self.assertEqual(c.read(st,"buy",D(100))["session"],"New York")
        self.assertIsNone(c.read(st,"buy",D(100))["session_move_pips"])

    def test_stationary_market_reports_news(self):
        st = SimpleNamespace(state=RANGING, direction=NONE)
        c = context(upcoming_news=({"event":"rate decision","time_utc":"2026-12-09T12:00:00Z"},))
        self.assertEqual(c.read(st,"buy",D(100))["next_news"]["event"], "rate decision")

    def test_missing_context_watches(self):
        st = SimpleNamespace(state=TREND, direction=UP)
        self.assertTrue(allowed(S, EMA_PULLBACK, "buy", D(100), st, None, None)[0])

    def test_context_engine_session_from_completed_candles(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from prices.store import CandleStore
        from prices.model import Candle
        from analyser.context import ContextEngine
        start = T.replace(hour=9,minute=45)
        with TemporaryDirectory() as tmp:
            store = CandleStore(Path(tmp)/"GBPUSD",30)
            for i in range(6):
                at = start+i*FIVE
                c = D(13000+i)
                store.add(Candle("5m",at,at+FIVE,c+1,c+2,c,c+1,c,c+1,c-1,c))
            engine = ContextEngine(S,store,[])
            before = engine.advance(start+3*FIVE)
            self.assertIsNone(before.session.open)  # no false session open from incomplete history
            after = engine.advance(start+6*FIVE)
            self.assertEqual(after.session.name,"London")
            self.assertEqual(after.session.open,D(13003))
            self.assertEqual(after.session.high,D(13006))
            replay = ContextEngine(S,store,[]).advance(start+6*FIVE)
            self.assertEqual(after.session,replay.session)

    def trade(self, hour=10):
        at = T.replace(hour=hour, minute=0)
        return plan(S, "test", SLOW_GRIND, "buy", at, D(100), D(100), D(10), calendar=[])

    def bar(self, t, high, low, close, n=1):
        h,l,c = map(D, (high,low,close))
        return Bar(t.opened_at+n*FIVE,c+1,h+1,l+1,c+1,c,h,l,c)

    def test_london_twenty_is_watch_not_target(self):
        t = self.trade()
        self.assertGreater(t.take_profit_pips, 20)
        self.assertIsNone(t.lock)
        self.assertEqual(step(S,t,self.bar(t,120,100,119)), [])
        self.assertEqual(step(S,t,self.bar(t,125,118,124,2),structure_direction=UP), [])
        self.assertEqual(step(S,t,self.bar(t,125,117,118,3),structure_direction=DOWN)[0].kind,CLOSE)

    def test_ny_thirty_not_twenty(self):
        t = self.trade(14)
        self.assertEqual(step(S,t,self.bar(t,125,100,124)), [])
        self.assertEqual(step(S,t,self.bar(t,126,120,122,2),structure_direction=DOWN), [])
        self.assertEqual(step(S,t,self.bar(t,132,122,131,3)), [])
        self.assertEqual(step(S,t,self.bar(t,132,125,126,4),structure_direction=DOWN)[0].kind,CLOSE)

    def test_structural_rejection_after_watch_distance_closes(self):
        t = self.trade()
        step(S,t,self.bar(t,125,100,124))
        reject = SimpleNamespace(direction=UP,status="REJECTED",live=True,
                    rejected_at={"time_utc":"2026-12-09T10:05:00Z","low":125,"high":126})
        c = context(at=t.opened_at+2*FIVE,journey=reject)
        self.assertEqual(step(S,t,self.bar(t,125,117,118,2), market_context=c)[0].kind,CLOSE)

    def test_stop_preserved(self):
        t = self.trade()
        self.assertEqual(step(S,t,self.bar(t,100,89,89))[0].kind,STOPPED_BY_IG)

    def test_stp_own_target_and_protection_unchanged(self):
        t = plan(S,"stp",STP_STRUCTURAL,"sell",T,D(100),D(100),D(14),calendar=[],
                 exits={"take_profit_pips": D(9), "half_at_pips": None, "break_even_after":D(4.5), "targets_on_chart":True})
        self.assertEqual(t.take_profit_pips,D(9))
        self.assertEqual(t.break_even_after,D(4.5))
        self.assertTrue(t.targets_on_chart)


if __name__ == "__main__":
    unittest.main()
