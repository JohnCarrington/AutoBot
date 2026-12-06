"""Inside the price service: start the structural classification recorder in its own process, never wait for it.
As planner/keeper.py PlannerUpdater: called after each new 5-minute candle, LAST, only while STRUCTURE_OBSERVE is
on; it starts `python -m structure_watch run` as a separate, low-priority process and returns at once, so it never
runs on the price feed's thread, never holds the trading engine up, and a problem (or crash) cannot reach the price
service. If the previous run is still going, it does not start another."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger("autobot.structure_watch")


class StructureUpdater:
    def __init__(self, settings: Any, warn: Callable[[str], None] | None = None, popen: Callable = subprocess.Popen):
        self.s = settings
        self.warn = warn or (lambda m: log.warning(m))
        self.popen = popen
        self.proc = None
        self.started = 0

    def command(self) -> list[str]:
        return ["nice", "-n", "15", sys.executable, "-m", "structure_watch", "run", "--pair", self.s.market.pair]

    def __call__(self, now: datetime) -> None:
        try:
            if self.proc is not None and self.proc.poll() is None:
                return
            root = Path(__file__).resolve().parents[1]
            self.proc = self.popen(self.command(), cwd=str(root), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   stdin=subprocess.DEVNULL, start_new_session=True, env=os.environ.copy())
            self.started += 1
        except Exception as e:                                  # noqa: BLE001  never stop the price service
            self.warn(f"Structural classification recorder not started ({type(e).__name__}: {e}); trading is not "
                      "affected.")
