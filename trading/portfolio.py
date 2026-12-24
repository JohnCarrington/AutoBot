"""The portfolio's one risk decision (multi-currency specification sections 7 and 8; policy P: proposed, replay only).

decide() answers a proposal with a size and a reservation, or with every reason it may not go. The limits are on the whole
account: open positions and orders on their way count alike, no gain is used to pay for more risk, a buy and a sell never cancel
out, and a size is rounded down or refused, never up. Nothing here is a promise about the loss: a gap can go past a stop."""
from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import ROUND_FLOOR, Decimal
from typing import Any, Callable, Mapping
from zoneinfo import ZoneInfo

from trading.campaign import LONG, Position, Proposal

UK = ZoneInfo("Europe/London")
Z = Decimal(0)


@dataclass(frozen=True)
class Spec:
    """What the broker says of the instrument (ig/instruments.py). A missing number refuses the trade."""
    pair: str
    epic: str
    pip: Decimal                                # in the real price (0.0001, yen 0.01)
    points_per_pip: Decimal
    min_stake: Decimal | None                   # GBP a point
    stake_step: Decimal | None                  # None: not published; the smallest stake is the step
    min_stop_points: Decimal | None
    margin: Decimal | None                      # of the exposure
    currency: str = "GBP"

    def missing(self) -> list[str]:
        return [n for n in ("epic", "min_stake", "min_stop_points", "margin") if getattr(self, n) in (None, "")] + (
            [] if self.currency == "GBP" else ["a stake in GBP"])


@dataclass(frozen=True)
class Reservation:
    key: str
    pair: str
    side: str
    strategy: str
    size: Decimal                               # GBP a pip
    risk: Decimal                               # GBP, to the stop with the allowance
    base_gbp: Decimal                           # the exposure in each currency, in GBP
    margin: Decimal

    @property
    def currencies(self) -> tuple[str, str]:
        return self.pair[:3], self.pair[3:]


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reasons: tuple
    reservation: Reservation | None = None
    detail: Mapping | None = None


class Book:
    """Everything reserved or open, and the account's marks. One lock: two orders can never use the same room."""

    def __init__(self, profile: Any, specs: Mapping[str, Spec], equity: Decimal, gbp: Callable[[str], Decimal | None]):
        """`gbp(currency)`: what one unit of it is worth in GBP now, or None."""
        self.p, self.r, self.specs, self.gbp = profile, profile.risk, dict(specs), gbp
        self.held: dict[str, Reservation] = {}
        self.unknown: set[str] = set()          # broker positions or orders not accounted for: no new trade
        self.other_risk = self.other_margin = Z  # the account's positions that are not the bot's: counted, never touched
        self.start = self.high = self.equity = Decimal(equity)
        self.day: date | None = None
        self.day_start = Decimal(equity)
        self.day_stopped = False
        self.halted = ""                        # the drawdown limit was reached: only the owner starts it again
        self.lock = threading.RLock()

    # ---- the marks --------------------------------------------------------------------------------------------------------

    def mark(self, now: datetime, equity: Decimal) -> bool:
        """The account's equity now, open positions at the price that closes them. True when the drawdown limit is reached now."""
        with self.lock:
            d = now.astimezone(UK).date()
            if d != self.day:
                self.day, self.day_start, self.day_stopped = d, self.equity, False
            self.equity = Decimal(equity)
            self.high = max(self.high, self.equity)
            if self.day_start - self.equity >= self.r.daily_loss_halt_fraction * self.day_start:
                self.day_stopped = True
            if not self.halted and self.high - self.equity >= self.r.drawdown_halt_fraction * self.high:
                self.halted = f"the account is {100 * (self.high - self.equity) / self.high:.1f}% under its highest value"
                return True
            return False

    def resume(self, who: str) -> None:
        """Only by hand, after a drawdown stop."""
        if not who:
            raise ValueError("who allows it?")
        with self.lock:
            self.halted, self.high = "", self.equity

    # ---- the decision -------------------------------------------------------------------------------------------------------

    def size(self, spec: Spec, stop_points: Decimal, price: Decimal | None = None) -> tuple[Decimal | None, Decimal, str]:
        """(GBP a pip, its money risk, why not). The risk is a most, not an amount to reach: with a near stop, the trade is
        only as big as an empty account could hold in one currency. What other positions already use never makes it smaller:
        that refuses it (_limits)."""
        budget = self.r.per_trade_equity_fraction * self.equity
        pips = stop_points / spec.points_per_pip + self.r.slippage_allowance_pips
        step = (spec.stake_step or spec.min_stake) * spec.points_per_pip
        least = spec.min_stake * spec.points_per_pip
        want = budget / pips
        if price is not None:
            most = min(self.r.currency_gross_notional_multiple, self.r.gross_notional_multiple) * self.equity
            want = min(want, most * spec.points_per_pip / price)
        got = (want / step).to_integral_value(ROUND_FLOOR) * step
        if got < least:
            return None, budget, f"SIZE: £{budget:.2f} over {pips:.1f} pips is £{want:.3f} a pip; the smallest stake is £{least}"
        return got, got * pips, ""

    def exposure(self, spec: Spec, price: Decimal, size: Decimal) -> Decimal | None:
        """The position's size in GBP. A stake of S a pip on XY is S / pip units of Y for each 1 of the price, in GBP: a bet
        of S GBP a pip at price P is worth S * P / pip GBP whatever the currencies are."""
        return size * price / spec.points_per_pip

    def decide(self, prop: Proposal, entry: Decimal, spread: Decimal, atr: Decimal | None, now: datetime,
               quote_age: float | None) -> Decision:
        with self.lock:
            pair, r, why, spec = prop.signal.pair, self.r, [], self.specs.get(prop.signal.pair)
            if pair not in self.p.top.execution_allowlist:
                return Decision(False, (f"OBSERVATION_ONLY: {pair} is not on the profile's list",))
            if spec is None or spec.missing():
                return Decision(False, (f"METADATA: {pair}: {'nothing known' if spec is None else ', '.join(spec.missing())}",))
            if prop.id in self.held:
                return Decision(False, ("DUPLICATE: this signal already has an order",))
            if any(x.pair == pair for x in self.held.values()):
                why.append(f"PAIR_OWNED: {pair} already has a position or an order")
            if len(self.held) >= r.max_positions:
                why.append(f"POSITIONS: {len(self.held)} open or on their way")
            if self.unknown:
                why.append(f"UNRECONCILED: {', '.join(sorted(self.unknown))}")
            if self.halted:
                why.append(f"DRAWDOWN: {self.halted}")
            if self.day_stopped:
                why.append("DAILY_LOSS: no new trades until the next UK day")
            if quote_age is None or quote_age > float(r.quote_age_max_s):
                why.append(f"QUOTE_AGE: {quote_age if quote_age is None else round(quote_age, 1)} s")
            pips = spread / spec.points_per_pip
            cap = None if atr is None else min(r.spread_max_pips, r.spread_max_h1_atr_fraction * atr / spec.points_per_pip)
            if cap is None or pips > cap:
                why.append(f"SPREAD: {pips:.1f} pips" + (" and no ATR" if cap is None else f" is over {cap:.2f}"))
            stop_points = abs(entry - prop.stop)
            if stop_points < spec.min_stop_points or stop_points <= 0:
                why.append(f"MIN_STOP: {stop_points} points; the broker needs {spec.min_stop_points}")
                return Decision(False, tuple(why))
            size, risk, no = self.size(spec, stop_points, entry)
            detail = {"equity": str(self.equity), "risk_target_gbp": str(r.per_trade_equity_fraction * self.equity), "risk_gbp": str(risk), "stop_pips": str(stop_points / spec.points_per_pip),
                      "spread_pips": str(pips)}
            if size is None:
                return Decision(False, (*why, no), detail=detail)
            worth = self.exposure(spec, entry, size)
            res = Reservation(prop.id, pair, prop.side, prop.signal.strategy, size, risk, worth, worth * spec.margin)
            why += self._limits(res)
            detail |= {"size": str(size), "exposure_gbp": str(worth), "margin_gbp": str(res.margin)}
            if why:
                return Decision(False, tuple(why), detail=detail)
            self.held[res.key] = res
            return Decision(True, (), res, detail)

    def _limits(self, new: Reservation) -> list[str]:
        r, eq, out = self.r, self.equity, []
        for c in new.currencies:
            if self.gbp(c) is None:
                out.append(f"CONVERSION: {c} to GBP is not known")
        rows = [*self.held.values(), new]
        total = sum((x.risk for x in rows), self.other_risk)
        if total > r.total_stop_risk_fraction * eq:
            out.append(f"TOTAL_RISK: £{total:.2f} over £{r.total_stop_risk_fraction * eq:.2f}")
        for c in new.currencies:
            near = [x for x in rows if c in x.currencies]
            risk, worth = sum((x.risk for x in near), Z), sum((x.base_gbp for x in near), Z)
            if risk > r.per_currency_risk_fraction * eq:
                out.append(f"CURRENCY_RISK: {c} £{risk:.2f} over £{r.per_currency_risk_fraction * eq:.2f}")
            if worth > r.currency_gross_notional_multiple * eq:
                out.append(f"CURRENCY_EXPOSURE: {c} £{worth:.0f} over £{r.currency_gross_notional_multiple * eq:.0f}")
        gross = sum((x.base_gbp for x in rows), Z)
        if gross > r.gross_notional_multiple * eq:
            out.append(f"EXPOSURE: £{gross:.0f} over £{r.gross_notional_multiple * eq:.0f}")
        free = eq - self.other_margin - sum((x.margin for x in rows), Z)
        if free < r.min_free_margin_fraction * eq:
            out.append(f"MARGIN: £{free:.2f} would be free, £{r.min_free_margin_fraction * eq:.2f} needed")
        return out

    # ---- what the broker confirmed --------------------------------------------------------------------------------------------

    def release(self, key: str) -> None:
        with self.lock:
            self.held.pop(key, None)

    def confirmed(self, p: Position) -> str | None:
        """The filled position's real risk replaces the reservation's. A reason when the fill takes it over the trade's own limit."""
        with self.lock:
            spec, was = self.specs[p.pair], self.held.get(p.key)
            pips = max(Z, p.sign * (p.entry - p.stop)) / spec.points_per_pip + self.r.slippage_allowance_pips
            worth = self.exposure(spec, p.entry, p.size)
            self.held[p.key] = Reservation(p.key, p.pair, "buy" if p.sign > 0 else "sell", p.strategy, p.size, p.size * pips, worth,
                                           worth * spec.margin)
            if was is None:
                return None
            most = self.r.per_trade_equity_fraction * self.equity + p.size * self.r.adverse_trigger_slippage_max_pips
            return f"the fill's risk £{p.size * pips:.2f} is over £{most:.2f}" if p.size * pips > most else None


# ---- the clock ------------------------------------------------------------------------------------------------------------------------------


class Session:
    """When a new trade may open and when a held one must be closed (sections 6.1 and 6.2)."""

    def __init__(self, profile: Any, close_at: Callable[[datetime], datetime | None], news: Callable[[str, datetime], list | None]):
        """`close_at(t)`: when the broker's week next closes. `news(pair, t)`: the big releases of the pair near t as
        (release, name), or None when the calendar is not known then."""
        self.p, self.s, self.close_at, self.news = profile, profile.session, close_at, news

    def friday_flat(self, t: datetime) -> datetime:
        """The earlier of 20:30 UK on the trading week's last day and half an hour before the broker's close."""
        end = self.close_at(t)
        half = end - timedelta(minutes=self.s.friday_before_broker_close_minutes)
        lt = end.astimezone(UK)
        return min(half, datetime.combine(lt.date(), time(20, 30), UK).astimezone(end.tzinfo))

    def entry(self, strategy: str, pair: str, t: datetime) -> list[str]:
        lt, out = t.astimezone(UK), []
        if lt.weekday() >= 5 or not self.s.new_trades_from <= lt.time() < self.s.new_trades_until:
            out.append(f"HOURS: {lt:%a %H:%M} UK")
        if strategy == LONG and self.p.campaign.hold_weekend is False or strategy != LONG:
            flat = self.friday_flat(t)
            if t >= flat - timedelta(minutes=30):
                out.append(f"WEEKEND: the last half hour before {flat.astimezone(UK):%a %H:%M} UK")
        rel = self.news(pair, t)
        if rel is None:
            out.append("NEWS_UNKNOWN: the calendar is not known")
        else:
            a, b = timedelta(minutes=self.s.news_before_minutes), timedelta(minutes=self.s.news_after_minutes)
            hit = [n for at, n in rel if at - a <= t < at + b]
            if hit:
                out.append(f"NEWS: {hit[0]}")
        return out

    def must_close(self, strategy: str, pair: str, opened: datetime, t: datetime) -> tuple[str, str] | None:
        """(code, why) when the clock ends the position now."""
        long_, c = strategy == LONG, self.p.campaign
        if not (long_ and c.hold_weekend) and t >= self.friday_flat(opened):
            return "WEEKEND", "flat before the weekend"
        if not long_ or not c.hold_overnight:
            lt = opened.astimezone(UK)
            end = datetime.combine(lt.date(), time(20, 30), UK)
            if t >= end:
                return "END_OF_DAY", "20:30 UK"
        if long_ and c.news_policy == "HOLD":
            return None
        rel = self.news(pair, t)
        for at, n in rel or ():
            if at - timedelta(minutes=self.s.news_before_minutes) <= t < at and opened < at:
                return "NEWS", n
        return None
