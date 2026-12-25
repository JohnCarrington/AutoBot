from decimal import Decimal as D
from types import SimpleNamespace as N
from research.failure_modes.admission import late_extension, countertrend_room, own_lifecycle, parent_lifecycle
import unittest
import json
from pathlib import Path

class AdmissionTests(unittest.TestCase):
    band = N(upper=D('110'),lower=D('90'))
    def fact(self,d,weak):return N(direction=d, weakening=weak)
    def test_up(self):
        self.assertTrue(late_extension('up','111',self.fact('up',('up',)),self.band))
        self.assertTrue(late_extension('up','110',self.fact('up',('up',)),self.band))
        self.assertFalse(late_extension('up','109.9',self.fact('up',('up',)),self.band))
    def test_down_mirror(self):
        self.assertTrue(late_extension('down','89',self.fact('down',('down',)),self.band))
        self.assertFalse(late_extension('down','90.1',self.fact('down',('down',)),self.band))
    def test_no_momentum_contraction_no_veto(self):
        self.assertFalse(late_extension('up','111',self.fact('up',()),self.band))
        self.assertFalse(late_extension('up','111',self.fact('down',('down',)),self.band))
    def test_missing(self):
        self.assertFalse(late_extension('up','111',None,self.band))
        self.assertFalse(late_extension('up','111',self.fact('up',('up',)),None))
    def test_room(self):
        self.assertTrue(countertrend_room({'1d':'opposed'},'18',12))
        self.assertFalse(countertrend_room({'4h':'opposed'},'17.999',12))
        self.assertFalse(countertrend_room({'4h':'opposed'},None,12))
        self.assertTrue(countertrend_room({'1w':'opposed'},None,12))
    def test_local_direction_not_weekly_alignment(self):
        c=N(ready=True,m5=N(direction='down',invalidated=False),m5_refused={})
        self.assertTrue(own_lifecycle(c,'down'))
        self.assertFalse(own_lifecycle(c,'up'))
        c.m5_refused['down']='stopped'
        self.assertFalse(own_lifecycle(c,'down'))
    def test_parent_permits_confirmed_countertrend(self):
        c=N(ready=True,h1_move=N(direction='down',state='CONFIRMED'),h4_move=N(direction='up',state='CONFIRMED'))
        self.assertTrue(parent_lifecycle(c,'down'))

    def test_recorded_failure_modes(self):
        rows=json.loads(Path(__file__).with_name('recorded_ema.json').read_text())
        for r,expected in zip(rows,[True,False,True,True,False,True]):
            with self.subTest(at=r['time']):
                d='up' if r['direction']=='buy' else 'down'
                self.assertEqual(late_extension(d,r['bid'],N(**r['m5_fact']),N(**r['hourly_band'])),expected)
        # The final case remains a stopped movement under the existing policy,
        # although that native trade subsequently profited. Do not erase that discrepancy.
        self.assertTrue(rows[-1]['local_refusal'].startswith('M5_STOPPED'))

if __name__=='__main__':unittest.main()
