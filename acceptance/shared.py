"""The 300-candle feature windows, a calculation from finished candles alone, worked out once for all the days of a run by the
deployed function. Each day uses one only after checking that its own candles are the same. usage: shared.py BOX OUT DAY [DAY ...]"""
import os, pickle, sys
from pathlib import Path
box = Path(sys.argv[1]).resolve(); CODE = Path(__file__).resolve().parents[1]
os.environ.update(REGR_SANDBOX=str(box), REGR_ALLOW=str(Path(sys.argv[2]).resolve().parent), AUTOBOT_ENV_FILE=str(box / "switches.env")); os.environ.pop("AUTOBOT_SETTINGS", None)
sys.dont_write_bytecode = True; sys.path.insert(0, str(CODE)); os.chdir(CODE)
import acceptance.guard  # noqa: E402,F401
from config.settings_loader import load_settings  # noqa: E402
from prices.model import parse_iso  # noqa: E402
from prices.store import CandleStore  # noqa: E402
import prices.service, trading.engine, trading.prospective_recording, planner.keeper, planner.technical, planner.opportunities  # noqa: E402,E401,F401
import housekeeping.files, market_structure.htf, strategies.replay  # noqa: E402,E401,F401
from acceptance import asof, fast, pins, prepare  # noqa: E402
asof.inject_clock(); pins.check(); asof.CLOCK["t"] = parse_iso(sys.argv[-1] + "T00:00:00Z")
s = load_settings(box / "settings.toml", switches_from=box / "switches.env").for_pair("GBPUSD"); fast.install(s)
from analyser import context as cx, features  # noqa: E402
store = CandleStore(s.candles.folder, 10**6); eng = cx.ContextEngine(s, store); five = [c for d in store.days("5m") for c in store.read_day("5m", d)]
first = min(eng.anchor_for(parse_iso(d + "T00:00:00Z")) for d in sys.argv[3:]); idx = [i for i, c in enumerate(five) if c.start >= first]
prepare.G.update(s=s, five=five, window=cx.FEATURE_WINDOW, compute=features.compute); w = int(os.environ.get("ACCEPTANCE_WORKERS", "7")); n = -(-len(idx) // (w * 4))
done = prepare.parallel(prepare._chunk, [[("window", i) for i in idx[k:k + n]] for k in range(0, len(idx), n)], w)
with open(sys.argv[2], "wb") as f: pickle.dump({"five": five, "windows": {k: v[-1:] for part in done for _, k, v in part}}, f, protocol=5)
print(len(idx), "windows shared")
