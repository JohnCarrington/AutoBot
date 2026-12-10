"""Enumerate every restriction in the backtesting framework.

For each item: location (file:line), rule, kind (strategy-parameter / technical-requirement /
unauthorised-restriction), and the remediation decision.

This is a pure-text inventory; no runtime behaviour. Values are read from the source
to avoid silent drift.
"""
from __future__ import annotations
from pathlib import Path
import re

REPO = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210")

ITEMS = [
    # file, line_regex, kind, decision, rule_description
    ("v2/simple_profit_capture.py", r"^DELAY = ",                    "strategy-parameter",     "retain", "Execution-latency: enter 2 ticks after signal."),
    ("v2/simple_profit_capture.py", r"^SLIP = ",                     "strategy-parameter",     "retain", "Round-trip slippage of 0.3p subtracted from every trade's pnl."),
    ("v2/simple_profit_capture.py", r"\+4\*3600\*NS",                "strategy-parameter",     "retain", "ML holding window: 4 hours post entry."),
    ("v2/simple_profit_capture.py", r"stamp\(end\)",                 "strategy-parameter",     "retain", "Session deadlines 06->10, 10->14, 14->16, 16->20 UK (yields `stamp(end)`)."),
    ("v2/simple_profit_capture.py", r"ts\[e\] >= deadline",          "strategy-parameter",     "retain", "Replay refuses to enter if fill tick already beyond deadline."),
    ("v2/simple_profit_capture.py", r"end_quote_limited",            "technical-requirement",  "retain-but-flag", "Signals that TIME exit was booked at the last available tick. Not silently excluded (area 5)."),
    ("v2/simple_profit_capture.py", r"if mode==.one_position. and row.entry_ns < until",
                                                                     "unauthorised-restriction","remove",  "one_position per-UTC-date occupancy reset: `until = -1` inside `for date, group in subset.groupby('date')`. Replaced by global occupancy across the universe."),
    ("v2/simple_profit_capture.py", r"daily = p.groupby.*fill_value=0\.0",
                                                                     "unauthorised-restriction","remove",  "Treating evaluated-but-ML-silent days as 0-pip days inflates denominator. Replaced by evaluated-days denominator per family."),
    ("v2/post_entry.py",            r"cooldown_s: int = 300",        "strategy-parameter",     "retain", "ML fire cooldown 5 min between candidate entries."),
    ("v2/post_entry.py",            r"sess_start \+ 100",            "technical-requirement",  "retain", "100-tick warmup after session start before the first ML fire (feature window stability)."),
    ("v2/post_entry.py",            r"at_lo = .* <= 1\.0",           "strategy-parameter",     "retain", "ML fires only when price is within 1p of running session low or high."),
    ("v2/post_entry.py",            r"if score < tau: continue",     "strategy-parameter",     "retain", "ML entry admission threshold tau=0.5."),
    ("v2/post_entry.py",            r"eval_window_ns = np.int64",    "strategy-parameter",     "retain", "ML 4-hour post-entry evaluation horizon."),
    ("v2/post_entry.py",            r"day_end_ns = ",                "technical-requirement",  "retain-but-document", "Post-entry evaluation window is truncated at the signal's UTC-date boundary (cache is per-UTC-day). Affects late-session ML signals."),
    ("src/session_classify.py",     r"if n < 20_000:",               "unauthorised-restriction","remove",  "Arbitrary 20k-tick FRAGMENT threshold. Replaced by per-checkpoint coverage (area 4)."),
    ("src/session_classify.py",     r"if n < 60_000 or hour_span",   "unauthorised-restriction","remove",  "Arbitrary 60k-tick + 20h-span PARTIAL/COMPLETE threshold. Replaced by per-checkpoint coverage (area 4)."),
    ("v2/simple_profit_capture.py", r"grid = np.arange\(start",      "technical-requirement",  "retain", "session_signals() samples the direction window on a 5-min grid; needs each grid point within 60s of a tick."),
    ("v2/simple_profit_capture.py", r"abs\(move\) >= 5",             "strategy-parameter",     "retain", "06_grind: requires |move| >= 5p and path-efficiency >= 0.5."),
    ("v2/simple_profit_capture.py", r"ts\[i\]-t <= 60\*NS",          "technical-requirement",  "retain", "Checkpoint entry requires a tick within 60s of the target time."),
]


def main():
    out = []
    width = 0
    for rel, rx, kind, decision, rule in ITEMS:
        path = REPO / rel
        if not path.exists():
            out.append((rel, "?", kind, decision, rule, "FILE MISSING"))
            continue
        txt = path.read_text().splitlines()
        hit = next((f"{i+1}: {ln.rstrip()}" for i, ln in enumerate(txt) if re.search(rx, ln)), None)
        out.append((rel, hit or "(regex no match)", kind, decision, rule, "ok" if hit else "MISS"))
    print(f"{'file':40s} {'kind':25s} {'decision':20s}  rule")
    for rel, hit, kind, dec, rule, status in out:
        print(f"{rel:40s} {kind:25s} {dec:20s}  {rule}")
        print(f"  @ {hit}  [{status}]")
    print(f"\nTotal items: {len(out)}; remove: {sum(1 for _,_,_,d,_,_ in out if d=='remove')}; "
          f"retain: {sum(1 for _,_,_,d,_,_ in out if d.startswith('retain'))}; "
          f"misses: {sum(1 for _,_,_,_,_,s in out if s=='MISS')}")


if __name__ == "__main__":
    main()
