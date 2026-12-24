"""Every quote kept (specification v1.15 section 8): hourly UTC segments, sealed, checksummed, compressed after checking, read the
same as the older daily files, never deleted; and the two watched pairs, which can never trade or disturb the traded one."""
import gzip
import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace as N

import pytest

from config.settings_loader import load_settings
from ig.stream import CandleUpdate, SubscriptionFailed, TickUpdate, candle_item, tick_item
from prices import tick_log as tl
from prices.model import Tick
from strategies.ema_pullback.ticks import TickLogSource

UTC = timezone.utc
T0 = datetime(2026, 12, 22, 9, 59, 58, tzinfo=UTC)


def tick(s, bid="12780.5"):
    return Tick(T0 + timedelta(seconds=s), buy=D(bid) + 1, sell=D(bid))


def log_in(tmp_path):
    return tl.TickLog(tmp_path, "GBPUSD", clock=lambda: 0, received=lambda: T0 + timedelta(milliseconds=250))


def test_an_hour_is_sealed_when_the_next_begins_and_reads_back_exactly(tmp_path):
    log = log_in(tmp_path)
    for x in (tick(0), tick(0), tick(1, "12780.6"), tick(2, "12780.7")):       # a repeated quote is kept
        log.append(x)
    log.close()
    f = tmp_path / "GBPUSD"
    assert sorted(p.name for p in f.iterdir()) == ["2026-12-22T09.csv.gz", "2026-12-22T10.csv", "segments.jsonl"]
    raw = gzip.decompress((f / "2026-12-22T09.csv.gz").read_bytes())
    row = json.loads((f / "segments.jsonl").read_text())
    assert row["sha256"] == hashlib.sha256(raw).hexdigest() and row["ticks"] == 3 and row["segment"] == "2026-12-22T09.csv"
    assert raw.decode().splitlines()[0] == "1797933598000,12780.5,12781.5,1797933598250,1,BO"   # number, sides sent: 24 Dec 2026
    assert [(x.time, x.sell, x.buy) for x in log.read(T0)] == [(x.time, x.sell, x.buy) for x in (tick(0), tick(0), tick(1, "12780.6"),
                                                                                             tick(2, "12780.7"))]


def test_a_stop_leaves_an_open_segment_and_the_next_start_goes_on_with_it_or_seals_it(tmp_path):
    a = log_in(tmp_path)
    a.append(tick(0))
    a.close()
    f = tmp_path / "GBPUSD" / "2026-12-22T09.csv"
    f.write_bytes(f.read_bytes() + b"179793359")                               # a line cut by a crash
    b = log_in(tmp_path)
    b.append(tick(1))
    assert [x.time for x in b.read(T0)] == [tick(0).time, tick(1).time]
    b.append(tick(5))
    assert b"179793359\n" in gzip.decompress((tmp_path / "GBPUSD/2026-12-22T09.csv.gz").read_bytes())       # kept as received


def test_a_late_tick_for_a_sealed_hour_never_touches_it(tmp_path):
    log = log_in(tmp_path)
    log.append(tick(0))
    log.append(tick(3))
    before = (tmp_path / "GBPUSD/2026-12-22T09.csv.gz").read_bytes()
    log.append(tick(1))
    log.append(tick(4))
    assert (tmp_path / "GBPUSD/2026-12-22T09.csv.gz").read_bytes() == before
    assert (tmp_path / "GBPUSD/2026-12-22T09.2.csv.gz").exists()
    log.close()
    assert sorted(x[0] for x in tl.lines(tmp_path / "GBPUSD", date(2026, 12, 22))) == [
        int(tick(s).time.timestamp() * 1000) for s in (0, 1, 3, 4)]


def test_a_segment_whose_copy_does_not_check_is_never_removed(tmp_path, monkeypatch):
    log = log_in(tmp_path)
    log.append(tick(0))
    real = gzip.compress
    monkeypatch.setattr(tl.gzip, "compress", lambda raw, *a, **k: real(raw[:-3], *a, **k))
    log.append(tick(3))
    f = tmp_path / "GBPUSD"
    assert (f / "2026-12-22T09.csv").exists() and not (f / "2026-12-22T09.csv.gz").exists()
    monkeypatch.undo()
    log.seal()
    assert (f / "2026-12-22T09.csv.gz").exists() and not (f / "2026-12-22T09.csv").exists()


def test_the_older_daily_files_read_the_same_and_nothing_is_deleted_by_age(tmp_path):
    f = tmp_path / "GBPUSD"
    f.mkdir()
    (f / "2024-01-02.csv").write_text("1704153600000,12700.1,12701.1\n")
    ms = int(T0.timestamp() * 1000)
    (f / "2026-12-22.csv").write_text(f"{ms - 5000},12779.5,12780.5\n{ms - 4000},127")
    log = log_in(tmp_path)
    log.append(tick(0))
    log.append(tick(3))
    log.flush()
    assert (f / "2024-01-02.csv").exists()
    assert [x[1] for x in tl.lines(f, date(2026, 12, 22))] == ["12779.5", "12780.5", "12780.5"]
    src = TickLogSource(tmp_path, "GBPUSD", "sell", 400, today=lambda: date(2026, 12, 23))
    got = src(N(start=T0.replace(minute=55, second=0), end=T0.replace(hour=10, minute=0, second=0)))
    assert [str(p) for _, p in got] == ["12779.5", "12780.5"]


# ---- the pairs that are only watched ----------------------------------------------------------------------------------------------

def stream(observed):
    from ig.stream import PriceStream
    seen, warned = [], []
    s = PriceStream(None, ("GBP", *observed), N(reconnect_waits_seconds=(1,), no_prices_warning_seconds=60, healthy_after_minutes=5),
                    lambda: None, on_tick=lambda e, f: seen.append(e), on_candle=lambda e, f: seen.append(e), observed=observed,
                    now=lambda: T0, warn=warned.append)
    s._reconnect = lambda why: warned.append("RECONNECT " + why)
    return s, seen, warned


def test_a_watched_pair_ig_refuses_never_reconnects_the_traded_pairs_stream():
    s, seen, warned = stream(("EUR",))
    s.handle(0, SubscriptionFailed(tick_item("EUR"), 21, "invalid"))
    s.handle(0, SubscriptionFailed(candle_item("EUR"), 21, "invalid"))
    assert len(warned) == 2 and not any("RECONNECT" in w for w in warned)
    s.handle(0, SubscriptionFailed(tick_item("GBP"), 21, "invalid"))
    assert warned[-1].startswith("RECONNECT")


def test_a_watched_pairs_prices_do_not_hide_that_the_traded_pair_is_quiet():
    s, seen, _ = stream(("EUR",))
    s.handle(0, TickUpdate("EUR", {}))
    s.handle(0, CandleUpdate("EUR", {}))
    assert seen == ["EUR", "EUR"] and s.last_price_at is None
    s.handle(0, TickUpdate("GBP", {}))
    assert s.last_price_at == T0


def test_the_watched_pairs_have_a_store_and_a_tick_log_and_nothing_that_can_trade(pretend_switches):
    from prices import service
    st = load_settings(switches_from=pretend_switches)
    assert [p.market.pair for p in service._observed(st)] == ["EURUSD", "USDJPY"]
    assert [p.market.pair for p in st.pairs_on()] == ["GBPUSD"]


def test_the_feed_keeps_every_tick_whichever_strategy_is_on_and_a_full_disk_never_stops_it():
    from prices.feed import PriceFeed
    feed = PriceFeed.__new__(PriceFeed)
    told = []
    feed.tick_log_problem, feed.pair, feed.on_tick_log_problem, feed.warn = None, "EURUSD", told.append, lambda m: None

    def full(*_):
        raise OSError("No space left on device")
    feed.tick_log = N(append=full)
    for s in (0, 1, 3, 4):
        feed._log_tick(tick(s))
    assert len(told) == 1 and "No space left" in told[0] and feed.tick_log_problem == (date(2026, 12, 22), 10)
