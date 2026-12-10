"""Shim to expose oracle calculations from five_day_research/scripts/per_day_analysis.py
without changing sys.path globally. Thin re-export; no business logic here."""
from __future__ import annotations
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent  # research/opportunity_bot_tick_oracle_20261210
sys.path.insert(0, str(ROOT / "five_day_research" / "scripts"))

from per_day_analysis import oracle_one_pos_long, oracle_one_pos_short  # noqa: E402,F401


def oracle_best(bid, ask, ts, s_ns, e_ns):
    L = oracle_one_pos_long(bid, ask, ts, s_ns, e_ns)
    S = oracle_one_pos_short(bid, ask, ts, s_ns, e_ns)
    return max((L or {}).get("pips", -1e9), (S or {}).get("pips", -1e9))
