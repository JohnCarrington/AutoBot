"""Management-only policy acceptance, using real configuration and a broker double."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from config.settings_loader import load_settings
from prices.model import Tick
from safety.rules import _limits, OpenTrade, order_for
from strategies.common import (BUY, SELL, DIRECT_MOVEMENT, SLOW_GRIND, RANGE_TRADE, LEVEL_REVERSAL,
                               EMA_PULLBACK, BOLLINGER_BOUNCE, STP_STRUCTURAL)
from trade_manager.manager import (TradeManager, plan, STOPPED_BY_IG, TAKE_PROFIT_AT_IG, FORCED_CLOSE)
from trade_manager.strategy_policy import POLICY_ID, POLICIES, revised
from test_orders import Over, make, idea, records

NOW = datetime(2025, 12, 15, 10, tzinfo=timezone.utc)

@pytest.fixture
def cfg(tmp_path):
    root = Path(__file__).resolve().parents[2]
    s = load_settings(switches_from=root/"deploy/rebuild_v115.env.example").for_pair("GBPUSD")
    return Over(s, trade_manager={"folder": tmp_path/"manager"},
                orders={"folder": tmp_path/"orders"}, safety={"folder": tmp_path/"safety"})

class Broker:
    def __init__(self, paper=True):
        self.paper = paper
        self.moves, self.closes = [], []
        self.approve_move, self.approve_close, self.ig_closed = True, True, True
    def move_stop(self, ref, level, why=""):
        self.moves.append(level)
        return SimpleNamespace(ok=self.approve_move, level=level if self.approve_move else None,
                               what="stop moved" if self.approve_move else "stop not moved", reasons=[])
    def closed_at_ig(self, ref, kind, price):
        self.closes.append((kind, price))
        return SimpleNamespace(ok=self.ig_closed, what="closed at IG" if self.ig_closed else "still open at IG",
                               level=price, reasons=[])
    def close(self, ref, *, why, price):
        self.closes.append(("market", price))
        return SimpleNamespace(ok=self.approve_close, what="closed" if self.approve_close else "refused",
                               level=price, reasons=[])

def setup(cfg, strat, direction=BUY, paper=True):
    b = Broker(paper)
    clock = {"now": NOW}
    m = TradeManager(cfg, b, now=lambda: clock["now"], ig_confirms=not paper)
    tr = plan(cfg, "TEST", strat, direction, NOW, D(100), D(100), POLICIES[strat][0], [],
              management_policy=POLICY_ID)
    m.add(tr)
    def tick(pips, secs=1):
        clock["now"] += timedelta(seconds=secs)
        px = D(100) + D(pips)*(1 if direction == BUY else -1)
        return m.on_policy_tick(Tick(clock["now"], px+D("1.5") if direction==BUY else px,
                                           px if direction==BUY else px-D("1.5")))
    return m,tr,b,clock,tick

@pytest.mark.parametrize("strat,sl,tp", [(SLOW_GRIND,10,40),(RANGE_TRADE,20,50),
                                       (DIRECT_MOVEMENT,25,70),(LEVEL_REVERSAL,12,None)])
def test_exact_policy(cfg,strat,sl,tp):
    m,tr,b,clock,tick = setup(cfg,strat)
    assert (tr.stop_pips,tr.take_profit_pips)==(D(sl),None if tp is None else D(tp))
    assert revised(tr) and tr.lock is None and not tr.ladder and not tr.level_close
    assert not tick(-sl+D("0.1"))
    assert tick(-sl) and tr.state==STOPPED_BY_IG and tr.total_pips()==-D(sl)

@pytest.mark.parametrize("direction", [BUY,SELL])
@pytest.mark.parametrize("strat", [DIRECT_MOVEMENT,LEVEL_REVERSAL])
def test_trail_arms_exactly_and_never_loosens(cfg,strat,direction):
    m,tr,b,clock,tick = setup(cfg,strat,direction)
    assert not tick("19.9") and not b.moves
    assert not tick(20) and b.moves==[D(100)]
    assert not tick(35) and len(b.moves)==2
    assert not tick("15.1") and len(b.moves)==2
    assert tick(15) and tr.total_pips()==15

@pytest.mark.parametrize("strat,target",[(SLOW_GRIND,40),(RANGE_TRADE,50),(DIRECT_MOVEMENT,70)])
def test_fixed_targets(cfg,strat,target):
    m,tr,b,clock,tick = setup(cfg,strat)
    assert tick(target+1) and tr.state==TAKE_PROFIT_AT_IG and tr.total_pips()==target

def test_unconfirmed_stop_and_failed_close_survive_restart(cfg):
    m,tr,b,clock,tick = setup(cfg,DIRECT_MOVEMENT,paper=False)
    b.approve_move=False
    tick(30)
    assert tr.open and tr.stop_level is None and tr.best==30
    b.approve_close=False
    tick(9)
    assert tr.open and tr.policy_exit_pending
    assert m.load_state()["TEST"]["best"]=="30"
    restarted = TradeManager(cfg,b,now=lambda: clock["now"],ig_confirms=True)
    new=plan(cfg,"TEST",DIRECT_MOVEMENT,BUY,NOW,D(100),D(100),D(25),[],management_policy=POLICY_ID)
    assert restarted.restore(new) and new.policy_exit_pending
    restarted.add(new)
    b.approve_close=True
    clock["now"]+=timedelta(seconds=20)
    assert restarted.on_policy_tick(Tick(clock["now"],D("140.5"),D(139)))
    assert not new.open and new.state==FORCED_CLOSE

def test_stop_only_closes_after_broker_confirms(cfg):
    m,tr,b,clock,tick=setup(cfg,SLOW_GRIND,paper=False)
    b.ig_closed=False
    assert not tick(-10) and tr.open and tr.policy_exit_pending
    b.approve_close=True
    assert tick(-9,secs=60) and not tr.open

def test_restored_legacy_positions_and_other_strategies_unchanged(cfg):
    for strat in (SLOW_GRIND, EMA_PULLBACK,BOLLINGER_BOUNCE,STP_STRUCTURAL):
        tr=plan(cfg,"REF",strat,BUY,NOW,D(100),D(100),D(12),[])
        assert not revised(tr)
    assert cfg.limits.max_open_trades==7

def test_only_aggregate_cap_removed_versioned_policy(cfg):
    i=idea(SLOW_GRIND,BUY,t=NOW)
    order=order_for(cfg,i)
    holds=[OpenTrade(SLOW_GRIND,BUY,NOW,D(10),D(1)) for _ in range(7)]
    assert not _limits(cfg,order,holds[:6])
    assert len(_limits(cfg,order,holds))==1
    old=Over(cfg,switches={"strategy_specific_management":False})
    assert _limits(old,order,holds[:1])

@pytest.mark.parametrize("strat,sl,tp", [(SLOW_GRIND,10,40),(RANGE_TRADE,20,50),(LEVEL_REVERSAL,12,None)])
def test_actual_sender_broker_request(cfg,strat,sl,tp):
    # Explicit demo-mode broker double; production source sends real stop/target geometry.
    s,ig,*_=make(cfg,t=NOW)
    assert not s.paper
    r=s.place(idea(strat,t=NOW),calendar=[])
    assert r.ok, r.reasons
    body=ig.orders_sent()[-1]
    if not isinstance(body,dict): body=body[3]
    assert body["stopDistance"]==sl and body["limitDistance"]==tp
    row=next(x for x in records(s) if x["event"]=="sending")
    assert row["recovery"]["management_policy"]==POLICY_ID
