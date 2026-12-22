"""A sandbox at START: candles finished by START, ticks before START, the calendar as fetched by START, the deployed
settings with every folder moved, the deployed switches read ONLY through config.switches.read_switches (trading off:
paper orders). usage: box.py BOX START"""
import json, shutil, sys
from datetime import datetime, time
from pathlib import Path
CODE = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(CODE))
from acceptance.asof import CALENDAR, INPUTS, News
from config.switches import SWITCHES, read_switches
from prices.model import parse_iso
from prices.store import CandleStore
PROD = Path("/opt/autobot")


def text(v):
    return ("on" if v else "off") if isinstance(v, bool) else ",".join(v) if isinstance(v, tuple) else \
        v.strftime("%H:%M") if isinstance(v, time) else str(v)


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
    prod, bad = read_switches(PROD / ".env"); assert not bad, bad
    (box / "switches.env").write_text("".join(f"{k}={'off' if k == 'TRADING' else text(prod[a])}\n"
                                              for k, (a, _) in SWITCHES.items()))
    mine, bad = read_switches(box / "switches.env"); assert not bad, bad
    diff = {k for k in prod if prod[k] != mine[k]}; assert diff <= {"trading"}, diff
    return n


def with_planner(box: Path, memory: Path) -> None:
    """The planner's memory at START (planner_warm.py)."""
    shutil.copytree(memory, box / "data/planner", dirs_exist_ok=True)


if __name__ == "__main__":
    b = Path(sys.argv[1]).resolve(); print(build(b, parse_iso(sys.argv[2])))
    if len(sys.argv) > 3: with_planner(b, Path(sys.argv[3]))
