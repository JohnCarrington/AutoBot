"""Hourly momentum through 3-4 Dec with the bot's own indicator code (prices/indicators.py): MACD 35/45/30, RSI 3,
Bollinger 20/2 on finished hourly candles (sell price). Shows rule 3's 'tiring' test and STP's EXHAUSTION recipe
applied to the hourly chart. Read-only."""
import sys
from decimal import Decimal as D
sys.path.insert(0, "/opt/autobot")
from prices.model import Candle
from prices import indicators as I
from load import *
c5 = five()
hb = agg(c5, H1)
C = [Candle("1h", b["t"], b["t"] + timedelta(hours=1), *[D(str(b[k])) for k in "ohlc"], *[D(str(b[k])) for k in "ohlc"]) for b in hb]
side = "sell"
mac = I.macd(C, side, 35, 45, 30); rs = I.rsi(C, side, 3); bb = I.bollinger(C, side, 20, 2)
# hourly swing lows (2 each side), as rule 1 / planner hourly swings
lows = [i for i in range(2, len(hb) - 2) if all(hb[i]["l"] < hb[j]["l"] for j in (i-2, i-1, i+1, i+2))]
for i, b in enumerate(hb):
    if b["t"] < P("2026-12-03T20:00:00Z") or b["t"] >= P("2026-12-04T15:00:00Z"): continue
    m = mac.get(C[i].start); mp = mac.get(C[i-1].start); r = rs.get(C[i].start); band = bb.get(C[i].start)
    tiring = m.histogram < 0 and m.histogram > mp.histogram
    rising3 = all(mac[C[k].start].histogram > mac[C[k-1].start].histogram and mac[C[k].start].histogram < 0 for k in range(i-2, i+1))
    prev_sw = [k for k in lows if k + 2 <= i - 1]           # swing low known before this bar
    pl = hb[prev_sw[-1]]["l"] if prev_sw else None
    newlow = pl is not None and min(x["l"] for x in hb[prev_sw[-1]+1:i+1]) < pl
    # MACD line at the new extreme vs at the previous swing low
    ext_i = min(range(prev_sw[-1]+1, i+1), key=lambda k: hb[k]["l"]) if prev_sw else i
    div = prev_sw and mac[C[ext_i].start].line > mac[C[prev_sw[-1]].start].line
    rsis = [rs[C[k].start] for k in range(max(0, i-6), i)]
    rsi_back = any(x < 30 for x in rsis) and r >= 30
    band_back = any(hb[k]["c"] < float(bb[C[k].start].lower) for k in range(max(0, i-6), i) if C[k].start in bb) and b["c"] >= float(band.lower)
    exh = newlow and (rising3 or div) and (rsi_back or band_back)
    print(f"{b['t']:%d %H:%M} c{b['c']:.1f} l{b['l']:.1f} hist {float(m.histogram):+6.2f} line {float(m.line):+6.2f} {'TIRING' if tiring else '      '} "
          f"RSI3 {float(r):5.1f} lowBB {float(band.lower):.1f} | prev swing low {pl} newlow {newlow} div {bool(div)} rsiback {rsi_back} bandback {band_back} => {'EXHAUSTION(1h)' if exh else ''}")
