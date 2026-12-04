"""Hand-checkable synthetic test of the TD rules."""
from datetime import datetime, timedelta, timezone
from td_core import td
t0 = datetime(2025, 1, 6, tzinfo=timezone.utc)
# 6 rising closes (so a flip is possible), then 14 steadily falling closes, then flat
cl = [100, 101, 102, 103, 104, 105, 106] + [105 - 2 * k for k in range(24)] + [60, 70, 80, 90, 100, 110]
B = [dict(t=t0 + timedelta(hours=k), known=t0 + timedelta(hours=k + 1), o=c, h=c + 0.5, l=c - 0.5, c=c) for k, c in enumerate(cl)]
for e in td(B): print(e["kind"], e["side"], "bar", e["i"], "start", e["start_i"], "X", e["X"], "perf", e["perfected"])
