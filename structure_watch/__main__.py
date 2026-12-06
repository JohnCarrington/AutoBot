"""The structural classification recorder from the command line (OBSERVE ONLY; never contacts IG, never touches a
trade).

    .venv/bin/python -m structure_watch run    [--pair GBPUSD]                 one recorder run now: what the price
                                                                              service starts after each new 5-minute
                                                                              candle while STRUCTURE_OBSERVE is on
                                                                              (writes structure_watch.folder/<PAIR>/)
    .venv/bin/python -m structure_watch review [--pair GBPUSD] [--date 2026-12-07]
                                                                              print a day's review (UK date; today if
                                                                              left out) and write it again

Only one run at a time: a run that finds another still going leaves at once (a lock file in the folder).
"""

from __future__ import annotations

import argparse
import fcntl
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

from config.env_file import env_path
from config.settings_loader import load_settings

log = logging.getLogger("autobot.structure_watch")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="structure_watch")
    ap.add_argument("command", choices=("run", "review"))
    ap.add_argument("--pair", default="GBPUSD")
    ap.add_argument("--date")
    a = ap.parse_args(argv)
    settings = load_settings(switches_from=env_path()).for_pair(a.pair)
    folder = Path(settings.structure_watch.folder) / a.pair
    folder.mkdir(parents=True, exist_ok=True)
    if a.command == "review":
        from structure_watch.recorder import uk_date
        from structure_watch.review import build_review, write_review
        day = a.date or uk_date(datetime.now(timezone.utc))
        write_review(settings, day)
        print(build_review(settings, day))
        return 0
    with (folder / ".lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        from structure_watch.recorder import run
        try:
            out = run(settings)
        except Exception:                                   # noqa: BLE001  a problem here never reaches trading
            log.exception("Structural classification run failed.")
            return 1
        print({k: out.get(k) for k in ("last_candle_utc", "state", "direction", "candles_written", "events_written")})
    return 0


if __name__ == "__main__":
    sys.exit(main())
