"""The three regime corrections of 3 December 2026 (owner; each switch off if left out of .env):

  P1 ANALYSER_CONSOLIDATION_FIRST: where the consolidation and ranging readings both pass, consolidation wins
     (analyser/states.py: base() and the consolidation -> ranging move).
  P2 ANALYSER_CONSOLIDATION_ENDS_ON_BREAKOUT: a level rejection no longer ends consolidation; a breakout (or the
     ranging reading) still does; from ranging a level rejection still starts an emerging trend.
  P3 STP_KEEPS_CONSOLIDATION: STP authorisation no longer replaces the analyser-state check in consolidation
     (strategies/common.py allowed()); every other state, and the hourly bounce, unchanged.

Each: the switch is off if left out, on changes the named case, and off behaves exactly as before.
Made-up features; contacts nobody."""

from decimal import Decimal as D
from types import SimpleNamespace

from analyser.states import CONSOLIDATION, DOWN, EMERGING, NONE, RANGING, UP
from config.settings_loader import load_settings
from rejection.watch import BUY, SELL
from tests.technical.test_market_states import (CONFIRMATION, F, OPEN, PIVOT, RANGING_OK, breakout_downtrend, downtrend, ev,
                                                machine, run,
                                                setups)
from tests.technical.test_market_states import st  # noqa: F401  (the fixture)

P1, P2, P3 = "analyser_consolidation_first", "analyser_consolidation_ends_on_breakout", "stp_keeps_consolidation"
# both readings pass: bands 10 pips wide (<= 14 and 6 to 18), flat, quiet, small even candles, both bands reached
BOTH = dict(RANGING_OK, mid_slope="0.05", no_close_outside=True, avg_body=1, colour_ratio="1.2")
# only the ranging reading passes: bands 16 pips wide (over 14) and not narrowing
RANGING_ONLY = dict(BOTH, width=16)


class With:
    """The given settings with some switches set."""

    def __init__(self, base, **sw):
        self._base = base
        old = {k: getattr(base.switches, k) for k in dir(base.switches) if not k.startswith("_")}
        self.switches = SimpleNamespace(**(old | sw))

    def __getattr__(self, name):
        return getattr(self._base, name)


def test_the_three_switches_are_off_if_left_out_and_can_be_turned_on(tmp_path, pretend_switches):
    names = ("ANALYSER_CONSOLIDATION_FIRST", "ANALYSER_CONSOLIDATION_ENDS_ON_BREAKOUT", "STP_KEEPS_CONSOLIDATION")
    text = "".join(l + "\n" for l in pretend_switches.read_text().splitlines() if not l.startswith(names))
    p = tmp_path / "s.env"
    p.write_text(text)
    sw = load_settings(switches_from=p).switches
    assert (getattr(sw, P1), getattr(sw, P2), getattr(sw, P3)) == (False, False, False)
    p.write_text(text + "".join(f"{n}=on\n" for n in names))
    sw = load_settings(switches_from=p).switches
    assert (getattr(sw, P1), getattr(sw, P2), getattr(sw, P3)) == (True, True, True)


# ---- P1 ---------------------------------------------------------------------------------------------------------

def test_p1_both_readings_keep_consolidation(st):
    m = machine(With(st, **{P1: True}))
    assert run(m, [(i, F(i, **BOTH)) for i in range(4)]) == []
    assert m.now.state == CONSOLIDATION


def test_p1_off_the_same_quiet_candles_flip_consolidation_and_ranging_as_before(st):
    """Off: both readings pass on every candle, so the state flips to ranging after 2 candles and back to
    consolidation 2 candles later, and so on (the flip-flop seen on 2 December 2026)."""
    m = machine(st)
    chs = run(m, [(i, F(i, **BOTH)) for i in range(8)])
    assert [c.state for c in chs] == [RANGING, CONSOLIDATION, RANGING, CONSOLIDATION]


def test_p1_the_ranging_reading_alone_still_gives_ranging(st):
    m = machine(With(st, **{P1: True}))
    (ch,) = run(m, [(i, F(i, **RANGING_ONLY)) for i in range(4)])
    assert ch.state == RANGING


def test_p1_ranging_still_ends_in_consolidation(st):
    for settings in (With(st, **{P1: True}), st):
        m = machine(settings)
        run(m, [(i, F(i, **RANGING_ONLY)) for i in range(2)])
        assert m.now.state == RANGING
        (ch,) = run(m, [(i, F(i, **BOTH)) for i in range(2, 4)])
        assert (ch.state, ch.previous_state) == (CONSOLIDATION, RANGING)


def test_p1_base_answers_consolidation_where_both_pass(st):
    on, off = machine(With(st, **{P1: True})), machine(st)
    assert on.base(F(0, **BOTH))[0] == CONSOLIDATION
    assert off.base(F(0, **BOTH))[0] == RANGING
    assert on.base(F(0, **RANGING_ONLY))[0] == RANGING
    assert on.base(F(0))[0] == CONSOLIDATION and on.base(F(0))[1] == "no direction any more: watch and wait"


def test_p1_a_fade_where_both_pass_goes_to_consolidation(st):
    m = downtrend(With(st, **{P1: True}))
    chs = run(m, [(i, F(i, c=11650, **BOTH)) for i in range(1, 30)])
    assert chs and all(c.state != RANGING for c in chs) and m.now.state == CONSOLIDATION


# ---- P2 ---------------------------------------------------------------------------------------------------------

def level_rejection(m, i=0, direction=SELL):
    return run(m, [(i, F(i))], {i: [ev(1, CONFIRMATION, direction, OPEN, "closed below the reversal low")]},
               setups(**{"1": PIVOT}))


def test_p2_a_level_rejection_does_not_end_consolidation(st):
    m = machine(With(st, **{P2: True}))
    assert level_rejection(m) == []
    assert (m.now.state, m.now.direction) == (CONSOLIDATION, NONE)


def test_p2_off_a_level_rejection_starts_an_emerging_trend_as_before(st):
    (ch,) = level_rejection(machine(st))
    assert (ch.state, ch.direction, ch.reason) == (EMERGING, DOWN, "rejected at a level: closed below the reversal low")


def test_p2_a_breakout_still_ends_consolidation(st):
    m = machine(With(st, **{P2: True}))
    (ch,) = run(m, [(0, F(0, c=11640, lower=11645))])
    assert (ch.state, ch.direction) == (EMERGING, DOWN)
    assert ch.reason.startswith("broke out of the consolidation")


def test_p2_from_ranging_a_level_rejection_still_starts_an_emerging_trend(st):
    m = machine(With(st, **{P2: True}))
    run(m, [(i, F(i, **RANGING_ONLY)) for i in range(2)])
    assert m.now.state == RANGING
    (ch,) = run(m, [(2, F(2))], {2: [ev(1, CONFIRMATION, BUY, OPEN, "closed above")]}, setups(**{"1": PIVOT}))
    assert (ch.state, ch.direction, ch.previous_state) == (EMERGING, UP, RANGING)


def test_p2_an_emerging_trend_is_still_replaced_by_an_opposite_level_rejection(st):
    m = breakout_downtrend(With(st, **{P2: True}))
    (ch,) = run(m, [(1, F(1))], {1: [ev(2, CONFIRMATION, BUY, OPEN, "closed above")]}, setups(**{"2": PIVOT}))
    assert (ch.state, ch.direction) == (EMERGING, UP)


def test_p2_the_ranging_reading_still_ends_consolidation(st):
    m = machine(With(st, **{P2: True}))
    (ch,) = run(m, [(i, F(i, **RANGING_ONLY)) for i in range(2)])
    assert ch.state == RANGING


# ---- P3 ---------------------------------------------------------------------------------------------------------

def _settings(**sw):
    from tests.planner_helpers import Over
    from tests.technical.test_planner import S as PS
    d = dict(stp_opportunities=True, stp_bidirectional=True, stp_authorises_entries=True, bollinger_bounce_5m=True,
             bollinger_bounce=True, level_reversal=True, ema_pullback=True, range_trade=True)
    d.update(sw)
    return Over(PS, switches=SimpleNamespace(**d))


def _allowed(settings, strategy, state, direction="sell", d="none"):
    from strategies.common import allowed
    reasons, _ = allowed(settings, strategy, direction, D(13230), SimpleNamespace(state=state, direction=d), None, None)
    return reasons


def test_p3_consolidation_refuses_the_stp_gated_5m_bounce_and_level_reversal():
    s = _settings(**{P3: True})
    for strategy in ("Bollinger bounce 5m", "level reversal"):
        r = _allowed(s, strategy, CONSOLIDATION)
        assert any(f"the analyser's state is consolidation, which does not allow {strategy}" in x for x in r), r


def test_p3_off_stp_authorisation_still_replaces_the_state_check_in_consolidation():
    s = _settings()
    for strategy in ("Bollinger bounce 5m", "level reversal"):
        assert not any("analyser's state" in x for x in _allowed(s, strategy, CONSOLIDATION))


def test_p3_every_other_state_keeps_the_stp_bypass():
    s = _settings(**{P3: True})
    # the 5m bounce's own table allows only trend (against) and possible reversal; with STP these are not checked
    assert not any("analyser's state" in x for x in _allowed(s, "Bollinger bounce 5m", EMERGING, "sell", "down"))
    assert not any("analyser's state" in x for x in _allowed(s, "Bollinger bounce 5m", RANGING))
    assert not any("analyser's state" in x for x in _allowed(s, "level reversal", RANGING))


def test_p3_the_hourly_bounce_still_opens_in_consolidation():
    s = _settings(**{P3: True})
    assert not any("analyser's state" in x for x in _allowed(s, "Bollinger bounce", CONSOLIDATION))


def test_p3_changes_nothing_without_stp_authorisation_or_for_ungated_strategies():
    without = _settings(**{P3: True, "stp_authorises_entries": False})
    assert any("analyser's state" in x for x in _allowed(without, "Bollinger bounce 5m", CONSOLIDATION))
    on, off = _settings(**{P3: True}), _settings()
    for strategy, state in (("range trade", CONSOLIDATION), ("range trade", RANGING), ("EMA pullback", CONSOLIDATION)):
        assert _allowed(on, strategy, state) == _allowed(off, strategy, state)
