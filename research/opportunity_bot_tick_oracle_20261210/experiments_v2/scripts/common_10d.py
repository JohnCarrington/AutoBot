"""Shared utilities for the Experiment-1 + Experiment-2 work on 10 days.

The 10-day universe is the original 5 in-sample + 5 OOS days, so neither half
is a fresh unseen sample. Results are reported separately by sample so the
operator can see whether the reported effect is uniform across both.
"""
from __future__ import annotations
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent  # research/opportunity_bot_tick_oracle_20261210
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "strategy_research" / "scripts"))
sys.path.insert(0, str(ROOT / "framework_remediation" / "scripts"))
sys.path.insert(0, str(ROOT / "v2"))

IN_SAMPLE = ["2025-07-01", "2025-07-07", "2025-08-15", "2025-09-02", "2026-01-23"]
OOS       = ["2025-10-09", "2026-03-04", "2025-08-14", "2026-01-12", "2025-09-29"]
TEN_DAYS = IN_SAMPLE + OOS


def sample_of(date: str) -> str:
    if date in IN_SAMPLE: return "orig5"
    if date in OOS:       return "next5"
    return "unknown"
