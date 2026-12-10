"""Pytest fixtures shared across the remediation regression suite."""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
REM = HERE.parent
ROOT = REM.parent  # research/opportunity_bot_tick_oracle_20261210
sys.path.insert(0, str(REM / "scripts"))
sys.path.insert(0, str(ROOT / "v2"))
sys.path.insert(0, str(ROOT / "src"))

PIP = 1e-4
NS = 1_000_000_000


@pytest.fixture
def pip(): return PIP


@pytest.fixture
def ns(): return NS


@pytest.fixture
def linear_ticks():
    """12 ticks at 1-second spacing, bid rises 0→50→0→2→8→12→12... (mirrors simple_profit_capture self-test)."""
    ts = np.arange(12, dtype=np.int64) * NS
    bid = 1.2 + np.array([0, 50, 0, 2, 8, 12, 12, 12, 12, 12, 12, 12]) * PIP
    ask = bid + PIP
    return ts, bid, ask


@pytest.fixture
def mirror_short_ticks(linear_ticks):
    ts, bid, ask = linear_ticks
    sb = 2.4 - ask
    sa = 2.4 - bid
    return ts, sb, sa
