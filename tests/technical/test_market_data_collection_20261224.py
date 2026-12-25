"""The 28 pairs' market data (multi-currency specification 24 December 2026, sections 3 and 12 F08/F10; the owner's additions 1
to 5): the broker's registry, collection apart from trading, ticks on demand, permanent checked storage. Pretend broker only."""
import gzip
import json
import threading
import time
from dataclasses import asdict
from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace as N

import pytest

import prices.tick_log as tl
from config.pairs import CURRENCIES, MAJOR_PAIRS, normal_pip
from config.settings_loader import load_settings
from ig import instruments as ins
from ig.markets import MarketFound
from ig.stream import CandleUpdate, SubscriptionFailed, TickUpdate, UpdatesLost, candle_item, tick_item
from prices import archive
from prices.collector import POSITION, SETUP, Collector, confirmed
from prices.model import Tick
from tests.technical.fake_stream import UTC, FakeTransport, T

T0 = T(2026, 12, 21, 10)
SPEC = ("GBPUSD EURUSD USDJPY AUDUSD NZDUSD USDCAD USDCHF EURGBP EURJPY GBPJPY AUDJPY GBPCHF AUDNZD EURCHF CADJPY EURAUD EURCAD "
        "GBPAUD GBPCAD GBPNZD EURNZD NZDJPY CHFJPY AUDCAD AUDCHF NZDCAD NZDCHF CADCHF").split()


def details(pair, **over):
    jpy = pair.endswith("JPY")
    d = {"instrument": {"epic": f"CS.D.{pair}.TODAY.IP", "expiry": "DFB", "name": f"{pair[:3]}/{pair[3:]}", "type": "CURRENCIES",
                        "forceOpenAllowed": True, "stopsLimitsAllowed": True, "marginFactor": 3.33, "marginFactorUnit": "PERCENTAGE",
                        "currencies": [{"code": "GBP", "isDefault": True}], "onePipMeans": f"{normal_pip(pair)} X/Y",
                        "streamingPricesAvailable": True},
         "dealingRules": {"minDealSize": {"unit": "POINTS", "value": 0.5},
                          "minNormalStopOrLimitDistance": {"unit": "POINTS", "value": 4.0}},
         "snapshot": {"marketStatus": "TRADEABLE", "bid": 15512.3 if jpy else 12631.4}}
    for k, v in over.items():
        sec, key = k.split("__")
        d[sec][key] = v
    return d


def registry(tmp_path, pairs=MAJOR_PAIRS):
    f = tmp_path / "pairs/registry.json"
    ins.save(f, [ins.read(p, f"CS.D.{p}.TODAY.IP", details(p), T0) for p in pairs])
    return f


def settings(tmp_path, **coll):
    s = load_settings()
    base = {"enabled": True, "registry": registry(tmp_path), "max_subscriptions": 40, "reserved_subscriptions": 2, "queue_size": 1000,
            "pair_enabled": dict.fromkeys(MAJOR_PAIRS, True)}
    s.__dict__["collection"] = N(**(base | coll))
    return s


# ---- the pairs and what the broker says about them ------------------------------------------------------------------------------

def test_the_28_pairs_are_the_specifications_and_no_pair_is_there_both_ways():
    assert sorted(MAJOR_PAIRS) == sorted(SPEC) and len(CURRENCIES) == 8
    assert not {p[3:] + p[:3] for p in MAJOR_PAIRS} & set(MAJOR_PAIRS)


def test_a_confirmed_pair_has_the_brokers_own_numbers():
    i = ins.read("USDJPY", "E", details("USDJPY", instrument__epic="E"), T0)
    assert i.usable and i.points_per_pip == 1 and i.price_scale == 100 and i.currency == "GBP" and i.min_stake == "0.5"
    assert D(i.margin_fraction) == D("0.0333") and i.min_stop_points(D(15500)) == 4
    assert i.as_pair().observe_only                             # collected, never tradable by being in the registry


@pytest.mark.parametrize("what,why", [
    ({"instrument__onePipMeans": "0.01 USD/GBP"}, "one pip"), ({"snapshot__bid": 1.2631}, "price scale"),
    ({"snapshot__bid": None}, "no price"), ({"instrument__expiry": "MAR-27"}, "expiry"), ({"instrument__epic": "OTHER"}, "details are of"),
    ({"dealingRules__minDealSize": {}}, "smallest stake"), ({"dealingRules__minNormalStopOrLimitDistance": {}}, "smallest stop"),
    ({"instrument__marginFactor": None}, "margin"), ({"instrument__streamingPricesAvailable": False}, "streaming"),
    ({"instrument__currencies": []}, "stake's currency"), ({"instrument__type": "INDICES"}, "CURRENCIES"),
])
def test_anything_missing_or_odd_refuses_the_pair(what, why):
    i = ins.read("GBPUSD", "CS.D.GBPUSD.TODAY.IP", details("GBPUSD", **what), T0)
    assert not i.usable and any(why in p for p in i.problems)
    with pytest.raises(ValueError):
        i.as_pair()


def test_discovery_takes_only_the_one_dfb_market_and_keeps_to_the_brokers_pace(monkeypatch):
    rows = {"EUR/GBP": [MarketFound("CS.D.EURGBP.TODAY.IP", "EUR/GBP", "CURRENCIES", "DFB", ""),
                        MarketFound("CS.D.EURGBP.MAR.IP", "EUR/GBP Forward", "CURRENCIES", "MAR-27", ""),
                        MarketFound("CS.D.EURGBP.MINI.IP", "EUR/GBP Mini", "CURRENCIES", "DFB", "")],
            "AUD/NZD": [], "GBP/CHF": [MarketFound("A", "GBP/CHF", "CURRENCIES", "DFB", ""), MarketFound("B", "GBP/CHF", "CURRENCIES", "DFB", "")]}
    monkeypatch.setattr("ig.markets.search_markets", lambda client, term: rows[term])
    slept, client = [], N(request=lambda m, p, v, what: N(json=lambda: details("EURGBP")))
    a, b, c = ins.discover(client, ("EURGBP", "AUDNZD", "GBPCHF"), now=lambda: T0, sleep=slept.append)
    assert a.usable and a.epic == "CS.D.EURGBP.TODAY.IP" and "no AUD/NZD" in b.problems[0] and "2 different" in c.problems[0]
    assert 60 / ins.SPACING_SECONDS < 30 and len(slept) == 3


def test_looking_one_pair_up_again_keeps_the_others(tmp_path):
    f = registry(tmp_path, ("EURUSD", "AUDUSD"))
    ins.save(f, [ins.Instrument("AUDUSD", problems=("gone",))])
    got = ins.load(f)
    assert got["EURUSD"].usable and not got["AUDUSD"].usable


# ---- collection -----------------------------------------------------------------------------------------------------------------------

def candle(at, bid=D(12600)):
    f = {"CONS_END": "1", "UTM": str(int(at.timestamp() * 1000)), "CONS_TICK_COUNT": "9"}
    for k, x in (("OPEN", 0), ("HIGH", 3), ("LOW", -3), ("CLOSE", 1)):
        f[f"BID_{k}"], f[f"OFR_{k}"] = str(bid + x), str(bid + x + 1)
    return f


@pytest.fixture
def collector(tmp_path):
    from prices.feed import PriceFeed
    from prices.store import CandleStore
    made = []

    def make(**coll):
        s = settings(tmp_path, **coll)
        pairs, why = confirmed(s)

        def feed(ps):
            f = PriceFeed(ps, CandleStore(tmp_path / "candles" / ps.pair.name, 30), now=lambda: made[0].clock if made and hasattr(made[0], 'clock') else T0 + timedelta(minutes=30))
            f.tick_log = tl.TickLog(tmp_path / "ticks", ps.pair.name, received=lambda: T0)
            return f
        told = []
        c = Collector(s, pairs, feed, problem=told.append, now=lambda: T0)
        c.told, c.why = told, why
        made.append(c)
        return c
    yield make
    for c in made:
        c.stop(5)


def test_every_other_confirmed_pair_is_collected_and_none_can_be_traded(collector):
    c = collector()
    assert len(c.epics) == 25 and {"GBPUSD", "EURUSD", "USDJPY"}.isdisjoint(c.epic)      # those three keep their own feeds
    assert all(f.settings.pair.observe_only for f in c.feeds.values())


def test_a_pair_that_is_not_confirmed_is_not_collected_and_no_registry_changes_nothing(tmp_path, collector):
    f = registry(tmp_path)
    ins.save(f, [ins.Instrument("AUDNZD", problems=("no market",))])
    s = N(collection=N(enabled=True, registry=f, pair_enabled=dict.fromkeys(MAJOR_PAIRS, True)), pairs={})
    got, why = confirmed(s)
    assert len(got) == 27 and why == {"AUDNZD": "no market"}
    s.collection.registry = tmp_path / "none.json"
    assert confirmed(s) == ([], {})
    s.collection.registry.write_text("{ damaged")
    assert confirmed(s)[0] == [] and "*" in confirmed(s)[1]


def test_candles_are_stored_and_built_into_the_bigger_ones(collector, tmp_path):
    c = collector()
    e = c.epic["AUDNZD"]
    c.start()
    for k in range(12):
        c.on_candle(e, candle(T0 + timedelta(minutes=5 * k), D(11000 + k)))
    for _ in range(500):                                        # all twelve taken before the hour is over
        if c.done == 12:
            break
        time.sleep(0.01)
    c.clock = T0 + timedelta(minutes=65)
    c.on_candle(e, candle(T0 + timedelta(minutes=60), D(11012)))
    assert c.stop()
    f = c.feeds[e]
    assert len(f.store.read_range("5m", T0, T0 + timedelta(hours=2))) == 13
    h = f.store.read_range("1h", T0, T0 + timedelta(hours=1))
    assert len(h) == 1 and h[0].parts == 12 and h[0].sell_open == 11000 and h[0].sell_high == 11014
    assert c.complete("AUDNZD") == (True, "")


def test_a_full_queue_never_waits_and_marks_the_pair(collector):
    c = collector(queue_size=100)
    e = c.epic["GBPJPY"]
    for k in range(130):                                        # its thread is not running: nothing is taken out
        c.on_tick(e, {"BID": "1", "OFR": "2", "UTM": "1"})
    assert c.lost[e] == 30 and not c.complete("GBPJPY")[0] and c.complete("EURGBP")[0] and len(c.told) == 1


def test_one_pairs_failure_stays_with_that_pair(collector):
    c = collector()
    bad, good = c.epic["EURCHF"], c.epic["EURGBP"]
    c.feeds[bad].store.add = lambda x: (_ for _ in ()).throw(OSError("disk"))
    c.start()
    c.on_candle(bad, candle(T0))
    c.on_candle(good, candle(T0))
    assert c.stop() and not c.complete("EURCHF")[0] and c.complete("EURGBP")[0]
    assert len(c.feeds[good].store.read_range("5m", T0, T0 + timedelta(hours=1))) == 1


def test_updates_the_broker_dropped_are_never_silent(collector):
    c = collector()
    c.on_lost(c.epic["EURJPY"], 4)
    assert c.complete("EURJPY") == (False, "the broker's server dropped updates") and c.lost[c.epic["EURJPY"]] == 4


# ---- the one stream ---------------------------------------------------------------------------------------------------------------------

class Transport(FakeTransport):
    def open(self, *a):
        super().open(*a)
        self.items = []

    def subscribe(self, item, epic):
        self.items.append(item)

    def unsubscribe(self, item):
        self.items.remove(item)


def stream(c, **kw):
    from ig.stream import PriceStream
    s = PriceStream(N(stream_login=lambda: ("u", "p"), streaming_endpoint="x"), ("G", "E", "J"), load_settings().stream, Transport,
                    on_tick=lambda e, f: c.on_tick(e, f) if e in c.feeds else None,
                    on_candle=lambda e, f: c.on_candle(e, f) if e in c.feeds else None, observed=("E", "J"),
                    candles_only=c.epics, on_lost=c.on_lost, on_unavailable=c.on_unavailable, now=lambda: T0, wait=lambda s: None,
                    warn=lambda m: None, **kw)
    c.stream = s
    s.start()
    return s


def test_ticks_only_on_demand_inside_the_limit_with_positions_first(collector):
    c = collector(max_subscriptions=35)                         # 33 may be used: 6 + 25 candles leaves 2
    s = stream(c)
    assert s.in_use == 31 and all(i.endswith("5MINUTE") for i in s.transport.items)
    assert c.want("EURGBP", SETUP) and c.want("GBPJPY", SETUP) and s.in_use == 33
    assert not c.want("AUDJPY", SETUP)                          # no room: it must not trade
    assert c.want("CADJPY", POSITION) and s.in_use == 33        # takes a setup's place
    assert c.epic["EURGBP"] not in s.tick_epics and tick_item(c.epic["CADJPY"]) in s.transport.items
    assert c.want("GBPJPY", POSITION)
    c.release("GBPJPY", SETUP)
    assert c.epic["GBPJPY"] in s.tick_epics                     # its position still needs them
    c.release("GBPJPY", POSITION)
    assert c.epic["GBPJPY"] not in s.tick_epics and not c.want("GBPUSD", POSITION)


def test_a_reconnect_asks_again_for_every_candle_and_wanted_tick(collector):
    from ig.stream import Dropped
    c = collector()
    s = stream(c)
    c.want("AUDJPY", POSITION)
    first = sorted(s.transport.items)
    s.handle(s.generation, Dropped("gone"))
    assert sorted(s.transport.items) == first and len(first) == 26


def test_a_collected_pair_refused_or_quiet_never_touches_the_trading_pair(collector):
    c = collector()
    s = stream(c)
    c.want("AUDJPY", SETUP)
    e = c.epic["AUDJPY"]
    s.handle(s.generation, SubscriptionFailed(tick_item(e), 19, "too many"))
    assert s.stats.drops == 0 and e not in s.tick_epics and e not in c.needs and not c.complete("AUDJPY")[0]
    s.last_price_at = None
    s.handle(s.generation, CandleUpdate(e, candle(T0)))
    s.handle(s.generation, TickUpdate(e, {}))
    assert s.last_price_at is None                              # its prices never hide a silent GBP/USD
    s.handle(s.generation, UpdatesLost(e, candle_item(e), 3))
    assert s.stats.lost == 3


# ---- the permanent store ------------------------------------------------------------------------------------------------------------------

def ticks(n, start=T0, step=60):
    return [Tick(start + timedelta(seconds=step * k), buy=D("12601.4") + k, sell=D("12600.9") + k) for k in range(n)]


def test_numbers_run_on_over_segments_and_restarts_and_every_line_can_be_read_back(tmp_path):
    a = tl.TickLog(tmp_path, "GBPUSD", received=lambda: T0)
    sent = ticks(150)
    for t in sent[:70]:
        a.append(t, "B")
    a.close()
    b = tl.TickLog(tmp_path, "GBPUSD", received=lambda: T0)     # a restart inside the second hour
    for t in sent[70:]:
        b.append(t)
    b.flush()
    f = tmp_path / "GBPUSD"
    rows = [x for p in tl.files(f, T0.date()) for x in (gzip.open(p, "rt") if p.suffix == ".gz" else p.open())]
    assert [int(r.split(",")[4]) for r in rows] == list(range(1, 151)) and rows[0].rstrip().endswith(",1,B")
    assert list(b.read(T0, T0 + timedelta(hours=3))) == sent
    m = tl.manifest(f)
    assert [(r["first_seq"], r["last_seq"], r["missing_seq"], r["schema"]) for r in m] == [(1, 60, 0, 2), (61, 120, 0, 2)]
    assert m[0]["first_ms"] == int(T0.timestamp() * 1000) and tl.verify(f) == []


def test_damage_and_missing_lines_are_found(tmp_path):
    a = tl.TickLog(tmp_path, "GBPUSD", received=lambda: T0)
    for t in ticks(190):
        a.append(t)
    f = tmp_path / "GBPUSD"
    g = sorted(f.glob("*.csv.gz"))
    g[0].write_bytes(gzip.compress(gzip.decompress(g[0].read_bytes()).replace(b"12600.9", b"12600.8")))
    assert any("not the segment" in x for x in tl.verify(f))
    g[1].unlink()
    assert any("cannot be read" in x for x in tl.verify(f))
    rows = [json.loads(x) for x in (f / "segments.jsonl").open()]
    (f / "segments.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows if r["segment"] != rows[1]["segment"]))
    assert any("starts at number 121; the one before ended at 60" in x for x in tl.verify(f))


def test_an_unreadable_update_is_kept_as_it_came(tmp_path):
    a = tl.TickLog(tmp_path, "GBPUSD", received=lambda: T0)
    a.unread({"BID": "abc", "OFR": None, "UTM": "1"}, "BID bad")
    got = json.loads((tmp_path / "GBPUSD/unread-2026-12.jsonl").read_text())
    assert got["fields"] == {"BID": "abc", "OFR": None, "UTM": "1"} and got["why"] == "BID bad"


def test_the_older_tick_lines_still_read(tmp_path):
    f = tmp_path / "GBPUSD"
    f.mkdir()
    ms = int(T0.timestamp() * 1000)
    (f / f"{T0:%Y-%m-%d}T10.csv").write_text(f"{ms},1.0,2.0,{ms}\n")
    a = tl.TickLog(tmp_path, "GBPUSD", received=lambda: T0)
    a.append(ticks(1, T0 + timedelta(hours=1))[0])
    assert tl.verify(f) == [] and "first_seq" not in tl.manifest(f)[0]


def test_the_copy_is_checked_never_overwrites_and_deletes_nothing(tmp_path):
    from prices.store import CandleStore
    from tests.technical.fake_stream import SETTINGS  # noqa: F401
    from prices.model import Candle
    a = tl.TickLog(tmp_path / "ticks", "GBPUSD", received=lambda: T0)
    for t in ticks(130):
        a.append(t)
    st = CandleStore(tmp_path / "candles/GBPUSD", 30)
    c = Candle("5m", T0, T0 + timedelta(minutes=5), *[D(2)] * 4, *[D(1)] * 4)
    st.add(c)
    s = N(tick_strategies=N(log_folder=tmp_path / "ticks"), candles=N(folder=tmp_path / "candles"))
    before = {p: p.read_bytes() for r in ("ticks", "candles") for p in (tmp_path / r).rglob("*") if p.is_file()}
    to, later = tmp_path / "away", T0 + timedelta(days=2)
    n, same, bad = archive.copy(s, to, later)
    assert (n, same, bad) == (4, 0, []) and archive.copy(s, to, later)[:2] == (0, 4)      # 2 segments, their record, 1 candle day
    assert {p: p.read_bytes() for p in before} == before
    st.add(Candle("5m", T0 + timedelta(minutes=5), T0 + timedelta(minutes=10), *[D(2)] * 4, *[D(1)] * 4))
    assert archive.copy(s, to, later)[0] == 1 and len(list((to / "candles").rglob("*.v2"))) == 1
    rows = [json.loads(x) for x in (to / "archive.jsonl").open()]
    assert all(archive.sha((to / r["file"]).read_bytes()) == r["sha256"] for r in rows)
    with pytest.raises(ValueError):
        archive.copy(s, tmp_path / "ticks/x", later)


# ---- apart from trading ---------------------------------------------------------------------------------------------------------------------

def test_collection_goes_on_when_trading_stops_and_trading_when_collection_does(monkeypatch, collector):
    """The service hands each update to its own side only: neither side's code can raise into the other's."""
    import prices.service as svc
    s = N(collection=N(enabled=True, registry="/nowhere/x.json"), pairs={}, pairs_on=lambda: [], switches=None)
    assert svc._collector(s, lambda: T0, lambda m: None) is None                      # nothing confirmed: as before
    monkeypatch.setattr("prices.collector.confirmed", lambda s: (_ for _ in ()).throw(RuntimeError("bad")))
    told = []
    assert svc._collector(s, lambda: T0, told.append) is None and "not collected" in told[0]
    c = collector()
    c.start()
    assert threading.current_thread() is not c._thread and c._thread.daemon
    src = open(svc.__file__).read()
    assert "import trading" not in open("prices/collector.py").read() and "collector.start()" in src
    assert src.index("collector.start()") < src.index("_start_trading(first, feed, client")


def test_the_registry_is_all_text_that_reads_back(tmp_path):
    i = ins.read("GBPCHF", "CS.D.GBPCHF.TODAY.IP", details("GBPCHF"), T0)
    ins.save(tmp_path / "r.json", [i])
    assert asdict(ins.load(tmp_path / "r.json")["GBPCHF"]) == asdict(i) and UTC is not None


def test_the_dashboards_status_is_written_and_a_full_disk_stops_nothing(tmp_path, collector):
    c = collector()
    c.write_status(tmp_path / "status/collection.json", T0)
    got = json.loads((tmp_path / "status/collection.json").read_text())
    assert got["schema"] == 1 and set(got["pairs"]) == set(c.status()["pairs"]) and len(got["pairs"]) > 20 and got["written_utc"] == T0.isoformat()
    (tmp_path / "file").write_text("")
    c.write_status(tmp_path / "file/collection.json", T0)          # not a folder: a warning, no error


def test_the_service_writes_it_with_its_own_status(tmp_path):
    import inspect

    from prices import service
    assert "collector.write_status(Path(" in inspect.getsource(service.serve) and service.Path.__name__ == "Path"
