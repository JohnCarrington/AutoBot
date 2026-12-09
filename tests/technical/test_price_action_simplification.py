"""Causal price-action regression tests, runnable with unittest or pytest."""
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace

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
            self.assertEqual(allowed(S, strategy, "buy", D(100), m.now, D(200), D(200))[0], [])
            self.assertTrue(allowed(S, strategy, "sell", D(100), m.now, D(200), D(200))[0])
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
        self.assertTrue(allowed(S, SLOW_GRIND, "buy", D(100), st, None, None)[0])
        self.assertFalse(allowed(S, SLOW_GRIND, "buy", D(97), st, None, None)[0])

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
