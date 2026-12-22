"""The planner's memory (opportunities it already holds) at a time, by the deployed planner itself run after every finished
5-minute candle from FROM, on a store to which each candle is added only when it has finished, with the calendar as
fetched by then. Saves planner/GBPUSD at each SAVE time. usage: planner_warm.py WORK FROM OUT SAVE [SAVE ...] [--slow] [--prof]"""
import os, shutil, sys, time
from pathlib import Path
flags = [a for a in sys.argv if a.startswith("--")]; argv = [a for a in sys.argv if not a.startswith("--")]
work, out = Path(argv[1]).resolve(), Path(argv[3]).resolve(); CODE = str(Path(__file__).resolve().parents[1])
os.environ.update(REGR_SANDBOX=str(work), REGR_ALLOW=str(out), AUTOBOT_ENV_FILE=str(work / "switches.env")); os.environ.pop("AUTOBOT_SETTINGS", None)
sys.dont_write_bytecode = True; sys.path.insert(0, CODE); os.chdir(CODE)
import acceptance.guard  # noqa: E402,F401
from datetime import timedelta  # noqa: E402
from acceptance import asof, box  # noqa: E402
from config.settings_loader import load_settings  # noqa: E402
from prices.model import parse_iso  # noqa: E402
from prices.store import CandleStore  # noqa: E402
import planner.keeper, planner.assess, planner.zones, trading.engine, market_structure.htf, trading.prospective_recording  # noqa: E402,E401,F401
from planner.opportunities import make_keeper  # noqa: E402
asof.inject_clock(); begin = parse_iso(argv[2]); saves = sorted(parse_iso(x) for x in argv[4:]); CLOCK = asof.CLOCK; CLOCK["t"] = begin
box.build(work, begin)
s = load_settings(work / "settings.toml", switches_from=work / "switches.env").for_pair("GBPUSD")
if "--slow" not in flags:
    from acceptance import fast, pins; pins.check(); fast.install(s)
if "--prof" in flags:
    from acceptance import sample; out.mkdir(parents=True, exist_ok=True); sample.start(out)
P = Path("/opt/autobot"); news = asof.NewsWriter(asof.News(asof.CALENDAR, P / "logs"), s); news.tick()
src, st = CandleStore(P / "data/candles/GBPUSD", 10**6), CandleStore(s.candles.folder, 10**6); late = timedelta(seconds=s.candles.wait_for_late_candle_seconds)
new = []
for i, tf in enumerate(("5m", "1h", "4h", "1d", "1w")):
    for c in src.read_range(tf, begin - timedelta(days=8), saves[-1]):
        if begin < c.end <= saves[-1]: new.append((c.end if tf == "5m" or c.parts >= c.expected_parts else c.end + late, i, c.start, c))
new.sort(key=lambda x: x[:3]); t0 = time.perf_counter(); n = k = 0
times = sorted({x[0] for x in new if x[1] == 0} | set(saves))
for t in times:
    while k < len(new) and new[k][0] <= t: st.add(new[k][3]); k += 1
    if t in saves:                                          # as at the save time: the run after this candle is the replay's own
        shutil.copytree(Path(s.planner.folder), out / t.strftime("%Y%m%dT%H%M"), dirs_exist_ok=True)
        if t == saves[-1]: break
    CLOCK["t"] = t + timedelta(seconds=3); news.tick(); make_keeper(s, st).run(CLOCK["t"]); n += 1
print(f"{n} planner runs from {begin} to {saves[-1]} in {time.perf_counter() - t0:.1f}s")
