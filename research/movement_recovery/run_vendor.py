"""Validation C wrapper (pre-registered, autobot_reports movement_watcher_validation_preregistration_20261219.md, addendum
C): runs the FROZEN earlier_watch.py unchanged, with the five-scale reader pointed at the vendor candle store
(/opt/autobot/data/research/replay_stores/main: vendor prices close to the broker's, 2024-01..2026-11-10). Read only.

  python run_vendor.py <name> <start ISO> <end ISO>
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adapters as A  # noqa: E402

A.STORE = Path("/opt/autobot/data/research/replay_stores/main/GBPUSD")
import earlier_watch as W  # noqa: E402

if __name__ == "__main__":
    W.main(sys.argv[1:4] + ["--warm-days", "7", "--bars"])
