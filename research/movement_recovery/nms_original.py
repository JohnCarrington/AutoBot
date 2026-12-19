"""Baseline A: the ORIGINAL NMS demonstrated direction (host 161, 11 Sep to mid Oct 2026), re-implemented from the
recorded specification; the original code is not on this host. Research only.

Specification (autobot_reports/trend_v3_vs_nms_direction_disagreement_20260925.md:42,162-190;
nms_audit_for_new_bot_20261106.md:80-85, 701-707, 915-917):
  * completed M5 candles only, evaluated at each bar close; rolling buffer of the last 60 bars;
  * confirmed swings: NMS_DIRECTION_SWING_N = 3 bars each side; min_bars = 2N + 2 = 8;
  * classify_structure: HH+HL -> up, LH+LL -> down, anything else -> None (re-evaluated from scratch every bar);
  * CHoCH override (default on): the last 3 closes all beyond the latest confirmed swing high + 2 pips -> up
    (mirror for down). It overrides the structure reading.

Stated assumptions where the record is silent (README section 3 of the study):
  A1 swing comparisons strict (equal highs are not a swing; equal swings are neither higher nor lower);
  A2 classify_structure compares the last two confirmed highs and the last two confirmed lows in the buffer;
  A3 price basis: the chart side used by AutoBot (sell/bid);
  A4 CHoCH reference: the newest confirmed swing in the buffer at each close; CHoCH wins over structure;
  A5 no reset on a missing candle (the original buffer was a deque of received bars).
No hysteresis, no regime label, nothing from the later v3 / exhaustion / authority architecture.
"""
from __future__ import annotations

from collections import deque
from decimal import Decimal

SWING_N = 3
BUFFER = 60
CHOCH_BARS = 3
CHOCH_BUFFER_PIPS = Decimal(2)


class NMSOriginal:
    def __init__(self, ppp: Decimal, side: str = "sell"):
        self.ppp = Decimal(ppp)
        self.side = side
        self.bars: deque = deque(maxlen=BUFFER)

    def _h(self, c):
        return getattr(c, f"{self.side}_high")

    def _l(self, c):
        return getattr(c, f"{self.side}_low")

    def _c(self, c):
        return getattr(c, f"{self.side}_close")

    def advance(self, c) -> tuple[str, str]:
        """One finished 5-minute candle; returns (up / down / none, reason)."""
        self.bars.append(c)
        bs = list(self.bars)
        n = len(bs)
        if n < 2 * SWING_N + 2:
            return "none", "too few bars"
        highs, lows = [], []
        for i in range(SWING_N, n - SWING_N):          # needs N bars after it inside the buffer (asof = n-1)
            nb = bs[i - SWING_N:i] + bs[i + 1:i + 1 + SWING_N]
            if all(self._h(bs[i]) > self._h(b) for b in nb):
                highs.append(self._h(bs[i]))
            if all(self._l(bs[i]) < self._l(b) for b in nb):
                lows.append(self._l(bs[i]))
        buf = CHOCH_BUFFER_PIPS * self.ppp
        closes = [self._c(b) for b in bs[-CHOCH_BARS:]]
        if highs and all(x > highs[-1] + buf for x in closes):
            return "up", f"choch_up: {CHOCH_BARS} closes > swing high {highs[-1]} + 2"
        if lows and all(x < lows[-1] - buf for x in closes):
            return "down", f"choch_down: {CHOCH_BARS} closes < swing low {lows[-1]} - 2"
        if len(highs) >= 2 and len(lows) >= 2:
            h0, h1 = highs[-2:]
            l0, l1 = lows[-2:]
            if h1 > h0 and l1 > l0:
                return "up", "structure_bullish:hh_hl"
            if h1 < h0 and l1 < l0:
                return "down", "structure_bearish:lh_ll"
            return "none", "structure_neutral:mixed"
        return "none", "structure_neutral:insufficient"
