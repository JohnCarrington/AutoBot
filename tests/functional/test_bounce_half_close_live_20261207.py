"""Functional: the live Bollinger bounce 5m sell of 7 December 2026 (AB261207094038, IG fill 13003.3 at 09:40:38 UTC,
stop 12, take profit 100) run again through the real order sender (with a pretend IG) and the real trade manager on
that morning's recorded 5-minute candles (fixtures/bounce_half_close_20261207, copied from the live store), with the
analyser's 20-period, 2-deviation Bollinger band of the last finished candle, as trading/engine.py gives it.

Live, the half close at the opposite band was refused about 40 times by the order sender (only the range trade could
close by half), and each refusal put the trade back as it was, so its best pips stayed at 7.8 and break-even waited
until 10:05:02. Here, with the correction:
  * the half close is sent once, confirmed, and never repeated;
  * the bot's remaining size, IG's remaining position and the records agree;
  * break-even moves the stop to the open price on the first price after the trade is 6 pips up (the 09:55 candle,
    after 7.3 up in the 09:50 candle);
  * the best pips are the candles' own (10.5, in the 10:00 candle)."""

import csv
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

import pytest

from config.settings_loader import load_settings
from prices.indicators import bollinger
from prices.model import Candle
from strategies.common import BOLLINGER_BOUNCE_5M, SELL
from tests.technical.test_orders import Over, PretendIG, closes, idea, make, records
from trade_manager.manager import Bar, TradeManager, plan

FIX = Path(__file__).parent / "fixtures" / "bounce_half_close_20261207" / "gbpusd_5m_0755_1030.csv"
OPENED = datetime(2026, 12, 7, 9, 40, 38, tzinfo=timezone.utc)
FILL = D("13003.3")


def candles():
    out = []
    for r in csv.DictReader(FIX.open()):
        t = lambda k: datetime.fromisoformat(r[k].replace("Z", "+00:00"))   # noqa: E731
        out.append(Candle("5m", t("start_utc"), t("end_utc"), *(D(r[k]) for k in (
            "buy_open", "buy_high", "buy_low", "buy_close", "sell_open", "sell_high", "sell_low", "sell_close"))))
    return out


class LiveIG(PretendIG):
    """The pretend IG, filling and closing at the morning's prices: the bounce's fill, and each close at the level the
    trade manager asked for (IG's confirmation)."""
    def __init__(self):
        super().__init__()
        self.close_level = None

    def request(self, method, path, version, body=None, *, what, headers=None):
        r = super().request(method, path, version, body, what=what, headers=headers)
        if method == "POST" and path == "/positions/otc" and headers.get("_method") == "DELETE":
            ref = r.body["dealReference"]
            if self.confirms.get(ref, {}).get("dealStatus") == "ACCEPTED":
                self.confirms[ref] |= {"level": float(self.close_level), "profit": None}
        return r


@pytest.fixture
def S(pretend_switches, tmp_path):
    s = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    return Over(s, switches={"bollinger_bounce_5m": True}, orders={"folder": tmp_path / "orders"},
                safety={"folder": tmp_path / "safety"}, trade_manager={"folder": tmp_path / "tm"})


class Asking:
    """Hands each half close's price to the pretend IG as its confirmation level, then asks the real sender."""
    def __init__(self, sender, ig):
        self.sender, self.ig = sender, ig

    def close(self, reference, *, half=False, why="", price=None):
        self.ig.close_level = price
        return self.sender.close(reference, half=half, why=why, price=price)

    def __getattr__(self, name):
        return getattr(self.sender, name)


def run_the_morning(S):
    sender, ig, _, _, clock = make(S, ig=LiveIG(), t=OPENED, quote=(FILL, FILL + D("1.5")))
    r = sender.place(idea(BOLLINGER_BOUNCE_5M, SELL, t=OPENED, price=str(FILL)), calendar=[])
    assert r.ok
    m = TradeManager(S, Asking(sender, ig), now=lambda: clock["t"], ig_confirms=True)
    tr = plan(S, r.reference, BOLLINGER_BOUNCE_5M, SELL, OPENED.replace(second=0), FILL, FILL, D("12"), [], None,
              market_state="trend up, slow grind")
    m.add(tr)
    cs = candles()
    bands = bollinger(cs, "sell", S.indicators.bollinger_periods, S.indicators.bollinger_std_devs)
    moves_at = {}
    for i, c in enumerate(cs):
        if c.start < tr.opened_at:
            continue
        clock["t"] = c.end
        sender.quote = lambda c=c: (c.sell_close, c.buy_close)            # IG's prices at the candle's close
        prev = bands.get(cs[i - 1].start)
        m.on_bar(Bar.of(c), (prev.upper, prev.lower), finished=True)
        if tr.stop_level is not None and "be" not in moves_at:
            moves_at["be"] = c.start
    return sender, ig, m, tr, r, moves_at


def tm_rows(S):
    return [json.loads(x) for x in (S.trade_manager.folder / "GBPUSD" / "decisions.jsonl").read_text().splitlines()]


def test_the_half_close_is_done_once_at_ig(S):
    sender, ig, m, tr, r, _ = run_the_morning(S)
    halves = [c for c in closes(ig) if c[3]["size"] == 5.0]
    assert len(halves) == 1 and len(closes(ig)) == 1
    assert [x["decision"] for x in tm_rows(S)].count("half close") == 1
    assert "close not done" not in [x["decision"] for x in tm_rows(S)]
    assert tr.half_done and tr.open


def test_the_rest_and_the_records_reconcile_with_ig(S):
    sender, ig, m, tr, r, _ = run_the_morning(S)
    t = sender.trades[r.reference]
    (pos,) = ig.positions
    assert t.size == D("5") and pos["position"]["size"] == 5.0 and pos["position"]["dealId"] == t.deal_id
    half = [x for x in records(sender) if x["event"] == "half closed"][0]
    assert (half["size"], half["remaining_size"]) == ("5.0", "5.0")
    h = next(d for d in tr.decisions if d.kind == "half close")
    assert tr.half_pips == h.pips and h.part == D("0.5") and h.price == D(str(half["level"]))


def test_break_even_moves_on_time_and_the_best_pips_are_kept(S):
    sender, ig, m, tr, r, moves_at = run_the_morning(S)
    assert moves_at["be"] == datetime(2026, 12, 7, 9, 55, tzinfo=timezone.utc)   # 7.3 up in the 09:50 candle
    assert tr.stop_level == FILL and ig.positions[0]["position"]["stopLevel"] == float(FILL)
    assert tr.best == D("10.5")                                                    # 12992.8 in the 10:00 candle
    moves = [x for x in records(sender) if x["event"] == "stop moved"]
    assert len(moves) == 1
