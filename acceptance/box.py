"""A sandbox at START: candles finished by START, ticks before START, the calendar as fetched by START, the deployed
settings with every folder moved, the v1.15 candidate's switches (deploy/rebuild_v115.env.example; ACCEPTANCE_SWITCHES names
another file, for a comparison) with trading off: paper orders. Production's .env is never read. usage: box.py BOX START [MEMORY]"""
import json, os, shutil, sys
from datetime import datetime
from pathlib import Path
CODE = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(CODE))
from acceptance.asof import CALENDAR, INPUTS, News
from config.switches import read_switches
from prices.model import parse_iso
from prices.store import CandleStore
CANDIDATE = Path(os.environ.get("ACCEPTANCE_SWITCHES", CODE / "deploy/rebuild_v115.env.example"))


def build(box: Path, start: datetime) -> dict:
    if box.exists():
        shutil.rmtree(box)
    d = box / "data"; d.mkdir(parents=True); (box / "logs").mkdir()
    src = CandleStore(INPUTS / "data/candles/GBPUSD", 10**6); dst = CandleStore(d / "candles/GBPUSD", 10**6)
    n = {}
    for tf in ("5m", "1h", "4h", "1d", "1w"):
        (dst.folder / tf).mkdir(parents=True, exist_ok=True)
        for day in src.days(tf):
            c = [x for x in src.read_day(tf, day) if x.end <= start] if day <= start.date() else []
            if c:
                dst._write_day(tf, day, c); n[tf] = n.get(tf, 0) + len(c)
    gaps = src.folder / "gaps.csv"
    if gaps.exists():                                   # only the gaps already recorded by START
        rows = gaps.read_text().splitlines()
        k = rows[0].split(",").index("found_utc")
        (dst.folder / "gaps.csv").write_text("\n".join([rows[0]] + [r for r in rows[1:]
                                             if r.split(",")[k] <= start.strftime("%Y-%m-%dT%H:%M:%SZ")]) + "\n")
    (d / "news").mkdir()
    news = News(CALENDAR, INPUTS / "logs").at(start)
    (d / "news/calendar.json").write_text(json.dumps(news, indent=1, sort_keys=True) + "\n")
    t = d / "ticks/GBPUSD"; t.mkdir(parents=True); lim = int(start.timestamp() * 1000)
    for f in sorted((INPUTS / "data/ticks/GBPUSD").glob("*.csv")):
        if f.stem <= start.date().isoformat():
            rows = [x for x in f.open() if int(x.split(",")[0]) < lim]
            if rows:
                (t / f.name).write_text("".join(rows))
    cfg = (CODE / "config/settings.toml").read_text().replace("/opt/autobot/", f"{box}/"); assert "/opt/autobot" not in cfg
    (box / "settings.toml").write_text(cfg)
    lines = CANDIDATE.read_text().splitlines()           # every line as given, the numbers too; only TRADING is turned off
    assert sum(x.startswith("TRADING=") for x in lines) == 1
    (box / "switches.env").write_text("\n".join("TRADING=off" if x.startswith("TRADING=") else x for x in lines) + "\n")
    want, bad = read_switches(CANDIDATE); assert not bad, bad
    mine, bad = read_switches(box / "switches.env"); assert not bad, bad
    diff = {k for k in want if want[k] != mine[k]}; assert diff <= {"trading"}, diff
    return n


def with_planner(box: Path, memory: Path) -> None:
    """The planner's memory at START (planner_warm.py)."""
    shutil.copytree(memory, box / "data/planner", dirs_exist_ok=True)


if __name__ == "__main__":
    b = Path(sys.argv[1]).resolve(); print(build(b, parse_iso(sys.argv[2])))
    if len(sys.argv) > 3: with_planner(b, Path(sys.argv[3]))
