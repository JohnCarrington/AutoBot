"""The owner's Bollinger extreme exception for STP zone entry (owner, 14 December 2026: "the only additional strategic
assessment": a BUY at the upper Bollinger extreme, a SELL at the lower one, where momentum and RSI should establish
whether continuation remains credible or exhaustion is evident). PROPOSED FOR APPROVAL, behind its own switch
STP_ZONE_ENTRY_BOLLINGER_EXCEPTION (off if left out: nothing is refused here, exactly as f5a12c8).
trading/stp_zone_entry.py calls extreme_exception() for every entry it is about to send, after STP's own checks and
before the safety rules; a non-empty answer is a temporary refusal, recorded with its reason and reassessed on the next
tick (the visit is not used up).

THE REASONING IT RECOVERS. STP's own approved exhaustion recipe (STP's assess module, condition EXHAUSTION; decision
register of 17 November 2026): a move is exhausted when it makes a new extreme while MOMENTUM DOES NOT CONFIRM it (the
MACD histogram moving towards zero for STP's macd_weakening_candles setting (3) candles in a row while still on the move's
side) AND at least one of: RSI 3 back inside its line after being beyond it in the move; a close back inside the
Bollinger band after a close beyond it in the move. CONTINUATION is the opposite reading (the histogram still growing on
the move's side). Johnny's rule of 21 October 2026 (entry filters rule 3) reads "tiring" from the same MACD 35/45/30
histogram. The exception applies that recipe, unchanged in form, to the move the entry would join, on the chart the
entry is made from (5 minutes), at the band the owner names.

THE RULE (every number an existing approved setting; no number of its own):
  1. AT THE EXTREME: the chart price ([chart] price, the bid) at the tick at or above the UPPER band for a BUY, at or
     below the LOWER band for a SELL; the band ([indicators] bollinger_periods 20, bollinger_std_devs 2) of the last
     FINISHED 5-minute candle. Anywhere else: no exception, the zone decides.
  1b. A NEW EXTREME (STP's recipe requires it; owner, 14 December 2026, review of 1d11b1f): the move's extreme, this
     tick included, beyond the previous confirmed swing of its kind, as STP measures it (stp.authorise.new_extreme):
     the impulse from the last confirmed opposite HOURLY swing, its extreme against the last confirmed hourly swing of
     its kind before it, on the hourly swings' existing rule ([levels] turning_*; no 5-minute swing rule is approved,
     so none is invented). Being at the band is not by itself a new extreme. Swings not known: no new extreme, no
     exception.
  2. THE MOVE: the finished 5-minute candles since the last one that closed on the other side of the middle band
     (below it for a BUY, above it for a SELL), up to and including the last finished candle.
  3. MOMENTUM NOT CONFIRMING: the 5-minute MACD ([indicators] 35/45/30) histogram moving towards zero for
     STP's macd_weakening_candles setting (3) finished candles in a row and still on the move's side of zero (above zero
     for a BUY, below for a SELL). STP's own rule, unchanged.
  4. RSI OR BAND TURNING BACK, at least one: RSI 3 ([indicators] rsi_periods) above rsi_upper_line (70) at an earlier
     candle of the move and at or below it at the last finished candle (a SELL: below rsi_lower_line 30, then at or
     above it); or a close above the upper band at an earlier candle of the move and the last finished close at or below
     the upper band (a SELL: the mirror at the lower band).
  5. EXHAUSTION EVIDENT = 1 and 1b and 3 and 4: no entry on this tick (a temporary refusal). Otherwise CONTINUATION CREDIBLE
     (or no extreme): enter.
  Indicators not warmed up ([indicators] warm_up_seed_weight_percent) or no finished candles: not checked, the entry
  proceeds (as the entry filters do).

Evidence (autobot_reports stp_entry_location_20261213 sections 3 and 4, phase6_exhaustion_reversal_design_20261208
section 2): adverse-extreme entries were 0-8% of STP trades; no momentum or RSI measure separated winners from losers
outside the sample it was chosen on (AUC about 0.5); predictive exhaustion has no validated method (P6-D3). The owner
decides whether to activate it; the live demo is the judge."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from analyser.indicators import last_candles
from prices.indicators import bollinger, macd, needs_macd, needs_rsi, rsi
from stp.authorise import macd_weakening_candles, new_extreme


def switched_on(settings: Any) -> bool:
    return bool(getattr(getattr(settings, "switches", None), "stp_zone_entry_bollinger_exception", False))


_cache: dict[tuple, dict] = {}


def reading(settings: Any, store: Any, now: datetime) -> dict | None:
    """The 5-minute bands, MACD and RSI up to the last candle finished by `now`, or None (no candles)."""
    ind, side = settings.indicators, settings.chart.price
    cs = last_candles(store, "5m", now, int(ind.history_candles))
    if not cs:
        return None
    key = (id(store), cs[-1].start, len(cs))
    got = _cache.get(key)
    if got is None:
        pct = ind.warm_up_seed_weight_percent
        need = max(needs_macd(ind.macd_fast_periods, ind.macd_slow_periods, ind.macd_signal_periods, pct),
                   needs_rsi(ind.rsi_periods, pct), ind.bollinger_periods)
        got = {"candles": cs, "ready": len(cs) >= need, "need": need,
               "bands": bollinger(cs, side, ind.bollinger_periods, ind.bollinger_std_devs),
               "macd": macd(cs, side, ind.macd_fast_periods, ind.macd_slow_periods, ind.macd_signal_periods),
               "rsi": rsi(cs, side, ind.rsi_periods)}
        if len(_cache) > 64:
            _cache.clear()
        _cache[key] = got
    return got


def assess(settings: Any, store: Any, direction: str, chart_price: Decimal, now: datetime) -> dict:
    """The exception's full reading: {"extreme": bool | None, "exhausted": bool, "why": str}."""
    buy = direction == "buy"
    r = reading(settings, store, now)
    if r is None or not r["ready"]:
        return {"extreme": None, "exhausted": False, "why": "5-minute indicators not warmed up: not checked"}
    cs, bands, m, rs = r["candles"], r["bands"], r["macd"], r["rsi"]
    side = settings.chart.price
    last = cs[-1]
    band = bands.get(last.start)
    if band is None:
        return {"extreme": None, "exhausted": False, "why": "no Bollinger band at the last finished candle: not checked"}
    edge = band.upper if buy else band.lower
    if not (chart_price >= edge if buy else chart_price <= edge):
        return {"extreme": False, "exhausted": False,
                "why": f"chart price {chart_price} {'below the upper' if buy else 'above the lower'} band {edge}"}

    def close(c: Any) -> Decimal:
        return getattr(c, f"{side}_close")

    move: list = []
    for c in reversed(cs):
        b = bands.get(c.start)
        if b is not None and ((close(c) < b.middle) if buy else (close(c) > b.middle)):
            break
        move.append(c)
    move.reverse()
    n = macd_weakening_candles(settings)
    hist = [m[c.start].histogram for c in cs[-(n + 1):] if c.start in m]
    toward = len(hist) == n + 1 and all((hist[-k] < hist[-k - 1]) if buy else (hist[-k] > hist[-k - 1])
                                        for k in range(1, n + 1))
    fading = toward and (hist[-1] > 0 if buy else hist[-1] < 0)
    up, lo = Decimal(str(settings.indicators.rsi_upper_line)), Decimal(str(settings.indicators.rsi_lower_line))
    earlier = move[:-1]
    rsi_move = [rs[c.start] for c in earlier if c.start in rs]
    rsi_now = rs.get(last.start)
    rsi_back = rsi_now is not None and bool(rsi_move) and (
        (any(x > up for x in rsi_move) and rsi_now <= up) if buy else (any(x < lo for x in rsi_move) and rsi_now >= lo))
    beyond = [c for c in earlier if c.start in bands
              and ((close(c) > bands[c.start].upper) if buy else (close(c) < bands[c.start].lower))]
    band_back = bool(beyond) and ((close(last) <= band.upper) if buy else (close(last) >= band.lower))
    newx, newx_why = new_extreme(settings, store, buy, chart_price, now)
    exhausted = bool(newx) and fading and (rsi_back or band_back)
    q = Decimal("0.01")
    why = (f"{'BUY at the upper' if buy else 'SELL at the lower'} Bollinger extreme (chart {chart_price}, band {edge}); "
           f"{newx_why}; move {len(move)} candles; histogram {', '.join(str(x.quantize(q)) for x in hist)} "
           f"{'towards zero' if fading else 'not fading'}; RSI 3 "
           f"{rsi_now.quantize(Decimal('0.1')) if rsi_now is not None else 'n/a'}"
           f"{' back inside its line' if rsi_back else ''}{'; close back inside the band' if band_back else ''}: "
           f"{'EXHAUSTION EVIDENT' if exhausted else 'continuation credible'}")
    return {"extreme": True, "new_extreme": newx, "exhausted": exhausted, "why": why}


def extreme_exception(settings: Any, store: Any, direction: str, tick: Any, now: datetime) -> str | None:
    """Why this entry must wait at a Bollinger extreme, or None. Off (the default): always None."""
    if not switched_on(settings):
        return None
    chart = tick.sell if str(settings.chart.price) == "sell" else tick.buy
    a = assess(settings, store, direction, Decimal(str(chart)), now)
    return a["why"] if a["exhausted"] else None
