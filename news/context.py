"""News context for the shared prospective-movement record (roadmap 7.7; owner 20 December 2026, F-16 approved:
"news and risk/reward enter the decision sequence as context", record level only).

CONTEXT ONLY. Nothing here authorises, refuses, delays, sizes or manages a trade, and nothing here is read by the
safety rules, the trade manager, STP's recommendation logic or any strategy's decision. The existing no-trading
windows (news.calendar.no_new_trades / close_open_trades, strategies.common.may_open / big_news_at / big_news_day),
the day news direction (trade_manager.manager.day_news_direction: rule 9 (b) and the big-news / trend-day take
profit) and the news table are only READ here, never changed. No direction rule, threshold or window is added:

  * tier (big / medium / small), the big-release windows, each big release's expected direction (forecast against
    previous, news.lower_is_better) and the per-time direction (the news table's [[headline]] order) are the
    existing functions of news/calendar.py and news/table.py, called unchanged;
  * the ACTUAL FIGURE's surprise is the SAME existing rule, news.calendar.expected_direction, applied to the actual
    against the forecast (and, separately, against the previous figure); the per-time surprise is the same
    news.calendar.time_direction (headline order) over those surprises;
  * the PRICE REACTION is raw observed facts only (reference price, change, extremes, with times) over the existing
    window lengths news.big_news_no_new_trades_before_minutes / _after_minutes, then up to the next big release's
    window or hours.close_all_trades_at (UK), whichever is first. Its assessment (progression, failed extension,
    reclaim, reversal, consolidation, resumption against structural references) belongs to the PMA (pma/), not here.

Four labelled parts, never merged into one bias:
  FORECAST        what was scheduled and expected (tier, previous, forecast, expected direction, headline decision,
                  safety window), as known at `as_of`;
  ACTUAL FIGURE   the published result, only once AutoBot could have had it (see "Availability"), and its surprise;
  PRICE REACTION  raw observed price facts after the release, only price data before `as_of`;
  AGREEMENT       whether forecast, surprise and reaction agree, disagree or are unresolved, pair by pair.
Unknown is "unresolved" or "unavailable: <why>": never an invented direction, never a refusal.

Availability (point in time). The calendar copy (news/finnhub.py) keeps ONE snapshot per release: the latest fetched
estimate, previous and actual, with no time of receipt. So:
  * a release is known from the first successful fetch whose range (fetch date - news.fetch_days_back to
    + news.fetch_days_ahead) covers its date; an actual is known no earlier than the first successful fetch at or after
    the release time (the "earliest knowable" time; the provider may have added it later still). The fetch times come
    from the caller (`fetches`: the price service's own log of "Economic calendar fetched"); without them the release
    time is used and every record says "receipt time not recorded";
  * the forecast and previous are the LAST fetched values: whether they equal the values known before the release is
    not recorded ("forecast_point_in_time": "not verified");
  * a revision is reported only as a fact the copy itself shows: the next release of the same name carries a
    previous figure different from this actual (known once that next release was fetched).
A missing actual is never inferred from price.

Interface (the shared prospective-movement record, roadmap 7.3/7.7, and the PMA). NewsContext.record_field() is the
one field the record carries, keyed so the parts stay apart: news_forecast (FORECAST, per release), news_actual
(ACTUAL FIGURE), news_observed_reaction (PRICE REACTION raw facts), news_agreement (pair by pair), plus the live day
news direction for display. The record's producer (the planner) calls news_context(settings, read_store(settings),
as_of=<the record's known_at>, start, end=<the record's horizon>) and attaches the field; the planner's own decisions
never read it. The PMA keeps its own evidence trace: when a scenario's window contains a release (release_utc in the
forecast part), the PMA's verdict on the scenario is the assessment of the response; news_observed_reaction stays raw
facts so that nothing here duplicates or overrides the PMA. For the record built by planner/prospective.py
(schema "prospective-movement/1"), record_news_entries() gives immutable NewsActual entries (kind "actual": actual,
availability time, surprise, revision, absent) to sit beside its NewsForecast entries (kind "forecast") in `news`;
they carry no price reaction (the PMA's pma.evidence.response owns the observed response).

Native AutoBot module: imports news.calendar, news.table and trade_manager.manager only (plus the standard library).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any, Callable, Iterable
from zoneinfo import ZoneInfo

from news.calendar import (BIG, IN_LINE, NO_DIRECTION, NewsWindow, _num, _t, big_news_windows, currency_of,
                           expected_direction, table, time_direction, time_directions)
from news.table import TABLE_PATH, classify, headline_rank, load_headline

UTC = timezone.utc
SCHEMA = "news-context/1"
FORECAST, ACTUAL_FIGURE, PRICE_REACTION, AGREEMENT = "FORECAST", "ACTUAL FIGURE", "PRICE REACTION", "AGREEMENT"
UP, DOWN = "up", "down"
UNCHANGED = "unchanged"
AGREE, DISAGREE, UNRESOLVED = "agree", "disagree", "unresolved"
NOT_RELEASED = "not yet released"
RECEIPT_NOT_RECORDED = "receipt time not recorded: the release time is the earliest bound"


# ---- the four parts ------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Forecast:
    """FORECAST: the scheduled release as known at as_of. direction/why are news.calendar.expected_direction's (big
    releases only: the approved design gives an expected direction to big releases only)."""
    label: str
    release_id: str
    release_utc: datetime
    country: str
    currency: str
    event: str
    tier: str                         # big / medium (news table)
    tier_rule: str
    provider_impact: Any
    previous: Any
    forecast: Any
    figures: str                      # "forecast and previous" / "unavailable: no forecast" / ...
    forecast_point_in_time: str
    known_from_utc: datetime | None   # first fetch that could have carried it (None: not recorded)
    direction: str                    # up / down / in line / no direction / "not assessed: ..."
    why: str
    headline_rank: tuple[int, str]
    time_direction: str               # the per-time decision (headline order), big releases only
    time_why: str
    time_deciding: tuple[str, ...]
    no_new_trades_from: datetime | None
    no_new_trades_until: datetime | None
    close_open_trades_at: datetime | None


@dataclass(frozen=True)
class Actual:
    """ACTUAL FIGURE: the published result, from the time AutoBot could have had it."""
    label: str
    release_id: str
    status: str                       # not yet released / not yet received / available / missing in the calendar copy
    actual: Any
    earliest_knowable_utc: datetime | None
    knowable_basis: str
    surprise: str                     # expected_direction(actual vs forecast), or unresolved / unavailable
    surprise_why: str
    vs_previous: str                  # expected_direction(actual vs previous)
    vs_previous_why: str
    time_surprise: str                # time_direction over the surprises of every big release at that time
    time_surprise_why: str
    revision: str                     # "none shown" / "revised to X (previous of the release at ...)" / unknown


@dataclass(frozen=True)
class Leg:
    """One window of observed price (chart side), raw facts only."""
    start: datetime
    end: datetime                     # the window's end (or as_of if earlier)
    complete: bool
    open_price: Decimal | None
    close_price: Decimal | None
    change_pips: Decimal | None
    direction: str                    # up / down / unchanged / unavailable
    high: Decimal | None
    high_utc: datetime | None
    low: Decimal | None
    low_utc: datetime | None


@dataclass(frozen=True)
class Reaction:
    """PRICE REACTION: raw observed facts; the PMA owns any assessment of them."""
    label: str
    release_id: str
    source: str                       # ticks / M5 candles (no ticks) / unavailable: ...
    before: Leg | None                # [release - before_minutes, release)
    first: Leg | None                 # [release, release + after_minutes)
    later: Leg | None                 # [release + after_minutes, next big window or UK close)
    note: str


@dataclass(frozen=True)
class Agreement:
    label: str
    forecast_vs_surprise: str
    forecast_vs_first: str
    surprise_vs_first: str
    first_vs_later: str


@dataclass(frozen=True)
class ReleaseContext:
    forecast: Forecast
    actual: Actual
    reaction: Reaction
    agreement: Agreement


@dataclass(frozen=True)
class NewsContext:
    """The news context at as_of for [start, end). Immutable; context only (no authorisation field exists)."""
    schema: str
    as_of: datetime
    pair: str
    start: datetime
    end: datetime
    calendar: str                     # available / calendar unavailable: ...
    day_news_direction: str | None    # the LIVE value (rule 9 (b), the news-day TP), read unchanged
    releases: tuple[ReleaseContext, ...]
    small_releases: int
    notes: tuple[str, ...] = field(default=())

    def record_field(self) -> dict:
        """The field carried by the shared prospective-movement record: the forecast and the observed reaction kept
        in separate keys, never one bias."""
        return {"schema": self.schema, "as_of": _iso(self.as_of), "pair": self.pair, "calendar": self.calendar,
                "day_news_direction_live": self.day_news_direction,
                "news_forecast": [as_dict(r.forecast) for r in self.releases],
                "news_actual": [as_dict(r.actual) for r in self.releases],
                "news_observed_reaction": [as_dict(r.reaction) for r in self.releases],
                "news_agreement": [dict(as_dict(r.agreement), release_id=r.forecast.release_id) for r in self.releases],
                "small_releases": self.small_releases, "notes": list(self.notes)}


@dataclass(frozen=True)
class NewsActual:
    """One big release's ACTUAL side, for the prospective-movement record's `news` tuple (planner/prospective.py),
    carried beside the planner's NewsForecast entries (kind "forecast"); this entry is kind "actual". Plain strings
    only, so the record stays immutable and serialisable. The observed price response is NOT here: it is the PMA's
    (pma.evidence.response). `absent` says why there is no actual at as_of (None when there is one)."""
    release_utc: str                  # same form as NewsForecast.release_utc (isoformat, +00:00)
    event: str
    currency: str
    forecast: str | None              # the forecast the surprise is measured against (last fetched value)
    actual: str | None
    available_utc: str | None         # earliest time AutoBot could have had it (first fetch at or after release)
    availability: str                 # how available_utc was found, or why it is only a bound
    surprise: str                     # actual vs forecast, existing rule; unresolved when absent
    surprise_reason: str
    time_surprise: str                # headline precedence over the surprises at that release time
    revision: str
    absent: str | None
    kind: str = "actual"


def record_news_entries(ctx: "NewsContext") -> tuple:
    """NewsActual entries for the big releases in a NewsContext, to extend a record's `news` tuple:
    record_news = news_forecasts(...) + record_news_entries(ctx). Reads the context; computes nothing new."""
    out = []
    for r in ctx.releases:
        f, a = r.forecast, r.actual
        if f.tier != BIG:
            continue
        out.append(NewsActual(f.release_utc.astimezone(UTC).isoformat(), f.event, f.currency,
                              None if f.forecast is None else str(f.forecast),
                              None if a.actual is None else str(a.actual), _iso(a.earliest_knowable_utc),
                              a.knowable_basis, a.surprise, a.surprise_why, a.time_surprise, a.revision,
                              None if a.actual is not None else a.status))
    return tuple(out)


# ---- helpers -------------------------------------------------------------------------------------------------------

def _iso(t: datetime | None) -> str | None:
    return None if t is None else t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def as_dict(x: Any) -> Any:
    if hasattr(x, "__dataclass_fields__"):
        return {k: as_dict(getattr(x, k)) for k in x.__dataclass_fields__}
    if isinstance(x, datetime):
        return _iso(x)
    if isinstance(x, Decimal):
        return str(x)
    if isinstance(x, (tuple, list)):
        return [as_dict(v) for v in x]
    return x


def release_id(e: dict) -> str:
    return f"{e['time_utc']}|{str(e.get('country') or '').upper()}|{e['event']}"


def _uk(settings: Any) -> ZoneInfo:
    tz = settings.hours.timezone
    return ZoneInfo(tz) if isinstance(tz, str) else tz


def uk_day(settings: Any, t: datetime) -> tuple[datetime, datetime]:
    """t's UK calendar day in UTC (as day_news_direction and big_news_day take it)."""
    uk = _uk(settings)
    d = t.astimezone(uk).date()
    return (datetime.combine(d, time(0), tzinfo=uk).astimezone(UTC),
            datetime.combine(d + timedelta(days=1), time(0), tzinfo=uk).astimezone(UTC))


def fetch_times(lines: Iterable[str]) -> list[datetime]:
    """Successful fetch times from the price service's "Economic calendar fetched" log lines (ISO UTC time first, or
    the tab-separated "time_utc / ok / message" form). Failed fetches are left out."""
    out = []
    for line in lines:
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split("\t") if "\t" in s else s.split(None, 1)
        if "\t" in s and (len(parts) < 2 or parts[1] != "ok"):
            continue
        if "\t" not in s and "NOT fetched" in s:
            continue
        ts = parts[0].replace("+00:00", "Z")
        out.append(datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC))
    return sorted(out)


def _first_fetch(fetches: list[datetime] | None, at_or_after: datetime) -> datetime | None:
    for f in fetches or ():
        if f >= at_or_after:
            return f
    return None


def _known_from(settings: Any, fetches: list[datetime] | None, release: datetime) -> datetime | None:
    """The first successful fetch whose range covers the release's date (news.fetch_days_back / _ahead)."""
    n = settings.news
    for f in fetches or ():
        d0 = (f - timedelta(days=n.fetch_days_back)).date()
        d1 = (f + timedelta(days=n.fetch_days_ahead)).date()
        if d0 <= release.date() <= d1:
            return f
    return None


def _covered(store: dict, d: date) -> bool:
    for c in store.get("covers", []):
        a, b = c.split("/")
        if date.fromisoformat(a) <= d <= date.fromisoformat(b):
            return True
    return False


def _figures(estimate: Any, prev: Any) -> str:
    e, p = _num(estimate), _num(prev)
    if e is not None and p is not None:
        return "forecast and previous"
    if e is None and p is None:
        return "unavailable: no forecast and no previous figure (speech, minutes or not provided)"
    return "unavailable: no forecast" if e is None else "unavailable: no previous figure"


def _agree(a: str, b: str, what_a: str, what_b: str) -> str:
    da, db = a in (UP, DOWN), b in (UP, DOWN)
    if da and db:
        return AGREE if a == b else DISAGREE
    missing = [f"{w}: {v}" for w, v, ok in ((what_a, a, da), (what_b, b, db)) if not ok]
    return f"{UNRESOLVED} ({'; '.join(missing)})"


def _pips(settings: Any, x: Decimal) -> Decimal:
    return (x / Decimal(settings.market.points_per_pip)).quantize(Decimal("0.1"))


# ---- price facts ---------------------------------------------------------------------------------------------------

class Prices:
    """Chart-side price facts from the tick log (prices.tick_log.TickLog-like: read(since, until) -> Tick) where it has
    ticks, else from the 5-minute candles (prices.store.CandleStore-like: read_range("5m", a, b)). Never infers the
    order of prices inside a candle: from candles, extremes carry the candle's start time and the window's price at
    an instant is the close of the last candle finished by then."""

    def __init__(self, settings: Any, ticks: Any = None, candles: Any = None):
        self.side = settings.chart.price
        self.ticks, self.candles = ticks, candles

    def _ticks(self, a: datetime, b: datetime) -> list[tuple[datetime, Decimal]]:
        if self.ticks is None or b <= a:
            return []
        return [(t.time, getattr(t, self.side)) for t in self.ticks.read(a, b)]

    def _bars(self, a: datetime, b: datetime) -> list:
        if self.candles is None or b <= a:
            return []
        return [c for c in self.candles.read_range("5m", a, b) if c.end <= b]

    def last_before(self, t: datetime, look: timedelta) -> tuple[datetime, Decimal, str] | None:
        tk = self._ticks(t - look, t)
        if tk:
            return tk[-1][0], tk[-1][1], "tick"
        bars = self._bars(t - look, t)
        if bars:
            c = bars[-1]
            return c.end, getattr(c, f"{self.side}_close"), "candle close"
        return None

    def leg(self, settings: Any, a: datetime, b: datetime, as_of: datetime, ref: Decimal | None,
            prefer_ticks: bool) -> tuple[Leg | None, str]:
        end = min(b, as_of)
        complete = b <= as_of
        if end <= a:
            return None, "not yet observable"
        tk = self._ticks(a, end) if prefer_ticks else []
        if tk:
            hi = max(tk, key=lambda r: (r[1], -r[0].timestamp()))
            lo = min(tk, key=lambda r: (r[1], r[0].timestamp()))
            close, src = tk[-1][1], "ticks"
            op = ref if ref is not None else tk[0][1]
        else:
            bars = self._bars(a, end)
            if not bars:
                return None, "unavailable: no ticks or candles recorded"
            hs = [(getattr(c, f"{self.side}_high"), c.start) for c in bars]
            ls_ = [(getattr(c, f"{self.side}_low"), c.start) for c in bars]
            h = max(hs, key=lambda r: (r[0], -r[1].timestamp()))
            lo_ = min(ls_, key=lambda r: (r[0], r[1].timestamp()))
            hi, lo = (h[1], h[0]), (lo_[1], lo_[0])
            close, src = getattr(bars[-1], f"{self.side}_close"), "M5 candles (no ticks)"
            op = ref if ref is not None else getattr(bars[0], f"{self.side}_open")
        ch = close - op
        d = UP if ch > 0 else DOWN if ch < 0 else UNCHANGED
        return Leg(a, end, complete, op, close, _pips(settings, ch), d, hi[1], hi[0], lo[1], lo[0]), src


# ---- the context ---------------------------------------------------------------------------------------------------

def _windows_by_id(settings: Any, pair: str, a: datetime, b: datetime, cal: list[dict]) -> dict:
    out = {}
    for w in big_news_windows(settings, pair, a, b, cal):
        out[(w.release_utc, w.event)] = w
    return out


def news_context(settings: Any, store: dict, as_of: datetime, start: datetime | None = None,
                 end: datetime | None = None, *, fetches: list[datetime] | None = None,
                 prices: Prices | None = None, pair: str | None = None) -> NewsContext:
    """The news context at `as_of` for releases in [start, end) (default: as_of's UK day, the day the live day news
    direction reads). `store`: the calendar copy as news.finnhub.read_store returns it. `fetches`: successful fetch
    times (fetch_times()); None means receipt times are not recorded. `prices`: a Prices, or None (no price facts).
    Uses only what was knowable at as_of; reads, never changes, the calendar list it is given."""
    pair = pair or settings.market.pair
    d0, d1 = uk_day(settings, as_of)
    start, end = start or d0, end or d1
    cal = list(store.get("events", []))
    notes: list[str] = []
    if fetches is None:
        notes.append("fetch times not given: " + RECEIPT_NOT_RECORDED)
    first_fetch = fetches[0] if fetches else None
    # Is the calendar available at as_of?
    if not cal:
        calendar = "calendar unavailable: the copy has no releases"
    elif fetches is not None and first_fetch is None:
        calendar = "calendar unavailable: no successful fetch recorded"
    elif not all(_covered(store, (start + timedelta(days=i)).date())
                 for i in range(max(1, (end - start).days))):
        calendar = "calendar unavailable: the copy does not cover these dates"
    else:
        calendar = "available"
        if fetches and first_fetch > as_of:
            calendar = ("available in the copy; fetch history starts " + _iso(first_fetch)
                        + ": availability at as_of not recorded")
        elif fetches:
            last = max(f for f in fetches if f <= as_of)
            age = as_of - last
            if age > timedelta(hours=settings.news.out_of_date_hours):
                calendar = (f"available but out of date at as_of: last fetch {_iso(last)} "
                            f"(news.out_of_date_hours {settings.news.out_of_date_hours})")
    try:
        from trade_manager.manager import day_news_direction
        dnd = day_news_direction(settings, pair, as_of, cal)
    except Exception as e:                                # noqa: BLE001  (context only)
        dnd = None
        notes.append(f"day news direction not worked out ({type(e).__name__})")
    if calendar.startswith("calendar unavailable"):
        return NewsContext(SCHEMA, as_of, pair, start, end, calendar, dnd, (), 0, tuple(notes))

    n = settings.news
    before = timedelta(minutes=n.big_news_no_new_trades_before_minutes)
    after = timedelta(minutes=n.big_news_no_new_trades_after_minutes)
    currencies = {pair[:3], pair[3:]}
    same_day: dict = {}
    for e in cal:
        same_day.setdefault((e["time_utc"][:10], currency_of(settings, e["country"])), []).append(e["event"])
    wins = _windows_by_id(settings, pair, start - timedelta(days=1), end + timedelta(days=1), cal)
    tdirs = {td.release_utc: td for td in time_directions(settings, pair, start, end, cal)}
    order = load_headline(TABLE_PATH)
    rows = table()
    big_times = sorted({w.release_utc for w in wins.values()})

    chosen, small = [], 0
    for e in cal:
        cur = currency_of(settings, e["country"])
        if cur not in currencies:
            continue
        t = _t(e["time_utc"])
        if not (start <= t < end):
            continue
        known = _known_from(settings, fetches, t) if fetches is not None else None
        if known is not None and known == first_fetch:
            known = None                                  # earlier fetches are not recorded: no time to give
        if known is not None and known > as_of:
            continue                                      # not yet in AutoBot's calendar at as_of
        m = classify(rows, settings, cur, e["event"], e.get("impact"), same_day[(e["time_utc"][:10], cur)])
        if m.tier == BIG or m.tier == "medium":
            chosen.append((e, cur, m, known))
        else:
            small += 1

    # The surprise of each big release whose actual is knowable: the per-time headline decision over them.
    out = []
    surprise_windows: dict = {}
    staged = []
    for e, cur, m, known in chosen:
        t = _t(e["time_utc"])
        w = wins.get((t, e["event"])) if m.tier == BIG else None
        est, prev, act = e.get("estimate"), e.get("prev"), e.get("actual")
        rid = release_id(e)
        if w is not None:
            d, why = w.direction, w.direction_reason
            td = tdirs.get(t)
            tdd, tdw, tddec = (td.direction, td.reason, td.deciding) if td else (NO_DIRECTION, "no time decision", ())
        else:
            d, why = (f"not assessed: {m.tier} tier",
                      "the approved design (section 2.4) gives an expected direction to big releases only")
            tdd, tdw, tddec = "not assessed", "medium releases do not enter the per-time decision", ()
        fc = Forecast(FORECAST, rid, t, e["country"], cur, e["event"], m.tier, m.rule, e.get("impact"), prev, est,
                      _figures(est, prev),
                      "not verified: the calendar copy keeps only the last fetched forecast and previous",
                      known, d, why, headline_rank(order, e["event"]), tdd, tdw, tuple(tddec),
                      w.no_new_trades_from if w else None, w.no_new_trades_until if w else None,
                      w.close_open_trades_at if w else None)
        # ACTUAL FIGURE
        if as_of < t:
            status, a_val, ek, basis = NOT_RELEASED, None, None, "scheduled after as_of"
        else:
            ek = _first_fetch(fetches, t) if fetches is not None else t
            basis = ("first successful fetch at or after the release (earliest bound; the provider may have added "
                     "the figure later)") if fetches is not None else RECEIPT_NOT_RECORDED
            if fetches is not None and (ek is None or (ek == first_fetch and first_fetch > t)):
                ek, basis = t, ("fetch history starts after this release (or has no fetch after it): "
                                + RECEIPT_NOT_RECORDED + "; point-in-time availability NOT supported")
            if _num(act) is None:
                status, a_val = "missing in the calendar copy (unavailable; not inferred from price)", None
            elif ek is None or ek > as_of:
                status, a_val = "released; not yet received by AutoBot at as_of", None
                ek, basis = None, "no successful fetch since the release at as_of"   # never reveal a later time
            else:
                status, a_val = "available", act
        if a_val is not None and w is not None:
            s, sw = expected_direction(settings, pair, cur, e["event"], a_val, est)
            if _num(est) is None:
                s, sw = UNRESOLVED, "unavailable: no forecast to compare the actual with"
            else:
                sw = sw.replace("forecast", "actual", 1).replace("previous", "forecast", 1)
            vp, vpw = expected_direction(settings, pair, cur, e["event"], a_val, prev)
            if _num(prev) is None:
                vp, vpw = UNRESOLVED, "unavailable: no previous figure"
            else:
                vpw = vpw.replace("forecast", "actual", 1)
            surprise_windows[(t, e["event"])] = replace(w, direction=s if s in (UP, DOWN, IN_LINE) else NO_DIRECTION,
                                                        direction_reason=sw)
        elif a_val is not None:
            s, sw, vp, vpw = (f"not assessed: {m.tier} tier", "big releases only (section 2.4)",
                              f"not assessed: {m.tier} tier", "big releases only (section 2.4)")
        else:
            s, sw, vp, vpw = UNRESOLVED, status, UNRESOLVED, status
        rev = _revision(settings, cal, e, a_val, as_of, fetches)
        staged.append((e, cur, m, w, fc, status, a_val, ek, basis, s, sw, vp, vpw, rev))

    # per-time surprise: only when every big release at that time has a knowable actual
    big_at: dict = {}
    for (t, ev), w in wins.items():
        if start <= t < end:
            big_at.setdefault(t, []).append(ev)
    time_surprise: dict = {}
    for t, evs in big_at.items():
        ws = [surprise_windows.get((t, ev)) for ev in evs]
        if all(ws):
            ts = time_direction(sorted(ws, key=lambda x: x.event))
            time_surprise[t] = (ts.direction, ts.reason)
        else:
            time_surprise[t] = (UNRESOLVED, "not every big release at this time has a received actual")

    for e, cur, m, w, fc, status, a_val, ek, basis, s, sw, vp, vpw, rev in staged:
        t = fc.release_utc
        tsd, tsw = time_surprise.get(t, ("not assessed", "medium releases do not enter the per-time decision")) \
            if w is not None else ("not assessed", "medium releases do not enter the per-time decision")
        ac = Actual(ACTUAL_FIGURE, fc.release_id, status, a_val, ek, basis, s, sw, vp, vpw, tsd, tsw, rev)
        rx = _reaction(settings, prices, fc, as_of, before, after, big_times, w is not None)
        first = rx.first.direction if rx.first else "unavailable"
        later = rx.later.direction if rx.later else "unavailable"
        fdir = fc.time_direction if w is not None else fc.direction
        sdir = tsd if w is not None else s
        ag = Agreement(AGREEMENT, _agree(fdir, sdir, "forecast", "surprise"),
                       _agree(fdir, first, "forecast", "first reaction"),
                       _agree(sdir, first, "surprise", "first reaction"),
                       _agree(first, later, "first reaction", "later reaction"))
        out.append(ReleaseContext(fc, ac, rx, ag))
    out.sort(key=lambda r: (r.forecast.release_utc, r.forecast.event))
    return NewsContext(SCHEMA, as_of, pair, start, end, calendar, dnd, tuple(out), small, tuple(notes))


def _revision(settings: Any, cal: list[dict], e: dict, actual: Any, as_of: datetime,
              fetches: list[datetime] | None) -> str:
    if actual is None:
        return "unknown: no actual"
    nxt = [x for x in cal if x["country"] == e["country"] and x["event"] == e["event"] and x["time_utc"] > e["time_utc"]]
    if not nxt:
        return "unknown: no later release of this name in the calendar copy"
    x = min(nxt, key=lambda r: r["time_utc"])
    tx = _t(x["time_utc"])
    known = _known_from(settings, fetches, tx) if fetches is not None else tx
    if known is None or known > as_of:
        return "unknown at as_of: the next release of this name was not yet fetched"
    p = _num(x.get("prev"))
    if p is None:
        return f"unknown: the next release ({x['time_utc']}) has no previous figure"
    if p == _num(actual):
        return f"none shown (the next release, {x['time_utc']}, carries the same previous figure)"
    return f"revised to {p} (previous figure of the next release, {x['time_utc']}; last fetched value)"


def _reaction(settings: Any, prices: Prices | None, fc: Forecast, as_of: datetime, before: timedelta,
              after: timedelta, big_times: list[datetime], big: bool) -> Reaction:
    t = fc.release_utc
    if prices is None:
        return Reaction(PRICE_REACTION, fc.release_id, "unavailable: no price data given", None, None, None, "")
    if as_of <= t:
        return Reaction(PRICE_REACTION, fc.release_id, "not yet observable (before the release)", None, None, None, "")
    uk = _uk(settings)
    close_uk = datetime.combine(t.astimezone(uk).date(), settings.hours.close_all_trades_at, tzinfo=uk).astimezone(UTC)
    nxt = [b - before for b in big_times if b > t]
    later_end = min([close_uk] + nxt)
    ref = prices.last_before(t, before)
    prefer = bool(prices._ticks(t, min(t + after, as_of)))
    bleg, _ = prices.leg(settings, t - before, t, as_of, None, prefer)
    first, src = prices.leg(settings, t, t + after, as_of, ref[1] if ref else None, prefer)
    later = None
    note = ("reference: last price before the release"
            + (f" ({ref[2]} at {_iso(ref[0])})" if ref else " not recorded; first observed price used"))
    if later_end > t + after:
        later, _ = prices.leg(settings, t + after, later_end, as_of, first.close_price if first else None, prefer)
        note += f"; later window ends {_iso(later_end)} (" + ("next big release window" if later_end < close_uk
                                                               else "hours.close_all_trades_at UK") + ")"
    else:
        note += "; no later window (next big release window or the UK close comes first)"
    if first is None and bleg is None:
        src = "unavailable: no ticks or candles recorded"
    return Reaction(PRICE_REACTION, fc.release_id, src, bleg, first, later, note)
