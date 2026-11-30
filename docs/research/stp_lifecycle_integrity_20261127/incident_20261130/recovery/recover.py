"""One-off candle recovery, 30 Nov 2026 (owner-authorised; price service stopped). ONE IG session:
login -> read open positions (GET) -> production gap fill (prices.history_fill.run_gap_fill) for the recorded gaps in
the window -> IG's own 5m candles for the 4 unreliable stored slots, for comparison only (never stored) -> logout.
Every raw IG reply is saved to the output folder. Not production code."""
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, "/opt/autobot")
from config.settings_loader import load_or_exit
from ig.client import IGClient
from ig.history import HistoryDoor
from ig.secrets import ENV_PATH, load_credentials
from prices.history_fill import FIVE_MIN, _block_alert, _calls, _counts, _say_rebuilt, candles_from_ig, run_gap_fill
from prices.model import parse_iso
from prices.store import CandleStore

UTC = timezone.utc
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
START, END = parse_iso(sys.argv[2]), parse_iso(sys.argv[3])
COMPARE = [("2026-11-29T21:55:00Z", "2026-11-29T22:00:00Z", 2), ("2026-11-29T23:05:00Z", "2026-11-29T23:05:00Z", 1),
           ("2026-11-30T11:55:00Z", "2026-11-30T11:55:00Z", 1)]
log = open(out / "recovery_output.txt", "a")


def say(t=""):
    print(t, flush=True); log.write(t + "\n"); log.flush()


if subprocess.run(["systemctl", "is-active", "--quiet", "autobot-prices.service"]).returncode == 0:
    say("REFUSED: autobot-prices is active; it must be stopped first (one IG session at a time)."); sys.exit(2)

s = load_or_exit().for_pair("GBPUSD")
store = CandleStore(s.candles.folder, s.candles.compress_after_days)
client = IGClient(s.ig, load_credentials(ENV_PATH))
door = HistoryDoor(client, s.history, on_block=_block_alert(s))
raw = []
_orig = door.fetch


def fetch(epic, resolution, start, end, points, purpose):
    r = _orig(epic, resolution, start, end, points, purpose)
    raw.append({"purpose": purpose, "resolution": resolution, "from": start.isoformat(), "to": end.isoformat(),
                "points": points, "points_counted": r.points_counted, "remaining": r.remaining, "total": r.total,
                "rows": r.rows})
    return r


door.fetch = fetch
now = datetime.now(UTC)
say(f"Recovery started {now.isoformat()}; window {START.isoformat()} to {END.isoformat()}")
say("BEFORE:"); _counts(store, s, say)
try:
    client.connect()
    say(f"Logged in: account {client.account_id_masked}")
    from orders.sender import _headers
    pos = client.request("GET", "/positions", "2", what="reading the open positions", headers=_headers("2"))
    positions = list((pos.json() or {}).get("positions") or [])
    (out / "ig_open_positions.json").write_text(json.dumps(positions, indent=1))
    say(f"IG open positions: {len(positions)}")
    if positions:
        say("STOPPED: IG has open positions; recovery not run.")
        raise SystemExit(3)
    res = run_gap_fill(door, store, s, START, END, now, say)
    say(f"Stored {res.stored} five-minute candle(s) from {res.requests} request(s), {res.points} point(s) counted.")
    _say_rebuilt(res.rebuilt, say)
    for c in res.built:
        say(f"  built {c.describe()} ({c.parts} of {c.expected_parts})")
    for n in res.notes:
        say(f"  note: {n}")
    say("COMPARISON (IG's own candles for the 4 unreliable stored slots; NOT stored):")
    cmp = []
    for a, b, n in COMPARE:
        r = door.fetch(s.market.epic, "MINUTE_5", parse_iso(a), parse_iso(b), n, "comparison only (not stored)")
        got, problems = candles_from_ig(r.rows, "5m", FIVE_MIN)
        for c in got:
            mine = next(iter(store.read_range("5m", c.start, c.start + FIVE_MIN)), None)
            cmp.append({"start": c.start.isoformat(), "ig": [str(x) for x in c.prices()],
                        "stored": [str(x) for x in mine.prices()] if mine else None})
            say(f"  {c.start.isoformat()} IG {[str(x) for x in c.prices()]} | stored "
                f"{[str(x) for x in mine.prices()] if mine else None}")
        if not got:
            say(f"  {a}..{b}: IG returned no candle {problems}")
    (out / "comparison.json").write_text(json.dumps(cmp, indent=1))
finally:
    (out / "ig_raw_replies.json").write_text(json.dumps(raw, indent=1, default=str))
    say(f"logout confirmed: {client.logout()}")
    _calls(client, say)
say("AFTER:"); _counts(store, s, say)
