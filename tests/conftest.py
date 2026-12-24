import socket
import sys
from pathlib import Path

import pytest

# Let tests import the project's parts (config, ig, prices, ...) from the project folder.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class RealNetworkUsed(RuntimeError):
    pass


@pytest.fixture(autouse=True)
def no_real_network(monkeypatch):
    """Tests must never call the real IG (or anything else on the network).
    Any attempt to open an internet connection fails the test."""
    real_connect = socket.socket.connect

    def guarded_connect(self, address):
        if self.family in (socket.AF_INET, socket.AF_INET6):
            raise RealNetworkUsed(f"Test tried to open a network connection to {address!r}")
        return real_connect(self, address)

    def guarded_create_connection(address, *args, **kwargs):
        raise RealNetworkUsed(f"Test tried to open a network connection to {address!r}")

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket, "create_connection", guarded_create_connection)

    import requests.adapters

    def guarded_send(self, request, *args, **kwargs):
        raise RealNetworkUsed(f"Test tried to send a real HTTP request to {request.url}")

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", guarded_send)


@pytest.fixture(autouse=True)
def shared_assessment(request, monkeypatch):
    """The shared movement assessment (trading/authority.py) is always there on live prices and refuses every order until it
    has its history. The tests of the other parts were written without it and give no history, so they run without it;
    a test marked `shared_assessment` runs the engine as it is."""
    if request.node.get_closest_marker("shared_assessment") is None:
        from trading import authority
        monkeypatch.setattr(authority, "mandatory", lambda engine: False)


# The switches normally come from the real .env, next to the IG secrets. Tests
# never read the real .env: every test uses this pretend file instead
# (GBPUSD only, 06:00 to 20:30, every strategy on except the three session strategies (their own tests switch
# them on), stop 6 pips (EMA pullback 12), take profit 100), unless it sets its own.
# PULLBACK_ENTRY off (owner, 19 November 2026: on if left out): the existing tests were written for the breakout and
# the Asian range breakout entering on the break; the pullback entry has its own tests with it on.
# HOURLY_CONTEXT, ENTRY_NEAR_EMA8, RSI_STRETCH and TREND_DAY_RSI_OFF off (owner, 21 November 2026), for the same reason: the
# entry filters have their own tests (tests/functional/test_entry_filters.py) with them on.
# COUNTER_TREND_TIRING off (owner, 23 November 2026: on if left out), the same: rule 3 has its own tests
# TREND_ENDS_IN_CONSOLIDATION off (owner, 24 November 2026: on if left out), the same: it has its own tests
# (tests/functional/test_counter_trend_tiring.py) with it on.
# EMERGING_LADDER off (owner, 21 November 2026: on if left out), the same: the existing trade-manager tests were written
# without it; the ladder has its own tests (tests/functional/test_emerging_ladder.py) with it on.
PRETEND_SWITCHES = """\
PAIRS_ON=GBPUSD
NEW_TRADES_FROM=06:00
NEW_TRADES_UNTIL=20:30
STRATEGY_SLOW_GRIND=on
STRATEGY_EMA_PULLBACK=on
STRATEGY_BOLLINGER_BOUNCE=on
STRATEGY_BOLLINGER_BOUNCE_5M=on
STRATEGY_RANGE_TRADE=on
STRATEGY_BREAKOUT=off
STRATEGY_LEVEL_REVERSAL=on
STRATEGY_ASIAN_RANGE_BREAKOUT=off
STRATEGY_SESSION_SWEEP=off
STRATEGY_NEW_YORK_OPEN_REVERSAL=off
PULLBACK_ENTRY=off
HOURLY_CONTEXT=off
ENTRY_NEAR_EMA8=off
RSI_STRETCH=off
TREND_DAY_RSI_OFF=off
EMERGING_LADDER=off
COUNTER_TREND_TIRING=off
TREND_ENDS_IN_CONSOLIDATION=off
TRADING=off
STOP_LOSS_PIPS=6
STOP_LOSS_PIPS_EMA_PULLBACK=12
TAKE_PROFIT_PIPS=100
SIZE_GBP_PER_PIP=10
CLOSE_ALL_TRADES_AT=20:30
TAKE_PROFIT_PIPS_EMA_PULLBACK=30
STOP_LOSS_PIPS_SLOW_GRIND=15
TAKE_PROFIT_PIPS_SLOW_GRIND=20
STOP_LOSS_PIPS_BREAKOUT=12
TAKE_PROFIT_PIPS_BREAKOUT=50
STOP_LOSS_PIPS_ASIAN_RANGE_BREAKOUT=12
STOP_LOSS_PIPS_NEW_YORK_OPEN_REVERSAL=12
MIN_STOP_PIPS_SESSION_SWEEP=12
STOP_BEYOND_FURTHEST_PIPS_SESSION_SWEEP=1
STOP_BEYOND_FURTHEST_PIPS_LEVEL_REVERSAL=6
TAKE_PROFIT_PIPS_LEVEL_REVERSAL=20
STOP_LOSS_PIPS_LSR=18
INITIAL_TRAIL_PIPS_MOMENTUM=30
"""


@pytest.fixture(autouse=True)
def pretend_switches(tmp_path_factory, monkeypatch):
    from config.env_file import ENV_PATH_VAR
    path = tmp_path_factory.getbasetemp() / "pretend_switches.env"
    if not path.exists():
        path.write_text(PRETEND_SWITCHES)
    monkeypatch.setenv(ENV_PATH_VAR, str(path))
    return path
