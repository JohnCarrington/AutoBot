"""The seven-pair data layer: the source's measured clock, nothing written to the live folders, the news of each pair, and the research EMA
pullback on real ticks."""
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace as N

import pytest

UTC = timezone.utc
H = 3600_000


def ms(*a):
    return int(datetime(*a, tzinfo=UTC).timestamp()) * 1000


def test_the_sources_clock_is_londons_less_five_hours_and_changes_on_the_monday():
    np = pytest.importorskip("numpy")
    from financial.seven.ticks import offsets
    o = lambda ts, y, m, p="GBPUSD": (offsets(np.array(ts), y, m, p)).tolist()                 # noqa: E731
    assert o([ms(2025, 7, 1)], 2025, 7) == [4] and o([ms(2025, 1, 6)], 2025, 1) == [5]
    # March 2025: Sunday the 30th, stamps jump from 18:59 to 20:00 at Monday 00:00 UTC
    assert o([ms(2025, 3, 30, 18, 59), ms(2025, 3, 30, 20, 0)], 2025, 3) == [5, 4]
    # October 2025: Sunday the 26th, 19:00 to 20:00 is told twice, in the order of the file
    got = o([ms(2025, 10, 26, 19, 10), ms(2025, 10, 26, 19, 59), ms(2025, 10, 26, 19, 0), ms(2025, 10, 26, 20, 0)], 2025, 10)
    assert got == [4, 4, 5, 5]


def test_an_october_without_the_repeated_hour_is_read_only_as_it_was_measured():
    np = pytest.importorskip("numpy")
    from financial.seven.ticks import LOST, offsets
    with pytest.raises(ValueError):
        offsets(np.array([ms(2025, 10, 26, 18), ms(2025, 10, 26, 21)]), 2025, 10, "GBPUSD")
    got = offsets(np.array([ms(2024, 10, 27, 18), ms(2024, 10, 27, 19, 30), ms(2024, 10, 27, 20)]), 2024, 10, "EURUSD").tolist()
    assert got == [4, LOST, 5]


def test_a_research_run_can_write_nothing_of_the_live_bot(tmp_path):
    code = ("import sys\nfrom financial.seven.market import settings\ns = settings('USDJPY')\nassert '/opt/autobot' not in str(s.news.folder)\n"
            "for f in ('/opt/autobot/data/news/x', '/home/autobot/x'):\n"
            "    try:\n        open(f, 'w')\n    except PermissionError:\n        continue\n    sys.exit(f)\n"
            "import socket\ntry:\n    socket.create_connection(('127.0.0.1', 9))\nexcept PermissionError:\n    sys.exit(0)\nsys.exit('network')")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env={"PYTHONPATH": ".", "SEVEN_BOX": str(tmp_path), "PATH": "/usr/bin"})
    assert r.returncode == 0, r.stderr[-800:]


def test_the_research_pullback_fires_on_the_first_real_price_at_its_frozen_trigger_of_a_later_candle():
    np = pytest.importorskip("numpy")
    from financial.seven.triggers import research_hits
    t0 = datetime(2026, 1, 12, 9, tzinfo=UTC)
    c = lambda k: N(start=t0 + timedelta(minutes=5 * k))                                         # noqa: E731
    e = N(e=N(setup_expires_after_minutes=20), setups=[N(touch=c(0), direction="buy", entry=D("12700.5")), N(touch=c(0), direction="sell", entry=D("12690"))])
    bids = np.array([127000, 127004, 127005, 127009, 126900])
    assert research_hits(e, c(1), None, bids) == [(2, "buy", D("12700.5")), (4, "sell", D("12690"))]
    assert research_hits(e, c(3), None, bids) and research_hits(e, c(4), None, bids) == []       # 20 minutes from the touch candle's start
    assert research_hits(e, c(1), None, np.array([127004, 126901])) == [] == research_hits(e, c(1), None, bids[:0])
