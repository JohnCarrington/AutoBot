"""Regression of the stale-restoration and repeated-phase-event defects."""
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from market_structure.lifecycle import Lifecycle,M5Fact,UP
import unittest
U=timezone.utc; base=datetime(2025,12,11,10,tzinfo=U)
def t(n):return base+timedelta(minutes=n)
def f(n,phase,known=None,weak=(),close='100'):
    return M5Fact(t(n),D(close),UP,False,phase,t(-30),D(80),D(90),D(110),True,weak, None if known is None else t(known))
class FreshEvidence(unittest.TestCase):
    def test_stale_reclamation_cannot_clear_new_failure(self):
        l=Lifecycle();l.candle(f(0,'reclaimed',0));l.swing_lost(UP,t(5),'protected swing')
        l.candle(f(10,'reclaimed',0))
        self.assertIsNotNone(l.refusal(UP))
        l.candle(f(15,'reclaimed',15))
        self.assertIsNone(l.refusal(UP))
    def test_a_new_failed_extension_with_same_label_stops_again(self):
        l=Lifecycle();l.candle(f(0,'failed_extension_swing',0,(UP,)))
        l.candle(f(5,'failed_extension_swing',0,(),close='111'))
        self.assertIsNone(l.refusal(UP))
        l.candle(f(10,'failed_extension_swing',10,(UP,)))
        self.assertIsNotNone(l.refusal(UP))
    def test_legacy_repeated_label_is_not_new_evidence(self):
        l=Lifecycle();l.candle(f(0,'reclaimed'));l.swing_lost(UP,t(5),'protected swing')
        l.candle(f(10,'reclaimed'));self.assertIsNotNone(l.refusal(UP))
        l.candle(f(15,'correction'));l.candle(f(20,'reclaimed'))
        self.assertIsNone(l.refusal(UP))
    def test_future_provenance_rejected(self):
        with self.assertRaises(ValueError):Lifecycle().candle(f(0,'reclaimed',5))
if __name__=='__main__':unittest.main()
