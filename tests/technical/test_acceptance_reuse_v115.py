"""The acceptance harness uses an answer again only while the files it came from are unchanged (acceptance/reuse.py). On 24 December
2026 a list of hourly candles read through production's MemoStore was kept with no file noted, and was still given 15 hours later.
In a process of its own: reuse.install changes the modules it is used with."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CODE = '''
import sys, tempfile
sys.path.insert(0, ".")
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from acceptance import reuse
reuse.install(None)
from analyser.market_state import MemoStore
from market_structure.htf import StatMemoStore
from prices.model import Candle
from prices.store import CandleStore
T = lambda h, m=0: datetime(2026, 12, 3, h, m, tzinfo=timezone.utc)
store = CandleStore(Path(tempfile.mkdtemp()) / "GBPUSD", 999)
def hour(h):
    p = D("13000") + h
    store.add(Candle(timeframe="1h", start=T(h), end=T(h + 1), sell_open=p, sell_high=p, sell_low=p, sell_close=p, buy_open=p,
                     buy_high=p, buy_low=p, buy_close=p, parts=12, expected_parts=12))
view = {"plain": lambda: store, "memo": lambda: MemoStore(store), "stat": lambda: StatMemoStore(store)}[sys.argv[1]]
keep = view()
for h in range(3, 9):
    hour(h)
    keep = view() if sys.argv[1] != "stat" else keep
    for m in range(60):                                     # asked through the hour, more than once
        for _ in range(2):
            got = keep.read_range("1h", T(h, m) - timedelta(days=1), T(h, m) + timedelta(hours=1))
            assert [c.start.hour for c in got] == list(range(3, h + 1)), (h, m, [c.start.hour for c in got])
print("between", reuse.STATS["prices.store:CandleStore.read_range"]["between"])
'''


@pytest.mark.parametrize("view", ["plain", "memo", "stat"])
def test_a_new_candle_ends_an_answer_whatever_store_it_was_read_through(view):
    r = subprocess.run([sys.executable, "-B", "-c", CODE, view], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-1500:]
    assert int(r.stdout.split()[-1]) > 0, "nothing was used again: the test shows nothing"
