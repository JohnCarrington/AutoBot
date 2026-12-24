"""The STP planner's own process, as live, for one replayed day: the deployed planner run 3 s after every finished 5-minute candle,
on a store that holds only the candles finished by then and the calendar as fetched by then. What each run wrote is handed to
the day's replay, which puts it in place at that time and checks that both had the same candles.
usage: planner_ahead.py BOX START END OUT (BOX: a sandbox of its own, built by box.py like the day's)"""
import io, logging, os, pickle, sys, time
from pathlib import Path
TFS = ("5m", "1h", "4h", "1d", "1w")


def basis(store, t) -> list:
    """The newest candles of every size in the store."""
    from datetime import timedelta
    out = []
    for tf, back in zip(TFS, (2, 3, 6, 12, 30)):
        cs = [c for c in store.read_range(tf, t - timedelta(days=back), t + timedelta(days=7))]
        out.append((tf, len(cs), [(str(c.start), str(c.end), str(c.sell_open), str(c.sell_high), str(c.sell_low), str(c.sell_close), str(c.buy_close), c.parts) for c in cs[-3:]]))
    return out


def take(folder: Path, t) -> dict:
    f = folder / t.strftime("%Y%m%dT%H%M%S")
    if (folder / "sums.json").exists() or (folder.parent / "sums.json").exists(): return pickle.loads(f.read_bytes())      # kept from an earlier run: left there
    while not f.exists():
        if (folder / "failed").exists(): raise SystemExit("the planner's process broke: " + (folder / "failed").read_text()[-600:])
        time.sleep(0.002)
    return pickle.loads(f.read_bytes())


def main() -> None:
    box, OUT = Path(sys.argv[1]).resolve(), Path(sys.argv[4]).resolve(); CODE = str(Path(__file__).resolve().parents[1]); OUT.mkdir(parents=True, exist_ok=True)
    os.environ.update(REGR_SANDBOX=str(box), REGR_ALLOW=str(OUT), AUTOBOT_ENV_FILE=str(box / "switches.env")); os.environ.pop("AUTOBOT_SETTINGS", None)
    sys.dont_write_bytecode = True; sys.path.insert(0, CODE); os.chdir(CODE)
    import acceptance.guard  # noqa: F401
    from datetime import timedelta
    from acceptance import asof, reuse
    from config.settings_loader import load_settings
    from prices.model import parse_iso
    from prices.store import CandleStore
    import housekeeping.files as hf
    import planner.keeper, planner.assess, planner.zones, trading.engine, trading.prospective_recording, market_structure.htf, strategies.replay  # noqa: E401,F401
    from planner.opportunities import make_keeper
    asof.inject_clock(); start, end = parse_iso(sys.argv[2]), parse_iso(sys.argv[3]); asof.CLOCK["t"] = start
    s = load_settings(box / "settings.toml", switches_from=box / "switches.env").for_pair("GBPUSD"); reuse.install(s)
    BOX, notes, wrote = str(box), [], set(); BOXB = BOX.encode(); clean = lambda b: b.replace(BOXB + b"/", b"BOX/")
    real_write, real_text, touched = hf.safe_write, Path.write_text, reuse.touched

    def safe_write(path, data):
        if ".gz" not in str(path): notes.append(("write " + str(path).replace(BOX, ""), clean(data)))
        real_write(path, data)

    def write_text(self, data, *a, **k):
        notes.append(("file " + str(self).replace(BOX, ""), clean(data.encode()))); return real_text(self, data, *a, **k)

    def seen(p):
        if not isinstance(p, int): wrote.add(os.path.abspath(os.fsdecode(p)))
        touched(p)
    reuse.swap(real_write, safe_write); Path.write_text = write_text; reuse.touched = seen
    # which releases are in no row of the news table is one list, kept by the day's replay (live, both processes share the file)
    from news import table
    table.UnmatchedLog.note = lambda self, *a: False
    log = io.StringIO(); logging.basicConfig(level=logging.INFO, stream=log, format="%(name)s %(levelname)s %(message)s")
    news = asof.NewsWriter(asof.News(asof.CALENDAR, asof.INPUTS / "logs"), s); news.tick()
    src, st = CandleStore(asof.INPUTS / "data/candles/GBPUSD", 10**6), CandleStore(s.candles.folder, 10**6); late = timedelta(seconds=s.candles.wait_for_late_candle_seconds); new = []
    for i, tf in enumerate(TFS):
        for c in src.read_range(tf, start - timedelta(days=8), end):
            if start < c.end <= end: new.append((c.end if tf == "5m" or c.parts >= c.expected_parts else c.end + late, i, c.start, c))
    new.sort(key=lambda x: x[:3]); k = 0
    for t in sorted({start} | {x[0] for x in new if x[1] == 0}):
        while k < len(new) and new[k][0] <= t: st.add(new[k][3]); k += 1
        asof.CLOCK["t"] = t; news.tick()
        notes.clear(); wrote.clear(); log.seek(0); log.truncate(); asof.CLOCK["t"] = t + timedelta(seconds=3)
        make_keeper(s, st).run(asof.CLOCK["t"]); files = {}
        for p in sorted(wrote):
            rel = os.path.relpath(p, BOX)
            if rel.startswith("data/planner/") and not os.path.isdir(p): files[rel] = clean(Path(p).read_bytes()) if os.path.exists(p) else None
            elif not rel.startswith(("data/planner", "data/news")): raise SystemExit(f"the planner wrote outside its folder: {rel}")
        f = OUT / asof.CLOCK["t"].strftime("%Y%m%dT%H%M%S"); tmp = f.with_suffix(".tmp")
        tmp.write_bytes(pickle.dumps({"basis": basis(st, asof.CLOCK["t"]), "files": files, "notes": [x for x in notes if "/data/news/" not in x[0]], "log": log.getvalue().replace(BOX + "/", "BOX/")}, 5)); os.rename(tmp, f)
    (OUT / "stats.txt").write_bytes("".join(f"{a:45} {b}\n" for a, b in reuse.STATS.items()).encode())


if __name__ == "__main__":
    try: main()
    except BaseException as e:
        import traceback
        f = Path(sys.argv[4]) / "failed"; f.parent.mkdir(parents=True, exist_ok=True); open(f, "w").write(traceback.format_exc()); raise
