"""A restart in the middle of a day against the run that never stopped: at every 5-minute candle after the warm-up the shared
assessment must be the same, and until then no new trade may be possible. Both are ordinary replays of the same day
(replay.py), the second begun later. usage: restart_check.py WHOLE_DAY_OUT RESTARTED_OUT"""
import json, sys
from pathlib import Path


def rows(p) -> dict: return {r["t"]: r for r in map(json.loads, (Path(p) / "readings.jsonl").open())}


def compare(whole, again) -> tuple[int, int, list]:
    """(candles compared once ready, candles before that, what differs)"""
    a, b = rows(whole), rows(again); same = [t for t in sorted(b) if t in a]; warm, bad, n = 0, [], 0
    for t in same:
        x, y = a[t], b[t]
        if not y["movement"]["ready"]:
            if n: bad.append(f"{t}: not ready again")
            warm += 1; continue
        n += 1
        for part in ("movement", "frames"):
            for k in x[part].keys() | y[part].keys():
                if x[part].get(k) != y[part].get(k): bad.append(f"{t} {part} {k}: {x[part].get(k)} / after the restart {y[part].get(k)}")
    return n, warm, bad


if __name__ == "__main__":
    n, warm, bad = compare(*sys.argv[1:3]); print(f"{n} candles after the warm-up, {warm} before it (no new trade possible); {len(bad)} differences"); print("\n".join(bad[:20])); sys.exit(1 if bad or not n else 0)
