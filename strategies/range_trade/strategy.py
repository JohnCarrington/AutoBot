"""Range trade (design 3.4). Its ideas are the triggers of the strategies' own
rejection watcher (rejection/watch.py, design_only=True), which has only the
rules written in 3.4: one candle pierces the upper Bollinger band; the next
candle is a red rejection candle; the sell opens as soon as price, during the
candle after that, goes below the rejection candle's low; cancelled if price
goes above its high first; spread spikes ignored as for the bounce. A buy is
the mirror image at the lower band. "Half the trade closes when price reaches
the other band" is for the trade manager; since 11 November 2026 the code closes
100% there (range_trade.close_percent_at_opposite_band; trade_manager/manager.py).
Choices section 3.4 does not make (listed for the owner): every pierce starts
its own setup; a candle going both past the trigger and the cancel price counts
as a trigger only if it opened past the trigger price. Ideas only.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from analyser.states import switch_on
from prices.model import plain
from strategies.common import BUY, RANGE_TRADE, SELL, Candidate


def from_rejection(watcher: Any, events: list, version: str, strategy: str, setup_side: str | None = None) -> list[Candidate]:
    """A candidate for each trigger of this version of the strategies' rejection watcher, with every step of its
    setup as the reason (the reversal/piercing size recorded, never a filter). `setup_side` (PMA_VALIDATION_RANGE_TRADE
    on: the chart price side): the context carries "setup_known_utc", the end of the setup's piercing candle (when the
    setup became known), and "setup_origin", that candle's extreme beyond the band (a sell: its high; a buy: its low),
    for the PMA validation's own-movement scenario; off (None): the context exactly as before ({})."""
    out = []
    for e in events:
        if e.version != version or e.kind != "trigger":
            continue
        steps = [x.describe() for x in watcher.events if x.setup == e.setup and x.kind not in ("ignored",)]
        st = watcher.setups[e.setup - 1]
        if st.size and st.size.get("body_ratio") is not None:
            steps.append(f"recorded, not used: reversal/piercing candle body {st.size['body_ratio']:.2f}x, "
                         f"high-low {st.size.get('range_ratio') or 0:.2f}x")
        ctx = {}
        if setup_side and getattr(st, "pierce", None) is not None:
            x = "high" if e.direction == "sell" else "low"
            ctx = {"setup_known_utc": st.pierce.end, "setup_origin": getattr(st.pierce, f"{setup_side}_{x}")}
        out.append(Candidate(strategy, SELL if e.direction == "sell" else BUY, e.time, e.price, steps, ctx))
    return out


def candidates(watcher: Any, events: list, setup_side: str | None = None) -> list[Candidate]:
    return from_rejection(watcher, events, "range", RANGE_TRADE, setup_side)


# ---- The edge entry: range trading correction RT-2 (owner, 8 December 2026: RT-D2, RT-D4; design
# range_trading_corrections_design_20261208.md section 4) -------------------------------------------------------------

FIVE_MINUTES = timedelta(minutes=5)


def edge_entry(settings: Any, context: Any, candle: Any) -> list[Candidate]:
    """EDGE_ENTRY (off if left out; needs REGIME_ADMISSION): the range trade's second trigger. `context`: the Market
    Context of the candles finished before `candle` (the one forming, or just finished in a replay). When the regime is
    RANGING and its latest edge event is a confirmed rejection on the candle straight before `candle` (2 closes back
    beyond the rejection line), one idea in the rejection's direction (a buy after the bottom's, a sell after the
    top's) at `candle`'s open: once per edge test, because only the candle straight after the rejection has it; none
    after a gap. Its entry price is the open on the chart price, as for every strategy; its executable price (the
    offer for a buy, the bid for a sell) is carried in its context, and the band (A-2) is checked at it
    (strategies/common.py check). It opens at the candle's open and is never sent late (trading/engine.py). Every
    other check, its stop, take profit and exits are the range trade's own."""
    if not (switch_on(settings, "edge_entry") and switch_on(settings, "regime_admission")) or context is None:
        return []
    r = getattr(context, "regime", None)
    e = getattr(r, "last_edge", None)
    at = getattr(context, "candle_utc", None)
    if r is None or r.regime != "RANGING" or e is None or e.kind != "rejected" or at is None:
        return []
    if e.time_utc != at or candle.start != at + FIVE_MINUTES:
        return []
    buy = e.edge == "bottom"
    side = settings.chart.price
    entry = getattr(candle, f"{side}_open")
    executable = candle.buy_open if buy else candle.sell_open
    steps = [f"{e.time_utc:%a %d %b %H:%M} GMT  the regime confirmed a rejection at the range {e.edge} "
             f"{e.zone.text()} (test {e.test}): extreme {plain(e.extreme)}"
             + (f", confirming close {plain(e.close)}" if e.close is not None else ""),
             f"{candle.start:%a %d %b %H:%M} GMT  edge entry {'buy' if buy else 'sell'} at this candle's open: "
             f"{plain(entry)} on the chart price, executable {plain(executable)} ({'offer' if buy else 'bid'}); "
             f"once per edge test (RT-2, EDGE_ENTRY)"]
    ctx = {"edge_entry": True, "executable_price": executable, "edge": e.edge, "edge_test": e.test,
           "rejection_candle": e.time_utc.strftime("%Y-%m-%dT%H:%M:%SZ")}
    return [Candidate(RANGE_TRADE, BUY if buy else SELL, candle.start, entry, steps, ctx)]
