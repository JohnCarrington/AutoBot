"""When did the TD Sequential countdowns and Combo counts seen at 06:13 on 4 Dec complete? (candles to 06:13 only)"""
import bisect
from datetime import datetime, timezone, timedelta
from tm import *
M = Market(until=datetime(2026, 12, 4, 6, 13, tzinfo=timezone.utc))
t = M.N - 1
for name, B in (("1h", M.h1), ("4h", M.h4)):
    k = M.last_closed(B, t)
    for kk in range(k - 60, k + 1):
        s = td_state(B, kk)
        p = td_state(B, kk - 1)
        for key in ("seq", "combo"):
            if s[key]["buy"] != p[key]["buy"] and s[key]["buy"] in (9, 13) or (key == "seq" and s["seq_done"]["buy"] == kk):
                print(name, key, "buy countdown", s[key]["buy"], "at bar", datetime.fromtimestamp(B["ep"][kk], timezone.utc).strftime("%a %d %H:%M"),
                      "close", B["c"][kk])
        if s["last9"]["buy"] == kk:
            print(name, "buy SETUP 9 completed at", datetime.fromtimestamp(B["ep"][kk], timezone.utc).strftime("%a %d %H:%M"), "close", B["c"][kk])
    s = td_state(B, k)
    print(name, "state at 06:13:", s["setup"], s["seq"], s["combo"], "\n")
for name, B in (("1h", M.h1), ("4h", M.h4)):
    k = M.last_closed(B, t); s = td_state(B, k, n=600)
    d = s["seq_done"]["buy"]
    print(name, "Sequential buy countdown 13 completed at", datetime.fromtimestamp(B["ep"][d], timezone.utc).strftime("%a %d %b %H:%M") if d else None,
          "close", B["c"][d] if d else None)
