"""The recorded market of the 2025 fixture days, made once from the tick archive and the historical candle store, read only:
UTC = stored time - expected_regime_lag_s, applied here and nowhere else. No tick is made up, moved otherwise or left out.
usage: archive.py FOLDER (freeze.py calls make())"""
import array, csv, hashlib, json, shutil
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from acceptance.fixtures import FIXTURES, ARCHIVE, LAG
TICKS = Path("/opt/autobot/data/research/ig161/ticks_2024_2026/GBPUSD"); CANDLES = Path("/opt/autobot/data/research/stp_phase_store/GBPUSD")      # its 5-minute bids are the corrected ticks' own (checked in candles())
NEWS = Path("/opt/autobot/data/research/news/finnhub_calendar.json")
MANIFEST = Path.home() / "autobot_reports/tick_correction_manifest_3e51faf/tick_correction_manifest.csv"
MANIFEST_SHA = "16701ce7a150a51e743b88b2ee4737dd1ff930cbfb374bcbbfe0127c0626acdc"
DAYS = [d for d, (r, _) in FIXTURES.items() if r == ARCHIVE]


def ticks(path: Path, lag: int) -> list[tuple[int, str, str]]:
    raw = path.read_bytes(); assert raw[:6] == b"\x93NUMPY"; v1 = raw[6] == 1
    n = int.from_bytes(raw[8:10 if v1 else 12], "little"); at = (10 if v1 else 12) + n; head = raw[at - n:at].decode()
    assert "'<f8'" in head and "'fortran_order': False" in head and ", 3)" in head, head
    a = array.array("d"); a.frombytes(raw[at:]); out = []
    for i in range(0, len(a), 3):
        q = lambda x: str(Decimal(repr(round(x * 10000, 1))))                            # noqa: E731  (one decimal, as recorded)
        out.append((round(a[i] / 1e6) - lag * 1000, q(a[i + 1]), q(a[i + 2])))
    return out


def fives(d: str, rows: dict) -> dict:
    """The 5-minute candles of one UTC day that lie wholly inside CLEAN ticks: {start: [bid o h l c, offer o h l c]}."""
    day = datetime.fromisoformat(d).replace(tzinfo=timezone.utc).timestamp() * 1000; out = {}
    for x in ((date.fromisoformat(d) - timedelta(days=1)).isoformat(), d):
        r = rows.get(x)
        if r is None or not (r["status"] == "ok" and r["is_unique"] == r["regime_match"] == "True") or not (TICKS / f"{x}.npy").exists(): continue
        got = ticks(TICKS / f"{x}.npy", int(r["expected_regime_lag_s"])); first, last = got[0][0], got[-1][0]
        for ms, bid, offer in got:
            s = ms - ms % 300000
            if s < day or s >= day + 86400000 or s < first or s + 300000 > last: continue
            b, o = Decimal(bid), Decimal(offer); c = out.get(s)
            if c is None: out[s] = [b, b, b, b, o, o, o, o]
            else: c[1] = max(c[1], b); c[2] = min(c[2], b); c[3] = b; c[5] = max(c[5], o); c[6] = min(c[6], o); c[7] = o
    return out


def one(x):
    return x[0], fives(*x)


def candles(root: Path, rows: dict) -> str:
    """The stored 5-minute candles with the ticks' own bid and offer wherever the ticks are CLEAN (a day whose
    stored bids are not the ticks' own is on another clock: then the ticks alone), and every bigger candle built from them by production's own builder (prices/model.py build_from, the market hours' own buckets)."""
    from concurrent.futures import ProcessPoolExecutor
    from config.settings_loader import load_settings
    from prices.calendar import Boundaries, MarketHours
    from prices.model import BUILT, Candle, build_from
    from prices.store import CandleStore
    s = load_settings(); have = CandleStore(CANDLES, 10**6); to = root / "data/candles/GBPUSD"; new = CandleStore(to, 10**6)
    since = lambda n: date.fromisoformat(min(DAYS)) - timedelta(days=n)                      # noqa: E731
    until = date.fromisoformat(max(DAYS)); days = [d for d in have.days("5m") if d <= until]; own = n = 0; other = []; day5, big = {}, {tf: {} for tf in BUILT}; b = Boundaries(s.candles, MarketHours(s.market_hours))
    with ProcessPoolExecutor(3) as ex: real = dict(ex.map(one, [(d.isoformat(), rows) for d in days if d >= since(75)]))
    for d in days:
        mine = real.get(d.isoformat(), {})
        ms = lambda c: int(c.start.timestamp() * 1000); stored = {ms(c): c for c in have.read_day("5m", d)}; n += len(stored)      # noqa: E731
        if any(abs(a - b) > Decimal("0.1") for k, c in stored.items() if k in mine for a, b in zip(mine[k][:4], (c.sell_open, c.sell_high, c.sell_low, c.sell_close))):
            other.append(d.isoformat()); stored = {}       # the stored day is on another clock than the verified ticks: only the ticks' own candles
        for k in sorted(stored.keys() | mine.keys()):
            at = datetime.fromtimestamp(k / 1000, timezone.utc); t = mine.get(k); own += t is not None
            c = stored[k] if t is None else Candle("5m", at, at + timedelta(minutes=5), *t[4:], *t[:4])
            day5.setdefault(c.start.date(), []).append(c)
            for tf in BUILT: big[tf].setdefault(b.bucket(tf, c.start), []).append(c)
    end = datetime.combine(until + timedelta(days=1), datetime.min.time(), timezone.utc)
    for d, cs in day5.items():
        if d >= since(75): new._write_day("5m", d, sorted(cs, key=lambda c: c.start))
    for tf in BUILT:
        by = {}
        for (a, e), parts in sorted(big[tf].items()):
            if e <= end and a.date() >= since({"1h": 140, "4h": 200}.get(tf, 10000)): by.setdefault(a.date(), []).append(build_from(tf, a, e, parts, b.expected_parts(a, e)))
        for d, cs in by.items(): new._write_day(tf, d, cs)
    for f in sorted((CANDLES / "1w").glob("*.csv")):        # the weeks before the 5-minute history begins
        if not (to / "1w" / f.name).exists() and f.stem < min(x.name for x in (to / "1w").glob("*.csv"))[:4]: shutil.copy2(f, to / "1w" / f.name)
    return f"{n} five-minute candles read, {own} candles with the recorded bid and offer; on another clock and not used: {', '.join(other) or 'none'}"


def make(root: Path) -> dict:
    assert hashlib.sha256(MANIFEST.read_bytes()).hexdigest() == MANIFEST_SHA, "the tick correction list is not the verified one"
    rows = {r["date"]: r for r in csv.DictReader(MANIFEST.open())}; report = {}
    out = root / "data/ticks/GBPUSD"; out.mkdir(parents=True); utc = {}
    for d in DAYS:
        before = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
        for x in (before, d):
            r = rows[x]; clean = r["status"] == "ok" and r["is_unique"] == r["regime_match"] == "True"; lag = int(r["expected_regime_lag_s"] or LAG[d])
            if x == d: assert clean and lag == LAG[d], (d, r)
            if not clean: report[x] = "not CLEAN: left out"; continue                    # never a guessed correction
            got = ticks(TICKS / f"{x}.npy", lag); assert len(got) == int(r["n_tick_rows"]), (x, len(got))
            assert all(a[0] <= b[0] for a, b in zip(got, got[1:])) and all(Decimal(o) >= Decimal(b) > 0 for _, b, o in got), x
            report[x] = f"{len(got)} ticks"
            for row in got: utc.setdefault(datetime.fromtimestamp(row[0] / 1000, timezone.utc).date().isoformat(), []).append(row)
    for x, got in utc.items(): (out / f"{x}.csv").write_text("".join(f"{a},{b},{c}\n" for a, b, c in sorted(got, key=lambda r: r[0])))
    report["candles"] = candles(root, rows)
    (root / "data/news").mkdir()
    ev = [e for e in json.loads(NEWS.read_text())["events"] if "2025-08" <= e["time_utc"][:7] <= "2025-12"]
    (root / "data/news/calendar.json").write_text(json.dumps({"events": ev}, indent=1, sort_keys=True) + "\n")
    # no receipt times were recorded: the schedule is taken as known at the start of each day, actual figures never after it
    (root / "assumed_fetches.json").write_text(json.dumps([[f"{(date.fromisoformat(d) - timedelta(days=k)).isoformat()}T00:00:00+00:00", d] for d in DAYS for k in range(9, -1, -1)]) + "\n")
    return report
