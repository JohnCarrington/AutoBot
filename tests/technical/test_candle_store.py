"""The candle store: files per day per size, UTC times, buy and sell kept
apart, never overwritten, safe writes, compression without deleting."""

import gzip
import os
from decimal import Decimal

import pytest

from housekeeping import files as files_mod
from prices import store as store_mod
from prices.store import COLUMNS, CandleStore, DamagedFile
from tests.technical.fake_stream import T, five


@pytest.fixture
def warnings():
    return []


@pytest.fixture
def store(tmp_path, warnings):
    return CandleStore(tmp_path / "candles" / "GBPUSD", 30, warn=warnings.append)


def test_one_file_per_day_per_candle_size_named_by_utc_date(store, tmp_path):
    store.add(five(T(2026, 11, 4, 23, 55)))
    store.add(five(T(2026, 11, 5, 0, 0)))
    store.add(five(T(2026, 11, 4, 22, 0), tf="1h", minutes=60))
    files = sorted(p.relative_to(tmp_path / "candles" / "GBPUSD").as_posix() for p in (tmp_path / "candles" / "GBPUSD").rglob("*.csv"))
    assert files == ["1h/2026-11-04.csv", "5m/2026-11-04.csv", "5m/2026-11-05.csv"]


def test_times_are_stored_in_utc_and_buy_and_sell_are_kept_apart(store, tmp_path):
    store.add(five(T(2026, 7, 6, 9, 0)))   # summer: UK time is 10:00 BST, stored as 09:00Z
    text = (tmp_path / "candles" / "GBPUSD" / "5m" / "2026-07-06.csv").read_text().splitlines()
    assert text[0].split(",") == list(COLUMNS)
    assert "mid" not in text[0]
    assert text[1] == ("2026-07-06T09:00:00Z,2026-07-06T09:05:00Z,"
                       "1.31010,1.31060,1.30960,1.31030,1.31000,1.31050,1.30950,1.31020,1,1")


def test_prices_are_kept_exactly(store):
    store.add(five(T(2026, 11, 4, 10, 0), bo="1.312345", sc="1.30001"))
    c = store.newest("5m")
    assert c.buy_open == Decimal("1.312345") and c.sell_close == Decimal("1.30001")


def test_a_stored_candle_is_never_overwritten_and_a_different_value_is_warned(store, warnings, tmp_path):
    start = T(2026, 11, 4, 10, 0)
    assert store.add(five(start)) == "stored"
    before = (tmp_path / "candles" / "GBPUSD" / "5m" / "2026-11-04.csv").read_bytes()
    assert store.add(five(start, bc="1.39999")) == "different"
    assert (tmp_path / "candles" / "GBPUSD" / "5m" / "2026-11-04.csv").read_bytes() == before
    assert str(store.get("5m", start).buy_close) == "1.31030"
    assert len(warnings) == 1 and "DIFFERENT VALUE" in warnings[0] and "kept the stored one" in warnings[0]


def test_the_same_candle_arriving_again_is_not_written_or_warned(store, warnings, tmp_path, monkeypatch):
    start = T(2026, 11, 4, 10, 0)
    store.add(five(start))
    monkeypatch.setattr(store_mod, "safe_write", lambda *a: pytest.fail("must not write"))
    assert store.add(five(start)) == "same"
    assert warnings == []


def test_crash_part_way_through_a_write_leaves_the_old_file_whole(store, tmp_path, monkeypatch):
    store.add(five(T(2026, 11, 4, 10, 0)))
    path = tmp_path / "candles" / "GBPUSD" / "5m" / "2026-11-04.csv"
    before = path.read_bytes()

    real_open = open

    class Crash(Exception):
        pass

    def crashing_open(file, mode="r", *a, **kw):
        f = real_open(file, mode, *a, **kw)
        if "w" in mode and store_mod.TMP_MARK in str(file):
            real_write = f.write

            def half_write(data):
                real_write(data[: len(data) // 2])  # half the file reaches the disk...
                raise Crash("power cut")           # ...then the power goes
            f.write = half_write
        return f

    monkeypatch.setattr("builtins.open", crashing_open)
    with pytest.raises(Crash):
        store.add(five(T(2026, 11, 4, 10, 5)))
    monkeypatch.undo()

    assert path.read_bytes() == before                     # the real file is untouched
    assert [c.start for c in store.read_day("5m", T(2026, 11, 4).date())] == [T(2026, 11, 4, 10, 0)]
    leftovers = list(path.parent.glob(f"*{store_mod.TMP_MARK}*"))
    assert leftovers                                        # a half-written temp file was left
    assert store.days("5m") == [T(2026, 11, 4).date()]      # and is ignored when reading
    assert store.remove_leftover_temp_files() == 1          # and removed at start-up
    assert store.add(five(T(2026, 11, 4, 10, 5))) == "stored"


def test_crash_between_writing_and_renaming_leaves_the_old_file_whole(store, tmp_path, monkeypatch):
    store.add(five(T(2026, 11, 4, 10, 0)))
    path = tmp_path / "candles" / "GBPUSD" / "5m" / "2026-11-04.csv"
    before = path.read_bytes()

    def no_rename(*a):
        raise OSError("power cut before rename")
    monkeypatch.setattr(files_mod.os, "replace", no_rename)
    with pytest.raises(OSError):
        store.add(five(T(2026, 11, 4, 10, 5)))
    monkeypatch.undo()
    assert path.read_bytes() == before


def test_writes_are_flushed_to_disk_before_the_rename(store, monkeypatch):
    order = []
    real_fsync, real_replace = os.fsync, os.replace
    monkeypatch.setattr(files_mod.os, "fsync", lambda fd: (order.append("fsync"), real_fsync(fd)))
    monkeypatch.setattr(files_mod.os, "replace", lambda a, b: (order.append("rename"), real_replace(a, b)))
    store.add(five(T(2026, 11, 4, 10, 0)))
    assert order == ["fsync", "rename", "fsync"]   # file data, rename, then the folder


def test_a_damaged_file_is_reported_and_never_written_over(store, tmp_path):
    path = tmp_path / "candles" / "GBPUSD" / "5m" / "2026-11-04.csv"
    path.parent.mkdir(parents=True)
    path.write_text("start_utc,end_utc\ngarbage")
    with pytest.raises(DamagedFile):
        store.add(five(T(2026, 11, 4, 10, 0)))
    assert path.read_text() == "start_utc,end_utc\ngarbage"


def test_old_files_are_compressed_not_deleted_and_still_readable(store, tmp_path):
    old, recent = T(2026, 9, 1, 10, 0), T(2026, 11, 1, 22, 0)
    store.add(five(old))
    store.add(five(recent))
    n = store.compress_old(T(2026, 11, 6, 12, 0))   # 30 days in the settings used here
    assert n == 1
    folder = tmp_path / "candles" / "GBPUSD" / "5m"
    assert not (folder / "2026-09-01.csv").exists()
    assert (folder / "2026-09-01.csv.gz").exists()
    assert (folder / "2026-11-01.csv").exists()
    assert store.get("5m", old).start == old
    assert gzip.decompress((folder / "2026-09-01.csv.gz").read_bytes()).startswith(b"start_utc")
    assert store.add(five(old, bc="1.5")) == "different"   # still never overwritten when compressed
    assert store.add(five(old + (T(2026, 1, 1, 0, 5) - T(2026, 1, 1)))) == "stored"
    assert len(store.read_day("5m", old.date())) == 2


def test_compress_after_days_comes_from_the_settings_file():
    from tests.technical.fake_stream import SETTINGS
    assert SETTINGS.candles.compress_after_days == 30


def test_gaps_are_recorded_safely(store):
    store.record_gap("5m", T(2026, 11, 4, 10), T(2026, 11, 4, 12), 24, T(2026, 11, 4, 12, 1), "test")
    store.record_gap("5m", T(2026, 11, 5, 10), T(2026, 11, 5, 10, 5), 1, T(2026, 11, 5, 11), "test")
    rows = store.recorded_gaps()
    assert [r["missing_candles"] for r in rows] == ["24", "1"]
    assert rows[0]["from_utc"] == "2026-11-04T10:00:00Z"


def test_a_note_can_be_added_to_a_gap_record_which_is_kept(store):
    store.record_gap("1h", T(2026, 10, 30, 21), T(2026, 10, 30, 22), 1, T(2026, 11, 6, 20), "store check")
    store.note_gap("1h", T(2026, 10, 30, 21), T(2026, 10, 30, 22), "closed hour, not a real gap")
    (r,) = store.recorded_gaps()
    assert r["how_found"] == "store check" and r["missing_candles"] == "1"
    assert r["note"] == "closed hour, not a real gap"
    with pytest.raises(KeyError):
        store.note_gap("1h", T(2026, 10, 30, 20), T(2026, 10, 30, 21), "no such gap")


def test_an_older_gap_file_without_the_note_column_still_reads_and_keeps_its_rows(store, tmp_path):
    old = ("timeframe,from_utc,to_utc,missing_candles,found_utc,how_found\n"
           "5m,2026-11-04T10:00:00Z,2026-11-04T10:05:00Z,1,2026-11-04T11:00:00Z,test\n")
    (tmp_path / "candles" / "GBPUSD").mkdir(parents=True)
    (tmp_path / "candles" / "GBPUSD" / "gaps.csv").write_text(old)
    assert store.recorded_gaps()[0]["note"] == ""
    store.record_gap("5m", T(2026, 11, 5, 10), T(2026, 11, 5, 10, 5), 1, T(2026, 11, 5, 11), "test")
    assert [r["from_utc"] for r in store.recorded_gaps()] == ["2026-11-04T10:00:00Z", "2026-11-05T10:00:00Z"]


def test_relabel_moves_a_candle_to_its_new_start_keeping_every_price(store):
    old = five(T(2026, 11, 1, 21), tf="1d", minutes=180, bo="13401.7")
    store.add(old)
    new = store.relabel("1d", T(2026, 11, 1, 21), T(2026, 11, 1, 0))
    assert store.get("1d", T(2026, 11, 1, 21)) is None
    got = store.get("1d", T(2026, 11, 1, 0))
    assert got == new and got.prices() == old.prices() and got.end == old.end
    with pytest.raises(KeyError):
        store.relabel("1d", T(2026, 11, 1, 21), T(2026, 11, 1, 0))


def test_relabel_into_another_days_file_and_never_over_a_stored_candle(store):
    store.add(five(T(2026, 10, 25, 21), tf="1d", minutes=180))
    store.relabel("1d", T(2026, 10, 25, 21), T(2026, 10, 24, 23))      # Sun 00:00 BST is the 24th in UTC
    assert [c.start for c in store.read_day("1d", T(2026, 10, 24).date())] == [T(2026, 10, 24, 23)]
    assert store.read_day("1d", T(2026, 10, 25).date()) == []
    store.add(five(T(2026, 11, 1, 21), tf="1d", minutes=180))
    store.add(five(T(2026, 11, 1, 0), tf="1d", minutes=180))
    with pytest.raises(ValueError):
        store.relabel("1d", T(2026, 11, 1, 21), T(2026, 11, 1, 0))


def test_parsed_days_are_shared_but_returned_lists_are_independent(store, monkeypatch):
    from analyser.market_state import MemoStore
    from market_structure.htf import StatMemoStore

    t = T(2026, 11, 4, 10)
    store.add(five(t))
    # Read the immutable candles just once across the original store and both views.
    parses = []
    real = store_mod._from_csv
    monkeypatch.setattr(store_mod, "_from_csv", lambda *args: (parses.append(args[2]), real(*args))[1])
    snapshot, live = MemoStore(store), StatMemoStore(store)
    original = store.read_day("5m", t.date())
    assert snapshot.read_day("5m", t.date()) == live.read_day("5m", t.date()) == original
    assert len(parses) == 1
    original.clear()
    assert len(store.read_day("5m", t.date())) == len(live.read_day("5m", t.date())) == 1
    assert len(parses) == 1
    # A different process's append is noticed by the live readers; the per-call snapshot
    # intentionally remains a snapshot until the next view is constructed.
    other = CandleStore(store.folder, 30)
    other.add(five(T(2026, 11, 4, 10, 5)))
    assert len(live.read_day("5m", t.date())) == len(store.read_day("5m", t.date())) == 2
    assert len(snapshot.read_day("5m", t.date())) == 1
    assert len(MemoStore(store).read_day("5m", t.date())) == 2


def test_changed_or_removed_files_never_serve_cached_data(store):
    t = T(2026, 11, 4, 10)
    path = store._plain("5m", t.date())
    store.add(five(t))
    assert store.read_day("5m", t.date()) == [five(t)]
    # Atomic replacement with a complete different file, preserving its mtime.
    old = path.stat()
    replacement = path.with_suffix(".replacement")
    replacement.write_bytes(store_mod._to_csv([five(t, bc="1.33333")]))
    os.utime(replacement, ns=(old.st_atime_ns, old.st_mtime_ns))
    os.replace(replacement, path)
    assert store.read_day("5m", t.date())[0].buy_close == Decimal("1.33333")
    # Compression, damage, repair and removal also invalidate a primed cache.
    assert store.compress_old(T(2027, 2, 1)) == 1
    gz = store._gz("5m", t.date())
    assert store.read_day("5m", t.date())[0].buy_close == Decimal("1.33333")
    gz.write_bytes(b"damaged gzip")
    with pytest.raises(DamagedFile):
        store.read_day("5m", t.date())
    gz.write_bytes(gzip.compress(store_mod._to_csv([five(t)])))
    assert store.read_day("5m", t.date()) == [five(t)]
    gz.unlink()
    assert store.read_day("5m", t.date()) == []
    assert store.days("5m") == []


def test_parsed_day_cache_is_bounded_and_directory_reads_notice_new_days(store, monkeypatch):
    monkeypatch.setattr(store_mod, "PARSED_DAYS_LIMIT", 2)
    assert store.days("5m") == []
    ts = [T(2026, 11, day, 10) for day in (4, 5, 6)]
    for t in ts:
        store.add(five(t))
        assert store.read_day("5m", t.date()) == [five(t)]
    assert store.days("5m") == [t.date() for t in ts]
    assert len(store._read_cache.files) <= 2
    assert store.read_day("5m", ts[0].date()) == [five(ts[0])]
    assert len(store._read_cache.files) <= 2
