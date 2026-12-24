"""Technical tests for the order sender (design sections 6 and 7), with a pretend IG. Nothing here
contacts IG or sends a real order."""

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from config.settings_loader import load_settings
from ig.errors import IGRequestError
from orders.sender import NotReady, OrderSender
from strategies.common import (BOLLINGER_BOUNCE, BREAKOUT, BUY, DIRECT_MOVEMENT, EMA_PULLBACK, LEVEL_REVERSAL, RANGE_TRADE, SELL,
                               SLOW_GRIND, Idea)

U = lambda *a: datetime(*a, tzinfo=timezone.utc)  # noqa: E731
WED = U(2026, 11, 4, 10, 0)
EPIC = "CS.D.GBPUSD.TODAY.IP"
DEMO_URL = "https://demo-api.ig.com/gateway/deal"
BOE_CAL = [{"time_utc": "2026-11-05T12:00:00Z", "country": "GB", "event": "BoE Interest Rate Decision",
            "estimate": 4.0, "prev": 4.0, "actual": None, "impact": "high", "unit": "%"}]


class Over:
    def __init__(self, base, **sections):
        self.base, self.sections = base, {}
        for name, values in sections.items():
            items = {k: v for k, v in vars(getattr(base, name)).items() if not k.startswith("_")}
            self.sections[name] = SimpleNamespace(**(items | values))

    def __getattr__(self, name):
        return self.sections[name] if name in self.sections else getattr(self.base, name)


@pytest.fixture
def S(pretend_switches, tmp_path):
    s = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    return Over(s, switches={k: True for k in ("slow_grind", "ema_pullback", "bollinger_bounce", "range_trade",
                                                 "breakout", "level_reversal")},
                orders={"folder": tmp_path / "orders"}, safety={"folder": tmp_path / "safety"})


class Reply:
    def __init__(self, body=None):
        self.body, self.status_code = body, 200

    def json(self):
        return self.body


class PretendIG:
    """Stands in for the price service's IG client: answers from a script, records every call."""
    def __init__(self, positions=(), confirms=None, available=20000.0, base_url=DEMO_URL, active=True):
        self.base_url, self.account_active = base_url, active
        self.positions = list(positions)                    # IG's open positions
        self.confirms = confirms if confirms is not None else {}   # reference -> confirmation (or a list of answers)
        self.available = available
        self.calls, self.post_open = [], None               # post_open: what to do with POST /positions/otc
        self.close_answer = "accept"
        self.journal_at_post = None
        self.journal = None
        self.next_deal = 1
        self.activity = []                                  # IG's activity history (GET /history/activity)
        self.positions_fail = False
        self.move_answer = "accept"                         # PUT /positions/otc/{dealId}: accept, reject, http-400, ...
        self.min_stop = 8.0                                 # IG's minimum stop distance (points) from GET /markets
        self.min_stop_fails = False

    def login(self):
        raise AssertionError("the order sender must never log in")

    connect = login

    def account_balance(self):
        self.calls.append(("GET", "/accounts"))
        if isinstance(self.available, Exception):
            raise self.available
        return {"balance": 20000.0, "available": self.available}

    def request(self, method, path, version, body=None, *, what, headers=None):
        self.calls.append((method, path, version, body, headers))
        if method == "GET" and path == "/positions":
            if self.positions_fail:
                raise IGRequestError(what, 500, "error.public-api.failure")
            return Reply({"positions": self.positions})
        if method == "GET" and path.startswith("/history/activity"):
            return Reply({"activities": self.activity})
        if method == "GET" and path.startswith("/confirms/"):
            ref = path.split("/")[-1]
            got = self.confirms.get(ref)
            if isinstance(got, list):
                got = got.pop(0) if got else None
            if got is None:
                raise IGRequestError(what, 404, "error.confirms.deal-not-found")
            return Reply(got)
        if method == "GET" and path.startswith("/markets/"):
            if self.min_stop_fails:
                raise IGRequestError(what, 500, "error.public-api.failure")
            return Reply({"dealingRules": {"minNormalStopOrLimitDistance": {"unit": "POINTS", "value": self.min_stop}}})
        if method == "GET" and path.startswith("/positions/"):
            deal = path.split("/")[-1]
            p = next((p for p in self.positions if p["position"]["dealId"] == deal), None)
            if p is None:
                raise IGRequestError(what, 404, "error.positions.generic.position.not.found")
            return Reply(p)
        if method == "POST" and path == "/positions/otc" and "_method" not in headers:     # an order
            self.journal_at_post = self.journal.read_text() if self.journal and self.journal.exists() else ""
            ref = body["dealReference"]
            act = self.post_open or "accept"
            if act == "timeout":
                raise IGRequestError(what, None, "ReadTimeout")
            if act == "timeout-but-done":
                self._fill(ref, body)
                raise IGRequestError(what, None, "ReadTimeout")
            if act == "timeout-position-only":
                self._fill(ref, body, confirm=False)
                raise IGRequestError(what, None, "ReadTimeout")
            if act == "http-400":
                raise IGRequestError(what, 400, "validation.null-not-allowed.request")
            if isinstance(act, dict):                       # a confirmation to give (e.g. REJECTED)
                self.confirms[ref] = dict(act, dealReference=ref)
                return Reply({"dealReference": ref})
            self._fill(ref, body)
            return Reply({"dealReference": ref})
        if method == "POST" and path == "/positions/otc" and headers.get("_method") == "DELETE":   # a close
            if self.close_answer == "timeout":
                raise IGRequestError(what, None, "ReadTimeout")
            if self.close_answer == "notional":                 # IG's answer at 20:30 UK on 10 November 2026
                raise IGRequestError(what, 400, "error.service.marketdata.position.notional.details.null.error")
            if self.close_answer == "timeout-done":
                self._close(body)
                raise IGRequestError(what, None, "ReadTimeout")
            ref = f"CLOSE{len(self.calls)}"
            if self.close_answer == "reject":
                self.confirms[ref] = {"dealStatus": "REJECTED", "reason": "POSITION_NOT_AVAILABLE_TO_CLOSE"}
            else:
                self._close(body)
                self.confirms[ref] = {"dealStatus": "ACCEPTED", "level": 13390.0, "profit": 100.0}
            return Reply({"dealReference": ref})
        if method == "PUT" and path.startswith("/positions/otc/"):      # moving a stop
            deal = path.split("/")[-1]
            p = next(p for p in self.positions if p["position"]["dealId"] == deal)
            if self.move_answer == "http-400":
                raise IGRequestError(what, 400, "error.service.otc.invalid.stop")
            if self.move_answer in ("timeout", "timeout-done"):
                if self.move_answer == "timeout-done":
                    p["position"]["stopLevel"] = body["stopLevel"]
                raise IGRequestError(what, None, "ReadTimeout")
            ref = f"MOVE{len(self.calls)}"
            mk = p.get("market") or {}
            if "offer" in mk and "bid" in mk:                   # as IG: a stop inside the minimum is refused
                short = p["position"]["direction"] == "SELL"
                gap = (body["stopLevel"] - mk["offer"]) if short else (mk["bid"] - body["stopLevel"])
                if gap < self.min_stop - 1e-9:
                    self.confirms[ref] = {"dealStatus": "REJECTED", "reason": "ATTACHED_ORDER_LEVEL_ERROR"}
                    return Reply({"dealReference": ref})
            if self.move_answer == "reject":
                self.confirms[ref] = {"dealStatus": "REJECTED", "reason": "ATTACHED_ORDER_LEVEL_ERROR"}
            else:
                p["position"]["stopLevel"], p["position"]["limitLevel"] = body["stopLevel"], body["limitLevel"]
                self.confirms[ref] = {"dealStatus": "ACCEPTED", "stopLevel": body["stopLevel"],
                                      "limitLevel": body["limitLevel"], "dealReference": ref}
            return Reply({"dealReference": ref})
        raise AssertionError(f"unexpected call {method} {path}")

    def _fill(self, ref, body, confirm=True):
        deal = f"DIAAA{self.next_deal}"
        self.next_deal += 1
        self.positions.append({"position": {"dealId": deal, "dealReference": ref, "direction": body["direction"],
                                            "size": body["size"], "level": 13400.5}, "market": {"epic": EPIC}})
        if confirm:
            self.confirms[ref] = {"dealStatus": "ACCEPTED", "dealId": deal, "level": 13400.5, "reason": "SUCCESS",
                                  "dealReference": ref}

    def _close(self, body):
        """As IG (AutoBot 161's close report): a part close leaves the rest as a position with a NEW deal ID."""
        p = next(p for p in self.positions if p["position"]["dealId"] == body["dealId"])
        left = p["position"]["size"] - body["size"]
        self.positions.remove(p)
        if left > 0:
            rest = {"position": dict(p["position"], dealId=f"DIREST{self.next_deal}", size=left), "market": p["market"]}
            self.next_deal += 1
            self.positions.append(rest)

    def system_close(self, deal, level, when, channel="SYSTEM", stop=None, limit=None):
        """A position closed at IG without the bot. Channel SYSTEM or WEB not at its stop or limit is the owner closing
        it by hand (as on 9 and 10 November, and on 23 November on IG's web platform); SYSTEM at its stop or limit is
        IG's stop or limit; another channel (DEALER here) is a close made some other way."""
        p = next(p for p in self.positions if p["position"]["dealId"] == deal)
        self.positions.remove(p)
        self.activity.append({"date": when, "epic": EPIC, "dealId": "DISYS" + deal[-4:], "channel": channel,
                              "type": "POSITION", "status": "ACCEPTED", "description": f"Position/s closed: {deal[-8:]}",
                              "details": {"actions": [{"actionType": "POSITION_CLOSED", "affectedDealId": deal}],
                                          "direction": "BUY", "level": level, "size": 10, "stopLevel": stop,
                                          "limitLevel": limit}})

    def orders_sent(self):
        return [c for c in self.calls if c[0] == "POST" and c[1] == "/positions/otc" and "_method" not in c[4]]


class FakeAlerts:
    def __init__(self):
        self.sent, self.infos = [], []

    def problem(self, key, text):
        self.sent.append((key, text))

    def info(self, text, key=None, html=False):
        self.infos.append(text)


def idea(strategy, direction=SELL, t=WED, price="13400.0", context=None):
    ctx = context if context is not None else ({"stop_price": D("13410.0")} if strategy == LEVEL_REVERSAL else {})
    return Idea("GBPUSD", strategy, direction, t, D(price), "trend", "down", None, "sell side", ["made up"], True, "", ctx)


def make(S, ig=None, t=WED, start=True, quote=(D("13400.0"), D("13401.5"))):
    ig = ig or PretendIG()
    alerts = FakeAlerts()
    clock = {"t": t}
    sleeps = []
    sender = OrderSender(S, ig, alerts, now=lambda: clock["t"], sleep=sleeps.append, quote=lambda: quote)
    ig.journal = sender.journal
    if start:
        sender.start()
    return sender, ig, alerts, sleeps, clock


def closes(ig):
    return [c for c in ig.calls if len(c) == 5 and (c[4] or {}).get("_method")]


def records(sender):
    return [json.loads(x) for x in sender.journal.read_text().splitlines()]


def events(sender):
    return [r["event"] for r in records(sender)]


# ---- the IG session, demo only -----------------------------------------------------------------

def test_it_uses_the_price_services_login_and_never_logs_in_itself(S):
    sender, ig, *_ = make(S)                                # PretendIG.login raises if called
    assert sender.ready and not any(c[1] == "/session" for c in ig.calls)
    with pytest.raises(NotReady, match="never logs in itself"):
        make(S, PretendIG(active=False))


def test_demo_only(S):
    with pytest.raises(NotReady, match="demo address"):
        make(S, PretendIG(base_url="https://api.ig.com/gateway/deal"))


def test_no_order_before_the_start_up_is_done(S):
    sender, ig, *_ = make(S, start=False)
    r = sender.place(idea(EMA_PULLBACK), calendar=[])
    assert (r.ok, r.what) == (False, "safety refused") and ig.orders_sent() == []


# ---- the order -----------------------------------------------------------------------------------

@pytest.mark.parametrize("strategy,stop,limit", [(EMA_PULLBACK, 12, 30), (BOLLINGER_BOUNCE, 6, 100), (RANGE_TRADE, 6, 100),
                                                 (BREAKOUT, 12, 50), (SLOW_GRIND, 15, 20)])
def test_a_market_order_with_its_strategys_stop_and_take_profit_and_force_open(S, strategy, stop, limit):
    sender, ig, *_ = make(S)
    r = sender.place(idea(strategy), calendar=[])
    assert r.ok and r.what == "opened"
    (_, path, version, body, headers), = ig.orders_sent()
    assert (path, version, headers) == ("/positions/otc", "2", {"VERSION": "2", "Content-Type": "application/json"})
    assert body == {"currencyCode": "GBP", "direction": "SELL", "epic": EPIC, "expiry": "DFB", "forceOpen": True,
                    "guaranteedStop": False, "level": None, "limitDistance": float(limit), "limitLevel": None,
                    "orderType": "MARKET", "quoteId": None, "size": 10.0, "stopDistance": float(stop),
                    "stopLevel": None, "trailingStop": False, "trailingStopIncrement": None,
                    "dealReference": r.reference}
    assert list(body) == ["currencyCode", "direction", "epic", "expiry", "forceOpen", "guaranteedStop", "level",
                          "limitDistance", "limitLevel", "orderType", "quoteId", "size", "stopDistance", "stopLevel",
                          "trailingStop", "trailingStopIncrement", "dealReference"]           # AutoBot 161's 17


def test_the_level_reversals_stop_price_becomes_a_distance_when_sent(S):
    sender, ig, *_ = make(S, quote=(D("13400.0"), D("13401.5")))
    sender.place(idea(LEVEL_REVERSAL, BUY, context={"stop_price": D("13387.5")}), calendar=[])
    body = ig.orders_sent()[0][3]                              # a buy opens on the offer, 13401.5
    assert body["stopDistance"] == 14.0 and body["stopLevel"] is None and body["limitDistance"] == 20.0
    sender, ig, *_ = make(S, quote=(D("13400.0"), D("13401.5")))
    sender.place(idea(LEVEL_REVERSAL, SELL, context={"stop_price": D("13410.0")}), calendar=[])
    assert ig.orders_sent()[0][3]["stopDistance"] == 10.0      # a sell opens on the bid, 13400.0


def test_the_level_reversal_needs_a_current_price_on_the_right_side_of_its_stop(S):
    sender, ig, *_ = make(S, quote=None)
    r = sender.place(idea(LEVEL_REVERSAL), calendar=[])
    assert r.reasons == ["no executable quote: the spread and the opportunity cannot be checked"] and not ig.orders_sent()
    sender, ig, *_ = make(S, quote=(D("13412.0"), D("13413.5")))
    r = sender.place(idea(LEVEL_REVERSAL, SELL, context={"stop_price": D("13410.0")}), calendar=[])
    assert "already past the level reversal's stop price" in r.reasons[0] and not ig.orders_sent()


def test_the_stop_is_never_sent_as_a_level_and_force_open_is_always_true(S):
    sender, ig, *_ = make(S)
    for n in (EMA_PULLBACK, BOLLINGER_BOUNCE, BREAKOUT, SLOW_GRIND, LEVEL_REVERSAL, RANGE_TRADE):
        sender.place(idea(n), calendar=[])
    for _, _, _, body, _ in ig.orders_sent():
        assert body["stopLevel"] is None and body["stopDistance"] > 0 and body["forceOpen"] is True


def test_the_big_news_and_trend_day_take_profit(S):
    sender, ig, *_ = make(S, t=U(2026, 11, 5, 9, 0))
    sender.place(idea(EMA_PULLBACK, t=U(2026, 11, 5, 9, 0)), calendar=BOE_CAL)
    assert ig.orders_sent()[-1][3]["limitDistance"] == 100.0
    sender, ig, *_ = make(S)
    sender.place(idea(SLOW_GRIND, SELL), calendar=[], trend_day="down")
    assert ig.orders_sent()[-1][3]["limitDistance"] == 100.0


def test_every_order_has_a_stop_and_a_take_profit(S):
    sender, ig, *_ = make(S)
    for n in (EMA_PULLBACK, BOLLINGER_BOUNCE, BREAKOUT, SLOW_GRIND, LEVEL_REVERSAL, RANGE_TRADE):
        sender.place(idea(n), calendar=[])
    for _, _, _, body, _ in ig.orders_sent():
        assert body["stopDistance"] > 0 and body["limitDistance"] > 0 and body["forceOpen"]


# ---- the deal reference and IG's confirmation --------------------------------------------------------

def test_its_own_deal_reference_is_recorded_before_sending(S):
    sender, ig, *_ = make(S)
    r = sender.place(idea(BREAKOUT), calendar=[])
    sent_before = [json.loads(x) for x in ig.journal_at_post.splitlines()]
    assert sent_before[-1]["event"] == "sending" and sent_before[-1]["reference"] == r.reference
    assert r.reference.startswith("AB") and len(r.reference) <= 30


def test_references_are_unique(S):
    sender, ig, *_ = make(Over(S, limits=vars(S.limits) | {"max_open_trades": 20}))      # room for all 20 at once
    refs = {sender.place(idea(EMA_PULLBACK), calendar=[]).reference for _ in range(20)}
    assert len(refs) == 20


def test_a_trade_counts_only_once_ig_confirms_it_with_its_deal_id_and_fill(S):
    sender, ig, *_ = make(S)
    r = sender.place(idea(BREAKOUT), calendar=[])
    opened = [x for x in records(sender) if x["event"] == "opened"][-1]
    assert (opened["reference"], opened["deal_id"], opened["level"]) == (r.reference, "DIAAA1", "13400.5")
    assert [t.strategy for t in sender.open_trades()] == [BREAKOUT]


def test_ig_rejecting_for_lack_of_funds_alerts_and_counts_nothing(S):
    ig = PretendIG()
    ig.post_open = {"dealStatus": "REJECTED", "reason": "INSUFFICIENT_FUNDS"}
    sender, ig, alerts, *_ = make(S, ig)
    r = sender.place(idea(BREAKOUT), calendar=[])
    assert (r.ok, r.what) == (False, "refused") and sender.open_trades() == []
    assert alerts.sent[-1][0] == "ig-funds-refused" and "refused" in events(sender)


def test_ig_rejecting_for_its_stop_reads_igs_minimum_once_and_alerts(S):
    ig = PretendIG()
    ig.post_open = {"dealStatus": "REJECTED", "reason": "ATTACHED_ORDER_LEVEL_ERROR"}
    sender, ig, alerts, *_ = make(S, ig)
    sender.place(idea(BOLLINGER_BOUNCE), calendar=[])
    assert [c[1] for c in ig.calls].count(f"/markets/{EPIC}") == 1
    assert "IG's minimum stop distance is now 8.0 pips" in alerts.sent[-1][1]
    assert (S.safety.folder / "ig_min_stop_refusals.jsonl").exists()


def test_an_error_reply_to_the_order_is_a_refusal(S):
    ig = PretendIG()
    ig.post_open = "http-400"
    sender, ig, *_ = make(S, ig)
    r = sender.place(idea(BREAKOUT), calendar=[])
    assert r.what == "refused" and "validation.null-not-allowed.request" in r.reasons[0] and len(ig.orders_sent()) == 1


# ---- a timeout or an unclear answer: check, never send twice ----------------------------------------------

def test_a_timeout_is_checked_by_its_reference_and_never_sent_again(S):
    ig = PretendIG()
    ig.post_open = "timeout-but-done"
    sender, ig, *_ = make(S, ig)
    r = sender.place(idea(BREAKOUT), calendar=[])
    assert r.ok and r.what == "opened" and len(ig.orders_sent()) == 1
    assert "unclear" in events(sender) and "checked" in events(sender)


def test_a_timeout_found_only_among_the_open_positions(S):
    ig = PretendIG()
    ig.post_open = "timeout-position-only"
    sender, ig, *_ = make(S, ig)
    r = sender.place(idea(SLOW_GRIND), calendar=[])
    assert r.ok and len(ig.orders_sent()) == 1 and [t.strategy for t in sender.open_trades()] == [SLOW_GRIND]
    assert [x for x in records(sender) if x["event"] == "adopted"][0]["reference"] == r.reference


def test_a_timeout_that_ig_cannot_account_for_is_reported_and_not_sent_again(S):
    ig = PretendIG()
    ig.post_open = "timeout"
    sender, ig, alerts, sleeps, _ = make(S, ig)
    r = sender.place(idea(BREAKOUT), calendar=[])
    assert (r.ok, r.what) == (False, "not found") and len(ig.orders_sent()) == 1
    assert sleeps == [2, 2] and [c[1] for c in ig.calls].count(f"/confirms/{r.reference}") == 3
    assert alerts.sent[-1][0] == "order-unclear" and "NOT sent again" in alerts.sent[-1][1]


def test_no_confirmation_yet_then_accepted(S):
    ig = PretendIG()
    sender, ig, *_ = make(S, ig)
    real_fill = ig._fill

    def fill_later(ref, body, confirm=True):
        real_fill(ref, body)
        ig.confirms[ref] = [None, ig.confirms[ref]]             # the first check: not there yet
    ig._fill = fill_later
    r = sender.place(idea(BREAKOUT), calendar=[])
    assert r.ok and len(ig.orders_sent()) == 1


# ---- the safety rules before every order -----------------------------------------------------------------

def test_the_safety_rules_come_first_with_its_own_open_trades_and_funds(S):
    sender, ig, *_ = make(S)
    assert sender.place(idea(BOLLINGER_BOUNCE), calendar=[]).ok
    r = sender.place(idea(BOLLINGER_BOUNCE), calendar=[])                  # a second sell bounce
    assert r.what == "safety refused" and "already has 1 sell trade(s) open" in r.reasons[0]
    assert len(ig.orders_sent()) == 1
    r = sender.place(idea(BREAKOUT), paused=True, calendar=[])
    assert r.reasons == ["the pause switch is on: no new trades"] and len(ig.orders_sent()) == 1
    assert events(sender).count("safety refused") == 2


def test_funds_are_read_at_start_up_and_whenever_a_trade_opens_or_closes(S):
    sender, ig, *_ = make(S)
    assert ig.calls.count(("GET", "/accounts")) == 1
    r = sender.place(idea(RANGE_TRADE), calendar=[])
    assert ig.calls.count(("GET", "/accounts")) == 2
    sender.close(r.reference, half=True)
    sender.close(r.reference)
    assert ig.calls.count(("GET", "/accounts")) == 4


def test_low_or_unknown_funds_stop_new_trades(S):
    sender, ig, *_ = make(S, PretendIG(available=4000.0))
    assert "less than the margin for one trade" in sender.place(idea(EMA_PULLBACK), calendar=[]).reasons[0]
    sender, ig, alerts, *_ = make(S, PretendIG(available=RuntimeError("no reply")))
    assert sender.funds is None and alerts.sent[-1][0] == "funds-not-read"
    assert "not known" in sender.place(idea(EMA_PULLBACK), calendar=[]).reasons[0] and ig.orders_sent() == []


# ---- restart recovery ----------------------------------------------------------------------------------

def theirs(deal="DIZZZ9", epic="IX.D.FTSE.DAILY.IP"):
    return {"position": {"dealId": deal, "dealReference": "BYHAND1", "direction": "BUY", "size": 1.0, "level": 7400.0},
            "market": {"epic": epic}}


def test_after_a_restart_it_finds_its_own_trades_and_leaves_others_alone(S):
    sender, ig, *_ = make(S)
    a = sender.place(idea(BREAKOUT), calendar=[])
    b = sender.place(idea(SLOW_GRIND), calendar=[])
    ig.positions = [p for p in ig.positions if p["position"]["dealReference"] != b.reference]   # b stopped at IG
    ig.positions.append(theirs())
    ig.calls.clear()
    again, ig2, alerts, *_ = make(S, ig)                       # a new start, the same record
    assert [t.deal_id for t in again.open_trades()] == [a.deal_id]
    ev = events(again)
    assert "found at IG" in ev and "gone at IG" in ev and "not ours" in ev
    assert alerts.sent[-1][0] == "position-not-ours" and "left alone" in alerts.sent[-1][1]
    assert not any(c[0] == "POST" for c in ig.calls)            # nothing sent, nothing closed


def test_an_order_sent_before_a_restart_is_adopted_or_settled_by_its_reference(S, tmp_path):
    sender, ig, *_ = make(S)
    ig.post_open = "timeout"
    lost = sender.place(idea(BREAKOUT), calendar=[]).reference          # IG never accounted for it
    ig.positions.append({"position": {"dealId": "DILATE1", "dealReference": lost, "direction": "SELL", "size": 10.0,
                                      "level": 13399.0}, "market": {"epic": EPIC}})      # it shows up later
    again, *_ = make(S, ig)
    assert [t.deal_id for t in again.open_trades()] == ["DILATE1"] and "adopted" in events(again)


def test_an_unresolved_order_ig_rejected_is_settled_at_start_up(S):
    sender, ig, *_ = make(S)
    ig.post_open = "timeout"
    ref = sender.place(idea(BREAKOUT), calendar=[]).reference
    ig.confirms[ref] = {"dealStatus": "REJECTED", "reason": "MARKET_CLOSED_WITH_EDITS"}
    again, ig, alerts, *_ = make(S, ig)
    assert again.open_trades() == [] and records(again)[-3]["event"] == "refused"


def test_an_unresolved_order_still_unknown_is_reported_at_start_up_and_never_sent(S):
    sender, ig, *_ = make(S)
    ig.post_open = "timeout"
    sender.place(idea(BREAKOUT), calendar=[])
    n = len(ig.orders_sent())
    again, ig, alerts, *_ = make(S, ig)
    assert "still unresolved" in events(again) and alerts.sent[-1][0] == "order-unresolved" and len(ig.orders_sent()) == n


def test_the_open_trades_are_rebuilt_from_the_record(S):
    sender, ig, *_ = make(S)
    r = sender.place(idea(RANGE_TRADE), calendar=[])
    sender.close(r.reference, half=True)
    again, ig, alerts, *_ = make(S, ig)
    (t,) = [t for t in again.trades.values() if t.status == "open"]
    assert t.half_closed and t.size == D("5.0") and again.open_trades()[0].size_gbp_per_pip == D(5)
    assert t.deal_id.startswith("DIREST") and "found at IG" in events(again) and "not ours" not in events(again)


# ---- closing -----------------------------------------------------------------------------------------

def test_a_full_close_confirmed_with_ig(S):
    sender, ig, *_ = make(S)
    r = sender.place(idea(BREAKOUT, BUY), calendar=[])
    c = sender.close(r.reference, why="20:30 close")
    assert (c.ok, c.what) == (True, "closed") and sender.open_trades() == []
    (m, path, version, body, headers), = closes(ig)
    assert (path, version, headers) == ("/positions/otc", "1",
                                        {"VERSION": "1", "Content-Type": "application/json", "_method": "DELETE"})
    assert body == {"dealId": r.deal_id, "direction": "SELL", "orderType": "MARKET", "size": 10.0}
    assert list(body) == ["dealId", "direction", "orderType", "size"] and "epic" not in body and "expiry" not in body
    closed = [x for x in records(sender) if x["event"] == "closed"][0]
    assert (closed["level"], closed["profit"], closed["how"]) == ("13390.0", 100.0, "confirmed")


def test_the_range_trade_closes_by_half_once_and_the_rest_is_followed_to_its_new_deal_id(S):
    sender, ig, *_ = make(S)
    r = sender.place(idea(RANGE_TRADE), calendar=[])
    h = sender.close(r.reference, half=True, why="the opposite band")
    assert (h.ok, h.what) == (True, "half closed")
    assert closes(ig)[-1][3] == {"dealId": r.deal_id, "direction": "BUY", "orderType": "MARKET", "size": 5.0}
    rest = [p["position"]["dealId"] for p in ig.positions][0]
    assert rest.startswith("DIREST") and sender.trades[r.reference].deal_id == rest
    changed = [x for x in records(sender) if x["event"] == "deal id changed"][0]
    assert (changed["old_deal_id"], changed["deal_id"]) == (r.deal_id, rest)
    assert not sender.close(r.reference, half=True).ok                  # only once
    assert sender.close(r.reference).ok
    assert closes(ig)[-1][3] == {"dealId": rest, "direction": "BUY", "orderType": "MARKET", "size": 5.0}
    assert ig.positions == []


def test_if_ig_keeps_the_deal_id_after_a_part_close_nothing_changes(S):
    sender, ig, *_ = make(S)
    r = sender.place(idea(RANGE_TRADE), calendar=[])

    def keep_id(body):
        p = next(p for p in ig.positions if p["position"]["dealId"] == body["dealId"])
        p["position"]["size"] -= body["size"]
    ig._close = keep_id
    sender.close(r.reference, half=True)
    assert sender.trades[r.reference].deal_id == r.deal_id and "deal id changed" not in events(sender)


def test_the_rest_of_a_part_close_not_found_is_reported(S):
    sender, ig, alerts, *_ = make(S)
    r = sender.place(idea(RANGE_TRADE), calendar=[])

    def vanish(body):
        ig.positions = []
    ig._close = vanish
    sender.close(r.reference, half=True)
    assert "rest not found" in events(sender) and alerts.sent[-1][0] == "part-close-rest"


def test_an_unclear_half_close_finds_the_rest_under_its_new_deal_id(S):
    sender, ig, *_ = make(S)
    r = sender.place(idea(RANGE_TRADE), calendar=[])
    ig.close_answer = "timeout-done"
    h = sender.close(r.reference, half=True)
    assert (h.ok, h.what) == (True, "half closed") and sender.trades[r.reference].deal_id.startswith("DIREST")
    assert sender.trades[r.reference].status == "open"


@pytest.mark.parametrize("strategy", (BREAKOUT, BOLLINGER_BOUNCE, RANGE_TRADE, EMA_PULLBACK, SLOW_GRIND, LEVEL_REVERSAL))
def test_an_authorised_half_close_is_sent_for_every_strategy_and_only_once(S, strategy):
    """Specification v1.15 section 6: the sender's strategy-name list refused half closes the manager had authorised."""
    sender, ig, *_ = make(S)
    r = sender.place(idea(strategy), calendar=[])
    c = sender.close(r.reference, half=True)
    assert c.ok and c.what == "half closed" and len(closes(ig)) == 1
    again = sender.close(r.reference, half=True)
    assert not again.ok and "already closed by half" in again.reasons[0] and len(closes(ig)) == 1


@pytest.mark.parametrize("strategy", (BREAKOUT, BOLLINGER_BOUNCE, RANGE_TRADE, EMA_PULLBACK, SLOW_GRIND, LEVEL_REVERSAL,
                                      DIRECT_MOVEMENT))
@pytest.mark.parametrize("spread,ok", [("3", True), ("3.1", False), ("-0.5", False)])
def test_the_common_spread_limit_at_sending(S, strategy, spread, ok):
    """Specification v1.15 section 5: at most 3 pips, the limit itself allowed, every strategy."""
    sender, ig, *_ = make(S, quote=(D("13400.0"), D("13400.0") + D(spread)))
    r = sender.place(idea(strategy), calendar=[])
    assert r.ok is ok, r.reasons
    assert len(ig.orders_sent()) == (1 if ok else 0)
    if not ok:
        assert "spread is 3.1 pips, over 3" in r.reasons[0] or "quote is crossed" in r.reasons[0]


def test_every_order_carries_a_stop_and_a_take_profit(S):
    for strategy in (BREAKOUT, BOLLINGER_BOUNCE, RANGE_TRADE, EMA_PULLBACK, SLOW_GRIND, LEVEL_REVERSAL, DIRECT_MOVEMENT):
        sender, ig, *_ = make(S)
        assert sender.place(idea(strategy), calendar=[]).ok
        body = ig.orders_sent()[0][3]
        assert body["stopDistance"] > 0 and body["limitDistance"] > 0 and body["forceOpen"] is True, strategy
    assert (body["stopDistance"], body["limitDistance"]) == \
        (float(S.switches.stop_loss_pips), float(S.switches.take_profit_pips))       # the direct price movement


def test_it_never_closes_a_position_it_did_not_open(S):
    ig = PretendIG(positions=[theirs()])
    sender, ig, *_ = make(S, ig)
    c = sender.close("BYHAND1")
    assert c.what == "not open" and not closes(ig)


def test_a_refused_close_is_recorded_and_alerted(S):
    sender, ig, alerts, *_ = make(S)
    r = sender.place(idea(BREAKOUT), calendar=[])
    ig.close_answer = "reject"
    c = sender.close(r.reference)
    assert c.what == "close refused" and len(sender.open_trades()) == 1
    key, text = alerts.sent[-1]
    assert key == f"close-refused-{r.deal_id}"             # each trade its own alert: never held back by another's
    assert "still open at IG" in text and "tried again" in text


def test_an_unclear_close_is_checked_on_the_position(S):
    sender, ig, *_ = make(S)
    r = sender.place(idea(BREAKOUT), calendar=[])
    ig.close_answer = "timeout-done"
    c = sender.close(r.reference)
    assert (c.ok, c.what) == (True, "closed")
    closed = [x for x in records(sender) if x["event"] == "closed"][0]
    assert closed["how"] == "the position is gone at IG"


def test_an_unclear_close_with_the_position_unchanged_is_not_sent_again(S):
    sender, ig, alerts, *_ = make(S)
    r = sender.place(idea(BREAKOUT), calendar=[])
    ig.close_answer = "timeout"
    c = sender.close(r.reference)
    assert c.what == "close not done" and len(closes(ig)) == 1 and alerts.sent[-1][0] == "close-unclear"


# ---- everything is recorded ----------------------------------------------------------------------------

def test_every_order_confirmation_refusal_and_close_is_recorded(S):
    sender, ig, *_ = make(S)
    r = sender.place(idea(RANGE_TRADE), calendar=[])
    sender.place(idea(RANGE_TRADE), calendar=[])                               # safety refused
    sender.close(r.reference, half=True)
    sender.close(r.reference)
    ig.post_open = {"dealStatus": "REJECTED", "reason": "MARKET_CLOSED"}
    sender.place(idea(BREAKOUT), calendar=[])
    ev = events(sender)
    for e in ("ready", "funds", "sending", "opened", "safety refused", "close sending", "half closed", "closed", "refused"):
        assert e in ev, e
    assert all(x["pair"] == "GBPUSD" and x["time_utc"] for x in records(sender))


# ---- with the real IG client: the close's header, and no login --------------------------------------------

def test_with_the_real_ig_client_the_close_sends_the_delete_header_and_no_login(S):
    from ig.client import IGClient
    from tests.technical.fake_ig import CREDS, FakeIG, Reply as R
    fake = FakeIG(
        R(200, {"positions": []}),                                                  # start-up: positions
        R(200, {"accounts": [{"accountId": CREDS.account_id, "balance": {"available": 20000.0}}]}),   # funds
        R(200, {"dealReference": "X"}),                                             # the order
    )
    client = IGClient(S.ig, CREDS, http=fake, sleep=lambda s: None)
    client._cst, client._security_token, client.account_active = "CST", "XST", True   # the price service's session
    sender = OrderSender(S, client, FakeAlerts(), now=lambda: WED, sleep=lambda s: None,
                         quote=lambda: (D("13400.0"), D("13401.5")))
    sender.start()
    fake.replies += [R(200, {"dealStatus": "ACCEPTED", "dealId": "DI1", "level": 13400.5}),          # the confirmation
                     R(200, {"accounts": [{"accountId": CREDS.account_id, "balance": {"available": 19000.0}}]})]
    r = sender.place(idea(BREAKOUT), calendar=[])
    assert r.ok
    fake.replies += [R(200, {"dealReference": "C1"}), R(200, {"dealStatus": "ACCEPTED", "level": 13390.0}),
                     R(200, {"accounts": [{"accountId": CREDS.account_id, "balance": {"available": 20100.0}}]})]
    assert sender.close(r.reference).ok
    order, close = [s for s in fake.sent if s.method == "POST" and s.path == "/positions/otc"]
    assert order.headers["VERSION"] == "2" and "Version" not in order.headers
    assert order.headers["Content-Type"] == "application/json" and order.headers["Accept"] == "application/json; charset=UTF-8"
    assert {"X-IG-API-KEY", "CST", "X-SECURITY-TOKEN"} <= set(order.headers)
    assert order.url == "https://demo-api.ig.com/gateway/deal/positions/otc"
    confirm = [s for s in fake.sent if s.path.startswith("/confirms/")][0]
    assert confirm.method == "GET" and confirm.headers["VERSION"] == "1" and confirm.json is None
    assert close.headers["_method"] == "DELETE" and close.headers["VERSION"] == "1"
    assert not any(s.path == "/session" for s in fake.sent) and fake.all_used()


def test_the_confirmation_is_asked_for_as_161_does(S):
    """GET /confirms/{reference}, VERSION 1, up to 5 times, 1 second apart, while IG answers 404."""
    sender, ig, alerts, sleeps, _ = make(S)
    real_fill = ig._fill

    def late(ref, body, confirm=True):
        real_fill(ref, body)
        ig.confirms[ref] = [None, None, None, None, ig.confirms[ref]]          # 404 four times, then there
    ig._fill = late
    r = sender.place(idea(BREAKOUT), calendar=[])
    confirms = [c for c in ig.calls if c[1].startswith("/confirms/")]
    assert r.ok and len(confirms) == 5 and sleeps == [1, 1, 1, 1]
    assert all(c[2] == "1" and c[4] == {"VERSION": "1", "Content-Type": "application/json"} for c in confirms)


def test_the_reference_ig_echoes_is_the_one_confirmed(S):
    sender, ig, *_ = make(S)
    real = ig.request

    def echo_other(method, path, version, body=None, *, what, headers=None):
        r = real(method, path, version, body, what=what, headers=headers)
        if method == "POST" and "_method" not in headers:
            ig.confirms["IGECHO1"] = ig.confirms[body["dealReference"]]
            return Reply({"dealReference": "IGECHO1"})
        return r
    ig.request = echo_other
    r = sender.place(idea(BREAKOUT), calendar=[])
    assert r.ok and any(c[1] == "/confirms/IGECHO1" for c in ig.calls)
    assert [x for x in records(sender) if x["event"] == "reference echoed"][0]["ig_reference"] == "IGECHO1"


# ---- IG refused the closes of positions it had already closed (10 November 2026) -----------------------

def test_a_close_of_a_position_ig_already_closed_is_recorded_with_igs_own_close(S):
    sender, ig, alerts, *_ = make(S)
    r = sender.place(idea(SLOW_GRIND), calendar=[])
    ig.system_close(r.deal_id, 13335.2, "2026-11-04T09:56:27", "DEALER")   # closed at IG some other way
    ig.close_answer = "notional"
    c = sender.close(r.reference, why="20:30 UK close")
    assert (c.ok, c.what, c.level) == (True, "gone at IG", D("13335.2"))
    assert c.closed_utc == U(2026, 11, 4, 9, 56, 27) and "already closed" in c.reasons[0]
    gone = [x for x in records(sender) if x["event"] == "gone at IG"][0]
    assert gone["ig_level"] == "13335.2" and gone["ig_channel"] == "DEALER" and gone["ig_time_utc"] == "2026-11-04T09:56:27Z"
    assert "close refused" in events(sender) and sender.open_trades() == []
    key, text = alerts.sent[-1]
    assert key == f"gone-at-ig-{r.deal_id}" and "13335.2" in text and "did not close it" in text
    n = len(closes(ig))
    assert sender.close(r.reference) is c and len(closes(ig)) == n       # never sent again
    again, *_ = make(S, ig)                                                 # and after a restart
    assert again.close(r.reference).level == D("13335.2")


def test_a_refused_close_of_a_position_still_open_keeps_the_trade_open_and_alerts_igs_error(S):
    sender, ig, alerts, *_ = make(S)
    a = sender.place(idea(SLOW_GRIND), calendar=[])
    b = sender.place(idea(BOLLINGER_BOUNCE, BUY), calendar=[])
    ig.close_answer = "notional"
    for t in (a, b):
        c = sender.close(t.reference)
        assert (c.ok, c.what) == (False, "close refused")
    assert len(sender.open_trades()) == 2 and "closed" not in events(sender)
    assert [k for k, _ in alerts.sent[-2:]] == [f"close-refused-{a.deal_id}", f"close-refused-{b.deal_id}"]
    assert all("error.service.marketdata.position.notional.details.null.error" in t for _, t in alerts.sent[-2:])
    ig.close_answer = "accept"                                              # tried again: IG confirms it
    assert sender.close(a.reference).what == "closed"


def test_the_regular_check_finds_every_difference_with_igs_open_positions(S):
    sender, ig, alerts, *_ = make(S)
    a = sender.place(idea(SLOW_GRIND), calendar=[])
    b = sender.place(idea(BREAKOUT), calendar=[])
    c = sender.place(idea(RANGE_TRADE, BUY), calendar=[])
    assert sender.reconcile() == [] and alerts.sent == []                  # all the same: nothing said
    ig.system_close(a.deal_id, 13390.0, "2026-11-04T10:30:00", "DEALER")
    ig.positions.append(theirs())
    next(p for p in ig.positions if p["position"]["dealId"] == c.deal_id)["position"]["size"] = 5.0
    gone = sender.reconcile()
    assert [(g.reference, g.level) for g in gone] == [(a.reference, D("13390.0"))]
    assert sender.take_gone() == gone and sender.take_gone() == []
    keys = [k for k, _ in alerts.sent]
    assert keys == [f"gone-at-ig-{a.deal_id}", f"size-differs-{c.deal_id}", "position-not-ours"]
    assert {t.deal_id for t in sender.trades.values() if t.status == "open"} == {b.deal_id, c.deal_id}
    assert sender.reconcile() == [] and len(alerts.sent) == 3              # each difference alerted once


def test_the_regular_check_never_closes_anything_on_a_guess(S):
    sender, ig, alerts, *_ = make(S)
    a = sender.place(idea(SLOW_GRIND), calendar=[])
    ig.positions_fail = True                                                # IG's list cannot be read
    assert sender.reconcile() == [] and alerts.sent[-1][0] == "positions-not-read"
    assert len(sender.open_trades()) == 1
    ig.positions_fail = False
    real = list(ig.positions)
    ig.positions.clear()                                                    # missing from the list only...
    orig = ig.request

    def single_still_there(method, path, version, body=None, *, what, headers=None):
        if method == "GET" and path == f"/positions/{a.deal_id}":          # ...IG still has it
            return orig(method, "/positions", version, what=what, headers=headers)
        return orig(method, path, version, body, what=what, headers=headers)
    ig.request = single_still_there
    assert sender.reconcile() == [] and len(sender.open_trades()) == 1
    ig.request, ig.positions = orig, real
    assert not any(c[0] == "POST" for c in ig.calls if c[1] == "/positions/otc" and (c[4] or {}).get("_method"))


def test_at_start_up_a_trade_ig_closed_while_the_bot_was_away_is_alerted_with_igs_close(S):
    sender, ig, *_ = make(S)
    a = sender.place(idea(SLOW_GRIND), calendar=[])
    ig.system_close(a.deal_id, 13404.1, "2026-11-04T15:21:00", "DEALER")
    again, ig, alerts, *_ = make(S, ig)
    assert again.open_trades() == []
    (g,) = again.take_gone()
    assert (g.reference, g.level) == (a.reference, D("13404.1"))
    assert alerts.sent[0][0] == f"gone-at-ig-{a.deal_id}" and "15:21" in alerts.sent[0][1]


def test_the_regular_check_is_live_only(S):
    ig = PretendIG()
    sender = OrderSender(S, ig, FakeAlerts(), now=lambda: WED, paper=True)
    sender.start()
    sender.place(idea(SLOW_GRIND), calendar=[])
    before = list(ig.calls)
    assert sender.reconcile() == [] and ig.calls == before                 # nothing asked of IG


def test_a_stop_at_ig_is_recorded_at_igs_own_level_not_the_bots(S):
    sender, ig, *_ = make(S)
    r = sender.place(idea(SLOW_GRIND), calendar=[])
    ig.system_close(r.deal_id, 13411.5, "2026-11-04T13:30:03", stop=13411.5)   # IG's stop filled at 13411.5
    c = sender.closed_at_ig(r.reference, "stopped by IG", D("13418.8"))     # the bot's own price said 13418.8
    assert (c.ok, c.level, c.closed_utc) == (True, D("13411.5"), U(2026, 11, 4, 13, 30, 3))
    rec = [x for x in records(sender) if x["event"] == "closed at IG"][0]
    assert rec["level"] == "13411.5" and rec["ig_level"] == "13411.5"


# ---- the owner's closes by hand (owner, 11 November 2026) ----------------------------------------------------------

def test_a_system_close_not_at_the_stop_or_limit_is_the_owners_with_a_short_message_not_a_warning(S):
    sender, ig, alerts, *_ = make(S)
    r = sender.place(idea(SLOW_GRIND), calendar=[])                         # a sell
    t = sender.trades[r.reference]
    ig.system_close(r.deal_id, float(t.level) - 37.8, "2026-11-04T17:56:27", stop=float(t.level) + 15,
                    limit=float(t.level) - 100)
    (g,) = sender.reconcile()
    assert (g.what, g.level, g.closed_utc) == ("closed by owner", t.level - D("37.8"), U(2026, 11, 4, 17, 56, 27))
    assert alerts.sent == []                                                # no warning
    (msg,) = alerts.infos
    assert "you closed the slow grind sell" in msg and "+37.8 pips" in msg and "£378.00" in msg and "17:56 UK" in msg
    assert "not counted" in msg
    rec = [x for x in records(sender) if x["event"] == "closed by owner"][0]
    assert rec["ig_channel"] == "SYSTEM" and rec["ig_time_utc"] == "2026-11-04T17:56:27Z"
    assert sender.open_trades() == []
    again, *_ = make(S, ig)                                                 # after a restart: still the owner's
    assert again.close(r.reference).what == "closed by owner"


def test_a_system_close_at_the_stop_or_take_profit_or_beyond_is_igs_not_the_owners(S):
    from orders.sender import closed_by_owner
    sys = {"ig_channel": "SYSTEM", "ig_stop_level": D("13388"), "ig_limit_level": D("13273")}
    assert not closed_by_owner("sell", sys | {"ig_level": D("13388")})      # at the stop
    assert not closed_by_owner("sell", sys | {"ig_level": D("13389.5")})    # a stop filled worse
    assert not closed_by_owner("sell", sys | {"ig_level": D("13273")})      # at the take profit
    assert closed_by_owner("sell", sys | {"ig_level": D("13335.2")})        # in between: the owner
    buy = {"ig_channel": "SYSTEM", "ig_stop_level": D("13317.7"), "ig_limit_level": D("13423.7")}
    assert not closed_by_owner("buy", buy | {"ig_level": D("13317.0")})
    assert not closed_by_owner("buy", buy | {"ig_level": D("13423.7")})
    assert closed_by_owner("buy", buy | {"ig_level": D("13324.3")})
    assert closed_by_owner("buy", buy | {"ig_level": D("13324.3"), "ig_channel": "WEB"})   # WEB: also the owner
    assert not closed_by_owner("buy", buy | {"ig_level": D("13317.0"), "ig_channel": "WEB"})   # WEB at the stop: IG's
    assert not closed_by_owner("buy", buy | {"ig_level": D("13324.3"), "ig_channel": "DEALER"})   # another channel
    assert not closed_by_owner("buy", buy | {"ig_level": D("13324.3"), "ig_channel": "MOBILE"})   # not given by the owner
    assert not closed_by_owner("buy", {})                                   # IG's activity did not show it


def test_at_start_up_trades_the_owner_closed_on_igs_web_platform_are_the_owners(S):
    """23 November 2026: four trades closed by hand on IG's web platform (channel WEB, IG's activity without stop or
    limit levels) 90 seconds before a restart were recorded as "gone at IG" and counted as the bot's. Now: the
    owner's, with a short message and no warning."""
    sender, ig, *_ = make(S)
    a = sender.place(idea(SLOW_GRIND), calendar=[])
    t = sender.trades[a.reference]
    ig.system_close(a.deal_id, float(t.level) + 6.1, "2026-11-04T18:36:05", "WEB")
    again, ig, alerts, *_ = make(S, ig)
    assert again.open_trades() == []
    (g,) = again.take_gone()
    assert (g.what, g.level) == ("closed by owner", t.level + D("6.1"))
    assert alerts.sent == [] and len(alerts.infos) == 1                      # a message, not a warning
    rec = [x for x in records(again) if x["event"] == "closed by owner"][0]
    assert rec["ig_channel"] == "WEB" and "IG's channel WEB" in rec["note"]


def test_a_stop_the_bot_expected_but_the_owner_closed_first_is_the_owners(S):
    sender, ig, alerts, *_ = make(S)
    r = sender.place(idea(LEVEL_REVERSAL), calendar=[])
    t = sender.trades[r.reference]
    ig.system_close(r.deal_id, float(t.level) + 14.6, "2026-11-04T17:56:34", stop=float(t.level) + 20.2)
    c = sender.closed_at_ig(r.reference, "stopped by IG", t.level + D("20.2"))
    assert (c.ok, c.what, c.level) == (True, "closed by owner", t.level + D("14.6"))
    assert "closed at IG" not in events(sender) and alerts.sent == [] and len(alerts.infos) == 1


def test_a_refused_close_of_a_position_the_owner_had_closed_is_the_owners(S):
    sender, ig, alerts, *_ = make(S)
    r = sender.place(idea(BOLLINGER_BOUNCE, BUY), calendar=[])
    ig.system_close(r.deal_id, 13400.6, "2026-11-04T17:12:04")
    ig.close_answer = "notional"
    c = sender.close(r.reference, why="20:30 UK close")
    assert (c.ok, c.what) == (True, "closed by owner") and alerts.sent == [] and len(alerts.infos) == 1


# ---- moving the Bollinger bounce's stop to break-even (owner, 13 November 2026) ----------------------------------

def moves(ig):
    return [c for c in ig.calls if c[0] == "PUT"]


def bounce_at_ig(S, bid=13412.0, offer=13413.5, **kw):
    """A bounce buy filled at 13400.5, with its stop (12 below) and take profit (100 above) as IG holds them, and
    IG's prices now (in its position's market snapshot): by default 11.5 pips up, so a stop at 13400.5 is 11.5 pips
    below IG's sell price, outside IG's minimum (8)."""
    sender, ig, alerts, sleeps, clock = make(S, **kw)
    r = sender.place(idea(BOLLINGER_BOUNCE, BUY), calendar=[])
    p = next(p for p in ig.positions if p["position"]["dealId"] == r.deal_id)
    p["position"]["stopLevel"], p["position"]["limitLevel"] = 13388.5, 13500.5
    p["market"].update(bid=bid, offer=offer)
    return sender, ig, alerts, r


def test_the_stop_is_moved_at_ig_with_the_take_profit_kept_and_counts_once_ig_confirms_it(S):
    sender, ig, alerts, r = bounce_at_ig(S)
    m = sender.move_stop(r.reference, D("13400.5"), why="6 pips up")
    assert (m.ok, m.what, m.level) == (True, "stop moved", D("13400.5"))
    (method, path, version, body, headers), = moves(ig)
    assert (path, version, headers) == (f"/positions/otc/{r.deal_id}", "2",
                                        {"VERSION": "2", "Content-Type": "application/json"})
    assert body == {"stopLevel": 13400.5, "limitLevel": 13500.5, "trailingStop": False, "trailingStopDistance": None,
                    "trailingStopIncrement": None, "guaranteedStop": False}       # the take profit is never removed
    assert ("GET", f"/positions/{r.deal_id}") in [c[:2] for c in ig.calls]      # IG's position read first
    assert events(sender)[-2:] == ["stop move sending", "stop moved"]
    moved = records(sender)[-1]
    assert (moved["stop_level"], moved["how"]) == ("13400.5", "confirmed")
    assert sender.trades[r.reference].stop_level == D("13400.5") and alerts.sent == []


def test_a_moved_stop_is_known_again_after_a_restart(S):
    sender, ig, alerts, r = bounce_at_ig(S)
    sender.move_stop(r.reference, D("13400.5"))
    again, *_ = make(S, ig)
    assert again.trades[r.reference].stop_level == D("13400.5")


@pytest.mark.parametrize("answer, reason", [("reject", "ATTACHED_ORDER_LEVEL_ERROR"),
                                            ("http-400", "error.service.otc.invalid.stop"),
                                            ("timeout", "no clear answer")])
def test_a_move_ig_does_not_confirm_keeps_the_old_stop_and_leaves_the_alert_to_the_trade_manager(S, answer, reason):
    sender, ig, alerts, r = bounce_at_ig(S)
    ig.move_answer = answer
    m = sender.move_stop(r.reference, D("13400.5"))
    assert (m.ok, m.what, m.level) == (False, "stop not moved", D("13400.5")) and reason in m.reasons[0]
    assert sender.trades[r.reference].stop_level is None
    assert next(p for p in ig.positions if p["position"]["dealId"] == r.deal_id)["position"]["stopLevel"] == 13388.5
    assert alerts.sent == []        # owner, 17 November 2026: one alert, from the trade manager, when it gives up
    assert events(sender)[-1] == "stop not moved"


def test_an_unclear_answer_with_the_new_stop_at_ig_counts_as_moved(S):
    sender, ig, alerts, r = bounce_at_ig(S)
    ig.move_answer = "timeout-done"
    m = sender.move_stop(r.reference, D("13400.5"))
    assert m.ok and records(sender)[-1]["how"] == "IG's position shows the new stop" and alerts.sent == []


def test_a_stop_already_there_is_not_sent_again(S):
    sender, ig, alerts, r = bounce_at_ig(S)
    next(p for p in ig.positions if p["position"]["dealId"] == r.deal_id)["position"]["stopLevel"] = 13400.5
    m = sender.move_stop(r.reference, D("13400.5"))
    assert m.ok and moves(ig) == [] and records(sender)[-1]["how"] == "already at IG"


def test_no_move_for_a_position_ig_no_longer_has_and_no_alert(S):
    sender, ig, alerts, r = bounce_at_ig(S)
    ig.positions = []
    m = sender.move_stop(r.reference, D("13400.5"))
    assert not m.ok and moves(ig) == [] and alerts.sent == [] and events(sender)[-1] == "stop not moved"


def test_paper_records_the_move_and_sends_nothing(S):
    ig = PretendIG()
    sender = OrderSender(S, ig, FakeAlerts(), now=lambda: WED, sleep=lambda s: None,
                         quote=lambda: (D("13400.0"), D("13401.5")), paper=True)
    sender.start()
    r = sender.place(idea(BOLLINGER_BOUNCE, BUY), calendar=[])
    m = sender.move_stop(r.reference, D("13401.5"))
    assert m.ok and moves(ig) == [] and records(sender)[-1]["how"] == "paper"


# ---- a stop move IG cannot accept, and what is recorded with every move (owner, 17 November 2026) -----------------

def test_every_stop_move_records_igs_buy_and_sell_prices_and_its_minimum_stop_distance(S):
    sender, ig, alerts, r = bounce_at_ig(S)
    sender.move_stop(r.reference, D("13400.5"))
    sending = next(x for x in records(sender) if x["event"] == "stop move sending")
    assert (sending["ig_bid"], sending["ig_offer"], sending["prices_from"]) == ("13412.0", "13413.5", "IG's position")
    assert (sending["ig_min_stop_value"], sending["ig_min_stop_unit"], sending["ig_min_stop_pips"]) == (8.0, "POINTS", "8.0")
    assert (sending["rule_level"], sending["stop_level"], sending["distance_from_market_pips"]) == \
        ("13400.5", "13400.5", "11.5")
    assert ("GET", "/markets/CS.D.GBPUSD.TODAY.IP") in [c[:2] for c in ig.calls]


def test_a_level_inside_igs_minimum_is_sent_as_the_nearest_level_ig_allows(S):
    # a buy: at least 8 below IG's sell price 13405.0, so 13397.0, not the 13400.5 asked for (4.5 below)
    sender, ig, alerts, r = bounce_at_ig(S, bid=13405.0, offer=13406.5)
    m = sender.move_stop(r.reference, D("13400.5"))
    assert (m.ok, m.level) == (True, D("13397.0"))
    sending = next(x for x in records(sender) if x["event"] == "stop move sending")
    assert (sending["rule_level"], sending["stop_level"], sending["distance_from_market_pips"]) == \
        ("13400.5", "13397.0", "8.0")


def test_a_level_on_the_wrong_side_of_the_price_is_sent_as_the_nearest_level_ig_allows(S):
    sender, ig, alerts, r = bounce_at_ig(S, bid=13399.0, offer=13400.5)    # the asked-for stop is above IG's sell price
    m = sender.move_stop(r.reference, D("13400.5"))
    assert (m.ok, m.level) == (True, D("13391.0"))


def test_no_move_when_the_nearest_level_ig_allows_is_not_closer_than_its_stop(S):
    sender, ig, alerts, r = bounce_at_ig(S, bid=13395.0, offer=13396.5)    # allowed: 13387.0, below the stop 13388.5
    m = sender.move_stop(r.reference, D("13400.5"))
    assert (m.ok, m.what) == (False, "stop not moved") and "not closer" in m.reasons[0]
    assert moves(ig) == [] and records(sender)[-1]["ig_bid"] == "13395.0"


def test_without_igs_prices_in_the_position_the_price_streams_are_used(S):
    sender, ig, alerts, r = bounce_at_ig(S, quote=(D("13412.0"), D("13413.5")))
    next(p for p in ig.positions if p["position"]["dealId"] == r.deal_id)["market"].pop("bid")
    sender.move_stop(r.reference, D("13400.5"))
    sending = next(x for x in records(sender) if x["event"] == "stop move sending")
    assert (sending["ig_bid"], sending["prices_from"]) == ("13412.0", "the price stream")


def test_a_minimum_ig_cannot_give_is_recorded_as_not_known_and_the_move_still_goes(S):
    sender, ig, alerts, r = bounce_at_ig(S)
    ig.min_stop_fails = True
    m = sender.move_stop(r.reference, D("13400.5"))
    sending = next(x for x in records(sender) if x["event"] == "stop move sending")
    assert m.ok and sending["ig_min_stop_pips"] is None and "error.public-api.failure" in sending["ig_min_stop_error"]


def test_the_once_a_day_key_is_kept_with_the_trade_and_after_a_restart(S):
    # owner, 16 November 2026: the Asian range breakout one trade each way per day, counted from trades that opened
    from strategies.common import ASIAN_RANGE_BREAKOUT
    s = Over(S, switches={k: v for k, v in vars(S.switches).items() if not k.startswith("_")}
             | {"asian_range_breakout": True})
    sender, ig, *_ = make(s)
    key = "Asian range breakout sell 2026-11-04"
    assert sender.place(idea(ASIAN_RANGE_BREAKOUT, context={"once_a_day": key}), calendar=[]).ok
    assert sender.used_once_a_day() == {key}
    again, *_ = make(s, ig)                                            # a restart: read back from the record
    assert again.used_once_a_day() == {key}
    r = again.place(idea(ASIAN_RANGE_BREAKOUT, context={"once_a_day": key}), calendar=[])
    assert r.what == "safety refused" and any(x.startswith("once a day") for x in r.reasons)


def test_one_signal_one_trade_the_second_strategy_on_the_same_rejection_candle_is_refused(S):
    s = Over(S, switches={k: v for k, v in vars(S.switches).items() if not k.startswith("_")}
             | {"bollinger_bounce": True, "level_reversal": True, "one_signal_one_trade": True})
    sender, ig, *_ = make(s)
    sig = {"signal": "sell 2026-11-04T09:55:00Z", "furthest": D("13404.0"), "rejection_close": D("13397.0")}
    assert sender.place(idea(BOLLINGER_BOUNCE, SELL, context=dict(sig)), calendar=[]).ok
    assert sender.used_signals() == {"sell 2026-11-04T09:55:00Z": BOLLINGER_BOUNCE}
    again, *_ = make(s, ig)                                            # a restart: read back from the record
    assert again.used_signals() == {"sell 2026-11-04T09:55:00Z": BOLLINGER_BOUNCE}
    r = again.place(idea(LEVEL_REVERSAL, SELL, context=dict(sig, stop_price=D("13410.0"))), calendar=[])
    assert r.what == "safety refused" and "same signal already traded by Bollinger bounce" in r.reasons
    other = dict(sig, signal="sell 2026-11-04T10:30:00Z", stop_price=D("13410.0"))
    assert "same signal already traded by Bollinger bounce" not in (again.place(idea(LEVEL_REVERSAL, SELL,
                                                                    context=other), calendar=[]).reasons or [])


def test_with_one_signal_one_trade_off_both_strategies_may_open_on_one_signal(S):
    s = Over(S, switches={k: v for k, v in vars(S.switches).items() if not k.startswith("_")}
             | {"bollinger_bounce": True, "level_reversal": True, "one_signal_one_trade": False})
    sender, ig, *_ = make(s)
    sig = {"signal": "sell 2026-11-04T09:55:00Z"}
    assert sender.place(idea(BOLLINGER_BOUNCE, SELL, context=dict(sig)), calendar=[]).ok
    assert sender.place(idea(LEVEL_REVERSAL, SELL, context=dict(sig, stop_price=D("13410.0"))), calendar=[]).ok


# ---- specification v1.15 section 9.3: the numbers of .env, and nothing else, reach the order ------------------------

@pytest.mark.parametrize("strategy,changes,want", [                              # want: stop and target in pips, stake
    (EMA_PULLBACK, {}, (12, 30, 10)), (SLOW_GRIND, {}, (15, 20, 10)), (RANGE_TRADE, {}, (6, 100, 10)), (DIRECT_MOVEMENT, {}, (6, 100, 10)),
    (EMA_PULLBACK, {"STOP_LOSS_PIPS_EMA_PULLBACK": 14, "TAKE_PROFIT_PIPS_EMA_PULLBACK": 41}, (14, 41, 10)),
    (SLOW_GRIND, {"STOP_LOSS_PIPS_SLOW_GRIND": 17, "TAKE_PROFIT_PIPS_SLOW_GRIND": 26, "SIZE_GBP_PER_PIP": 7}, (17, 26, 7)),
    (RANGE_TRADE, {"STOP_LOSS_PIPS": 13, "TAKE_PROFIT_PIPS": 90}, (13, 90, 10)),
    (DIRECT_MOVEMENT, {"STOP_LOSS_PIPS": 13, "TAKE_PROFIT_PIPS": 90, "SIZE_GBP_PER_PIP": 3}, (13, 90, 3)),
    (LEVEL_REVERSAL, {"TAKE_PROFIT_PIPS_LEVEL_REVERSAL": 33}, (None, 33, 10)),
])
def test_the_env_numbers_are_the_orders_stop_target_and_stake(pretend_switches, tmp_path, strategy, changes, want):
    lines = [x for x in pretend_switches.read_text().splitlines() if x.split("=")[0] not in changes]
    env = tmp_path / "other.env"
    env.write_text("\n".join(lines + [f"{k}={v}" for k, v in changes.items()]) + "\n")
    s = load_settings(switches_from=env).for_pair("GBPUSD")
    s = Over(s, switches={k: True for k in ("slow_grind", "ema_pullback", "range_trade", "level_reversal")},
             orders={"folder": tmp_path / "orders"}, safety={"folder": tmp_path / "safety"})
    sender, ig, *_ = make(s)
    r = sender.place(idea(strategy))
    assert r.what == "opened", r
    ((_, _, _, sent, *_),) = ig.orders_sent()
    stop, target, stake = want
    assert D(str(sent["size"])) == stake, r
    assert stop is None or D(str(sent["stopDistance"])) == stop
    assert D(str(sent["limitDistance"])) == target
