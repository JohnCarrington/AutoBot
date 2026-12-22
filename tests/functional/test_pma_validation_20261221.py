"""PMA_VALIDATION_<STRATEGY> (owner, 21 December 2026: "Restore the active strategies to their original intended
functionality, removing the inappropriate Market Analyser dependencies ... Do not replace them with Market Intelligence
admission gates"; correction: "PMA must validate the particular price movement that a strategy is attempting to trade.
An absence of a matching STP recommendation must not automatically refuse a trade or be interpreted as contradictory
price action."). Checks:

  1. the switches and the owner's setting: off if left out, documented; all off: allowed() and check() exactly as
     before and the validation callable is never read;
  2. on, slow grind / range trade: the analyser's state table is replaced (not supplemented) by the PMA verdict;
     supported passes on to the remaining checks, contradicted refuses with the why, unresolved follows
     pma_validation.unresolved (refuse | admit); breakout / level reversal: an extra step only inside their branches;
  3. the recorder: an STP movement is used only when the idea BELONGS to it; every other membership ("no anticipated
     movement" included) is never refused on STP grounds: the strategy's own movement is judged instead;
  4. the verdict is on the idea (decision row) only while the strategy's switch is on."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from strategies.common import (BREAKOUT, LEVEL_REVERSAL, PMA_VALIDATED, RANGE_TRADE, SLOW_GRIND, Candidate, allowed,
                               check, own_movement)
from tests.technical.test_range_corrections import CONSOLIDATING, EMERGING_DOWN, S  # noqa: F401
from tests.technical.test_trade_manager import Over
from trading import prospective_recording as pr

U = timezone.utc
T = datetime(2026, 12, 15, 10, 0, tzinfo=U)
NAMES = ("SLOW_GRIND", "RANGE_TRADE", "BREAKOUT", "LEVEL_REVERSAL")


def on(S, *names, unresolved="refuse", **more):
    sw = {f"pma_validation_{n.lower()}": True for n in names} | more
    return Over(S, switches={**vars(S.switches), **sw}, pma_validation={"unresolved": unresolved})


def verdict(outcome, basis="strategy's own movement"):
    return lambda *a: {"basis": basis, "outcome": outcome, "why": f"test {outcome}", "membership": "no anticipated "
                       "movement", "movement_status": None}


def never(*a):
    raise AssertionError("the PMA validation was read while its switch is off")


# ---- 1 ---------------------------------------------------------------------------------------------------------------





# ---- 2 ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("strategy", [SLOW_GRIND, RANGE_TRADE])
def test_on_the_state_table_is_replaced_by_the_verdict(S, strategy):
    s = on(S, strategy.upper().replace(" ", "_"))
    ok = allowed(s, strategy, "buy", D("12990"), CONSOLIDATING, None, None, T, None, validate=verdict("supported"))[0]
    assert not any("analyser" in r or "PMA" in r for r in ok)
    # the remaining existing checks are unchanged: the strategy switch still refuses
    off = Over(s, switches={**vars(s.switches), "slow_grind": False, "range_trade": False})
    assert any("STRATEGY_" in r for r in allowed(off, strategy, "buy", D("12990"), CONSOLIDATING, None, None, T,
                                                 None, validate=verdict("supported"))[0])
    no = allowed(s, strategy, "buy", D("12990"), EMERGING_DOWN, None, None, T, None, validate=verdict("contradicted"))[0]
    assert [r for r in no if r.startswith("PMA_VALIDATION")] == [
        "PMA_VALIDATION: the strategy's own movement is contradicted by price (test contradicted)"]
    ref = allowed(s, strategy, "buy", D("12990"), CONSOLIDATING, None, None, T, None, validate=verdict("unresolved"))[0]
    assert any("pma_validation.unresolved is refuse" in r for r in ref)
    adm = allowed(on(S, strategy.upper().replace(" ", "_"), unresolved="admit"), strategy, "buy", D("12990"),
                  CONSOLIDATING, None, None, T, None, validate=verdict("unresolved"))[0]
    assert not any("PMA" in r or "analyser" in r for r in adm)


def test_breakout_and_level_reversal_only_inside_their_branches(S):
    for strategy, branch in ((BREAKOUT, "breakout_hourly_range_setup"), (LEVEL_REVERSAL, "level_reversal_hourly_structure")):
        name = strategy.upper().replace(" ", "_")
        without = on(S, name)                            # its hourly branch off: the step is never reached
        assert allowed(without, strategy, "buy", D("12990"), CONSOLIDATING, None, None, T, None, validate=never)[0] == \
            allowed(S, strategy, "buy", D("12990"), CONSOLIDATING, None, None, T, None)[0]
        inside = on(S, name, **{branch: True})
        r = allowed(inside, strategy, "buy", D("12990"), EMERGING_DOWN, None, None, T, None,
                    validate=verdict("contradicted"))[0]
        assert any(x.startswith("PMA_VALIDATION") for x in r)


def test_the_verdict_is_on_the_idea(S):
    c = Candidate(SLOW_GRIND, "buy", T, D("12990"), ["setup"], {})
    idea = check(on(S, "SLOW_GRIND"), "GBPUSD", c, CONSOLIDATING, None, None, None, validate=verdict("supported"))
    assert idea.pma_validation["outcome"] == "supported" and idea.allowed
    assert idea.pma_validation["basis"] == "strategy's own movement"


def test_own_movement_uses_only_what_the_idea_carries(S):
    lr = Candidate(LEVEL_REVERSAL, "sell", T, D("13000"), [], {"stop_price": D("13010"),
                                                              "pierce_utc": "2026-12-15T09:40:00Z"})
    lr.context["furthest"], lr.context["level"] = D("13006"), D("13000")
    m = own_movement(S, lr)
    assert m["known_at"] == datetime(2026, 12, 15, 9, 45, tzinfo=U) and m["stop"] == D("13010")
    assert (m["origin"], m["reference"]) == (D("13006"), D("13000"))        # from the furthest point past the level
    assert m["target"] == D("13000") - D(S.market.points_per_pip) * S.level_reversal.take_profit_pips
    bo = Candidate(BREAKOUT, "buy", T, D("13010"), [], {"base_high": D("13005"), "base_low": D("12980"),
                                                       "breakout_candle": (T - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")})
    m = own_movement(S, bo)
    assert m["origin"] == D("13005") and m["known_at"] == T - timedelta(minutes=5)      # the boundary it broke
    rt = own_movement(S, Candidate(RANGE_TRADE, "buy", T, D("13000"), [], {}))     # nothing carried: its entry
    assert rt["premise"] == "rotation" and rt["known_at"] == T and rt["stop"] < D("13000") < rt["target"]
    assert rt["origin"] == D("13000") and rt["origin_source"] == "its entry"


# ---- 3: the recorder -------------------------------------------------------------------------------------------------

def bar(start, o, h, lo, c):
    return SimpleNamespace(start=start, end=start + timedelta(minutes=5), open=D(o), high=D(h), low=D(lo), close=D(c))


def recorder(S, week, opportunities=()):
    s = on(S, "SLOW_GRIND", "RANGE_TRADE")
    e = SimpleNamespace(s=s, replay=True, runner=SimpleNamespace(week=week))
    rec = pr.ProspectiveRecorder(e)
    rec.source = SimpleNamespace(state_at=lambda t: {"opportunities": list(opportunities)})
    return rec


RISING = [bar(T + timedelta(minutes=5 * i), 13000 + 3 * i, 13004 + 3 * i, 12999 + 3 * i, 13003 + 3 * i)
          for i in range(6)]
FALLING = [bar(T + timedelta(minutes=5 * i), 13000 - 4 * i, 13001 - 4 * i, 12994 - 4 * i, 12995 - 4 * i)
           for i in range(8)]


def own(entry="13000", stop="12985", target="13020"):
    return {"known_at": T, "setup": "test", "origin": D(entry), "stop": D(stop), "target": D(target),
            "premise": "directional"}


def test_the_pma_is_built_without_recording(S):
    rec = recorder(S, [])
    assert rec.pma is not None and not pr.switched_on(rec.s)
    assert rec.fields(SLOW_GRIND, T, "buy", D("13000")) == {}          # nothing recorded: PROSPECTIVE_RECORD is off








# ---- the one decision read path --------------------------------------------------------------------------------------

def test_the_engine_gives_the_runner_the_callable():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[2] / "trading" / "engine.py").read_text()
    assert "self.runner.pma_validation = self.prospective.validation" in src
    assert src.count("self.prospective.validation") == 1


def test_slow_grind_and_range_trade_carry_their_setup_time(S):
    """Known_at = when the setup became known: the slow grind's completed pause, the range trade's piercing candle
    (setup_known_utc); with the switch off the candidates' context is exactly as before ({})."""
    from strategies.range_trade.strategy import from_rejection
    from strategies.slow_grind.strategy import SlowGrind
    pierce = SimpleNamespace(start=T, end=T + timedelta(minutes=5), sell_low=D("12990"), sell_high=D("13004"))
    w = SimpleNamespace(events=[], setups=[SimpleNamespace(size=None, pierce=pierce)])
    ev = [SimpleNamespace(version="range", kind="trigger", setup=1, direction="buy", time=T + timedelta(minutes=15),
                          price=D("13000"))]
    assert from_rejection(w, ev, "range", RANGE_TRADE)[0].context == {}
    c = from_rejection(w, ev, "range", RANGE_TRADE, setup_side="sell")[0]
    assert c.context == {"setup_known_utc": T + timedelta(minutes=5), "setup_origin": D("12990")}   # a buy: its low
    m = own_movement(S, c)
    assert m["known_at"] == T + timedelta(minutes=5) and m["origin"] == D("12990")

    def grind(s):
        g, side = SlowGrind(s), s.chart.price
        out = []
        for i, (h, lo, cl) in enumerate([(100, 95, 96), (99, 96, 97), (99, 96, 97), (99, 96, 97), (99, 96, 97),
                                         (99, 96, 97), (97, 90, 91)]):
            k = SimpleNamespace(start=T + timedelta(minutes=5 * i), end=T + timedelta(minutes=5 * i + 5),
                                **{f"{side}_open": D(cl), f"{side}_high": D(h), f"{side}_low": D(lo),
                                   f"{side}_close": D(cl)})
            out += g.on_candle(k, D(200))
        return [x for x in out if x.direction == "sell"]
    off, on_ = grind(S), grind(on(S, "SLOW_GRIND"))
    assert off and [x.context for x in off] == [x.context for x in on_]
    need = S.slow_grind.min_pause_candles
    assert on_[0].context == {"setup_known_utc": T + timedelta(minutes=5 * need + 5), "setup_origin": D(99)}
    assert own_movement(S, on_[0])["origin"] == D(99)          # the pause's highest high (a sell)
