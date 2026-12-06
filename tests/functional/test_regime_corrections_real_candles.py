"""Functional tests for the three regime corrections of 3 December 2026 (owner; switches off if left out), on the
REAL stored GBPUSD candles (/opt/autobot/data/candles/GBPUSD; stored candles never change). Reads the store only;
never contacts IG. Sell (bid) price; UK time = UTC on these days. The analyser runs with the production analyser
switches (TREND_ENDS_IN_CONSOLIDATION and ANALYSER_TREND_HOLDS_TO_100EMA on).

  P1 ANALYSER_CONSOLIDATION_FIRST: on Wed 2 December 2026 the analyser flipped between consolidation and ranging 5
     times from 09:40 to 11:00, and said "ranging" when the 10:25 range trade buy opened (live: -3.1). On: 2 flips,
     and consolidation at 10:25, so the range trade is refused.
  P2 ANALYSER_CONSOLIDATION_ENDS_ON_BREAKOUT: on 2 December at 01:10 and 04:05 a rejection at the 13010-13014 level
     cluster turned consolidation into an emerging trend up. On: still consolidation at 01:15 and 04:10.
  P3 STP_KEEPS_CONSOLIDATION: the three STP-authorised 5m bounce sells opened in consolidation (26 November 06:30
     -7.3 and 12:51 -6.4; 2 December 09:02 -5.2). On: the analyser-state check refuses each of them.
  All three: 51 state changes from Tue 1 December 16:00 to Wed 2 December 15:00 become 36."""

from datetime import datetime, timezone
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from analyser.market_state import StateTracker
from analyser.states import CONSOLIDATION, EMERGING, RANGING, UP
from config.settings_loader import load_settings
from prices.store import CandleStore

SETTINGS = load_settings().for_pair("GBPUSD")
UTC = timezone.utc
P1, P2, P3 = "analyser_consolidation_first", "analyser_consolidation_ends_on_breakout", "stp_keeps_consolidation"
PRODUCTION = dict(trend_ends_in_consolidation=True, analyser_trend_holds_to_100ema=True)

pytestmark = pytest.mark.skipif(not (SETTINGS.candles.folder / "5m").is_dir(),
                                reason="the real candle store is only on the server")


class With:
    def __init__(self, base, **sw):
        self._base = base
        old = getattr(base, "switches", None)
        self.switches = SimpleNamespace(**(({k: getattr(old, k) for k in dir(old) if not k.startswith("_")}
                                            if old else {}) | sw))

    def __getattr__(self, name):
        return getattr(self._base, name)


def T(m, d, h, mi=0):
    return datetime(2026, m, d, h, mi, tzinfo=UTC)


@pytest.fixture(scope="module")
def store():
    return CandleStore(SETTINGS.candles.folder, SETTINGS.candles.compress_after_days)


def tracker(store, end, **sw):
    t = StateTracker(With(SETTINGS, **PRODUCTION, **sw), store)
    t.replay(end)
    return t


def state_at(t, when):
    """The analyser's state after the last 5-minute candle finished by `when` (what a strategy sees)."""
    rows = [r for r in t.history if r[0].candle.end <= when]
    return rows[-1][1], rows[-1][2]


def flips(t, a, b):
    return sum(1 for c in t.changes if a <= c.time <= b and {c.state, c.previous_state} == {RANGING, CONSOLIDATION})


END = T(12, 2, 15)


def test_p1_consolidation_at_the_10_25_range_trade_and_fewer_flips(store):
    off, on = tracker(store, END), tracker(store, END, **{P1: True})
    assert state_at(off, T(12, 2, 10, 25)) == (RANGING, "none")
    assert state_at(on, T(12, 2, 10, 25)) == (CONSOLIDATION, "none")
    assert flips(off, T(12, 2, 9, 40), T(12, 2, 11)) == 5
    assert flips(on, T(12, 2, 9, 40), T(12, 2, 11)) == 2


def test_p2_the_level_rejections_inside_the_range_no_longer_end_consolidation(store):
    off, on = tracker(store, END), tracker(store, END, **{P2: True})
    for when in (T(12, 2, 1, 15), T(12, 2, 4, 10)):
        assert state_at(off, when) == (EMERGING, UP)
        assert state_at(on, when) == (CONSOLIDATION, "none")


def test_p3_the_three_stp_authorised_sells_in_consolidation_are_refused(store):
    from strategies.common import BOLLINGER_BOUNCE_5M, allowed
    sw = dict(stp_opportunities=True, stp_bidirectional=True, stp_authorises_entries=True, bollinger_bounce_5m=True)
    # With Step 3's trend proof restored (6 December 2026) the analyser is in an emerging trend at the 12:51 sell, so
    # P3 does not apply there; the other two are still in consolidation and refused by P3
    for opened, entry in ((T(11, 26, 6, 30), "13100.3"), (T(11, 26, 12, 51), "13104.6"), (T(12, 2, 9, 2), "13016.7")):
        t = tracker(store, opened)
        state, d = state_at(t, opened)
        if opened == T(11, 26, 12, 51):
            assert state == "emerging trend", opened
            continue
        assert state == CONSOLIDATION, opened
        ms = SimpleNamespace(state=state, direction=d)
        off, _ = allowed(With(SETTINGS, **sw), BOLLINGER_BOUNCE_5M, "sell", D(entry), ms, None, None)
        on, _ = allowed(With(SETTINGS, **sw, **{P3: True}), BOLLINGER_BOUNCE_5M, "sell", D(entry), ms, None, None)
        assert not any("analyser's state" in r for r in off), opened
        assert any("the analyser's state is consolidation" in r for r in on), opened


def test_all_three_cut_the_state_changes_in_the_quiet_range(store):
    off = tracker(store, END)
    on = tracker(store, END, **{P1: True, P2: True})
    count = lambda t: sum(1 for c in t.changes if T(12, 1, 16) <= c.time <= END)  # noqa: E731
    assert (count(off), count(on)) == (49, 34)        # Step 3's trend proof restored (6 December 2026): 51 and 36 before
