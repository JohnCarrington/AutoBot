"""The permanent market data: checked, and copied elsewhere (multi-currency specification, section 3.2; owner's addition 4).

    .venv/bin/python -m prices.archive check               every sealed tick segment against its record, every candle file read
    .venv/bin/python -m prices.archive copy FOLDER         the same, then a checked copy of everything finished into FOLDER

Nothing is ever deleted, here or in the copy: the live files stay. A file goes to FOLDER/<ticks|candles>/<PAIR>/..., is read back
and compared by SHA-256, and is written down in FOLDER/archive.jsonl with that sum. A file already there with the same content is
not copied again; one with other content is kept beside the new one (a candle day filled later), never overwritten."""
from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from housekeeping.files import safe_write
from prices.store import CandleStore, DamagedFile
from prices.tick_log import SEGMENT, verify

UTC = timezone.utc


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def folders(settings: Any) -> dict[str, Path]:
    return {"ticks": Path(settings.tick_strategies.log_folder), "candles": Path(settings.candles.folder)}


def pairs(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []


def check(settings: Any) -> list[str]:
    bad = []
    f = folders(settings)
    for p in pairs(f["ticks"]):
        bad += [f"ticks {p.name}: {x}" for x in verify(p)]
    for p in pairs(f["candles"]):
        st = CandleStore(p, 10**6)
        for tf in ("5m", "1h", "4h", "1d", "1w"):
            for d in st.days(tf):
                try:
                    cs = st.read_day(tf, d)
                except DamagedFile as e:
                    bad.append(f"candles {p.name}: {e}")
                    continue
                if len({c.start for c in cs}) != len(cs):
                    bad.append(f"candles {p.name} {tf} {d}: one candle stored twice")
    return bad


def finished(kind: str, folder: Path, today: str) -> list[Path]:
    """What will not change any more: sealed segments, older day files, and the records themselves."""
    if kind == "ticks":
        keep = [f for f in folder.iterdir() if f.is_file() and f.suffix == ".gz" and SEGMENT.match(f.name)]
        return sorted(keep + [f for f in folder.glob("*.csv") if not SEGMENT.match(f.name) and f.stem < today]
                      + [f for f in folder.glob("*.jsonl")])
    return sorted(f for f in folder.rglob("*") if f.is_file() and ".tmp-" not in f.name
                  and (f.name[:10] < today or not f.name[:4].isdigit()))


def copy(settings: Any, to: Path, now: datetime | None = None) -> tuple[int, int, list[str]]:
    """(files copied, files already there, problems)."""
    now, to = now or datetime.now(UTC), Path(to).resolve()
    f = folders(settings)
    if any(to == x.resolve() or x.resolve() in to.parents or to in x.resolve().parents for x in f.values()):
        raise ValueError("the copy must be outside the live data folders")
    done = same = 0
    bad = check(settings)
    broken = {x.split(": ")[1] for x in bad if x.startswith("ticks ")}
    to.mkdir(parents=True, exist_ok=True)
    with (to / "archive.jsonl").open("a") as rec:
        for kind, root in f.items():
            for p in pairs(root):
                for src in finished(kind, p, now.date().isoformat()):
                    if src.name in broken:
                        bad.append(f"{src}: not copied")
                        continue
                    data = src.read_bytes()
                    dst = to / kind / p.name / src.relative_to(p)
                    k = 1
                    while dst.exists() and sha(dst.read_bytes()) != sha(data):
                        k += 1
                        dst = to / kind / p.name / src.relative_to(p).with_name(f"{src.name}.v{k}")
                    if dst.exists():
                        same += 1
                        continue
                    if shutil.disk_usage(to).free < 2 * len(data) + (1 << 20):
                        bad.append(f"{to}: the disk is full; stopped at {src}")
                        return done, same, bad
                    safe_write(dst, data)
                    if sha(dst.read_bytes()) != sha(data):
                        bad.append(f"{dst}: does not read back the same")
                        continue
                    row = {"file": str(dst.relative_to(to)), "sha256": sha(data), "bytes": len(data),
                           "copied_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ")}
                    if dst.suffix == ".gz":
                        row["content_sha256"] = sha(gzip.decompress(data))
                    rec.write(json.dumps(row) + "\n")
                    done += 1
    return done, same, bad


def main(argv: list[str]) -> int:
    from config.settings_loader import load_or_exit
    if argv[:1] == ["check"] and len(argv) == 1:
        bad = check(load_or_exit())
    elif argv[:1] == ["copy"] and len(argv) == 2:
        n, m, bad = copy(load_or_exit(), Path(argv[1]))
        print(f"{n} file(s) copied and checked, {m} already there")
    else:
        print(__doc__)
        return 2
    for b in bad:
        print("PROBLEM:", b)
    print("No problem found." if not bad else f"{len(bad)} problem(s).")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
