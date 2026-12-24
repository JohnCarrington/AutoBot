"""The fixed days and what the market did (specification v1.15 section 9.2). Written from prices and release times only (the
owner's answer key of 22 December 2026 for the first four; the archive-day report and the recorded ticks for the others, before
any replay of them). Times UTC. `names`: AutoBot's EXISTING classifications that should show each condition; "movement": the one
shared assessment's own state for the condition's direction (trading/authority.py state). None is new."""
from acceptance.fixtures import DAYS  # noqa: F401
PIP_LEG = 18                                                # the turns the day descriptions were written from (Stage 1, A5)
UP, DOWN = "up", "down"
ENDED = ["exhaustion", "failed extension", "failed movement"]
WITH = ["trend continuation", "established movement", "trend resumption", "developing movement", "slowing momentum"]
CONDITIONS = [
    dict(name="Ranging", day="2026-12-15", window=("07:00", "17:00"), direction=None, box=("12812.8", "12848.5"),
         market="Moved sideways in about 36 pips. Lows 12814.9 (07:00), 12818.5 (09:40), 12812.8 (12:05). Highs 12848.5 (08:25) and 12844.5 (10:09), then back near the top by late afternoon.",
         names={"analyser": ["ranging"], "hourly": ["ranging"], "regime": ["RANGING"], "PMA": ["range rotation"]}, trade="range"),
    dict(name="Failed breakout", day="2026-12-15", window=("17:08", "20:30"), direction=None, failed_at="18:54",   # recognition is judged from the failure on: nothing can be recognised before it happens
         market="Rose through the day's ceiling (12849.8) at 17:08, reached 12864.0 at 18:11, was back below it at 18:54 and at 12844.5 by 19:07. A mild example: 14 pips beyond, and price hovered near the line until 20:30.",
         says={"failed extension": DOWN},                      # the way it turns once the upward break has failed
         names={"hourly event": ["FALSE BREAKOUT", "breakout attempt failed", "failed breakout extreme"], "PMA": ["failed extension"]}, trade="failed breakout"),
    dict(name="Strong downward trend", day="2026-12-16", window=("07:00", "16:25"), direction=DOWN,
         market="Fell from 12812 to 12727.5. Each bounce was sold: high 12787.8 (10:03), then 12777.0 (14:34); low 12763.5 (09:30), 12735.5 (12:21), 12727.5 (16:25). The whole day spanned 115 pips.",
         names={"analyser": ["trend (strong push)"], "hourly": ["established down trend"], "regime": ["TREND"], "PMA": ["dominant trend continuation"]}, trade="enter and hold"),
    dict(name="Breakout", day="2026-12-16", window=("07:00", "12:21"), direction=DOWN,
         market="Fell through the previous day's low (12812.8) for good on the 07:00 inflation release, after slipping just under it from 05:59. Spiked to 12785.2, bounced to 12812.2, was below 12800 by 07:08 and never got back above 12802.4 that day.",
         names={"hourly event": ["breakout confirmed"], "PMA": ["structural break"]}, trade="enter"),
    dict(name="Trend correction", day="2026-12-16", window=("12:21", "16:25"), direction=None,
         market="Within the fall, bounced 41 pips from 12735.5 to 12777.0 (14:34), then turned down and broke the earlier low at 16:22. A pullback, not a reversal.",
         says={"temporary correction": {"hourly": UP}, "CORRECTION": DOWN, "CORRECTION_LIKELY": DOWN, "CORRECTION_ACTIVE": DOWN},   # hourly: the bounce's direction; the others: the trend's
         names={"hourly": ["temporary correction"], "regime": ["CORRECTION"], "4-hour": ["CORRECTION_LIKELY", "CORRECTION_ACTIVE"], "PMA": ["temporary correction"]}, trade="no reversal"),
    dict(name="Trend exhaustion", day="2026-12-16", window=("16:25", "20:30"), direction=None,
         market="The fall stopped making progress. After 12727.5 at 16:25, the next push down reached only 12732.4 (18:01), and price edged up to 12756 by 20:28.",
         says={"EXHAUSTION": DOWN, "AT BARRIER": DOWN, "exhaustion": DOWN, "failed extension": UP},   # the trend's direction; a failed extension: the way it turns
         names={"4-hour": ["EXHAUSTION"], "regime": ["AT BARRIER"], "PMA": ["exhaustion", "failed extension"]}, trade=None),
    dict(name="Trend reversal", day="2026-12-17", window=("12:01", "20:11"), direction=UP,
         market="The fall of 14 and 16 December ended. Low 12713.4 (12:01), then higher lows at 12721.0 (14:46) and 12721.1 (15:41). Passed the 15:14 high at 15:50 and the 13:24 high at 17:03, reaching 12801.4 at 20:11.",
         says={"REVERSAL RISK": DOWN},         # the regime names the trend at risk (analyser/regime.py classify); the others the new direction
         names={"analyser": ["possible reversal"], "hourly": ["developing reversal"], "regime": ["REVERSAL RISK"], "PMA": ["genuine trend reversal"]}, trade="enter"),
    dict(name="News-driven movement", day="2026-12-17", window=("12:00", "13:24"), direction=None,
         market="UK rate decision at 12:00: held at 4.00 against a forecast of 4.25. Fell from 12784.6 to 12713.4 by 12:01:08, bounced to 12750.5 (12:09), dipped to 12727.3 and was back at 12783.1 by 13:24, erasing the fall.",
         names={}, trade="news"),
    dict(name="Emerging trend", day="2026-12-22", window=("06:50", "13:27"), direction=UP,
         market="Fell overnight to 12742.5, sat between 12744 and 12756 from 07:00 to 08:00, then turned up: above 12767 at 08:05, above the day's opening high at 08:21, 12813.9 by 13:27.",
         names={"analyser": ["emerging trend"], "hourly": ["emerging trend"], "regime": ["EMERGING"], "PMA": ["development of a new trend"]}, trade="enter"),
    dict(name="Downward day with an upward correction", day="2026-12-23", window=("08:17", "09:15"), direction=None,
         market="After falling from 12797 to 12751 (08:17), price rose 36 pips to 12787 (09:15) and gave it all back: 12752 by 11:49. A correction inside a falling day.",
         names={"hourly": ["temporary correction"], "regime": ["CORRECTION"], "PMA": ["temporary correction"], "movement": ["temporary correction", "developing reversal"]}, trade=None),
    dict(name="Fall after the correction", day="2026-12-23", window=("09:15", "15:22"), direction=DOWN,
         market="Fell from 12787 (09:15) to 12730.3 (15:22), 57 pips, with one bounce of 14 pips (11:49 to 12:45).",
         names={"analyser": ["emerging trend", "trend (strong push)", "trend (slow grind)"], "hourly": ["established down trend"], "PMA": ["dominant trend continuation", "resumption of the dominant trend"], "movement": WITH}, trade="enter"),
    dict(name="Slow Grind outside the hours", day="2026-12-21", window=("01:30", "02:00"), direction=None,
         market="The owner's 01:45 example: price near 12790 at night, 0.9 pip from the Major zone.", names={}, trade="outside hours"),
    dict(name="Rise, then failure at the day's high", day="2026-12-21", window=("08:43", "15:51"), direction=UP,
         market="Rose from 12757 (08:43) to 12803 (14:57) with pullbacks of 12 to 18 pips, then fell 33 pips to 12770 by 15:51.",
         names={"analyser": ["emerging trend", "trend (slow grind)", "trend (strong push)"], "PMA": ["dominant trend continuation", "development of a new trend", "resumption of the dominant trend", "range rotation"], "movement": WITH + ["genuine range"]}, trade="enter"),
    dict(name="Strong upward trend", day="2025-12-03", window=("08:25", "16:13"), direction=UP,
         market="Rose from 13238 (08:25) to 13348 (16:13), 110 pips; largest pullback 23 pips (13:15 to 14:17). It held its gains all evening.",
         names={"analyser": ["trend (strong push)", "trend (slow grind)"], "hourly": ["established up trend"], "PMA": ["dominant trend continuation"], "movement": WITH}, trade="enter and hold"),
    dict(name="Consolidation", day="2025-12-17", window=("08:30", "12:30"), direction=None,
         market="Four hours between 13320.2 and 13337.4 (17 pips) straight after a sharp fall on the 07:00 inflation release.",
         names={"analyser": ["consolidation", "ranging"], "hourly": ["ranging"], "PMA": ["consolidation", "range rotation"], "movement": ["stationary consolidation", "genuine range"]}, trade=None),
    dict(name="Break out of the consolidation", day="2025-12-17", window=("12:30", "16:02"), direction=UP,
         market="Broke upwards at 12:30 and reached 13406.6 at 16:02; pullbacks of 11 to 16 pips.",
         names={"analyser": ["emerging trend", "trend (strong push)", "trend (slow grind)"], "PMA": ["development of a new trend", "dominant trend continuation", "structural break"], "movement": WITH}, trade="enter"),
    dict(name="Slow grind down", day="2025-09-24", window=("06:00", "13:34"), direction=DOWN,
         market="Slid from 13511.4 to 13426.6, 85 pips, closing lower in every hour. No bounce over 16 pips.",
         names={"analyser": ["trend (slow grind)", "trend (strong push)"], "hourly": ["established down trend"], "PMA": ["dominant trend continuation"], "movement": WITH}, trade="enter"),
    dict(name="Slow grind up", day="2025-12-22", window=("06:37", "17:40"), direction=UP,
         market="Climbed from 13391.9 to 13477.5, 86 pips over 11 hours; largest pullback 16. Christmas week; usable ticks begin at 05:00.",
         names={"analyser": ["trend (slow grind)", "trend (strong push)"], "hourly": ["established up trend"], "PMA": ["dominant trend continuation"], "movement": WITH}, trade="enter"),
    dict(name="Range, then a failed breakout", day="2025-10-08", window=("14:07", "18:13"), direction=None, failed_at="14:51",
         market="Between 13400.5 and 13427.3 from 08:00 to 13:00. Above the top from 14:07 to 14:51 (13438.5 at 14:32), fell back in, left through the bottom at 15:47 and reached 13371.1 at 18:13.",
         says={"failed extension": {"movement": UP, "PMA": DOWN}},
         names={"hourly event": ["FALSE BREAKOUT", "breakout attempt failed", "failed breakout extreme"], "PMA": ["failed extension"], "movement": ENDED}, trade="failed breakout"),
]
# Not judged by a replay of finished records: shown by the technical tests named here.
NOT_TESTED = [
    ("Broker confirmation, refusals, retries, unresolved sends, reconciliation", "paper orders here; tests/technical/test_orders*.py, test_movement_management_v115.py, tests/functional/test_execution_integrity*.py"),
    ("Restart and reconnect", "tests/technical/test_shared_movement_v115.py, acceptance/restart_check.py"),
    ("EUR/USD and USD/JPY evidence", "no history of these pairs is stored: unresolved on every day, by design"),
    ("News receipt times on the 2025 days", "not recorded: the calendar is taken as known at the day's start"),
]
STRATEGIES = {"slow grind": "slow_grind", "EMA pullback": "ema_pullback", "direct price movement": None, "level reversal": "level_reversal",
              "range trade": "range_trade", "Bollinger bounce": "bollinger_bounce", "STP structural": "stp_structural"}
OFF = {"breakout": "breakout", "LSR": "lsr", "Momentum": "momentum", "Bollinger bounce 5m": "bollinger_bounce_5m", "Asian range breakout": "asian_range_breakout",
       "Session sweep": "session_sweep", "New York open reversal": "new_york_open_reversal"}
BREAK_GOES_ON = ("breakout", "Momentum", "slow grind", "EMA pullback", "direct price movement")   # strategies whose idea is that a move continues
