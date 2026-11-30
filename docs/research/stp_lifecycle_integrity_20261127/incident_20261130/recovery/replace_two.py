"""One-off (owner-approved 30 Nov 2026): replace the stored 5m candles Sun 29 Nov 22:00 and 23:05 UTC with IG's own
historical versions, already fetched in the single recovery session (out/ig_raw_replies.json; no new IG call), then
rebuild the bigger candles that hold them (1h 22:00, 1h 23:00, 4h 20:00, 1d 29 Nov) with the production builder.
Every replaced candle is archived first (5m: <store>/archive_replaced/5m/2026-11-29.csv; built: the production
archive_rebuilt/<tf>/<date>.csv format), and copied to the evidence folder. Refuses while the price service runs.
Default is a dry run; --apply writes. Not production code."""
import csv, io, json, shutil, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, "/opt/autobot")
from config.settings_loader import load_or_exit
from housekeeping.files import safe_write
from prices.builder import build_from
from prices.calendar import Boundaries, MarketHours
from prices.history_fill import FIVE_MIN, candles_from_ig
from prices.model import parse_iso, plain
from dataclasses import replace as dc_replace
from prices.store import CandleStore

UTC = timezone.utc
APPLY = "--apply" in sys.argv
EV = Path("/home/autobot/incidents/20261130_price_stream_stall/recovery")
TARGETS = ["2026-11-29T22:00:00Z", "2026-11-29T23:05:00Z"]
KEEP = ["2026-11-29T21:55:00Z", "2026-11-30T11:55:00Z"]          # identical to IG's: not replaced
NOW = datetime.now(UTC)
REASON = "owner-approved replacement with IG's historical candle (incident 29-30 Nov 2026)"

if APPLY and subprocess.run(["systemctl", "is-active", "--quiet", "autobot-prices.service"]).returncode == 0:
    sys.exit("REFUSED: autobot-prices is active; stop it first.")
s = load_or_exit().for_pair("GBPUSD")
assert s.market.epic == "CS.D.GBPUSD.TODAY.IP", s.market.epic
store = CandleStore(s.candles.folder, s.candles.compress_after_days)
b = Boundaries(s.candles, MarketHours(s.market_hours))

raw = json.loads((EV / "out/ig_raw_replies.json").read_text())
rows = [r for x in raw if x["purpose"].startswith("comparison") and x["resolution"] == "MINUTE_5" for r in x["rows"]]
ig, problems = candles_from_ig(rows, "5m", FIVE_MIN)
ig = {c.start: c for c in ig}
assert not problems, problems


def ok(c):
    bo, bh, bl, bc, so, sh, sl, sc = c.prices()
    return (bh >= max(bo, bc) and bl <= min(bo, bc) and sh >= max(so, sc) and sl <= min(so, sc)
            and all(x > 0 for x in c.prices()) and bl >= sl and bh >= sh)          # buy (ask) at or above sell (bid)


def arow(c, extra):
    return [c.start.strftime("%Y-%m-%dT%H:%M:%SZ"), c.end.strftime("%Y-%m-%dT%H:%M:%SZ"),
            *(plain(x) for x in c.prices()), str(c.parts), str(c.expected_parts), *extra]


def archive(path, old, extra, last="replaced_by"):
    cols = list(CandleStore.ARCHIVE_COLUMNS[:-1]) + [last]
    have = list(csv.reader(io.StringIO(path.read_text())))[1:] if path.exists() else []
    r = arow(old, extra)
    if not any(h[:len(r) - 3] == r[:-3] for h in have):
        have.append(r)
    buf = io.StringIO(); w = csv.writer(buf, lineterminator="\n"); w.writerow(cols); w.writerows(have)
    if APPLY:
        path.parent.mkdir(parents=True, exist_ok=True)
        safe_write(path, buf.getvalue().encode())


def put(tf, new):
    day = new.start.astimezone(UTC).date()
    cur = store.read_day(tf, day)
    assert sum(1 for c in cur if c.start == new.start) == 1
    if APPLY:
        store._write_day(tf, day, [new if c.start == new.start else c for c in cur])


if APPLY:
    (EV / "originals").mkdir(exist_ok=True)
    for tf in ("5m", "1h", "4h", "1d"):
        src = Path(s.candles.folder) / tf / "2026-11-29.csv"
        shutil.copy2(src, EV / "originals" / f"{tf}_2026-11-29.csv")

print(("APPLY" if APPLY else "DRY RUN") + f" {NOW.isoformat()}")
for t in KEEP:
    st, c = store.get("5m", parse_iso(t)), ig.get(parse_iso(t))
    print(f"  keep {t}: identical to IG's = {st is not None and c is not None and st.prices() == c.prices()}")
for t in TARGETS:
    start = parse_iso(t)
    old, new = store.get("5m", start), ig[start]
    assert old is not None and new.start == old.start and new.end == old.end, t
    assert ok(new), f"IG candle {t} fails the OHLC checks"
    new = dc_replace(new, parts=old.parts, expected_parts=old.expected_parts)
    print(f"  5m {t}: stored {[plain(x) for x in old.prices()]} -> IG {[plain(x) for x in new.prices()]}")
    archive(Path(s.candles.folder) / "archive_replaced" / "5m" / "2026-11-29.csv", old, [NOW.strftime("%Y-%m-%dT%H:%M:%SZ"), REASON, "IG historical 5m"])
    put("5m", new)

for tf, t in (("1h", "2026-11-29T22:00:00Z"), ("1h", "2026-11-29T23:00:00Z"), ("4h", "2026-11-29T20:00:00Z"),
              ("1d", "2026-11-29T00:00:00Z")):
    old = store.get(tf, parse_iso(t))
    bs, be = old.start, old.end
    parts = store.read_range("5m", bs, be)
    if not APPLY:                                       # what the rebuild will see once the 5m candles are replaced
        parts = [ig[c.start] if c.start.strftime("%Y-%m-%dT%H:%M:%SZ") in TARGETS else c for c in parts]
    new = build_from(tf, bs, be, parts, old.expected_parts)
    assert new.end == old.end and new.parts == old.parts, (tf, t, new.parts, old.parts)
    print(f"  {tf} {t}: {old.describe()}  ->  {new.describe()}  ({new.parts}/{new.expected_parts})")
    archive(Path(s.candles.folder) / store.ARCHIVE_REBUILT / tf / f"{bs.astimezone(UTC).date().isoformat()}.csv", old,
            [NOW.strftime("%Y-%m-%dT%H:%M:%SZ"), REASON, str(new.parts)], last="replaced_by_parts")
    put(tf, new)
print("done" if APPLY else "dry run only: nothing written")
